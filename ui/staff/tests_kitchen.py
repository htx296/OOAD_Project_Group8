"""Tests for UC07 Review Order: Kitchen rejects a Pending order."""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from management.models import Category, MenuItem
from ordering.models import Order, OrderItem, OrderStatus, Table, TableSession
from staff.models import Role, RoleName, StaffAccount
from staff.services import kitchen as kitchen_rules


class RejectOrderTestBase(TestCase):
    """Shared set-up: one table, one Pending order, a Kitchen user (logged in) and a customer phone."""

    password = "KitchenPass#1"  # test-only value, the account exists only in the test database

    def setUp(self):
        self.roles = {name: Role.objects.create(role_name=name) for name in (RoleName.KITCHEN, RoleName.WAITER, RoleName.CASHIER)}
        self._make_staff("kitchen.test", RoleName.KITCHEN)
        self.client.post(reverse("staff:login"), {"username": "kitchen.test", "password": self.password})

        # Customer phone: scanning the QR link creates the TableSession and the cookies.
        self.table = Table.objects.create(
            table_number="07", table_token="tok_rej_07", qr_code_url="http://localhost/t/tok_rej_07/"
        )
        self.customer = Client()
        self.customer.get(reverse("ordering:scan", args=[self.table.table_token]))
        self.session = TableSession.objects.get(table=self.table)

        category = Category.objects.create(name="Tea", display_order=1)
        self.item = MenuItem.objects.create(category=category, name="Matcha Latte", price=Decimal("55000.00"))
        self.order = self._make_order("req_rej_1")

    def _make_staff(self, username, role_name):
        account = StaffAccount(username=username, full_name=username, role=self.roles[role_name])
        account.set_password(self.password)  # stored hashed, never as plain text
        account.save()
        return account

    def _make_order(self, request_id, status=OrderStatus.PENDING):
        order = Order.objects.create(
            table=self.table,
            table_session=self.session,
            request_id=request_id,
            status=status,
            total_amount=Decimal("55000.00"),
        )
        OrderItem.objects.create(
            order=order,
            item=self.item,
            item_name_snapshot="Matcha Latte",
            unit_price_snapshot=Decimal("55000.00"),
            quantity=1,
            notes="",
            subtotal=Decimal("55000.00"),
        )
        return order

    def _post_reject(self, order_id, reason, client=None):
        # HTTP_HX_REQUEST makes the request look like it came from HTMX.
        return (client or self.client).post(
            reverse("staff:kitchen_reject"),
            {"order_id": order_id, "reason": reason},
            HTTP_HX_REQUEST="true",
        )


class RejectOrderServiceTests(RejectOrderTestBase):
    """The rules, without going through HTTP."""

    # --- happy path
    def test_reject_saves_status_and_reason(self):
        ok, message = kitchen_rules.reject_order(self.order.order_id, "Out of matcha")
        self.assertTrue(ok)
        self.assertIn(f"#{self.order.order_id}", message)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.REJECTED)
        self.assertEqual(self.order.rejection_reason, "Out of matcha")

    def test_reason_is_stripped_before_saving(self):
        kitchen_rules.reject_order(self.order.order_id, "   Kitchen closing \n")
        self.order.refresh_from_db()
        self.assertEqual(self.order.rejection_reason, "Kitchen closing")

    def test_rejecting_does_not_fake_a_confirmation_time(self):
        # The history screen shows "Confirmed by Kitchen" when confirmed_at is set.
        kitchen_rules.reject_order(self.order.order_id, "Out of matcha")
        self.order.refresh_from_db()
        self.assertIsNone(self.order.confirmed_at)
        self.assertIsNone(self.order.payment_deadline)

    # --- reason validation
    def test_empty_or_blank_reason_is_refused(self):
        for reason in ("", "   ", "\n\t "):
            with self.subTest(reason=reason):
                ok, message = kitchen_rules.reject_order(self.order.order_id, reason)
                self.assertFalse(ok)
                self.assertIn("reason", message.lower())
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)
        self.assertIsNone(self.order.rejection_reason)

    def test_reason_length_boundary_255_ok_256_refused(self):
        ok, _ = kitchen_rules.reject_order(self.order.order_id, "x" * 256)
        self.assertFalse(ok)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)

        ok, _ = kitchen_rules.reject_order(self.order.order_id, "x" * 255)
        self.assertTrue(ok)
        self.order.refresh_from_db()
        self.assertEqual(len(self.order.rejection_reason), 255)

    def test_length_is_checked_after_stripping(self):
        # 255 real characters plus spaces around them is still fine.
        ok, _ = kitchen_rules.reject_order(self.order.order_id, "  " + "x" * 255 + "  ")
        self.assertTrue(ok)

    # --- already processed by someone else (the one conditional UPDATE)
    def test_already_confirmed_order_cannot_be_rejected(self):
        ok, _ = kitchen_rules.confirm_order(self.order.order_id)
        self.assertTrue(ok)

        ok, message = kitchen_rules.reject_order(self.order.order_id, "Too late")
        self.assertFalse(ok)
        self.assertIn("already processed", message)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.AWAITING_PAYMENT)
        self.assertIsNone(self.order.rejection_reason)

    def test_second_reject_fails_and_keeps_the_first_reason(self):
        self.assertTrue(kitchen_rules.reject_order(self.order.order_id, "First reason")[0])
        ok, message = kitchen_rules.reject_order(self.order.order_id, "Second reason")
        self.assertFalse(ok)
        self.assertIn("already processed", message)
        self.order.refresh_from_db()
        self.assertEqual(self.order.rejection_reason, "First reason")

    def test_confirm_after_reject_fails(self):
        kitchen_rules.reject_order(self.order.order_id, "Out of matcha")
        ok, _ = kitchen_rules.confirm_order(self.order.order_id)
        self.assertFalse(ok)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.REJECTED)

    def test_only_the_chosen_order_changes(self):
        other = self._make_order("req_rej_2")
        kitchen_rules.reject_order(self.order.order_id, "Out of matcha")
        other.refresh_from_db()
        self.assertEqual(other.status, OrderStatus.PENDING)

    def test_unknown_order_id(self):
        # The second number is bigger than a 32-bit database integer: it must not crash either.
        for order_id in (999999, 10**20):
            with self.subTest(order_id=order_id):
                ok, message = kitchen_rules.reject_order(order_id, "Out of matcha")
                self.assertFalse(ok)
                self.assertIn("already processed", message)


class RejectOrderViewTests(RejectOrderTestBase):
    """HTTP behaviour: access control, flash messages and what the customer sees."""

    # --- happy path
    def test_reject_view_updates_database_and_refreshes_queue(self):
        other = self._make_order("req_rej_2")
        resp = self._post_reject(self.order.order_id, "Out of matcha")
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "staff/partials/queue_list.html")
        self.assertEqual(resp.context["flash_type"], "success")
        self.assertContains(resp, f"Order #{self.order.order_id} rejected")

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.REJECTED)
        self.assertEqual(self.order.rejection_reason, "Out of matcha")
        # The queue now lists only the remaining Pending order.
        self.assertEqual([o["id"] for o in resp.context["orders"]], [other.order_id])

    # --- validation messages
    def test_empty_reason_shows_danger_message_and_changes_nothing(self):
        resp = self._post_reject(self.order.order_id, "   ")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["flash_type"], "danger")
        self.assertContains(resp, "Enter a reason")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)

    def test_missing_reason_field_is_treated_as_empty(self):
        resp = self.client.post(reverse("staff:kitchen_reject"), {"order_id": self.order.order_id})
        self.assertEqual(resp.context["flash_type"], "danger")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)

    def test_256_character_reason_shows_danger_message(self):
        resp = self._post_reject(self.order.order_id, "x" * 256)
        self.assertEqual(resp.context["flash_type"], "danger")
        self.assertContains(resp, "too long")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)

    def test_already_confirmed_order_shows_danger_message(self):
        kitchen_rules.confirm_order(self.order.order_id)
        resp = self._post_reject(self.order.order_id, "Too late")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["flash_type"], "danger")
        self.assertContains(resp, "already processed")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.AWAITING_PAYMENT)

    def test_unknown_order_shows_danger_message(self):
        resp = self._post_reject(999999, "Out of matcha")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["flash_type"], "danger")

    def test_non_integer_order_id_is_a_400(self):
        for bad in ("abc", "", "1.5"):
            with self.subTest(order_id=bad):
                self.assertEqual(self._post_reject(bad, "Out of matcha").status_code, 400)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)

    def test_reject_with_get_is_not_allowed(self):
        self.assertEqual(self.client.get(reverse("staff:kitchen_reject")).status_code, 405)

    # --- authorization
    def test_only_kitchen_can_reject(self):
        for username, role_name in (("waiter.test", RoleName.WAITER), ("cashier.test", RoleName.CASHIER)):
            with self.subTest(role=role_name):
                self._make_staff(username, role_name)
                other_staff = Client()
                other_staff.post(reverse("staff:login"), {"username": username, "password": self.password})
                resp = self._post_reject(self.order.order_id, "Out of matcha", client=other_staff)
                self.assertEqual(resp.status_code, 403)
                self.order.refresh_from_db()
                self.assertEqual(self.order.status, OrderStatus.PENDING)

    def test_anonymous_user_cannot_reject(self):
        resp = self._post_reject(self.order.order_id, "Out of matcha", client=Client())
        self.assertEqual(resp.status_code, 204)  # HTMX: told to go to the login page
        self.assertEqual(resp.headers["HX-Redirect"], reverse("staff:login"))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)

    def test_customer_phone_cannot_reject(self):
        # A customer's cookies are not a staff login.
        resp = self._post_reject(self.order.order_id, "Out of matcha", client=self.customer)
        self.assertNotEqual(resp.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)

    def test_csrf_token_is_required(self):
        strict = Client(enforce_csrf_checks=True)  # the normal test client skips the CSRF check
        strict.cookies = self.client.cookies
        resp = strict.post(reverse("staff:kitchen_reject"), {"order_id": self.order.order_id, "reason": "x"})
        self.assertEqual(resp.status_code, 403)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)

    # --- what the customer sees
    def test_customer_status_page_shows_the_reason(self):
        self._post_reject(self.order.order_id, "Out of matcha")
        status_url = reverse("ordering:status_order", args=[self.order.order_id])

        page = self.customer.get(status_url)
        self.assertContains(page, "Order rejected by kitchen")
        self.assertContains(page, "Out of matcha")

        # The part that refreshes itself shows it too, and stops refreshing (final status).
        tracker = self.customer.get(reverse("ordering:status_tracker", args=[self.order.order_id]))
        self.assertContains(tracker, "Out of matcha")
        self.assertNotContains(tracker, 'hx-trigger="every 5s"')

    def test_reason_is_escaped_on_the_customer_page(self):
        self._post_reject(self.order.order_id, "<script>alert(1)</script>")
        tracker = self.customer.get(reverse("ordering:status_tracker", args=[self.order.order_id]))
        self.assertNotContains(tracker, "<script>alert(1)</script>")
        self.assertContains(tracker, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_reason_is_escaped_in_the_kitchen_flash_message(self):
        # The message does not echo the reason today, but this guards against it being added unescaped.
        resp = self._post_reject(self.order.order_id, "<b>bold</b>")
        self.assertNotContains(resp, "<b>bold</b>")


class StaleCardTests(RejectOrderTestBase):
    """UC08 A2: a button on an out-of-date card must not move the order further."""

    def test_start_preparing_on_a_preparing_order_changes_nothing(self):
        order = self._make_order("req_stale", status=OrderStatus.PREPARING)
        resp = self.client.post(
            reverse("staff:kitchen_prep_advance", args=[order.order_id]), {"expected": "Paid"}
        )
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.PREPARING)
        self.assertEqual(resp.context["flash_type"], "danger")

    def test_missing_expected_status_changes_nothing(self):
        order = self._make_order("req_stale_2", status=OrderStatus.PAID)
        self.client.post(reverse("staff:kitchen_prep_advance", args=[order.order_id]))
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.PAID)

    def test_line_breaks_count_once_in_the_reason_length(self):
        reason = "a\r\n" * 100 + "b" * 55  # 255 characters as the textarea counts them
        ok, _ = kitchen_rules.reject_order(self.order.order_id, reason)
        self.assertTrue(ok)



class EndedVisitTests(RejectOrderTestBase):
    """An order of a released or idle-expired visit can be rejected, but not confirmed."""

    def release(self):
        TableSession.objects.filter(pk=self.session.pk).update(is_active=False, locked_by=None)

    def expire(self):
        TableSession.objects.filter(pk=self.session.pk).update(
            last_activity=timezone.now() - timedelta(minutes=settings.TABLE_LOCK_TIMEOUT_MINUTES + 1))

    def test_confirm_is_refused_and_the_order_stays_pending(self):
        for end in (self.release, self.expire):
            with self.subTest(end=end.__name__):
                TableSession.objects.filter(pk=self.session.pk).update(is_active=True, last_activity=timezone.now())
                end()
                response = self.client.post(
                    reverse("staff:kitchen_confirm", args=[self.order.order_id]), HTTP_HX_REQUEST="true")
                self.assertEqual(response.context["flash_type"], "danger")
                self.assertContains(response, "that table visit has ended")
                self.assertContains(response, "Visit ended.")
                self.order.refresh_from_db()
                self.assertEqual(self.order.status, OrderStatus.PENDING)
                self.assertIsNone(self.order.payment_deadline)

    def test_card_of_an_active_visit_has_no_warning(self):
        response = self.client.get(reverse("staff:kitchen_queue"))
        self.assertNotContains(response, "Visit ended.")

    def test_reject_still_works_and_does_not_promise_that_the_customer_sees_it(self):
        for end in (self.release, self.expire):
            with self.subTest(end=end.__name__):
                Order.objects.filter(pk=self.order.pk).update(status=OrderStatus.PENDING)
                TableSession.objects.filter(pk=self.session.pk).update(is_active=True, last_activity=timezone.now())
                end()
                ok, message = kitchen_rules.reject_order(self.order.order_id, "Out of matcha")
                self.assertTrue(ok)
                self.assertIn("cannot see the reason", message)
                self.order.refresh_from_db()
                self.assertEqual(self.order.status, OrderStatus.REJECTED)

    def test_reject_dialog_is_told_that_the_visit_has_ended(self):
        url = reverse("staff:kitchen_queue")
        self.assertNotContains(self.client.get(url), "data-visit-ended")
        self.release()
        self.assertContains(self.client.get(url), "data-visit-ended")
        self.assertContains(self.client.get(url),
                            "This table visit has ended, so the customer cannot see this reason.")
        response = self.client.post(reverse("staff:kitchen_reject"),
                                    {"order_id": self.order.order_id, "reason": "  "})
        self.assertContains(response, "Enter a reason before rejecting.")
        self.assertNotContains(response, "the customer sees it")

    def test_reject_of_an_active_visit_says_the_customer_sees_it(self):
        ok, message = kitchen_rules.reject_order(self.order.order_id, "Out of matcha")
        self.assertTrue(ok)
        self.assertIn("customer can see the reason", message)
