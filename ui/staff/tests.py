import re
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from management.models import Category, MenuItem
from ordering.models import (
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    ServiceEvent,
    Table,
    TableSession,
)
from staff.auth import SESSION_COOKIE_NAME
from staff.models import Role, RoleName, StaffAccount, StaffSession


class StaffModelTests(TestCase):
    def setUp(self):
        self.role = Role.objects.create(role_name=RoleName.CASHIER, description="Cashier role")

    def test_password_hashing_and_verification(self):
        acct = StaffAccount(username="cashier.test", full_name="Test Cashier", role=self.role)
        acct.set_password("StrongPass#123")
        acct.save()

        acct.refresh_from_db()
        self.assertNotEqual(acct.password_hash, "StrongPass#123")
        self.assertTrue(acct.check_password("StrongPass#123"))
        self.assertFalse(acct.check_password("wrong"))

    def test_username_and_role_name_unique(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Role.objects.create(role_name=RoleName.CASHIER)

        StaffAccount.objects.create(
            username="dup.user",
            password_hash="hash",
            full_name="One",
            role=self.role,
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffAccount.objects.create(
                username="dup.user",
                password_hash="hash",
                full_name="Two",
                role=self.role,
            )

    def test_staff_session_pk_token(self):
        acct = StaffAccount.objects.create(
            username="kitchen.test",
            password_hash="hash",
            full_name="Kitchen Test",
            role=self.role,
        )
        sess = StaffSession.objects.create(
            session_id="tok_abc123",
            staff=acct,
            expires_at=timezone.now() + timedelta(hours=12),
        )
        self.assertTrue(sess.is_valid)
        self.assertEqual(sess.pk, "tok_abc123")


class StaffAuthRBACTests(TestCase):
    def setUp(self):
        self.roles = {
            name: Role.objects.create(role_name=name)
            for name in (RoleName.KITCHEN, RoleName.CASHIER, RoleName.WAITER, RoleName.MANAGER)
        }
        self.password = "SecretPass#99"
        self.kitchen = self._make_user("kitchen.tuan", "Le Anh Tuan", RoleName.KITCHEN)
        self.cashier = self._make_user("cashier.minh", "Tran Van Minh", RoleName.CASHIER)
        self.waiter = self._make_user("waiter.lan", "Vo Ngoc Lan", RoleName.WAITER)
        self.manager = self._make_user("manager.hoa", "Nguyen Thi Hoa", RoleName.MANAGER)
        self.inactive = self._make_user("waiter.off", "Inactive User", RoleName.WAITER, is_active=False)

    def _make_user(self, username, full_name, role_name, is_active=True):
        acct = StaffAccount(username=username, full_name=full_name, role=self.roles[role_name], is_active=is_active)
        acct.set_password(self.password)
        acct.save()
        return acct

    def _login(self, username, password=None):
        return self.client.post(
            reverse("staff:login"),
            {"username": username, "password": self.password if password is None else password},
        )

    def test_anonymous_redirects_to_login_and_htmx_returns_204_hx_redirect(self):
        for url_name in ("staff:kitchen_queue", "staff:cashier", "staff:waiter_tasks", "management:menu"):
            resp = self.client.get(reverse(url_name))
            self.assertRedirects(resp, reverse("staff:login"), fetch_redirect_response=False)

        hx_resp = self.client.get(reverse("staff:kitchen_queue_partial"), HTTP_HX_REQUEST="true")
        self.assertEqual(hx_resp.status_code, 204)
        self.assertEqual(hx_resp.headers["HX-Redirect"], reverse("staff:login"))

    def test_failed_login_logs_warning_without_password(self):
        with self.assertLogs("staff.views", level="WARNING") as cm:
            resp = self._login("kitchen.tuan", password="WrongPassword!1")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["error"])
        self.assertNotIn(SESSION_COOKIE_NAME, resp.cookies)
        joined = " ".join(cm.output)
        self.assertIn("kitchen.tuan", joined)
        self.assertNotIn("WrongPassword!1", joined)

        inactive_resp = self._login("waiter.off")
        self.assertEqual(inactive_resp.status_code, 200)
        self.assertTrue(inactive_resp.context["error"])

    def test_login_creates_session_and_redirects_by_role(self):
        expected_homes = [
            ("kitchen.tuan", "staff:kitchen_queue"),
            ("cashier.minh", "staff:cashier"),
            ("waiter.lan", "staff:waiter_tasks"),
            ("manager.hoa", "management:menu"),
        ]
        for username, home_name in expected_homes:
            resp = self._login(username)
            self.assertRedirects(resp, reverse(home_name), fetch_redirect_response=False)
            cookie = resp.cookies[SESSION_COOKIE_NAME]
            self.assertTrue(cookie["httponly"])
            sess = StaffSession.objects.get(session_id=cookie.value)
            self.assertTrue(sess.is_valid)
            self.assertEqual(sess.staff.username, username)

    def test_rbac_enforcement_and_manager_inherits_cashier(self):
        self._login("kitchen.tuan")
        self.assertEqual(self.client.get(reverse("staff:kitchen_queue")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staff:cashier")).status_code, 403)
        self.assertEqual(self.client.get(reverse("management:menu")).status_code, 403)
        self.assertContains(self.client.get(reverse("staff:kitchen_queue")), reverse("staff:logout"), count=2)

        self._login("manager.hoa")
        self.assertEqual(self.client.get(reverse("management:menu")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staff:cashier")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staff:history")).status_code, 200)
        self.assertEqual(self.client.get(reverse("staff:kitchen_queue")).status_code, 403)

        self._login("waiter.lan")
        w_resp = self.client.get(reverse("staff:waiter_tasks"))
        self.assertEqual(w_resp.status_code, 200)
        self.assertContains(w_resp, "Vo Ngoc Lan")
        self.assertContains(w_resp, reverse("staff:logout"), count=1)

    def test_logout_invalidates_session_and_requires_post(self):
        self.assertEqual(self.client.get(reverse("staff:logout")).status_code, 405)

        login_resp = self._login("cashier.minh")
        token = login_resp.cookies[SESSION_COOKIE_NAME].value

        logout_resp = self.client.post(reverse("staff:logout"))
        self.assertRedirects(logout_resp, reverse("staff:login"), fetch_redirect_response=False)
        self.assertFalse(StaffSession.objects.get(session_id=token).is_valid)

        # Even if client replays the old token, access is denied.
        self.client.cookies[SESSION_COOKIE_NAME] = token
        after_resp = self.client.get(reverse("staff:cashier"))
        self.assertRedirects(after_resp, reverse("staff:login"), fetch_redirect_response=False)

    def test_expired_session_rejected(self):
        sess = StaffSession.objects.create(
            session_id="expired_tok_123",
            staff=self.cashier,
            expires_at=timezone.now() - timedelta(minutes=1),
            is_valid=True,
        )
        self.client.cookies[SESSION_COOKIE_NAME] = sess.session_id
        resp = self.client.get(reverse("staff:cashier"))
        self.assertRedirects(resp, reverse("staff:login"), fetch_redirect_response=False)


class KitchenWorkflowTests(TestCase):
    def setUp(self):
        self.kitchen_role = Role.objects.create(role_name=RoleName.KITCHEN)
        self.kitchen = StaffAccount(
            username="kitchen.tuan",
            full_name="Le Anh Tuan",
            role=self.kitchen_role,
        )
        self.kitchen.set_password("KitchenPass#1")
        self.kitchen.save()
        self.client.post(
            reverse("staff:login"),
            {"username": "kitchen.tuan", "password": "KitchenPass#1"},
        )

        self.table = Table.objects.create(
            table_number="05",
            table_token="tok_k_05",
            qr_code_url="http://127.0.0.1:8000/t/tok_k_05/",
        )
        self.ts = TableSession.objects.create(
            table_session_id="sess_k_05",
            table=self.table,
            is_active=True,
        )
        self.cat = Category.objects.create(name="Coffee", display_order=1)
        self.item = MenuItem.objects.create(
            category=self.cat,
            name="Coconut Coffee",
            price=Decimal("49000.00"),
        )
        now = timezone.now()
        self.older_order = Order.objects.create(
            table=self.table,
            table_session=self.ts,
            request_id="req_k_old",
            status=OrderStatus.PENDING,
            total_amount=Decimal("49000.00"),
            created_at=now - timedelta(minutes=5),
        )
        OrderItem.objects.create(
            order=self.older_order,
            item=self.item,
            item_name_snapshot="Coconut Coffee",
            unit_price_snapshot=Decimal("49000.00"),
            quantity=1,
            notes="Less ice",
            subtotal=Decimal("49000.00"),
        )
        self.newer_order = Order.objects.create(
            table=self.table,
            table_session=self.ts,
            request_id="req_k_new",
            status=OrderStatus.PENDING,
            total_amount=Decimal("98000.00"),
            created_at=now - timedelta(minutes=1),
        )
        OrderItem.objects.create(
            order=self.newer_order,
            item=self.item,
            item_name_snapshot="Coconut Coffee",
            unit_price_snapshot=Decimal("49000.00"),
            quantity=2,
            notes="",
            subtotal=Decimal("98000.00"),
        )

    def test_queue_lists_pending_orders_fifo(self):
        resp = self.client.get(reverse("staff:kitchen_queue"))
        self.assertEqual(resp.status_code, 200)
        order_ids = [o["id"] for o in resp.context["orders"]]
        self.assertEqual(order_ids, [self.older_order.order_id, self.newer_order.order_id])
        self.assertContains(resp, "Less ice")

    def test_confirm_sets_awaiting_payment_and_deadline_once(self):
        confirm_url = reverse("staff:kitchen_confirm", args=[self.older_order.order_id])
        resp1 = self.client.post(confirm_url, HTTP_HX_REQUEST="true")
        self.assertEqual(resp1.status_code, 200)

        self.older_order.refresh_from_db()
        self.assertEqual(self.older_order.status, OrderStatus.AWAITING_PAYMENT)
        self.assertIsNotNone(self.older_order.confirmed_at)
        self.assertEqual(
            self.older_order.payment_deadline,
            self.older_order.confirmed_at + timedelta(minutes=settings.PAYMENT_WINDOW_MINUTES),
        )
        self.assertEqual([o["id"] for o in resp1.context["orders"]], [self.newer_order.order_id])
        self.assertEqual(resp1.context["flash_type"], "success")

        first_deadline = self.older_order.payment_deadline
        resp2 = self.client.post(confirm_url, HTTP_HX_REQUEST="true")
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.context["flash_type"], "danger")
        self.older_order.refresh_from_db()
        self.assertEqual(self.older_order.payment_deadline, first_deadline)


class CashierWorkflowTests(TestCase):
    def setUp(self):
        self.role = Role.objects.create(role_name=RoleName.CASHIER)
        self.cashier = StaffAccount(username="cashier.minh", full_name="Tran Van Minh", role=self.role)
        self.cashier.set_password("CashPass#1")
        self.cashier.save()
        self.client.post(reverse("staff:login"), {"username": "cashier.minh", "password": "CashPass#1"})

        self.table = Table.objects.create(
            table_number="05",
            table_token="tok_ca_05",
            qr_code_url="http://127.0.0.1:8000/t/tok_ca_05/",
        )
        self.ts = TableSession.objects.create(table_session_id="sess_ca_05", table=self.table, is_active=True)
        self.cat = Category.objects.create(name="Coffee", display_order=1)
        self.item = MenuItem.objects.create(category=self.cat, name="Americano", price=Decimal("38000.00"))

        self.cash_order = Order.objects.create(
            table=self.table,
            table_session=self.ts,
            request_id="req_ca_cash",
            status=OrderStatus.AWAITING_PAYMENT,
            total_amount=Decimal("76000.00"),
            confirmed_at=timezone.now(),
            payment_deadline=timezone.now() + timedelta(minutes=8),
        )
        OrderItem.objects.create(
            order=self.cash_order,
            item=self.item,
            item_name_snapshot="Americano",
            unit_price_snapshot=Decimal("38000.00"),
            quantity=2,
            notes="",
            subtotal=Decimal("76000.00"),
        )
        self.payment = Payment.objects.create(
            order=self.cash_order,
            method=PaymentMethod.CASH,
            amount=Decimal("76000.00"),
            status=PaymentStatus.PENDING,
        )

    def test_cashier_search_and_confirm_cash_payment_idempotent(self):
        board = self.client.get(reverse("staff:cashier"), {"q": "table 5"})
        self.assertEqual(board.status_code, 200)
        self.assertEqual([o["id"] for o in board.context["cash_orders"]], [self.cash_order.order_id])
        self.assertEqual(board.context["kpi_awaiting"], 1)
        self.assertEqual(board.context["kpi_confirmed"], 0)
        self.assertEqual(board.context["kpi_collected"], Decimal("0.00"))

        confirm_url = reverse("staff:cashier_confirm", args=[self.cash_order.order_id])
        r1 = self.client.post(confirm_url, HTTP_HX_REQUEST="true")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.context["flash_type"], "success")
        self.assertEqual(r1.context["kpi_awaiting"], 0)
        self.assertEqual(r1.context["kpi_confirmed"], 1)
        self.assertEqual(r1.context["kpi_collected"], Decimal("76000.00"))

        self.cash_order.refresh_from_db()
        self.payment.refresh_from_db()
        self.assertEqual(self.cash_order.status, OrderStatus.PAID)
        self.assertEqual(self.payment.status, PaymentStatus.SUCCESS)
        self.assertEqual(self.payment.confirmed_by_staff_id, self.cashier.staff_id)
        paid_at_first = self.payment.paid_at
        self.assertIsNotNone(paid_at_first)

        # Idempotent second confirm keeps KPIs and timestamps intact.
        r2 = self.client.post(confirm_url, HTTP_HX_REQUEST="true")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.context["flash_type"], "success")
        self.assertEqual(r2.context["kpi_confirmed"], 1)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.paid_at, paid_at_first)

    def test_cash_is_not_reported_as_recorded_for_an_order_paid_another_way(self):
        url = reverse("staff:cashier_confirm", args=[self.cash_order.order_id])
        for method in (PaymentMethod.EWALLET, PaymentMethod.BANK_CARD):
            for status in (OrderStatus.PAID, OrderStatus.PREPARING, OrderStatus.SERVED):
                with self.subTest(method=method, status=status):
                    Order.objects.filter(pk=self.cash_order.pk).update(status=status)
                    Payment.objects.filter(pk=self.payment.pk).update(method=method, status=PaymentStatus.SUCCESS)
                    response = self.client.post(url, HTTP_HX_REQUEST="true")
                    self.assertEqual(response.context["flash_type"], "danger")
                    self.assertEqual(
                        response.context["flash"],
                        f"Order #{self.cash_order.pk} is {status}, already paid by "
                        f"{PaymentMethod(method).label}. No cash was recorded.",
                    )
                    self.payment.refresh_from_db()
                    self.assertEqual(self.payment.method, method)
                    self.assertIsNone(self.payment.confirmed_by_staff)

    def test_cash_order_of_an_ended_visit_is_labelled_and_can_still_be_paid(self):
        url = reverse("staff:cashier")
        self.assertNotContains(self.client.get(url), "Visit ended")
        TableSession.objects.filter(pk=self.ts.pk).update(is_active=False)
        self.assertContains(self.client.get(url), "Visit ended")
        self.client.post(reverse("staff:cashier_confirm", args=[self.cash_order.order_id]), HTTP_HX_REQUEST="true")
        self.cash_order.refresh_from_db()
        self.assertEqual(self.cash_order.status, OrderStatus.PAID)

    def test_menu_number_poll_fails_quietly(self):
        page = self.client.get(reverse("staff:history"))
        self.assertContains(page, f'hx-get="{reverse("staff:nav_badges")}" data-quiet')
        self.assertContains(page, "hasAttribute('data-quiet')")

    def test_menu_numbers_are_sent_again_for_every_place_they_are_shown(self):
        page = self.client.get(reverse("staff:history"))
        self.assertContains(page, f'hx-get="{reverse("staff:nav_badges")}"')
        for where in ("side", "bottom", "menu"):
            self.assertContains(page, f'id="badge-{where}-cashier"')

        def badge():
            response = self.client.get(reverse("staff:nav_badges"), HTTP_HX_REQUEST="true")
            return re.findall(r'<span id="badge-side-cashier" class="([^"]*)" hx-swap-oob="true">(\d*)<',
                              response.content.decode())[0]

        self.assertEqual(badge()[1], "1")
        self.assertNotIn("d-none", badge()[0])
        self.client.post(reverse("staff:cashier_confirm", args=[self.cash_order.order_id]), HTTP_HX_REQUEST="true")
        self.assertEqual(badge()[1], "")
        self.assertIn("d-none", badge()[0])

    def test_cashier_rejects_expired_order_and_cancels_it(self):
        self.cash_order.payment_deadline = timezone.now() - timedelta(seconds=10)
        self.cash_order.save(update_fields=["payment_deadline"])

        r = self.client.post(
            reverse("staff:cashier_confirm", args=[self.cash_order.order_id]),
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["flash_type"], "danger")
        self.cash_order.refresh_from_db()
        self.payment.refresh_from_db()
        self.assertEqual(self.cash_order.status, OrderStatus.CANCELLED)
        self.assertEqual(self.payment.status, PaymentStatus.CANCELLED)

    def test_cashier_board_lazily_expires_overdue_orders(self):
        self.cash_order.payment_deadline = timezone.now() - timedelta(seconds=10)
        self.cash_order.save(update_fields=["payment_deadline"])

        board = self.client.get(reverse("staff:cashier"))
        self.assertEqual(board.status_code, 200)
        self.assertEqual(board.context["cash_orders"], [])
        self.cash_order.refresh_from_db()
        self.payment.refresh_from_db()
        self.assertEqual(self.cash_order.status, OrderStatus.CANCELLED)
        self.assertEqual(self.payment.status, PaymentStatus.CANCELLED)


class PrepAndWaiterWorkflowTests(TestCase):
    def setUp(self):
        self.kitchen_role = Role.objects.create(role_name=RoleName.KITCHEN)
        self.waiter_role = Role.objects.create(role_name=RoleName.WAITER)
        self.pw = "StaffPass#1"
        self.kitchen = self._make_staff("kitchen.tuan", "Le Anh Tuan", self.kitchen_role)
        self.waiter_a = self._make_staff("waiter.lan", "Vo Ngoc Lan", self.waiter_role)
        self.waiter_b = self._make_staff("waiter.khoa", "Dang Minh Khoa", self.waiter_role)
        self.waiter_offline = self._make_staff("waiter.off", "Offline Waiter", self.waiter_role)

        self.table = Table.objects.create(
            table_number="07",
            table_token="tok_pw_07",
            qr_code_url="http://127.0.0.1:8000/t/tok_pw_07/",
        )
        self.ts = TableSession.objects.create(table_session_id="sess_pw_07", table=self.table, is_active=True)
        self.cat = Category.objects.create(name="Coffee", display_order=1)
        self.item = MenuItem.objects.create(category=self.cat, name="Latte", price=Decimal("50000.00"))
        self.order = self._make_order("req_pw_1", OrderStatus.PAID)
        self.busy_order = self._make_order("req_pw_busy", OrderStatus.READY)

    def _make_staff(self, username, full_name, role):
        acct = StaffAccount(username=username, full_name=full_name, role=role)
        acct.set_password(self.pw)
        acct.save()
        return acct

    def _make_order(self, req_id, status):
        order = Order.objects.create(
            table=self.table,
            table_session=self.ts,
            request_id=req_id,
            status=status,
            total_amount=Decimal("50000.00"),
        )
        OrderItem.objects.create(
            order=order,
            item=self.item,
            item_name_snapshot="Latte",
            unit_price_snapshot=Decimal("50000.00"),
            quantity=1,
            notes="",
            subtotal=Decimal("50000.00"),
        )
        return order

    def _login(self, username):
        return self.client.post(reverse("staff:login"), {"username": username, "password": self.pw})

    def test_prep_assigns_least_busy_online_waiter_and_serves(self):
        # Put waiter_a (1 open task) and waiter_b (0 open tasks) online; waiter_offline has no valid session.
        StaffSession.objects.create(
            session_id="sess_wa_1", staff=self.waiter_a, expires_at=timezone.now() + timedelta(hours=2), is_valid=True
        )
        StaffSession.objects.create(
            session_id="sess_wb_1", staff=self.waiter_b, expires_at=timezone.now() + timedelta(hours=2), is_valid=True
        )
        StaffSession.objects.create(
            session_id="sess_wo_expired",
            staff=self.waiter_offline,
            expires_at=timezone.now() - timedelta(minutes=5),
            is_valid=True,
        )
        ServiceEvent.objects.create(order=self.busy_order, waiter=self.waiter_a, assigned_at=timezone.now())

        self._login("kitchen.tuan")
        adv_url = reverse("staff:kitchen_prep_advance", args=[self.order.order_id])

        # Paid -> Preparing
        r1 = self.client.post(adv_url, {"expected": "Paid"}, HTTP_HX_REQUEST="true")
        self.assertEqual(r1.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PREPARING)
        self.assertIsNotNone(self.order.preparing_at)

        # Preparing -> Ready (auto-assigns waiter_b, fewest open tasks)
        r2 = self.client.post(adv_url, {"expected": "Preparing"}, HTTP_HX_REQUEST="true")
        self.assertEqual(r2.status_code, 200)
        self.order.refresh_from_db()
        ev = ServiceEvent.objects.get(order=self.order)
        self.assertEqual(self.order.status, OrderStatus.READY)
        self.assertIsNotNone(self.order.ready_at)
        self.assertEqual(ev.waiter_id, self.waiter_b.staff_id)
        self.assertIsNotNone(ev.assigned_at)
        self.assertContains(r2, "Dang Minh Khoa")

        # Unassigned waiter_a cannot serve waiter_b's order.
        self._login("waiter.lan")
        deny = self.client.post(reverse("staff:waiter_serve", args=[self.order.order_id]), HTTP_HX_REQUEST="true")
        self.assertEqual(deny.context["flash_type"], "danger")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.READY)

        # Assigned waiter_b serves order and served_today increments.
        self._login("waiter.khoa")
        tasks_page = self.client.get(reverse("staff:waiter_tasks"))
        self.assertEqual([t["id"] for t in tasks_page.context["tasks"]], [self.order.order_id])
        ok_resp = self.client.post(reverse("staff:waiter_serve", args=[self.order.order_id]), HTTP_HX_REQUEST="true")
        self.assertEqual(ok_resp.context["flash_type"], "success")
        self.assertEqual(ok_resp.context["tasks"], [])
        self.assertEqual(ok_resp.context["served_today"], 1)

        self.order.refresh_from_db()
        ev.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.SERVED)
        self.assertIsNotNone(self.order.served_at)
        self.assertIsNotNone(ev.served_at)

    def test_prep_ready_without_online_waiter_stays_unassigned(self):
        self.order.status = OrderStatus.PREPARING
        self.order.save(update_fields=["status"])

        self._login("kitchen.tuan")
        resp = self.client.post(
            reverse("staff:kitchen_prep_advance", args=[self.order.order_id]),
            {"expected": "Preparing"},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "waiting for an on-duty waiter")
        ev = ServiceEvent.objects.get(order=self.order)
        self.assertIsNone(ev.waiter_id)
        self.assertIsNone(ev.served_at)
        self.assertEqual(ev.status, "Unassigned")


class HistoryAndReleaseTableTests(TestCase):
    def setUp(self):
        self.role = Role.objects.create(role_name=RoleName.CASHIER)
        self.cashier = StaffAccount(username="cashier.rel", full_name="Cashier Rel", role=self.role)
        self.cashier.set_password("RelPass#1")
        self.cashier.save()
        self.client.post(reverse("staff:login"), {"username": "cashier.rel", "password": "RelPass#1"})

        self.table = Table.objects.create(
            table_number="06",
            table_token="tok_rel_06",
            qr_code_url="http://127.0.0.1:8000/t/tok_rel_06/",
            status="Occupied",
        )
        self.ts = TableSession.objects.create(
            table_session_id="sess_rel_06",
            table=self.table,
            locked_by="device_phone_a",
            is_active=True,
        )
        self.cat = Category.objects.create(name="Coffee", display_order=1)
        self.item = MenuItem.objects.create(category=self.cat, name="Espresso", price=Decimal("30000.00"))
        self.order = Order.objects.create(
            table=self.table,
            table_session=self.ts,
            request_id="req_rel_01",
            status=OrderStatus.PENDING,
            total_amount=Decimal("30000.00"),
        )
        OrderItem.objects.create(
            order=self.order,
            item=self.item,
            item_name_snapshot="Espresso",
            unit_price_snapshot=Decimal("30000.00"),
            quantity=1,
            notes="",
            subtotal=Decimal("30000.00"),
        )

    def test_history_uses_today_iso_and_release_table_by_id_unlocks_for_phone_b(self):
        hist = self.client.get(reverse("staff:history"))
        self.assertEqual(hist.status_code, 200)
        today_iso = timezone.localdate().isoformat()
        self.assertEqual(hist.context["today_iso"], today_iso)
        self.assertContains(hist, f'value="{today_iso}"')
        self.assertNotContains(hist, "2026-12-19")
        release_url = reverse("staff:release_table", args=[self.table.table_id])
        self.assertContains(hist, release_url)

        # Release table closes active session and sets Table.status back to Available.
        rel = self.client.post(release_url, {"qs": "status=Pending", "confirmed": str(self.order.order_id)}, HTTP_HX_REQUEST="true")
        self.assertEqual(rel.status_code, 204)
        self.assertEqual(rel.headers["HX-Redirect"], f"{reverse('staff:history')}?status=Pending")

        self.ts.refresh_from_db()
        self.table.refresh_from_db()
        self.assertFalse(self.ts.is_active)
        self.assertIsNone(self.ts.locked_by)
        self.assertIsNotNone(self.ts.ended_at)
        self.assertEqual(self.table.status, "Available")

        # Phone B can now scan QR and enter menu.
        phone_b = Client()
        scan_resp = phone_b.get(reverse("ordering:scan", args=[self.table.table_token]))
        self.assertRedirects(scan_resp, reverse("ordering:contact"), fetch_redirect_response=False)

    def test_history_detail_renders_db_order_and_404_for_missing(self):
        detail = self.client.get(reverse("staff:history_detail", args=[self.order.order_id]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, f"Order #{self.order.order_id}")
        self.assertContains(detail, "Espresso")
        self.assertContains(detail, "Order submitted by customer")
        self.assertEqual(self.client.get(reverse("staff:history_detail", args=[99999])).status_code, 404)
