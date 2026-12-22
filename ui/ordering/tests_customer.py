"""Customer visit, order status and the automatic jobs (UC01, UC03, UC05, UC06)."""
from datetime import timedelta
from decimal import Decimal
from io import StringIO
import threading
from unittest import skipUnless
from unittest import mock

from django.core.management import call_command
from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from management.models import Category, MenuItem
from ordering import services as svc
from ordering.management.commands import run_jobs
from ordering.models import Cart, CartItem, Order, Payment, Table, TableSession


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


class ItemPageAddTests(CustomerCase):
    """The item page posts a plain form (no HTMX): the result must still be told to the customer."""

    def add(self, quantity=1, **headers):
        return self.client.post(f"/cart/add/{self.item.pk}/", {"quantity": quantity}, follow=not headers, **headers)

    def test_sold_out_item_says_so_on_the_item_page(self):
        MenuItem.objects.filter(pk=self.item.pk).update(is_available=False)
        response = self.add()
        self.assertRedirects(response, f"/menu/item/{self.item.pk}/")
        self.assertContains(response, "Item is sold out or unavailable")
        self.assertContains(response, "alert-danger")
        self.assertFalse(CartItem.objects.exists())

    def test_hidden_item_says_so_on_the_menu(self):
        MenuItem.objects.filter(pk=self.item.pk).update(is_active=False)
        response = self.add()
        self.assertRedirects(response, "/menu/")
        self.assertContains(response, "Item is sold out or unavailable")

    def test_success_goes_to_the_menu_and_says_what_was_added_once(self):
        response = self.add(2)
        self.assertRedirects(response, "/menu/")
        self.assertContains(response, "Added 2 × Latte")
        self.assertNotContains(self.client.get("/menu/"), "Added 2 × Latte")

    def test_message_is_truthful_at_the_line_limit(self):
        self.add(15)
        self.assertContains(self.add(15), "Added only 5 × Latte: the limit is 20 per cart line.")
        self.assertEqual(CartItem.objects.get().quantity, 20)
        full = self.add(1, HTTP_HX_REQUEST="true")
        self.assertContains(full, "Latte is already at the limit of 20 in your cart. Nothing was added.")
        self.assertEqual(CartItem.objects.get().quantity, 20)


class SecondTableTests(CustomerCase):
    """A phone that obtains another table gives up only visits without any order."""

    def setUp(self):
        super().setUp()
        self.second = Table.objects.create(table_number="02", table_token="token-two", qr_code_url="x")

    def test_visit_without_orders_is_ended_and_the_table_freed(self):
        Table.objects.filter(pk=self.table.pk).update(status="Occupied")
        self.client.post(f"/cart/add/{self.item.pk}/", {"quantity": 1})
        self.client.get("/t/token-two/")
        self.visit.refresh_from_db()
        self.table.refresh_from_db()
        self.assertFalse(self.visit.is_active)
        self.assertIsNone(self.visit.locked_by)
        self.assertIsNotNone(self.visit.ended_at)
        self.assertEqual(self.table.status, "Available")
        self.assertTrue(TableSession.objects.get(table=self.second).is_active)
        self.assertRedirects(Client().get("/t/token-one/"), "/contact/")

    def test_visit_with_an_order_of_any_status_stays_locked(self):
        for status in ("Pending", "Rejected", "Cancelled", "Served"):
            with self.subTest(status=status):
                Order.objects.all().delete()
                TableSession.objects.filter(table=self.second).update(is_active=False, locked_by=None)
                self.make_order(status)
                self.client.get("/t/token-two/")
                self.visit.refresh_from_db()
                self.assertTrue(self.visit.is_active)
                self.assertTrue(Client().get("/t/token-one/").url.startswith("/table-in-use/"))

    def test_nothing_is_ended_when_the_new_table_is_not_obtained(self):
        Client().get("/t/token-two/")
        self.assertTrue(self.client.get("/t/token-two/").url.startswith("/table-in-use/"))
        self.visit.refresh_from_db()
        self.assertTrue(self.visit.is_active)

    def test_scanning_a_table_already_held_also_ends_the_visit_without_orders(self):
        self.make_order("Pending")
        self.client.get("/t/token-two/")  # holds both: the first visit has an order
        self.client.get("/t/token-one/")  # resumes the first: the second has no order
        second = TableSession.objects.get(table=self.second)
        self.assertFalse(second.is_active)
        self.assertIsNone(second.locked_by)
        self.visit.refresh_from_db()
        self.assertTrue(self.visit.is_active)
        self.assertRedirects(Client().get("/t/token-two/"), "/contact/")

    def test_another_phone_is_not_affected(self):
        Client().get("/t/token-two/")
        self.visit.refresh_from_db()
        self.assertTrue(self.visit.is_active)


@skipUnless(connection.vendor == "mysql", "needs real concurrent transactions (MySQL)")
class SamePhoneScansAtOnceTests(TransactionTestCase):
    def test_two_scans_at_the_same_moment_leave_one_table_held(self):
        tables = [
            Table.objects.create(table_number=n, table_token=f"tok_race_{n}", qr_code_url=f"http://x/t/{n}/")
            for n in ("71", "72")
        ]
        for attempt in range(20):
            device, barrier, errors = f"race-device-{attempt}", threading.Barrier(2), []

            def scan(token):
                try:
                    connections["default"].ensure_connection()
                    barrier.wait()
                    svc.acquire_table_lock(device, token)
                except Exception as exc:  # noqa: BLE001 - reported below, a thread cannot fail the test itself
                    errors.append(exc)
                finally:
                    connections["default"].close()

            threads = [threading.Thread(target=scan, args=(t.table_token,)) for t in tables]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

            self.assertEqual(errors, [])
            self.assertEqual(TableSession.objects.filter(locked_by=device, is_active=True).count(), 1)
            TableSession.objects.update(is_active=False, locked_by=None)  # free both tables for the next try


class HeldTableNoticeTests(CustomerCase):
    """A phone that left an order at one table and scanned another is told, and can go back."""

    NOTICE = "You still have an order at Table&nbsp;01"

    def setUp(self):
        super().setUp()
        Table.objects.create(table_number="02", table_token="token-two", qr_code_url="x")
        self.order = self.make_order()
        self.client.get("/t/token-two/")

    def test_customer_pages_show_the_notice_with_a_link_back(self):
        for url in ("/contact/", "/menu/", "/order/status/", "/cart/", f"/menu/item/{self.item.pk}/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, self.NOTICE)
                self.assertContains(response, 'href="/t/token-one/"')
                self.assertContains(response, "Going back empties the cart at Table&nbsp;02.")

    def test_the_link_resumes_the_old_visit(self):
        self.assertRedirects(self.client.get("/t/token-one/"), "/menu/")
        self.assertContains(self.client.get("/order/status/"), f"Order #{self.order.pk}")
        self.assertNotContains(self.client.get("/menu/"), "You still have an order")

    def test_no_cart_warning_when_the_new_table_has_an_order_too(self):
        second = TableSession.objects.get(table__table_number="02")
        Order.objects.create(table=second.table, table_session=second, request_id="x2", total_amount=40000)
        response = self.client.get("/menu/")
        self.assertContains(response, self.NOTICE)
        self.assertNotContains(response, "empties the cart")

    def test_no_notice_once_the_old_visit_is_released_or_idle(self):
        self.idle(hours=3)
        self.assertNotContains(self.client.get("/menu/"), self.NOTICE)
        TableSession.objects.filter(pk=self.visit.pk).update(is_active=False, locked_by=None,
                                                             last_activity=timezone.now())
        self.assertNotContains(self.client.get("/menu/"), self.NOTICE)

    def test_another_phone_sees_nothing(self):
        Table.objects.create(table_number="03", table_token="token-three", qr_code_url="x")
        other = Client()
        other.get("/t/token-three/")
        response = other.get("/menu/")
        self.assertNotContains(response, "You still have an order")
        self.assertNotContains(response, "token-one")

    def test_old_tracker_tab_is_sent_to_my_orders(self):
        response = self.client.get(f"/order/{self.order.pk}/status/tracker/", HTTP_HX_REQUEST="true")
        self.assertEqual((response.status_code, response.get("HX-Redirect")), (204, "/order/status/"))

    def test_old_order_pages_lead_to_my_orders(self):
        for url in (f"/order/{self.order.pk}/pay/", f"/order/{self.order.pk}/status/"):
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), "/order/status/")

    def test_another_phones_order_pages_stay_404(self):
        Table.objects.create(table_number="03", table_token="token-three", qr_code_url="x")
        other = Client()
        other.get("/t/token-three/")
        for url in (f"/order/{self.order.pk}/pay/", f"/order/{self.order.pk}/status/"):
            with self.subTest(url=url):
                self.assertEqual(other.get(url).status_code, 404)


class RefusedAddTests(CustomerCase):
    def fill_line(self, note=""):
        self.client.post(f"/cart/add/{self.item.pk}/", {"quantity": 20, "note": note})

    def test_item_page_keeps_the_quantity_and_note(self):
        self.fill_line("less ice")
        response = self.client.post(f"/cart/add/{self.item.pk}/", {"quantity": 3, "note": "less ice"}, follow=True)
        self.assertContains(response, "Nothing was added.")
        self.assertEqual((response.context["qty"], response.context["note"]), (3, "less ice"))
        self.assertContains(response, ">less ice</textarea>")

    def test_menu_button_shows_an_error_message_not_the_success_tick(self):
        self.fill_line()
        response = self.client.post(f"/cart/add/{self.item.pk}/", HTTP_HX_REQUEST="true")
        self.assertContains(response, "app-toast error")
        self.assertNotContains(response, "bi-check-circle-fill")

    def test_menu_button_keeps_the_tick_when_something_was_added(self):
        response = self.client.post(f"/cart/add/{self.item.pk}/", HTTP_HX_REQUEST="true")
        self.assertContains(response, "bi-check-circle-fill")
        self.assertNotContains(response, "app-toast error")


@skipUnless(connection.vendor == "mysql", "needs real concurrent transactions (MySQL)")
class SameCartWritesAtOnceTests(TransactionTestCase):
    """Taps that arrive together change one cart one after another."""

    ATTEMPTS = 10

    def setUp(self):
        table = Table.objects.create(table_number="81", table_token="tok_cart_race", qr_code_url="x")
        self.visit = TableSession.objects.create(table_session_id="cart-race", table=table)
        self.item = MenuItem.objects.create(
            category=Category.objects.create(name="Coffee"), name="Latte", price=Decimal("40000"))
        self.cart = Cart.objects.create(table_session=self.visit)

    def at_once(self, *calls):
        barrier, errors = threading.Barrier(len(calls)), []

        def run(call):
            try:
                connections["default"].ensure_connection()
                barrier.wait()
                call()
            except Exception as exc:  # noqa: BLE001 - reported below, a thread cannot fail the test itself
                errors.append(exc)
            finally:
                connections["default"].close()

        threads = [threading.Thread(target=run, args=(call,)) for call in calls]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])

    def add(self, qty):
        return lambda: svc.add_to_cart(self.visit, self.item.pk, qty, "")

    def quantities(self):
        return list(CartItem.objects.values_list("quantity", flat=True))

    def empty_the_cart(self):
        CartItem.objects.all().delete()

    def test_same_adds_make_one_line_with_every_cup(self):
        for _ in range(self.ATTEMPTS):
            self.empty_the_cart()
            self.at_once(*[self.add(2)] * 4)
            self.assertEqual(self.quantities(), [8])

    def test_first_adds_of_a_visit_create_one_cart(self):
        for _ in range(self.ATTEMPTS):
            Cart.objects.all().delete()
            self.at_once(*[self.add(2)] * 4)
            self.assertEqual(self.quantities(), [8])

    def test_adds_together_stay_within_the_line_limit(self):
        for _ in range(self.ATTEMPTS):
            self.empty_the_cart()
            self.at_once(*[self.add(15)] * 4)
            self.assertEqual(self.quantities(), [20])

    def test_plus_taps_and_an_add_are_all_counted(self):
        for _ in range(self.ATTEMPTS):
            self.empty_the_cart()
            self.add(1)()
            line = CartItem.objects.get()
            plus = lambda: svc.update_cart_item(self.visit, line.pk, delta=1)
            self.at_once(plus, plus, plus, self.add(1))
            self.assertEqual(self.quantities(), [5])

    def test_remove_during_other_changes_raises_no_error(self):
        for _ in range(self.ATTEMPTS):
            self.empty_the_cart()
            self.add(1)()
            line = CartItem.objects.get()
            self.at_once(
                lambda: svc.remove_cart_item(self.visit, line.pk),
                lambda: svc.update_cart_item(self.visit, line.pk, delta=1),
                self.add(1), self.add(1),
            )
            # Adds before the removal go with the old line; adds after it start a new one.
            self.assertIn(self.quantities(), ([], [1], [2]))


class OrderSizeTests(CustomerCase):
    """One order stays within MAX_CART_LINES, MAX_ORDER_CUPS and what DECIMAL(10,2) holds."""

    def add(self, qty, note="", item=None):
        return self.client.post(f"/cart/add/{(item or self.item).pk}/", {"quantity": qty, "note": note},
                                headers={"HX-Request": "true"})

    def cart_quantities(self):
        return list(CartItem.objects.order_by("cart_item_id").values_list("quantity", flat=True))

    def submit(self):
        return self.client.post("/cart/submit/", {"request_id": "size-test"})

    def test_cart_stops_at_the_cup_limit(self):
        for number in range(4):
            self.add(20, str(number))
        self.add(15, "4")
        self.assertContains(self.add(20, "5"), f"Added only 5 × Latte: the limit is {svc.MAX_ORDER_CUPS} items")
        self.assertContains(self.add(1, "6"), "Nothing was added.")
        self.assertEqual(sum(self.cart_quantities()), svc.MAX_ORDER_CUPS)
        self.assertEqual(len(self.cart_quantities()), 6)

        line = CartItem.objects.get(notes="4")  # 15 cups, so only the order limit stops it
        response = self.client.post(f"/cart/update/{line.pk}/", {"delta": 1})
        self.assertContains(response, f"at most {svc.MAX_ORDER_CUPS} items")
        self.client.post(f"/cart/update/{line.pk}/", {"delta": -1})
        line.refresh_from_db()
        self.assertEqual(line.quantity, 14)

    def test_cart_stops_at_the_line_limit_but_an_existing_line_can_grow(self):
        for number in range(svc.MAX_CART_LINES):
            self.add(1, str(number))
        self.assertContains(self.add(1, "one more"), f"already has {svc.MAX_CART_LINES} lines")
        self.add(1, "0")
        self.assertEqual(len(self.cart_quantities()), svc.MAX_CART_LINES)
        self.assertEqual(sum(self.cart_quantities()), svc.MAX_CART_LINES + 1)

    def test_older_oversized_cart_is_not_submitted(self):
        cart = Cart.objects.create(table_session=self.visit)
        for number in range(95):
            CartItem.objects.create(cart=cart, item=self.item, quantity=20, notes=str(number),
                                    unit_price=self.item.price)
        self.assertContains(self.submit(), f"at most {svc.MAX_CART_LINES} lines and {svc.MAX_ORDER_CUPS} items")
        self.assertFalse(Order.objects.exists())
        self.assertEqual(CartItem.objects.count(), 95)

    def test_total_or_subtotal_too_large_for_the_column_is_refused_before_writing(self):
        MenuItem.objects.filter(pk=self.item.pk).update(price=Decimal("99999999"))
        other = MenuItem.objects.create(category=self.item.category, name="Water", price=Decimal("1"))
        for quantities in ((2, 0), (1, 1)):  # one line too large; two lines that only together are too large
            CartItem.objects.all().delete()
            self.add(quantities[0])
            if quantities[1]:
                self.add(quantities[1], item=other)
            self.assertContains(self.submit(), "total is too large")
            self.assertFalse(Order.objects.exists())
            self.assertTrue(CartItem.objects.exists())

    def test_the_largest_total_that_fits_is_ordered_and_can_be_read(self):
        MenuItem.objects.filter(pk=self.item.pk).update(price=Decimal("99999999"))
        self.add(1)
        self.assertEqual(self.submit().status_code, 302)
        self.assertEqual(Order.objects.get().total_amount, Decimal("99999999"))
        self.assertEqual(self.client.get("/order/status/").status_code, 200)
