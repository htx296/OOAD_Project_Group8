"""End-to-end integration tests across Customer, Kitchen, Cashier, and Waiter (MVP-14)."""
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
import tempfile

from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from management.models import Category, MenuItem
from ordering.models import (
    Order,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    ServiceEvent,
    Table,
    TableSession,
    TableStatus,
)
from staff.models import Role, RoleName, StaffAccount


class GenerateQrCommandTests(TestCase):
    def test_generate_qr_skips_inactive_updates_urls_and_exports_pngs(self):
        t1 = Table.objects.create(
            table_number="01",
            table_token="tok_qr_01",
            qr_code_url="http://old.local/t/tok_qr_01/",
            status=TableStatus.AVAILABLE,
        )
        t2 = Table.objects.create(
            table_number="02",
            table_token="tok_qr_02",
            qr_code_url="http://old.local/t/tok_qr_02/",
            status=TableStatus.OCCUPIED,
        )
        t_off = Table.objects.create(
            table_number="99",
            table_token="tok_qr_99",
            qr_code_url="http://old.local/t/tok_qr_99/",
            status=TableStatus.INACTIVE,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            out = StringIO()
            call_command(
                "generate_qr",
                "--base-url",
                "https://cafe.example.com/",
                "--output-dir",
                tmpdir,
                stdout=out,
            )
            t1.refresh_from_db()
            t2.refresh_from_db()
            t_off.refresh_from_db()
            self.assertEqual(t1.qr_code_url, "https://cafe.example.com/t/tok_qr_01/")
            self.assertEqual(t2.qr_code_url, "https://cafe.example.com/t/tok_qr_02/")
            self.assertEqual(t_off.qr_code_url, "http://old.local/t/tok_qr_99/")

            files = sorted(p.name for p in Path(tmpdir).glob("*.png"))
            self.assertEqual(files, ["table_01.png", "table_02.png"])
            for fname in files:
                self.assertGreater((Path(tmpdir) / fname).stat().st_size, 0)


class EndToEndFlowTests(TestCase):
    def setUp(self):
        self.pw = "E2EPass#2026"
        self.roles = {
            name: Role.objects.create(role_name=name)
            for name in (RoleName.KITCHEN, RoleName.CASHIER, RoleName.WAITER, RoleName.MANAGER)
        }
        self.kitchen_user = self._make_staff("kitchen.tuan", "Le Anh Tuan", RoleName.KITCHEN)
        self.cashier_user = self._make_staff("cashier.minh", "Tran Van Minh", RoleName.CASHIER)
        self.waiter_user = self._make_staff("waiter.lan", "Vo Ngoc Lan", RoleName.WAITER)

        self.table_1 = Table.objects.create(
            table_number="01",
            table_token="tok_e2e_01",
            qr_code_url="http://localhost:8000/t/tok_e2e_01/",
        )
        self.table_2 = Table.objects.create(
            table_number="02",
            table_token="tok_e2e_02",
            qr_code_url="http://localhost:8000/t/tok_e2e_02/",
        )
        self.cat = Category.objects.create(name="Coffee", display_order=1, icon="bi-cup-hot")
        self.coffee = MenuItem.objects.create(
            category=self.cat,
            name="Salted Cream Coffee",
            price=Decimal("45000.00"),
            is_available=True,
        )
        self.croissant = MenuItem.objects.create(
            category=self.cat,
            name="Butter Croissant",
            price=Decimal("32000.00"),
            is_available=True,
        )

        self.customer_a = Client()
        self.customer_b = Client()
        self.kitchen = Client()
        self.cashier = Client()
        self.waiter = Client()

        self.kitchen.post(reverse("staff:login"), {"username": "kitchen.tuan", "password": self.pw})
        self.cashier.post(reverse("staff:login"), {"username": "cashier.minh", "password": self.pw})
        self.waiter.post(reverse("staff:login"), {"username": "waiter.lan", "password": self.pw})

    def _make_staff(self, username, full_name, role_name):
        acct = StaffAccount(username=username, full_name=full_name, role=self.roles[role_name])
        acct.set_password(self.pw)
        acct.save()
        return acct

    def test_full_cash_flow_end_to_end_and_release_table(self):
        # Customer A scans QR -> locked Occupied
        scan_url = reverse("ordering:scan", args=[self.table_1.table_token])
        self.assertRedirects(self.customer_a.get(scan_url), reverse("ordering:contact"), fetch_redirect_response=False)
        self.table_1.refresh_from_db()
        self.assertEqual(self.table_1.status, TableStatus.AVAILABLE)

        # Customer A adds items with note and submits idempotently
        self.customer_a.post(
            reverse("ordering:cart_add", args=[self.coffee.item_id]),
            {"quantity": 2, "note": "Less ice"},
        )
        self.customer_a.post(
            reverse("ordering:cart_add", args=[self.croissant.item_id]),
            {"quantity": 1, "note": ""},
        )
        req_id = "e2e-cash-req-001"
        sub1 = self.customer_a.post(reverse("ordering:cart_submit"), {"request_id": req_id})
        sub2 = self.customer_a.post(reverse("ordering:cart_submit"), {"request_id": req_id})
        self.assertEqual(Order.objects.count(), 1)
        order = Order.objects.first()
        self.assertRedirects(sub1, reverse("ordering:status_order", args=[order.order_id]), fetch_redirect_response=False)
        self.assertRedirects(sub2, reverse("ordering:status_order", args=[order.order_id]), fetch_redirect_response=False)
        self.assertEqual(order.total_amount, Decimal("122000.00"))

        # Kitchen confirms order -> Awaiting Payment
        k_resp = self.kitchen.post(reverse("staff:kitchen_confirm", args=[order.order_id]), HTTP_HX_REQUEST="true")
        self.assertEqual(k_resp.context["flash_type"], "success")
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.AWAITING_PAYMENT)

        # Customer A selects Cash
        pay_url = reverse("ordering:payment", args=[order.order_id])
        self.assertRedirects(
            self.customer_a.post(pay_url, {"method": "cash"}),
            reverse("ordering:status_order", args=[order.order_id]),
            fetch_redirect_response=False,
        )

        # Cashier confirms cash -> Paid + KPIs Decimal
        ca_resp = self.cashier.post(reverse("staff:cashier_confirm", args=[order.order_id]), HTTP_HX_REQUEST="true")
        self.assertEqual(ca_resp.context["flash_type"], "success")
        self.assertEqual(ca_resp.context["kpi_confirmed"], 1)
        self.assertEqual(ca_resp.context["kpi_collected"], Decimal("122000.00"))
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.PAID)

        # Kitchen Paid -> Preparing -> Ready (auto-assign online waiter.lan)
        adv_url = reverse("staff:kitchen_prep_advance", args=[order.order_id])
        self.kitchen.post(adv_url, {"expected": "Paid"}, HTTP_HX_REQUEST="true")
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.PREPARING)

        self.kitchen.post(adv_url, {"expected": "Preparing"}, HTTP_HX_REQUEST="true")
        order.refresh_from_db()
        ev = ServiceEvent.objects.get(order=order)
        self.assertEqual(order.status, OrderStatus.READY)
        self.assertEqual(ev.waiter_id, self.waiter_user.staff_id)

        # Waiter serves order -> Served
        w_resp = self.waiter.post(reverse("staff:waiter_serve", args=[order.order_id]), HTTP_HX_REQUEST="true")
        self.assertEqual(w_resp.context["flash_type"], "success")
        self.assertEqual(w_resp.context["served_today"], 1)
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.SERVED)

        # Tracker stops polling on terminal Served state
        tr = self.customer_a.get(reverse("ordering:status_tracker", args=[order.order_id]))
        self.assertTrue(tr.context["t"]["is_terminal"])
        self.assertNotContains(tr, 'hx-trigger="every 5s"')

        # Cashier releases table -> Customer B can now scan QR and enter menu
        rel = self.cashier.post(reverse("staff:release_table", args=[self.table_1.table_id]), HTTP_HX_REQUEST="true")
        self.assertEqual(rel.status_code, 204)
        self.table_1.refresh_from_db()
        self.assertEqual(self.table_1.status, TableStatus.AVAILABLE)

        self.assertRedirects(
            self.customer_a.get(reverse("ordering:menu")),
            reverse("ordering:session_expired"),
            fetch_redirect_response=False,
        )
        self.assertRedirects(
            self.customer_b.get(scan_url),
            reverse("ordering:contact"),
            fetch_redirect_response=False,
        )

    def test_full_non_cash_flow_skips_cashier_board(self):
        self.customer_a.get(reverse("ordering:scan", args=[self.table_1.table_token]))
        for idx, ui_method in enumerate(("ewallet", "card"), start=1):
            self.customer_a.post(reverse("ordering:cart_add", args=[self.coffee.item_id]), {"quantity": 1})
            self.customer_a.post(reverse("ordering:cart_submit"), {"request_id": f"e2e-nc-{idx}"})
            order = Order.objects.get(request_id=f"e2e-nc-{idx}")
            self.kitchen.post(reverse("staff:kitchen_confirm", args=[order.order_id]), HTTP_HX_REQUEST="true")

            self.customer_a.post(reverse("ordering:payment", args=[order.order_id]), {"method": ui_method})
            order.refresh_from_db()
            self.assertEqual(order.status, OrderStatus.PAID)

            # Must not appear on Cashier cash verification list
            ca_board = self.cashier.get(reverse("staff:cashier"))
            self.assertNotIn(order.order_id, [o["id"] for o in ca_board.context["cash_orders"]])

            adv_url = reverse("staff:kitchen_prep_advance", args=[order.order_id])
            self.kitchen.post(adv_url, {"expected": "Paid"}, HTTP_HX_REQUEST="true")
            self.kitchen.post(adv_url, {"expected": "Preparing"}, HTTP_HX_REQUEST="true")
            self.waiter.post(reverse("staff:waiter_serve", args=[order.order_id]), HTTP_HX_REQUEST="true")
            order.refresh_from_db()
            self.assertEqual(order.status, OrderStatus.SERVED)

    def test_error_paths_lock_isolation_expiry_rbac_and_healthz(self):
        # Healthz 200
        hz = Client().get(reverse("healthz"))
        self.assertEqual(hz.status_code, 200)
        self.assertEqual(hz.json(), {"status": "ok"})

        # Customer A locks table 1; Customer B is blocked
        scan_1 = reverse("ordering:scan", args=[self.table_1.table_token])
        self.customer_a.get(scan_1)
        blocked = self.customer_b.get(scan_1)
        self.assertRedirects(
            blocked,
            f"{reverse('ordering:table_in_use')}?table=01",
            fetch_redirect_response=False,
        )

        # Customer B scans table 2 and cannot access Customer A's order (404)
        self.customer_b.get(reverse("ordering:scan", args=[self.table_2.table_token]))
        self.customer_a.post(reverse("ordering:cart_add", args=[self.coffee.item_id]), {"quantity": 1})
        self.customer_a.post(reverse("ordering:cart_submit"), {"request_id": "e2e-err-001"})
        order = Order.objects.get(request_id="e2e-err-001")
        self.kitchen.post(reverse("staff:kitchen_confirm", args=[order.order_id]), HTTP_HX_REQUEST="true")

        self.assertEqual(self.customer_b.get(reverse("ordering:payment", args=[order.order_id])).status_code, 404)
        self.assertEqual(self.customer_b.get(reverse("ordering:status_order", args=[order.order_id])).status_code, 404)

        # Overdue 10-minute payment window cancels both Order and pending Payment
        self.customer_a.post(reverse("ordering:payment", args=[order.order_id]), {"method": "cash"})
        Order.objects.filter(order_id=order.order_id).update(
            payment_deadline=timezone.now() - timedelta(minutes=1)
        )
        tr = self.customer_a.get(reverse("ordering:status_tracker", args=[order.order_id]))
        self.assertTrue(tr.context["t"]["cancelled"])
        self.assertTrue(tr.context["t"]["is_terminal"])
        self.assertNotContains(tr, 'hx-trigger="every 5s"')
        order.refresh_from_db()
        payment = Payment.objects.get(order=order)
        self.assertEqual(order.status, OrderStatus.CANCELLED)
        self.assertEqual(payment.status, PaymentStatus.CANCELLED)

        # Cross-role RBAC returns 403
        self.assertEqual(self.kitchen.get(reverse("staff:cashier")).status_code, 403)
        self.assertEqual(self.cashier.get(reverse("staff:kitchen_queue")).status_code, 403)
        self.assertEqual(self.waiter.get(reverse("management:menu")).status_code, 403)
        self.assertEqual(self.cashier.get(reverse("staff:waiter_tasks")).status_code, 403)
