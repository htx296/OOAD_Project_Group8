from datetime import timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
import tempfile

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from management.models import Category, MenuItem
from ordering.models import (
    Cart,
    CartItem,
    Notification,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    RecipientType,
    ServiceEvent,
    Table,
    TableSession,
)
from staff.models import Role, RoleName, StaffAccount


class SchemaAndModelTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(
            table_number="01",
            table_token="tok_table_01",
            qr_code_url="http://localhost/t/tok_table_01/",
        )
        self.session = TableSession.objects.create(
            table_session_id="sess_01",
            table=self.table,
            locked_by="dev_01",
        )
        self.cat = Category.objects.create(name="Coffee", display_order=1)
        self.item = MenuItem.objects.create(
            category=self.cat,
            name="Americano",
            price=Decimal("35000.00"),
        )
        self.waiter_role = Role.objects.create(role_name=RoleName.WAITER)
        self.waiter = StaffAccount.objects.create(
            username="waiter.one",
            password_hash="hash",
            full_name="Waiter One",
            role=self.waiter_role,
        )

    def test_all_14_business_tables_and_columns(self):
        expected_tables = {
            "roles",
            "staff_accounts",
            "staff_sessions",
            "tables",
            "table_sessions",
            "categories",
            "menu_items",
            "carts",
            "cart_items",
            "orders",
            "order_items",
            "payments",
            "service_events",
            "notifications",
        }
        with connection.cursor() as cursor:
            tables = set(connection.introspection.table_names(cursor))
            self.assertTrue(expected_tables.issubset(tables))

            order_cols = {col.name for col in connection.introspection.get_table_description(cursor, "orders")}
            self.assertNotIn("assigned_waiter_id", order_cols)
            for extra in ("confirmed_at", "preparing_at", "ready_at", "served_at"):
                self.assertIn(extra, order_cols)

            se_cols = {col.name for col in connection.introspection.get_table_description(cursor, "service_events")}
            self.assertNotIn("status", se_cols)
            self.assertIn("waiter_id", se_cols)
            self.assertIn("served_at", se_cols)

    def test_cart_item_and_order_item_quantity_check(self):
        cart = Cart.objects.create(table_session=self.session)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CartItem.objects.create(cart=cart, item=self.item, quantity=0, unit_price=self.item.price)

        order = Order.objects.create(
            table=self.table,
            table_session=self.session,
            request_id="req_qty_01",
            status=OrderStatus.PENDING,
            total_amount=Decimal("35000.00"),
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            OrderItem.objects.create(
                order=order,
                item=self.item,
                item_name_snapshot=self.item.name,
                unit_price_snapshot=self.item.price,
                quantity=0,
                subtotal=Decimal("0.00"),
            )

    def test_order_request_id_unique_and_one_payment_per_order(self):
        order = Order.objects.create(
            table=self.table,
            table_session=self.session,
            request_id="req_unique_01",
            total_amount=Decimal("70000.00"),
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Order.objects.create(
                table=self.table,
                table_session=self.session,
                request_id="req_unique_01",
                total_amount=Decimal("70000.00"),
            )

        Payment.objects.create(
            order=order,
            method=PaymentMethod.CASH,
            amount=Decimal("70000.00"),
            status=PaymentStatus.PENDING,
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Payment.objects.create(
                order=order,
                method=PaymentMethod.EWALLET,
                amount=Decimal("70000.00"),
                status=PaymentStatus.SUCCESS,
            )

    def test_service_event_derived_status_and_notification(self):
        order = Order.objects.create(
            table=self.table,
            table_session=self.session,
            request_id="req_se_01",
            status=OrderStatus.READY,
            total_amount=Decimal("35000.00"),
        )
        ev = ServiceEvent.objects.create(order=order)
        self.assertEqual(ev.status, "Unassigned")

        ev.waiter = self.waiter
        ev.assigned_at = timezone.now()
        ev.save()
        self.assertEqual(ev.status, "Assigned")

        ev.served_at = timezone.now()
        ev.save()
        self.assertEqual(ev.status, "Served")

        notif = Notification.objects.create(
            order=order,
            recipient_type=RecipientType.CUSTOMER,
            recipient_id=self.session.table_session_id,
            message="Order ready",
        )
        self.assertFalse(notif.is_read)


class SeedDemoCommandTests(TestCase):
    def test_seed_demo_is_idempotent_and_generates_qr_pngs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out1 = StringIO()
            call_command(
                "seed_demo",
                "--base-url",
                "http://127.0.0.1:8000",
                "--qr-dir",
                tmpdir,
                "--password",
                "DemoPass#2026",
                stdout=out1,
            )
            tokens_first = dict(Table.objects.values_list("table_number", "table_token"))
            self.assertEqual(Role.objects.count(), 4)
            self.assertEqual(StaffAccount.objects.count(), 4)
            self.assertEqual(Table.objects.count(), 10)
            self.assertEqual(Category.objects.count(), 3)
            self.assertEqual(MenuItem.objects.count(), 10)
            self.assertEqual(MenuItem.objects.filter(is_available=True).count(), 9)
            self.assertFalse(MenuItem.objects.get(name="Cappuccino").is_available)

            qr_files = sorted(Path(tmpdir).glob("table_*.png"))
            self.assertEqual(len(qr_files), 10)
            self.assertGreater(qr_files[0].stat().st_size, 0)

            manager = StaffAccount.objects.get(username="manager.hoa")
            self.assertTrue(manager.check_password("DemoPass#2026"))
            self.assertNotEqual(manager.password_hash, "DemoPass#2026")

            # Run a second time: counts and table tokens must remain unchanged.
            out2 = StringIO()
            call_command(
                "seed_demo",
                "--base-url",
                "http://127.0.0.1:8000",
                "--qr-dir",
                tmpdir,
                "--password",
                "DemoPass#2026",
                stdout=out2,
            )
            tokens_second = dict(Table.objects.values_list("table_number", "table_token"))
            self.assertEqual(tokens_first, tokens_second)
            self.assertEqual(Role.objects.count(), 4)
            self.assertEqual(StaffAccount.objects.count(), 4)
            self.assertEqual(Table.objects.count(), 10)
            self.assertEqual(Category.objects.count(), 3)
            self.assertEqual(MenuItem.objects.count(), 10)

    @override_settings(DEBUG=False)
    def test_seed_demo_requires_password_when_debug_false(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())


class CartFlowTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(
            table_number="01",
            table_token="tok_cart_01",
            qr_code_url="http://127.0.0.1:8000/t/tok_cart_01/",
        )
        self.other_table = Table.objects.create(
            table_number="02",
            table_token="tok_cart_02",
            qr_code_url="http://127.0.0.1:8000/t/tok_cart_02/",
        )
        self.cat_coffee = Category.objects.create(name="Coffee", display_order=1, icon="bi-cup-hot")
        self.cat_hidden = Category.objects.create(name="Hidden", display_order=2, is_active=False)
        self.salted = MenuItem.objects.create(
            category=self.cat_coffee,
            name="Salted Cream Coffee",
            price=Decimal("45000.00"),
            is_available=True,
        )
        self.sold_out = MenuItem.objects.create(
            category=self.cat_coffee,
            name="Cappuccino",
            price=Decimal("50000.00"),
            is_available=False,
        )
        MenuItem.objects.create(
            category=self.cat_hidden,
            name="Hidden Drink",
            price=Decimal("60000.00"),
            is_available=True,
        )

    def _scan(self, table_token="tok_cart_01"):
        resp = self.client.get(reverse("ordering:scan", args=[table_token]))
        self.assertRedirects(resp, reverse("ordering:contact"), fetch_redirect_response=False)
        return resp

    def test_missing_session_redirects_or_hx_redirects(self):
        resp = self.client.get(reverse("ordering:menu"))
        self.assertRedirects(resp, reverse("ordering:session_expired"), fetch_redirect_response=False)
        hx_resp = self.client.get(reverse("ordering:cart"), HTTP_HX_REQUEST="true")
        self.assertEqual(hx_resp.status_code, 204)
        self.assertEqual(hx_resp.headers["HX-Redirect"], reverse("ordering:session_expired"))

    def test_scan_and_menu_filters(self):
        scan_resp = self._scan()
        self.assertTrue(scan_resp.cookies["table_session"]["httponly"])
        menu_resp = self.client.get(reverse("ordering:menu"))
        self.assertEqual(menu_resp.status_code, 200)
        self.assertContains(menu_resp, "Salted Cream Coffee")
        self.assertContains(menu_resp, "Cappuccino")
        self.assertNotContains(menu_resp, "Hidden Drink")

        filtered = self.client.get(reverse("ordering:menu"), {"q": "salted"})
        self.assertContains(filtered, "Salted Cream Coffee")
        self.assertNotContains(filtered, "Cappuccino")

    def test_two_notes_create_separate_lines_and_empty_note_normalizes(self):
        self._scan()
        add_url = reverse("ordering:cart_add", args=[self.salted.item_id])
        self.client.post(add_url, {"quantity": 1, "note": "It da"})
        self.client.post(add_url, {"quantity": 1, "note": "It duong"})
        self.client.post(add_url, {"quantity": 1, "note": "   "})
        self.client.post(add_url, {"quantity": 2, "note": ""})

        lines = list(CartItem.objects.order_by("cart_item_id"))
        self.assertEqual(len(lines), 3)
        self.assertEqual([l.notes for l in lines], ["It da", "It duong", ""])
        self.assertEqual([l.quantity for l in lines], [1, 1, 3])
        self.assertIsNotNone(lines[2].notes)

        # Updating line 1 does not affect line 2.
        upd_resp = self.client.post(
            reverse("ordering:cart_update", args=[lines[0].cart_item_id]),
            {"delta": 1},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(upd_resp.status_code, 200)
        lines[0].refresh_from_db()
        lines[1].refresh_from_db()
        self.assertEqual(lines[0].quantity, 2)
        self.assertEqual(lines[1].quantity, 1)

        # Updating note truncates at 255 chars and renders updated cart_body URLs.
        self.client.post(
            reverse("ordering:cart_update", args=[lines[1].cart_item_id]),
            {"note": "a" * 300},
        )
        lines[1].refresh_from_db()
        self.assertEqual(len(lines[1].notes), 255)

        cart_resp = self.client.get(reverse("ordering:cart"))
        self.assertContains(cart_resp, reverse("ordering:cart_update", args=[lines[0].cart_item_id]))
        self.assertContains(cart_resp, reverse("ordering:cart_remove", args=[lines[0].cart_item_id]))
        self.assertContains(cart_resp, 'maxlength="255"')
        self.assertEqual(cart_resp.context["cart_total"], Decimal("270000.00"))

        # Remove line 1 leaves lines 2 and 3 intact.
        self.client.post(reverse("ordering:cart_remove", args=[lines[0].cart_item_id]))
        self.assertEqual(CartItem.objects.count(), 2)

    def test_sold_out_and_invalid_inputs_rejected(self):
        self._scan()
        self.client.post(
            reverse("ordering:cart_add", args=[self.sold_out.item_id]),
            {"quantity": 1},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(CartItem.objects.count(), 0)

        r_zero = self.client.post(reverse("ordering:cart_add", args=[self.salted.item_id]), {"quantity": 0})
        r_high = self.client.post(reverse("ordering:cart_add", args=[self.salted.item_id]), {"quantity": 21})
        self.assertEqual(r_zero.status_code, 400)
        self.assertEqual(r_high.status_code, 400)
        self.assertEqual(CartItem.objects.count(), 0)

        bad_qty = self.client.post(
            reverse("ordering:cart_add", args=[self.salted.item_id]),
            {"quantity": "abc"},
        )
        self.assertEqual(bad_qty.status_code, 400)

        self.client.post(reverse("ordering:cart_add", args=[self.salted.item_id]), {"quantity": 1})
        line = CartItem.objects.first()
        bad_delta = self.client.post(
            reverse("ordering:cart_update", args=[line.cart_item_id]),
            {"delta": "nope"},
        )
        self.assertEqual(bad_delta.status_code, 400)

    def test_cannot_modify_other_session_cart_item(self):
        self._scan("tok_cart_01")
        self.client.post(reverse("ordering:cart_add", args=[self.salted.item_id]), {"quantity": 1})
        line = CartItem.objects.first()

        self.client.cookies.clear()
        self._scan("tok_cart_02")
        self.client.post(reverse("ordering:cart_update", args=[line.cart_item_id]), {"delta": 5})
        self.client.post(reverse("ordering:cart_remove", args=[line.cart_item_id]))
        line.refresh_from_db()
        self.assertEqual(line.quantity, 1)


class OrderSubmitTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(
            table_number="01",
            table_token="tok_sub_01",
            qr_code_url="http://127.0.0.1:8000/t/tok_sub_01/",
        )
        self.cat = Category.objects.create(name="Coffee", display_order=1)
        self.coffee = MenuItem.objects.create(
            category=self.cat,
            name="Salted Cream Coffee",
            price=Decimal("45000.00"),
            is_available=True,
        )
        self.cake = MenuItem.objects.create(
            category=self.cat,
            name="Butter Croissant",
            price=Decimal("32000.00"),
            is_available=True,
        )
        self.client.get(reverse("ordering:scan", args=[self.table.table_token]))

    def test_cart_and_htmx_fragment_include_request_id(self):
        self.client.post(reverse("ordering:cart_add", args=[self.coffee.item_id]), {"quantity": 1})
        cart_resp = self.client.get(reverse("ordering:cart"))
        self.assertTrue(cart_resp.context["request_id"])
        self.assertContains(cart_resp, f'name="request_id" value="{cart_resp.context["request_id"]}"')

        line = CartItem.objects.first()
        hx_resp = self.client.post(
            reverse("ordering:cart_update", args=[line.cart_item_id]),
            {"delta": 1},
            HTTP_HX_REQUEST="true",
        )
        self.assertTrue(hx_resp.context["request_id"])
        self.assertContains(hx_resp, f'name="request_id" value="{hx_resp.context["request_id"]}"')

    def test_submit_creates_snapshot_clears_cart_and_is_idempotent(self):
        self.client.post(
            reverse("ordering:cart_add", args=[self.coffee.item_id]),
            {"quantity": 2, "note": "Less ice"},
        )
        self.client.post(reverse("ordering:cart_add", args=[self.cake.item_id]), {"quantity": 1})

        req_id = "req-idempotent-001"
        resp1 = self.client.post(reverse("ordering:cart_submit"), {"request_id": req_id})
        self.assertEqual(Order.objects.count(), 1)
        order = Order.objects.first()
        self.assertRedirects(resp1, reverse("ordering:status_order", args=[order.order_id]), fetch_redirect_response=False)
        self.assertEqual(order.status, OrderStatus.PENDING)
        self.assertEqual(order.total_amount, Decimal("122000.00"))
        self.assertEqual(CartItem.objects.count(), 0)

        # Duplicate POST with the same request_id returns the exact same order.
        resp2 = self.client.post(reverse("ordering:cart_submit"), {"request_id": req_id})
        self.assertRedirects(resp2, reverse("ordering:status_order", args=[order.order_id]), fetch_redirect_response=False)
        self.assertEqual(Order.objects.count(), 1)

        # Updating menu price does not mutate historical OrderItem snapshot.
        self.coffee.price = Decimal("60000.00")
        self.coffee.save(update_fields=["price"])
        oi = OrderItem.objects.get(order=order, item=self.coffee)
        self.assertEqual(oi.item_name_snapshot, "Salted Cream Coffee")
        self.assertEqual(oi.unit_price_snapshot, Decimal("45000.00"))
        self.assertEqual(oi.subtotal, Decimal("90000.00"))
        self.assertEqual(oi.notes, "Less ice")

    def test_submit_rolls_back_when_item_sold_out_and_keeps_cart(self):
        self.client.post(reverse("ordering:cart_add", args=[self.coffee.item_id]), {"quantity": 1})
        self.client.post(reverse("ordering:cart_add", args=[self.cake.item_id]), {"quantity": 1})

        self.cake.is_available = False
        self.cake.save(update_fields=["is_available"])

        resp = self.client.post(reverse("ordering:cart_submit"), {"request_id": "req-soldout-001"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Butter Croissant is no longer available")
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(CartItem.objects.count(), 2)

    def test_submit_empty_or_missing_request_id_shows_error(self):
        resp_empty = self.client.post(reverse("ordering:cart_submit"), {"request_id": "req-empty-001"})
        self.assertEqual(resp_empty.status_code, 200)
        self.assertContains(resp_empty, "Your cart is empty.")

        resp_missing = self.client.post(reverse("ordering:cart_submit"), {})
        self.assertEqual(resp_missing.status_code, 200)
        self.assertContains(resp_missing, "Invalid order request")


class PaymentTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(
            table_number="03",
            table_token="tok_pay_03",
            qr_code_url="http://127.0.0.1:8000/t/tok_pay_03/",
        )
        self.other_table = Table.objects.create(
            table_number="04",
            table_token="tok_pay_04",
            qr_code_url="http://127.0.0.1:8000/t/tok_pay_04/",
        )
        self.cat = Category.objects.create(name="Tea", display_order=1)
        self.item = MenuItem.objects.create(
            category=self.cat,
            name="Matcha Latte",
            price=Decimal("55000.00"),
        )
        self.client.get(reverse("ordering:scan", args=[self.table.table_token]))
        self.session = TableSession.objects.get(table=self.table)
        self.order = Order.objects.create(
            table=self.table,
            table_session=self.session,
            request_id="req_pay_01",
            status=OrderStatus.AWAITING_PAYMENT,
            total_amount=Decimal("55000.00"),
            confirmed_at=timezone.now(),
            payment_deadline=timezone.now() + timedelta(minutes=10),
        )
        OrderItem.objects.create(
            order=self.order,
            item=self.item,
            item_name_snapshot=self.item.name,
            unit_price_snapshot=self.item.price,
            quantity=1,
            notes="",
            subtotal=self.item.price,
        )

    def test_cash_then_switch_to_ewallet_keeps_single_payment_row(self):
        pay_url = reverse("ordering:payment", args=[self.order.order_id])
        r1 = self.client.post(pay_url, {"method": "cash"})
        self.assertRedirects(r1, reverse("ordering:status_order", args=[self.order.order_id]), fetch_redirect_response=False)
        self.assertEqual(Payment.objects.count(), 1)
        p = Payment.objects.get(order=self.order)
        self.assertEqual(p.method, PaymentMethod.CASH)
        self.assertEqual(p.status, PaymentStatus.PENDING)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.AWAITING_PAYMENT)

        r2 = self.client.post(pay_url, {"method": "ewallet"})
        self.assertRedirects(r2, reverse("ordering:status_order", args=[self.order.order_id]), fetch_redirect_response=False)
        self.assertEqual(Payment.objects.count(), 1)
        p.refresh_from_db()
        self.assertEqual(p.method, PaymentMethod.EWALLET)
        self.assertEqual(p.status, PaymentStatus.SUCCESS)
        self.assertTrue(p.transaction_ref.startswith("SIM-EWALLET-"))
        self.assertIsNotNone(p.paid_at)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PAID)

    def test_invalid_payment_method_returns_400(self):
        resp = self.client.post(reverse("ordering:payment", args=[self.order.order_id]), {"method": "crypto"})
        self.assertEqual(resp.status_code, 400)

    def test_expired_order_cancels_order_and_pending_payment(self):
        Payment.objects.create(
            order=self.order,
            method=PaymentMethod.CASH,
            amount=self.order.total_amount,
            status=PaymentStatus.PENDING,
        )
        self.order.payment_deadline = timezone.now() - timedelta(seconds=5)
        self.order.save(update_fields=["payment_deadline"])

        pay_url = reverse("ordering:payment", args=[self.order.order_id])
        resp = self.client.get(pay_url)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["expired"])
        self.assertContains(resp, "Payment time ran out")

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.CANCELLED)
        self.assertEqual(Payment.objects.get(order=self.order).status, PaymentStatus.CANCELLED)

    def test_payment_post_after_deadline_cancels_and_charges_nothing(self):
        self.order.payment_deadline = timezone.now() - timedelta(seconds=5)
        self.order.save(update_fields=["payment_deadline"])

        self.client.post(reverse("ordering:payment", args=[self.order.order_id]), {"method": "ewallet"})

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.CANCELLED)
        self.assertFalse(Payment.objects.filter(order=self.order, status=PaymentStatus.SUCCESS).exists())

    def test_payment_post_while_pending_charges_nothing(self):
        self.order.status = OrderStatus.PENDING
        self.order.save(update_fields=["status"])

        self.client.post(reverse("ordering:payment", args=[self.order.order_id]), {"method": "ewallet"})

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PENDING)
        self.assertFalse(Payment.objects.filter(order=self.order).exists())

    def test_cannot_pay_other_session_order(self):
        self.client.cookies.clear()
        self.client.get(reverse("ordering:scan", args=[self.other_table.table_token]))
        resp = self.client.get(reverse("ordering:payment", args=[self.order.order_id]))
        self.assertEqual(resp.status_code, 404)
        post_resp = self.client.post(reverse("ordering:payment", args=[self.order.order_id]), {"method": "ewallet"})
        self.assertEqual(post_resp.status_code, 404)

    def test_get_payment_redirects_for_non_payable_statuses(self):
        for non_payable in (
            OrderStatus.PENDING,
            OrderStatus.PAID,
            OrderStatus.PREPARING,
            OrderStatus.READY,
            OrderStatus.SERVED,
            OrderStatus.REJECTED,
        ):
            self.order.status = non_payable
            self.order.save(update_fields=["status"])
            resp = self.client.get(reverse("ordering:payment", args=[self.order.order_id]))
            self.assertRedirects(
                resp,
                reverse("ordering:status_order", args=[self.order.order_id]),
                fetch_redirect_response=False,
            )


class OrderStatusTrackerTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(
            table_number="08",
            table_token="tok_st_08",
            qr_code_url="http://127.0.0.1:8000/t/tok_st_08/",
        )
        self.other_table = Table.objects.create(
            table_number="09",
            table_token="tok_st_09",
            qr_code_url="http://127.0.0.1:8000/t/tok_st_09/",
        )
        self.cat = Category.objects.create(name="Tea", display_order=1)
        self.item = MenuItem.objects.create(category=self.cat, name="Matcha Latte", price=Decimal("55000.00"))
        self.client.get(reverse("ordering:scan", args=[self.table.table_token]))
        self.session = TableSession.objects.get(table=self.table)

    def _make_order(self, req_id, status, **kw):
        order = Order.objects.create(
            table=self.table,
            table_session=self.session,
            request_id=req_id,
            status=status,
            total_amount=Decimal("55000.00"),
            **kw,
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

    def test_empty_status_page_when_no_orders(self):
        resp = self.client.get(reverse("ordering:status"))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["empty"])
        self.assertContains(resp, "No orders yet")

    def test_awaiting_payment_shows_pay_now_and_polls(self):
        order = self._make_order(
            "req_st_aw",
            OrderStatus.AWAITING_PAYMENT,
            confirmed_at=timezone.now(),
            payment_deadline=timezone.now() + timedelta(minutes=10),
        )
        resp = self.client.get(reverse("ordering:status_order", args=[order.order_id]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'hx-trigger="every 5s"')
        self.assertContains(resp, reverse("ordering:payment", args=[order.order_id]))
        self.assertContains(resp, "Pay Now")
        self.assertNotContains(resp, "Paid by")

        Payment.objects.create(
            order=order,
            method=PaymentMethod.CASH,
            amount=Decimal("55000.00"),
            status=PaymentStatus.PENDING,
        )
        cash_resp = self.client.get(reverse("ordering:status_tracker", args=[order.order_id]))
        self.assertContains(cash_resp, "Change Payment Method / View Counter Info")
        self.assertContains(cash_resp, 'hx-trigger="every 5s"')

    def test_terminal_states_stop_polling(self):
        for status, req_id, expected_text in (
            (OrderStatus.SERVED, "req_st_srv", "Served"),
            (OrderStatus.CANCELLED, "req_st_can", "Order cancelled"),
            (OrderStatus.REJECTED, "req_st_rej", "Out of matcha"),
        ):
            extra = {"rejection_reason": "Out of matcha"} if status == OrderStatus.REJECTED else {}
            order = self._make_order(req_id, status, **extra)
            resp = self.client.get(reverse("ordering:status_tracker", args=[order.order_id]))
            self.assertEqual(resp.status_code, 200)
            self.assertTrue(resp.context["t"]["is_terminal"])
            self.assertNotContains(resp, 'hx-trigger="every 5s"')
            self.assertContains(resp, expected_text)

    def test_cannot_view_other_session_order_status(self):
        order = self._make_order("req_st_idor", OrderStatus.PENDING)
        self.client.cookies.clear()
        self.client.get(reverse("ordering:scan", args=[self.other_table.table_token]))
        self.assertEqual(self.client.get(reverse("ordering:status_order", args=[order.order_id])).status_code, 404)
        self.assertEqual(self.client.get(reverse("ordering:status_tracker", args=[order.order_id])).status_code, 404)


class TableLockTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(
            table_number="06",
            table_token="tok_lock_06",
            qr_code_url="http://127.0.0.1:8000/t/tok_lock_06/",
        )
        self.inactive_table = Table.objects.create(
            table_number="99",
            table_token="tok_lock_99",
            qr_code_url="http://127.0.0.1:8000/t/tok_lock_99/",
            status="Inactive",
        )

    def test_phone_a_acquires_resumes_and_phone_b_is_blocked(self):
        client_a = Client()
        client_b = Client()
        scan_url = reverse("ordering:scan", args=[self.table.table_token])

        r1 = client_a.get(scan_url)
        self.assertRedirects(r1, reverse("ordering:contact"), fetch_redirect_response=False)
        self.assertIn("device_token", r1.cookies)
        self.assertTrue(r1.cookies["device_token"]["httponly"])
        self.assertEqual(r1.cookies["device_token"]["max-age"], 30 * 24 * 3600)
        sess_id_1 = r1.cookies["table_session"].value

        self.table.refresh_from_db()
        self.assertEqual(self.table.status, "Available")

        # Phone A scans again -> resumes the same session even though the table is locked.
        r2 = client_a.get(scan_url)
        self.assertRedirects(r2, reverse("ordering:menu"), fetch_redirect_response=False)
        self.assertEqual(r2.cookies["table_session"].value, sess_id_1)
        self.assertEqual(TableSession.objects.filter(table=self.table, is_active=True).count(), 1)

        # Phone B (different device) scans the same QR -> blocked to table_in_use without session cookie.
        r_b = client_b.get(scan_url)
        self.assertRedirects(
            r_b,
            f"{reverse('ordering:table_in_use')}?table=06",
            fetch_redirect_response=False,
        )
        self.assertNotIn("table_session", r_b.cookies)
        blocked_page = client_b.get(f"{reverse('ordering:table_in_use')}?table=06")
        self.assertContains(blocked_page, "06")

    def test_expired_lock_allows_phone_b_to_take_over(self):
        client_a = Client()
        client_b = Client()
        scan_url = reverse("ordering:scan", args=[self.table.table_token])

        r_a = client_a.get(scan_url)
        old_sess_id = r_a.cookies["table_session"].value
        TableSession.objects.filter(table_session_id=old_sess_id).update(
            last_activity=timezone.now() - timedelta(minutes=settings.TABLE_LOCK_TIMEOUT_MINUTES + 1)
        )

        r_b = client_b.get(scan_url)
        self.assertRedirects(r_b, reverse("ordering:contact"), fetch_redirect_response=False)
        new_sess_id = r_b.cookies["table_session"].value
        self.assertNotEqual(new_sess_id, old_sess_id)
        old_sess = TableSession.objects.get(table_session_id=old_sess_id)
        self.assertFalse(old_sess.is_active)
        self.assertIsNotNone(old_sess.ended_at)

    def test_inactive_or_unknown_table_returns_404(self):
        self.assertEqual(self.client.get(reverse("ordering:scan", args=["tok_lock_99"])).status_code, 404)
        self.assertEqual(self.client.get(reverse("ordering:scan", args=["does_not_exist"])).status_code, 404)


class CustomerSecurityTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(
            table_number="10",
            table_token="tok_sec_10",
            qr_code_url="http://127.0.0.1:8000/t/tok_sec_10/",
        )
        self.cat = Category.objects.create(name="Coffee", display_order=1)
        self.item = MenuItem.objects.create(category=self.cat, name="Espresso", price=Decimal("30000.00"))
        self.client.get(reverse("ordering:scan", args=[self.table.table_token]))
        self.session = TableSession.objects.get(table=self.table)
        self.order = Order.objects.create(
            table=self.table,
            table_session=self.session,
            request_id="req_sec_01",
            status=OrderStatus.AWAITING_PAYMENT,
            total_amount=Decimal("30000.00"),
            payment_deadline=timezone.now() + timedelta(minutes=10),
        )

    def test_endpoints_redirect_to_session_expired_on_missing_or_mismatched_device_token(self):
        urls = [
            reverse("ordering:menu"),
            reverse("ordering:cart"),
            reverse("ordering:payment", args=[self.order.order_id]),
            reverse("ordering:status_tracker", args=[self.order.order_id]),
        ]
        # Mismatched device_token
        self.client.cookies["device_token"] = "wrong-device-token"
        for url in urls:
            resp = self.client.get(url)
            self.assertRedirects(resp, reverse("ordering:session_expired"), fetch_redirect_response=False)
            self.assertEqual(resp.cookies["table_session"].value, "")

        # HTMX request returns 204 + HX-Redirect
        hx = self.client.get(reverse("ordering:status_tracker", args=[self.order.order_id]), HTTP_HX_REQUEST="true")
        self.assertEqual(hx.status_code, 204)
        self.assertEqual(hx.headers["HX-Redirect"], reverse("ordering:session_expired"))

        # Missing cookies entirely
        anon = Client()
        resp = anon.get(reverse("ordering:menu"))
        self.assertRedirects(resp, reverse("ordering:session_expired"), fetch_redirect_response=False)
        expired_page = anon.get(reverse("ordering:session_expired"))
        self.assertEqual(expired_page.status_code, 200)
        self.assertContains(expired_page, "Session Ended")

    def test_released_session_and_idle_timeout_end_session_and_free_table(self):
        # Idle timeout closes session and sets Table.status = Available.
        TableSession.objects.filter(table_session_id=self.session.table_session_id).update(
            last_activity=timezone.now() - timedelta(minutes=settings.TABLE_LOCK_TIMEOUT_MINUTES + 1)
        )
        resp = self.client.get(reverse("ordering:menu"))
        self.assertRedirects(resp, reverse("ordering:session_expired"), fetch_redirect_response=False)
        self.session.refresh_from_db()
        self.table.refresh_from_db()
        self.assertFalse(self.session.is_active)
        self.assertIsNotNone(self.session.ended_at)
        self.assertEqual(self.table.status, "Available")

        # Released session blocks access immediately.
        self.client.get(reverse("ordering:scan", args=[self.table.table_token]))
        TableSession.objects.filter(table=self.table, is_active=True).update(is_active=False, locked_by=None)
        resp2 = self.client.get(reverse("ordering:cart"))
        self.assertRedirects(resp2, reverse("ordering:session_expired"), fetch_redirect_response=False)

    def test_last_activity_update_is_throttled_within_60s(self):
        old_ts = timezone.now() - timedelta(seconds=10)
        TableSession.objects.filter(table_session_id=self.session.table_session_id).update(last_activity=old_ts)
        self.client.get(reverse("ordering:menu"))
        self.session.refresh_from_db()
        self.assertEqual(self.session.last_activity, old_ts)

        stale_ts = timezone.now() - timedelta(seconds=90)
        TableSession.objects.filter(table_session_id=self.session.table_session_id).update(last_activity=stale_ts)
        self.client.get(reverse("ordering:menu"))
        self.session.refresh_from_db()
        self.assertGreater(self.session.last_activity, stale_ts)
