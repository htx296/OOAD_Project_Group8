"""Tests for UC10 Serve Order: automatic assignment, taking tasks back, and the Waiter screen."""
import threading
import time
from datetime import timedelta
from decimal import Decimal

from unittest import skipUnless
from unittest.mock import patch

from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from management.models import Category, MenuItem
from management.services.accounts import set_active, update_account
from ordering.models import Order, OrderItem, OrderStatus, ServiceEvent, Table, TableSession
from staff.auth import end_all_sessions
from staff.models import Role, RoleName, StaffAccount, StaffSession
from staff.services.kitchen import advance_preparation
from staff.services.waiter import (
    assign_waiter_if_unassigned,
    confirm_served,
    get_waiter_tasks,
    reassign_open_tasks,
    retry_waiting_orders,
)


from staff.services import waiter as waiter_rules


class WaiterTestBase(TestCase):
    """Two Waiters (Lan, Khoa), a Cashier, and small helpers to create orders and sessions."""

    PASSWORD = "WaiterPass#1"

    def setUp(self):
        self.waiter_role = Role.objects.create(role_name=RoleName.WAITER)
        self.cashier_role = Role.objects.create(role_name=RoleName.CASHIER)
        self.lan = self._make_staff("waiter.lan", "Vo Ngoc Lan")
        self.khoa = self._make_staff("waiter.khoa", "Dang Minh Khoa")

        table = Table.objects.create(
            table_number="09", table_token="tok_w_09", qr_code_url="http://127.0.0.1:8000/t/tok_w_09/"
        )
        self.table = table
        self.table_session = TableSession.objects.create(table_session_id="sess_w_09", table=table)
        category = Category.objects.create(name="Coffee", display_order=1)
        self.menu_item = MenuItem.objects.create(category=category, name="Latte", price=Decimal("50000.00"))
        self.counter = 0

    # ---- helpers ----
    def _make_staff(self, username, full_name, role=None, is_active=True):
        staff = StaffAccount(username=username, full_name=full_name, role=role or self.waiter_role, is_active=is_active)
        staff.set_password(self.PASSWORD)
        staff.save()
        return staff

    def _sign_in(self, staff, expires_in=timedelta(hours=12)):
        """Create a valid staff session directly (no HTTP)."""
        self.counter += 1
        return StaffSession.objects.create(
            session_id=f"token_{staff.username}_{self.counter}",
            staff=staff,
            expires_at=timezone.now() + expires_in,
            is_valid=True,
        )

    def _ready_order(self, with_event=True, minutes_ago=5):
        """A Ready order. Older orders (bigger minutes_ago) must be assigned first."""
        self.counter += 1
        order = Order.objects.create(
            table=self.table,
            table_session=self.table_session,
            request_id=f"req_w_{self.counter}",
            status=OrderStatus.READY,
            total_amount=Decimal("50000.00"),
            ready_at=timezone.now() - timedelta(minutes=minutes_ago),
        )
        OrderItem.objects.create(
            order=order,
            item=self.menu_item,
            item_name_snapshot="Latte",
            unit_price_snapshot=Decimal("50000.00"),
            quantity=1,
            notes="",
            subtotal=Decimal("50000.00"),
        )
        if with_event:
            ServiceEvent.objects.create(order=order)
        return order

    def _assigned_order(self, waiter, minutes_ago=5):
        order = self._ready_order(minutes_ago=minutes_ago)
        ServiceEvent.objects.filter(order=order).update(waiter=waiter, assigned_at=timezone.now())
        return order

    def _waiter_of(self, order):
        return ServiceEvent.objects.get(order=order).waiter


class AutomaticAssignmentTests(WaiterTestBase):
    """Happy path: Ready order with nobody signed in, then a Waiter signs in."""

    def test_ready_order_without_waiter_signed_in_stays_unassigned(self):
        order = self._ready_order()
        self.assertEqual(retry_waiting_orders(), 0)
        self.assertIsNone(self._waiter_of(order))

    def test_waiter_signs_in_later_and_retry_assigns_the_order(self):
        order = self._ready_order()
        self.assertEqual(retry_waiting_orders(), 0)
        self._sign_in(self.lan)
        self.assertEqual(retry_waiting_orders(), 1)
        event = ServiceEvent.objects.get(order=order)
        self.assertEqual(event.waiter, self.lan)
        self.assertIsNotNone(event.assigned_at)

    def test_retry_does_nothing_twice(self):
        self._ready_order()
        self._sign_in(self.lan)
        self.assertEqual(retry_waiting_orders(), 1)
        self.assertEqual(retry_waiting_orders(), 0)

    def test_ready_order_without_service_event_row_does_not_crash(self):
        order = self._ready_order(with_event=False)
        self.assertEqual(retry_waiting_orders(), 0)  # nobody signed in: no crash, row is created
        self._sign_in(self.lan)
        self.assertEqual(retry_waiting_orders(), 1)
        self.assertEqual(self._waiter_of(order), self.lan)

    def test_oldest_ready_order_is_assigned_first(self):
        newer = self._ready_order(minutes_ago=1)
        older = self._ready_order(minutes_ago=30)
        self._sign_in(self.lan)
        self._sign_in(self.khoa)
        retry_waiting_orders()
        # The first Waiter chosen is the one with the lowest staff_id (a tie), so Lan gets the older order.
        self.assertEqual(self._waiter_of(older), self.lan)
        self.assertEqual(self._waiter_of(newer), self.khoa)

    def test_only_ready_orders_are_assigned(self):
        order = self._ready_order()
        Order.objects.filter(pk=order.pk).update(status=OrderStatus.PREPARING)
        self._sign_in(self.lan)
        self.assertEqual(retry_waiting_orders(), 0)
        self.assertIsNone(self._waiter_of(order))

    def test_served_order_is_never_reassigned(self):
        order = self._ready_order()
        ServiceEvent.objects.filter(order=order).update(served_at=timezone.now())
        self._sign_in(self.lan)
        self.assertEqual(retry_waiting_orders(), 0)
        self.assertIsNone(self._waiter_of(order))


class LoginAssignmentTests(WaiterTestBase):
    def test_waiting_order_is_assigned_at_login(self):
        order = self._ready_order()
        self.client.post(reverse("staff:login"), {"username": "waiter.lan", "password": self.PASSWORD})
        self.assertEqual(self._waiter_of(order), self.lan)

    def test_served_today_counts_only_today(self):
        for when in (timezone.now(), timezone.now() - timedelta(days=2)):
            order = self._assigned_order(self.lan)
            ServiceEvent.objects.filter(order=order).update(served_at=when)
        self.assertEqual(get_waiter_tasks(self.lan)["served_today"], 1)


class LoadBalancingTests(WaiterTestBase):
    def test_next_waiter_is_tried_when_the_first_choice_just_left(self):
        # UC10 A5
        self._sign_in(self.lan)
        self._sign_in(self.khoa)
        order = self._ready_order()
        real = waiter_rules._lock_if_on_duty

        def lan_just_left(staff_id):
            return None if staff_id == self.lan.staff_id else real(staff_id)

        with patch.object(waiter_rules, "_lock_if_on_duty", side_effect=lan_just_left):
            self.assertEqual(assign_waiter_if_unassigned(order.order_id), self.khoa)

    def test_waiter_with_fewest_open_tasks_gets_the_order(self):
        self._sign_in(self.lan)
        self._sign_in(self.khoa)
        self._assigned_order(self.lan)
        self._assigned_order(self.lan)
        self._assigned_order(self.khoa)
        order = self._ready_order()
        self.assertEqual(assign_waiter_if_unassigned(order.pk), self.khoa)

    def test_served_tasks_do_not_count_as_open(self):
        self._sign_in(self.lan)
        self._sign_in(self.khoa)
        for _ in range(3):  # Lan served three, so she has no OPEN task
            done = self._assigned_order(self.lan)
            ServiceEvent.objects.filter(order=done).update(served_at=timezone.now())
        self._assigned_order(self.khoa)
        order = self._ready_order()
        self.assertEqual(assign_waiter_if_unassigned(order.pk), self.lan)

    def test_waiter_without_session_is_not_chosen_even_with_no_tasks(self):
        self._sign_in(self.khoa)
        self._assigned_order(self.khoa)  # Khoa is busier, but Lan is not signed in
        order = self._ready_order()
        self.assertEqual(assign_waiter_if_unassigned(order.pk), self.khoa)

    def test_assign_loses_the_race_when_the_order_already_has_a_waiter(self):
        self._sign_in(self.lan)
        self._sign_in(self.khoa)
        order = self._ready_order()
        first = assign_waiter_if_unassigned(order.pk)
        second = assign_waiter_if_unassigned(order.pk)  # second click of the "race"
        self.assertIsNotNone(first)
        self.assertIsNone(second)
        self.assertEqual(self._waiter_of(order), first)  # the first one is not overwritten

    def test_only_waiter_role_is_chosen(self):
        cashier = self._make_staff("cashier.minh", "Tran Van Minh", role=self.cashier_role)
        self._sign_in(cashier)
        order = self._ready_order()
        self.assertIsNone(assign_waiter_if_unassigned(order.pk))

    def test_deactivated_waiter_is_not_chosen(self):
        self._sign_in(self.lan)
        StaffAccount.objects.filter(pk=self.lan.pk).update(is_active=False)
        order = self._ready_order()
        self.assertIsNone(assign_waiter_if_unassigned(order.pk))

    def test_excluded_waiter_is_not_chosen(self):
        self._sign_in(self.lan)
        order = self._ready_order()
        self.assertIsNone(assign_waiter_if_unassigned(order.pk, exclude_staff_id=self.lan.pk))


class ReassignOpenTasksTests(WaiterTestBase):
    def test_logout_of_lan_moves_open_tasks_to_khoa(self):
        client = Client()
        client.post(reverse("staff:login"), {"username": "waiter.lan", "password": self.PASSWORD})
        self._sign_in(self.khoa)
        orders = [self._assigned_order(self.lan) for _ in range(2)]

        client.post(reverse("staff:logout"))  # calls invalidate_staff_session -> reassign_open_tasks

        for order in orders:
            self.assertEqual(self._waiter_of(order), self.khoa)

    def test_reassign_returns_number_of_tasks_taken_back(self):
        self._sign_in(self.khoa)
        self._assigned_order(self.lan)
        self._assigned_order(self.lan)
        self.assertEqual(reassign_open_tasks(self.lan.pk), 2)

    def test_only_lan_exists_tasks_stay_unassigned_and_nothing_crashes(self):
        order = self._assigned_order(self.lan)
        self.assertEqual(reassign_open_tasks(self.lan.pk), 1)
        event = ServiceEvent.objects.get(order=order)
        self.assertIsNone(event.waiter)
        self.assertIsNone(event.assigned_at)

    def test_still_signed_in_on_another_device_nothing_is_taken(self):
        phone = self._sign_in(self.lan)
        self._sign_in(self.lan)  # second device
        self._sign_in(self.khoa)
        order = self._assigned_order(self.lan)
        StaffSession.objects.filter(pk=phone.pk).update(is_valid=False)  # logout on the phone only
        self.assertEqual(reassign_open_tasks(self.lan.pk), 0)
        self.assertEqual(self._waiter_of(order), self.lan)

    def test_role_change_to_cashier_takes_tasks_back(self):
        self._sign_in(self.lan)
        self._sign_in(self.khoa)
        order = self._assigned_order(self.lan)
        StaffAccount.objects.filter(pk=self.lan.pk).update(role=self.cashier_role)
        end_all_sessions(self.lan.pk)  # what UC14 calls after a role change
        self.assertEqual(self._waiter_of(order), self.khoa)

    def test_deactivation_takes_tasks_back(self):
        self._sign_in(self.lan)
        self._sign_in(self.khoa)
        order = self._assigned_order(self.lan)
        StaffAccount.objects.filter(pk=self.lan.pk).update(is_active=False)
        end_all_sessions(self.lan.pk)
        self.assertEqual(self._waiter_of(order), self.khoa)

    def test_served_tasks_are_never_taken_back(self):
        order = self._assigned_order(self.lan)
        ServiceEvent.objects.filter(order=order).update(served_at=timezone.now())
        self.assertEqual(reassign_open_tasks(self.lan.pk), 0)
        self.assertEqual(self._waiter_of(order), self.lan)

    def test_person_without_tasks_returns_zero(self):
        self.assertEqual(reassign_open_tasks(self.lan.pk), 0)
        self.assertEqual(reassign_open_tasks(99999), 0)  # unknown id


class SessionExpiryTests(WaiterTestBase):
    def test_expired_session_tasks_go_to_the_other_waiter(self):
        self._sign_in(self.lan, expires_in=timedelta(minutes=-1))  # 12 h are over, is_valid still True
        self._sign_in(self.khoa)
        order = self._assigned_order(self.lan)
        # Step 1 takes the task back, step 2 of the same run gives it to Khoa.
        self.assertEqual(retry_waiting_orders(), 1)
        self.assertEqual(self._waiter_of(order), self.khoa)

    def test_session_boundary_exactly_now_counts_as_expired(self):
        self._sign_in(self.lan, expires_in=timedelta(seconds=0))
        order = self._assigned_order(self.lan)
        retry_waiting_orders()
        self.assertIsNone(self._waiter_of(order))

    def test_waiter_with_valid_session_keeps_the_tasks(self):
        self._sign_in(self.lan)
        order = self._assigned_order(self.lan)
        retry_waiting_orders()
        self.assertEqual(self._waiter_of(order), self.lan)

    def test_waiter_with_one_expired_and_one_valid_session_keeps_the_tasks(self):
        self._sign_in(self.lan, expires_in=timedelta(hours=-1))
        self._sign_in(self.lan)
        order = self._assigned_order(self.lan)
        retry_waiting_orders()
        self.assertEqual(self._waiter_of(order), self.lan)

    def test_invalidated_session_tasks_are_taken_back(self):
        session = self._sign_in(self.lan)
        order = self._assigned_order(self.lan)
        StaffSession.objects.filter(pk=session.pk).update(is_valid=False)
        retry_waiting_orders()
        self.assertIsNone(self._waiter_of(order))

    def test_retry_takes_back_tasks_of_a_cashier_with_tasks(self):
        self._sign_in(self.lan)
        order = self._assigned_order(self.lan)
        StaffAccount.objects.filter(pk=self.lan.pk).update(role=self.cashier_role)
        retry_waiting_orders()
        self.assertIsNone(self._waiter_of(order))


class WaiterScreenAndAuthorizationTests(WaiterTestBase):
    def _login(self, username):
        client = Client()
        client.post(reverse("staff:login"), {"username": username, "password": self.PASSWORD})
        return client

    def test_lan_cannot_mark_khoas_order_as_served(self):
        order = self._assigned_order(self.khoa)
        ok, message = confirm_served(order.pk, self.lan)
        self.assertFalse(ok)
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.READY)
        self.assertIsNone(ServiceEvent.objects.get(order=order).served_at)

    def test_lan_cannot_serve_khoas_order_through_the_page(self):
        self._sign_in(self.khoa)  # otherwise Lan's login would move the task to Lan
        order = self._assigned_order(self.khoa)
        client = self._login("waiter.lan")
        response = client.post(reverse("staff:waiter_serve", args=[order.pk]), HTTP_HX_REQUEST="true")
        self.assertEqual(response.context["flash_type"], "danger")
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.READY)

    def test_waiter_cannot_serve_an_unassigned_order(self):
        order = self._ready_order()
        ok, _ = confirm_served(order.pk, self.lan)
        self.assertFalse(ok)
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.READY)

    def test_waiter_cannot_serve_an_order_without_service_event_row(self):
        order = self._ready_order(with_event=False)
        ok, _ = confirm_served(order.pk, self.lan)
        self.assertFalse(ok)

    def test_assigned_waiter_can_serve_own_order(self):
        order = self._assigned_order(self.lan)
        ok, _ = confirm_served(order.pk, self.lan)
        self.assertTrue(ok)
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.SERVED)

    def test_task_taken_back_cannot_be_served_by_the_old_waiter(self):
        order = self._assigned_order(self.lan)
        reassign_open_tasks(self.lan.pk)
        ok, _ = confirm_served(order.pk, self.lan)
        self.assertFalse(ok)

    def test_unassigned_ready_orders_appear_on_the_waiter_screen(self):
        client = self._login("waiter.lan")  # before the orders: logging in assigns waiting ones
        unassigned = self._ready_order(minutes_ago=10)
        no_event = self._ready_order(with_event=False, minutes_ago=8)
        own = self._assigned_order(self.lan, minutes_ago=5)

        response = client.get(reverse("staff:waiter_tasks"))

        tasks = {t["id"]: t for t in response.context["tasks"]}
        self.assertEqual(set(tasks), {unassigned.pk, no_event.pk, own.pk})
        self.assertTrue(tasks[unassigned.pk]["unassigned"])
        self.assertTrue(tasks[no_event.pk]["unassigned"])
        self.assertFalse(tasks[own.pk]["unassigned"])
        self.assertContains(response, "Unassigned")

    def test_unassigned_order_has_no_serve_button_but_own_order_has(self):
        client = self._login("waiter.lan")  # before the orders: logging in assigns waiting ones
        unassigned = self._ready_order()
        own = self._assigned_order(self.lan)
        response = client.get(reverse("staff:waiter_tasks_partial"))
        self.assertNotContains(response, reverse("staff:waiter_serve", args=[unassigned.pk]))
        self.assertContains(response, reverse("staff:waiter_serve", args=[own.pk]))

    def test_other_waiters_orders_and_served_orders_are_not_shown(self):
        khoas = self._assigned_order(self.khoa)
        served = self._assigned_order(self.lan)
        ServiceEvent.objects.filter(order=served).update(served_at=timezone.now())
        Order.objects.filter(pk=served.pk).update(status=OrderStatus.SERVED)
        preparing = self._ready_order()
        Order.objects.filter(pk=preparing.pk).update(status=OrderStatus.PREPARING)
        ids = [t["id"] for t in get_waiter_tasks(self.lan)["tasks"]]
        self.assertNotIn(khoas.pk, ids)
        self.assertNotIn(served.pk, ids)
        self.assertNotIn(preparing.pk, ids)

    def test_waiter_screen_uses_a_fixed_number_of_queries(self):
        for minutes in range(1, 6):
            self._ready_order(minutes_ago=minutes)
        # select_related + prefetch_related: no query per order (no N+1).
        waiter = StaffAccount.objects.select_related("role").get(pk=self.lan.pk)  # as the login does
        with self.assertNumQueries(3):  # orders (with table and event), items, served_today
            get_waiter_tasks(waiter)

    def test_non_waiter_cannot_open_the_waiter_screen(self):
        self._make_staff("cashier.minh", "Tran Van Minh", role=self.cashier_role)
        client = self._login("cashier.minh")
        self.assertEqual(client.get(reverse("staff:waiter_tasks")).status_code, 403)


class ReLoginSameDeviceTests(WaiterTestBase):
    """A login ends the session that this browser already had (its cookie is replaced)."""

    def _post_login(self, client, username, password=None):
        return client.post(reverse("staff:login"), {"username": username, "password": password or self.PASSWORD})

    def _token(self, client):
        return client.cookies["staff_session_token"].value

    def _is_valid(self, token):
        return StaffSession.objects.get(session_id=token).is_valid

    def test_same_waiter_signs_in_again_keeps_tasks_and_one_logout_is_enough(self):
        client = Client()
        self._post_login(client, "waiter.lan")
        first = self._token(client)
        self._sign_in(self.khoa)
        order = self._assigned_order(self.lan)
        assigned_at = ServiceEvent.objects.get(order=order).assigned_at

        self._post_login(client, "waiter.lan")

        self.assertFalse(self._is_valid(first))
        self.assertTrue(self._is_valid(self._token(client)))
        event = ServiceEvent.objects.get(order=order)
        self.assertEqual((event.waiter, event.assigned_at), (self.lan, assigned_at))

        client.post(reverse("staff:logout"))
        self.assertFalse(StaffSession.objects.filter(staff=self.lan, is_valid=True).exists())
        self.assertEqual(self._waiter_of(order), self.khoa)

    def test_another_person_signs_in_and_previous_tasks_are_reassigned(self):
        client = Client()
        self._post_login(client, "waiter.lan")
        first = self._token(client)
        order = self._assigned_order(self.lan)

        self._post_login(client, "waiter.khoa")

        self.assertFalse(self._is_valid(first))
        self.assertEqual(self._waiter_of(order), self.khoa)

    def test_failed_login_ends_nothing(self):
        client = Client()
        self._post_login(client, "waiter.lan")
        first = self._token(client)
        self._sign_in(self.khoa)
        order = self._assigned_order(self.lan)

        self._post_login(client, "waiter.khoa", "wrong-password")

        self.assertTrue(self._is_valid(first))
        self.assertEqual(self._token(client), first)
        self.assertEqual(self._waiter_of(order), self.lan)

    def test_sessions_on_other_devices_stay_valid(self):
        phone, tablet = Client(), Client()
        self._post_login(phone, "waiter.lan")
        self._post_login(tablet, "waiter.lan")
        phone_token = self._token(phone)
        order = self._assigned_order(self.lan)

        self._post_login(tablet, "waiter.lan")
        self._post_login(tablet, "waiter.khoa")

        self.assertTrue(self._is_valid(phone_token))
        self.assertEqual(self._waiter_of(order), self.lan)


@skipUnless(connection.vendor == "mysql", "needs real concurrent transactions (MySQL)")
class OrdersReadyAtOnceTests(TransactionTestCase):
    """Two orders that become Ready at the same moment are shared out between the Waiters."""

    PASSWORD = WaiterTestBase.PASSWORD
    setUp = WaiterTestBase.setUp
    _make_staff = WaiterTestBase._make_staff
    _sign_in = WaiterTestBase._sign_in
    _ready_order = WaiterTestBase._ready_order

    ROUNDS = 10  # one round can pass by luck

    def _two_preparing_orders(self):
        ServiceEvent.objects.all().delete()
        Order.objects.all().delete()
        orders = [self._ready_order(with_event=False) for _ in range(2)]
        Order.objects.update(status=OrderStatus.PREPARING)
        return orders

    def _at_once(self, *calls):
        barrier = threading.Barrier(len(calls))
        errors = []

        def run(call):
            try:
                connections["default"].ensure_connection()
                barrier.wait()
                call()
            except Exception as exc:  # a thread's error would not fail the test by itself
                errors.append(exc)
            finally:
                connections["default"].close()

        threads = [threading.Thread(target=run, args=(call,)) for call in calls]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])

    def _mark_ready(self, order):
        return lambda: advance_preparation(order.pk, OrderStatus.PREPARING)

    def test_two_orders_ready_at_once_go_to_two_waiters(self):
        self._sign_in(self.lan)
        self._sign_in(self.khoa)
        for _ in range(self.ROUNDS):
            orders = self._two_preparing_orders()
            self._at_once(*[self._mark_ready(order) for order in orders])
            waiters = set(ServiceEvent.objects.values_list("waiter_id", flat=True))
            self.assertEqual(waiters, {self.lan.pk, self.khoa.pk})

    def test_deactivating_a_waiter_while_orders_become_ready_does_not_deadlock(self):
        manager = self._make_staff("manager.hoa", "Nguyen Thi Hoa", Role.objects.create(role_name=RoleName.MANAGER))
        minh = self._make_staff("waiter.minh", "Tran Van Minh")
        for staff in (self.lan, self.khoa, minh):
            self._sign_in(staff)
        for _ in range(self.ROUNDS):
            StaffAccount.objects.filter(pk=minh.pk).update(is_active=True)
            self._sign_in(minh)
            orders = self._two_preparing_orders()
            old = self._ready_order()
            ServiceEvent.objects.filter(order=old).update(waiter=minh)
            self._at_once(*[self._mark_ready(order) for order in orders],
                          lambda: set_active(minh.pk, False, manager.pk))
            self.assertFalse(ServiceEvent.objects.filter(waiter=minh).exists())

    def test_changing_a_waiter_password_while_orders_become_ready_does_not_deadlock(self):
        manager = self._make_staff("manager.hoa", "Nguyen Thi Hoa", Role.objects.create(role_name=RoleName.MANAGER))
        minh = self._make_staff("waiter.minh", "Tran Van Minh")
        for staff in (self.lan, self.khoa):
            self._sign_in(staff)
        data = {"username": minh.username, "full_name": minh.full_name, "role": RoleName.WAITER,
                "password": "NewWaiterPass#2"}

        def ready_a_bit_later(order):
            time.sleep(0.05)  # the change now holds Minh's account and is hashing the new password
            advance_preparation(order.pk, OrderStatus.PREPARING)

        for _ in range(3):
            self._sign_in(minh)
            orders = self._two_preparing_orders()
            old = self._ready_order()
            ServiceEvent.objects.filter(order=old).update(waiter=minh)
            self._at_once(*[lambda order=order: ready_a_bit_later(order) for order in orders],
                          lambda: update_account(minh.pk, data, manager.pk))
            self.assertFalse(ServiceEvent.objects.filter(waiter=minh).exists())
