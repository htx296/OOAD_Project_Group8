"""Customer visit, order status and the automatic jobs (UC01, UC03, UC05, UC06)."""
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import Client, TestCase
from django.utils import timezone

from management.models import Category, MenuItem
from ordering import services as svc
from ordering.management.commands import run_jobs
from ordering.models import CartItem, Order, Payment, Table, TableSession


class CustomerCase(TestCase):
    def setUp(self):
        self.table = Table.objects.create(table_number="01", table_token="token-one", qr_code_url="x")
        self.item = MenuItem.objects.create(
            category=Category.objects.create(name="Coffee"), name="Latte", price=Decimal("40000"))
        self.scan = self.client.get("/t/token-one/")
        self.visit = TableSession.objects.get()

    def make_order(self, status="Pending", **fields):
        return Order.objects.create(table=self.table, table_session=self.visit, status=status,
                                    request_id=f"r{Order.objects.count()}", total_amount=40000, **fields)

    def idle(self, **ago):
        old = timezone.now() - timedelta(**ago)
        TableSession.objects.filter(pk=self.visit.pk).update(last_activity=old)
        return old


class ContactTests(CustomerCase):
    def test_first_scan_offers_contact_page_and_second_scan_goes_to_menu(self):
        self.assertRedirects(self.scan, "/contact/")
        self.assertRedirects(self.client.get("/t/token-one/"), "/menu/")

    def test_name_and_phone_are_saved_with_the_time(self):
        response = self.client.post("/contact/", {"name": " Minh ", "phone": "0901 234 567"})
        self.assertRedirects(response, "/menu/")
        self.visit.refresh_from_db()
        self.assertEqual((self.visit.contact_name, self.visit.contact_phone), ("Minh", "0901 234 567"))
        self.assertIsNotNone(self.visit.contact_saved_at)

    def test_both_fields_are_optional(self):
        self.assertRedirects(self.client.post("/contact/", {"name": "", "phone": " "}), "/menu/")
        self.visit.refresh_from_db()
        self.assertIsNone(self.visit.contact_saved_at)

    def test_wrong_input_shows_a_message_and_keeps_what_was_typed(self):
        for data in ({"name": "Minh", "phone": "call me"}, {"name": "x" * 61, "phone": ""},
                     {"name": "", "phone": "1" * 30}):
            response = self.client.post("/contact/", data)
            self.assertContains(response, 'role="alert"')
            self.assertContains(response, f'value="{data["name"]}"')
        self.visit.refresh_from_db()
        self.assertIsNone(self.visit.contact_saved_at)


class IdleVisitTests(CustomerCase):
    def test_automatic_refresh_is_not_activity_but_opening_a_page_is(self):
        order = self.make_order()
        old = self.idle(minutes=30)
        self.assertEqual(self.client.get(f"/order/{order.pk}/status/tracker/").status_code, 200)
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.last_activity, old)
        self.client.get("/order/status/")
        self.visit.refresh_from_db()
        self.assertGreater(self.visit.last_activity, old)

    def test_job_frees_only_idle_tables(self):
        Table.objects.create(table_number="02", table_token="token-two", qr_code_url="y")
        Client().get("/t/token-two/")
        self.idle(hours=2)
        self.assertEqual(svc.release_idle_tables(), 1)
        self.visit.refresh_from_db()
        self.assertFalse(self.visit.is_active)
        self.assertIsNone(self.visit.locked_by)
        self.assertEqual(list(Table.objects.order_by("table_number").values_list("status", flat=True)),
                         ["Available", "Available"])
        self.assertEqual(svc.release_idle_tables(), 0)

    def test_visit_used_a_moment_ago_is_not_ended(self):
        self.idle(hours=3)
        stale = TableSession.objects.get(pk=self.visit.pk)
        self.idle(minutes=0)     # the customer did something after the job read the list
        self.assertFalse(svc._end_idle_visit(stale))
        self.visit.refresh_from_db()
        self.assertTrue(self.visit.is_active)

    def test_old_contact_data_is_deleted_after_7_days(self):
        for days, left in ((6, "Minh"), (7, None)):
            TableSession.objects.update(contact_name="Minh", contact_phone="0901234567",
                                        contact_saved_at=timezone.now() - timedelta(days=days))
            svc.delete_old_contacts()
            self.visit.refresh_from_db()
            self.assertEqual(self.visit.contact_name, left)
        self.assertIsNone(self.visit.contact_phone)

    def test_contact_page_starts_with_the_saved_values(self):
        svc.save_contact(self.visit, "Minh", "0901 234 567")
        response = self.client.get("/contact/")
        self.assertContains(response, 'value="Minh"')
        self.assertContains(response, 'value="0901 234 567"')
        self.client.post("/contact/", {"name": "", "phone": ""})      # the customer clears both
        self.visit.refresh_from_db()
        self.assertEqual((self.visit.contact_name, self.visit.contact_phone, self.visit.contact_saved_at), (None, None, None))


class ExpiryTests(CustomerCase):
    def test_job_cancels_late_orders_and_their_cash_payment_only(self):
        now = timezone.now()
        late = self.make_order("Awaiting Payment", payment_deadline=now - timedelta(seconds=1))
        in_time = self.make_order("Awaiting Payment", payment_deadline=now + timedelta(minutes=5))
        paid = self.make_order("Paid", payment_deadline=now - timedelta(minutes=5))
        for order, status in ((late, "Pending"), (paid, "Success")):
            Payment.objects.create(order=order, method="CASH", amount=40000, status=status)
        self.assertEqual(svc.expire_unpaid_orders(), 1)
        self.assertEqual([Order.objects.get(pk=o.pk).status for o in (late, in_time, paid)],
                         ["Cancelled", "Awaiting Payment", "Paid"])
        self.assertEqual([Payment.objects.get(order=o).status for o in (late, paid)], ["Cancelled", "Success"])

    def test_a_payment_that_was_faster_wins(self):
        order = self.make_order("Awaiting Payment", payment_deadline=timezone.now() - timedelta(seconds=1))
        stale = Order.objects.get(pk=order.pk)
        Order.objects.filter(pk=order.pk).update(status="Paid")
        self.assertFalse(svc.lazy_expire_if_needed(stale))
        self.assertEqual(stale.status, "Paid")

    def test_sample_data_with_run_jobs(self):
        call_command("seed_demo", password="a-test-password", stdout=StringIO())
        Order.objects.all().delete()
        call_command("seed_orders", stdout=StringIO())
        with mock.patch.object(run_jobs, "close_old_connections"):   # the test needs its own connection
            call_command("run_jobs", "--once", stdout=StringIO())
        names = set(TableSession.objects.exclude(contact_name=None).values_list("contact_name", flat=True))
        self.assertEqual(names, {"New Contact"})
        self.assertFalse(Order.objects.filter(status="Awaiting Payment", payment_deadline__lte=timezone.now()).exists())


class StatusPageTests(CustomerCase):
    def test_shows_every_order_of_this_visit_newest_first(self):
        now = timezone.now()
        old = self.make_order("Rejected", rejection_reason="No milk", created_at=now - timedelta(minutes=9))
        new = self.make_order("Pending", created_at=now)
        earlier_visit = TableSession.objects.create(table_session_id="earlier", table=self.table, is_active=False)
        other = Order.objects.create(table=self.table, table_session=earlier_visit, request_id="other", total_amount=1)
        response = self.client.get("/order/status/")
        self.assertEqual([t["order"]["id"] for t in response.context["trackers"]], [new.pk, old.pk])
        self.assertContains(response, "No milk")
        self.assertNotContains(response, f"Order #{other.pk}<")
        self.assertContains(response, 'hx-trigger="every 5s"', count=1)   # the finished order does not refresh
        self.assertEqual(self.client.get(f"/order/{other.pk}/status/").status_code, 404)

    def test_only_older_served_orders_start_closed(self):
        now = timezone.now()
        orders = [self.make_order(status, created_at=now - timedelta(minutes=n))
                  for n, status in enumerate(["Pending", "Rejected", "Served"])]
        self.assertEqual([t["open"] for t in self.client.get("/order/status/").context["trackers"]], [True, True, False])
        opened = self.client.get(f"/order/{orders[2].pk}/status/").context["trackers"]
        self.assertTrue(opened[2]["open"])

    def test_payment_line_changes_with_the_refresh(self):
        order = self.make_order("Awaiting Payment", payment_deadline=timezone.now() + timedelta(minutes=5))
        payment = Payment.objects.create(order=order, method="CASH", amount=40000)
        url = f"/order/{order.pk}/status/tracker/"
        self.assertContains(self.client.get(url), "Selected Cash")
        Order.objects.filter(pk=order.pk).update(status="Paid")
        Payment.objects.filter(pk=payment.pk).update(status="Success", paid_at=timezone.now())
        self.assertContains(self.client.get(url), "Paid by Cash")

    def test_refresh_also_updates_the_status_label(self):
        order = self.make_order("Preparing")
        response = self.client.get(f"/order/{order.pk}/status/tracker/")
        self.assertContains(response, f'<span id="status-{order.pk}" hx-swap-oob="true"')
        page = self.client.get("/order/status/")
        self.assertContains(page, f'id="status-{order.pk}"', count=1)


class SubmitTests(CustomerCase):
    def add(self):
        self.client.post(f"/cart/add/{self.item.pk}/", {"quantity": 2})

    def test_new_price_is_shown_before_the_order_is_created(self):
        self.add()
        MenuItem.objects.update(price=45000)
        response = self.client.post("/cart/submit/", {"request_id": "a"})
        self.assertContains(response, "The price changed: Latte")
        self.assertContains(response, "90,000")
        self.assertFalse(Order.objects.exists())
        # The Back button shows the old page again: still no order.
        again = self.client.post("/cart/submit/", {"request_id": "a", "shown_total": "80000.00"})
        self.assertContains(again, "Check the new total")
        self.assertFalse(Order.objects.exists())
        self.assertContains(again, 'name="shown_total" autocomplete="off" value="90000.00"')
        self.client.post("/cart/submit/", {"request_id": "b", "shown_total": "90000.00"})
        self.assertEqual(Order.objects.get().total_amount, 90000)

    def test_second_copy_of_the_same_form_gets_the_same_order(self):
        self.add()
        first, _ = svc.submit_order(self.visit, "same")
        self.assertFalse(CartItem.objects.exists())
        # The second copy looked before the first one was saved, then waited for the cart.
        real, answers = Order.objects.filter, iter([Order.objects.none()])
        with mock.patch.object(Order.objects, "filter", side_effect=lambda **k: next(answers, None) or real(**k)):
            order, error = svc.submit_order(self.visit, "same")
        self.assertEqual((order, error), (first, None))

    def test_no_order_after_the_table_was_released(self):
        self.add()
        TableSession.objects.update(is_active=False)      # released while the form was on its way
        order, error = svc.submit_order(self.visit, "late")
        self.assertIsNone(order)
        self.assertIn("visit has ended", error)
        self.assertFalse(Order.objects.exists())

    def test_undo_address_is_gone(self):
        self.assertEqual(self.client.post("/cart/restore/").status_code, 404)


class ReportFixTests(CustomerCase):
    def test_unknown_qr_code_shows_the_invalid_qr_page(self):
        response = Client().get("/t/no-such-code/")
        self.assertContains(response, "Invalid QR", status_code=404)

    def test_menu_keeps_an_entry_to_the_order_status_page(self):
        self.assertContains(self.client.get("/menu/"), 'href="/order/status/"')
        self.assertNotContains(self.client.get("/contact/"), "My Orders")

    def test_quantity_outside_the_limits_shows_a_message_and_changes_nothing(self):
        self.client.post(f"/cart/add/{self.item.pk}/", {"quantity": 20})
        line = CartItem.objects.get()
        response = self.client.post(f"/cart/update/{line.pk}/", {"delta": 1})
        self.assertContains(response, "Quantity must be between 1 and 20.")
        line.refresh_from_db()
        self.assertEqual(line.quantity, 20)

    def test_phone_without_enough_digits_is_refused(self):
        self.assertContains(self.client.post("/contact/", {"phone": "1()()()()"}), 'role="alert"')

    def test_scanning_does_not_mark_the_table_occupied(self):
        self.table.refresh_from_db()
        self.assertEqual(self.table.status, "Available")
