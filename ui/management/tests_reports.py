"""Tests for UC15 Generate Sales Report (service, views, templates, RBAC)."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
from io import StringIO
import secrets
import threading
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from management.models import Category, MenuItem
from management.services.reports import (
    STATUS_ORDER,
    ZERO_AMOUNT,
    generate_sales_report,
    parse_date_range,
)
from ordering.models import (
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Table,
    TableSession,
)
from staff import auth
from staff.models import Role, RoleName, StaffAccount


class SalesReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.roles = {
            name: Role.objects.create(role_name=name)
            for name in RoleName.values
        }
        cls.manager = StaffAccount.objects.create(
            username="manager.test",
            full_name="Test Manager",
            role=cls.roles[RoleName.MANAGER],
            is_active=True,
        )
        cls.manager.set_password("test-pass-123")
        cls.manager.save()

        cls.cashier = StaffAccount.objects.create(
            username="cashier.test",
            full_name="Test Cashier",
            role=cls.roles[RoleName.CASHIER],
            is_active=True,
        )
        cls.cashier.set_password("test-pass-123")
        cls.cashier.save()

        cls.kitchen = StaffAccount.objects.create(
            username="kitchen.test",
            full_name="Test Kitchen",
            role=cls.roles[RoleName.KITCHEN],
            is_active=True,
        )
        cls.kitchen.set_password("test-pass-123")
        cls.kitchen.save()

        cls.waiter = StaffAccount.objects.create(
            username="waiter.test",
            full_name="Test Waiter",
            role=cls.roles[RoleName.WAITER],
            is_active=True,
        )
        cls.waiter.set_password("test-pass-123")
        cls.waiter.save()

        cls.table = Table.objects.create(
            table_number="01",
            table_token="tok-report-01",
            qr_code_url="http://127.0.0.1:8000/t/tok-report-01/",
        )
        cls.session = TableSession.objects.create(
            table_session_id="sess-report-01",
            table=cls.table,
            is_active=False,
        )

        cls.cat = Category.objects.create(name="Coffee", display_order=1)
        cls.coffee = MenuItem.objects.create(
            category=cls.cat,
            name="Salted Cream Coffee",
            price=Decimal("45000.00"),
        )
        cls.tea = MenuItem.objects.create(
            category=cls.cat,
            name="Matcha Latte",
            price=Decimal("55000.00"),
        )
        cls.cake = MenuItem.objects.create(
            category=cls.cat,
            name="Butter Croissant",
            price=Decimal("32000.00"),
        )

    def _login_as(self, staff: StaffAccount):
        sess = auth.create_staff_session(staff)
        self.client.cookies[auth.SESSION_COOKIE_NAME] = sess.session_id

    def _local_dt(self, d: date, hour: int = 10, minute: int = 0, second: int = 0) -> datetime:
        tz = timezone.get_current_timezone()
        return timezone.make_aware(datetime.combine(d, time(hour, minute, second)), tz)

    def _create_order(
        self,
        *,
        status: str,
        created_at: datetime,
        lines: list[tuple[MenuItem, int]],
        payment_status: str | None = None,
        payment_method: str = PaymentMethod.CASH,
        paid_at: datetime | None = None,
        item_name_override: dict[int, str] | None = None,
    ) -> Order:
        total = sum((item.price * qty for item, qty in lines), ZERO_AMOUNT)
        order = Order.objects.create(
            table=self.table,
            table_session=self.session,
            request_id=secrets.token_hex(12),
            status=status,
            total_amount=total,
            created_at=created_at,
        )
        for item, qty in lines:
            snap_name = (item_name_override or {}).get(item.item_id, item.name)
            OrderItem.objects.create(
                order=order,
                item=item,
                item_name_snapshot=snap_name,
                unit_price_snapshot=item.price,
                quantity=qty,
                subtotal=item.price * qty,
            )
        if payment_status is not None:
            Payment.objects.create(
                order=order,
                method=payment_method,
                amount=total,
                status=payment_status,
                paid_at=paid_at if paid_at is not None else (created_at if payment_status == PaymentStatus.SUCCESS else None),
            )
        return order

    # --- RBAC & export removal -------------------------------------------------

    def test_requires_manager_role(self):
        url = reverse("management:reports")
        partial_url = reverse("management:reports_partial")

        # Anonymous -> redirect (full page) and HX-Redirect (HTMX)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("staff:login"), resp["Location"])

        hx_resp = self.client.get(partial_url, HTTP_HX_REQUEST="true")
        self.assertEqual(hx_resp.status_code, 204)
        self.assertEqual(hx_resp["HX-Redirect"], reverse("staff:login"))

        # Other staff roles -> 403
        for staff in (self.cashier, self.kitchen, self.waiter):
            self._login_as(staff)
            self.assertEqual(self.client.get(url).status_code, 403, staff.role.role_name)
            self.assertEqual(self.client.get(partial_url).status_code, 403, staff.role.role_name)

        # Manager -> 200
        self._login_as(self.manager)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(partial_url).status_code, 200)

    def test_export_route_and_button_removed(self):
        self._login_as(self.manager)
        self.assertEqual(self.client.get("/staff/manage/reports/export/").status_code, 404)

        resp = self.client.get(reverse("management:reports"))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "Export CSV")
        self.assertNotContains(resp, "reports/export")

    # --- Core revenue, status counts & best sellers ----------------------------

    def test_revenue_and_best_sellers_count_only_successful_payments(self):
        d1 = date(2026, 12, 10)
        d2 = date(2026, 12, 11)

        # Paid orders across Paid / Preparing / Ready / Served
        self._create_order(
            status=OrderStatus.SERVED,
            created_at=self._local_dt(d1, 9, 0),
            lines=[(self.coffee, 2), (self.cake, 1)],  # 90k + 32k = 122k
            payment_status=PaymentStatus.SUCCESS,
            payment_method=PaymentMethod.CASH,
        )
        self._create_order(
            status=OrderStatus.PAID,
            created_at=self._local_dt(d1, 14, 0),
            lines=[(self.tea, 1)],  # 55k
            payment_status=PaymentStatus.SUCCESS,
            payment_method=PaymentMethod.EWALLET,
        )
        self._create_order(
            status=OrderStatus.PREPARING,
            created_at=self._local_dt(d2, 10, 0),
            lines=[(self.coffee, 1)],  # 45k
            payment_status=PaymentStatus.SUCCESS,
            payment_method=PaymentMethod.BANK_CARD,
        )
        self._create_order(
            status=OrderStatus.READY,
            created_at=self._local_dt(d2, 11, 0),
            lines=[(self.tea, 2)],  # 110k
            payment_status=PaymentStatus.SUCCESS,
            payment_method=PaymentMethod.CASH,
        )

        # Unpaid, Rejected and Cancelled orders -> must NOT be in revenue or best sellers
        self._create_order(
            status=OrderStatus.PENDING,
            created_at=self._local_dt(d1, 15, 0),
            lines=[(self.cake, 10)],
            payment_status=None,
        )
        self._create_order(
            status=OrderStatus.AWAITING_PAYMENT,
            created_at=self._local_dt(d1, 16, 0),
            lines=[(self.cake, 8)],
            payment_status=PaymentStatus.PENDING,
            payment_method=PaymentMethod.CASH,
        )
        self._create_order(
            status=OrderStatus.REJECTED,
            created_at=self._local_dt(d2, 12, 0),
            lines=[(self.cake, 6)],
            payment_status=None,
        )
        self._create_order(
            status=OrderStatus.CANCELLED,
            created_at=self._local_dt(d2, 13, 0),
            lines=[(self.cake, 5)],
            payment_status=PaymentStatus.CANCELLED,
            payment_method=PaymentMethod.CASH,
        )

        # Outside date range -> must be excluded from everything
        self._create_order(
            status=OrderStatus.SERVED,
            created_at=self._local_dt(date(2026, 12, 9), 23, 59),
            lines=[(self.coffee, 10)],
            payment_status=PaymentStatus.SUCCESS,
        )
        self._create_order(
            status=OrderStatus.SERVED,
            created_at=self._local_dt(date(2026, 12, 12), 0, 0),
            lines=[(self.coffee, 10)],
            payment_status=PaymentStatus.SUCCESS,
        )

        report = generate_sales_report(d1, d2)

        # Revenue = 122k + 55k + 45k + 110k = 332k
        self.assertEqual(report["total"], Decimal("332000.00"))
        self.assertEqual(report["daily_revenue"][d1], Decimal("177000.00"))
        self.assertEqual(report["daily_revenue"][d2], Decimal("155000.00"))
        self.assertEqual(report["labels"], ["10/12", "11/12"])
        self.assertEqual(report["values"], [177000, 155000])

        # Orders by status include all 8 orders created inside [d1, d2]
        self.assertEqual(report["orders"], 8)
        self.assertEqual(report["served"], 1)
        by_status = dict(report["by_status"])
        self.assertEqual([s for s, _ in report["by_status"]], [str(s) for s in STATUS_ORDER])
        for status in STATUS_ORDER:
            self.assertEqual(by_status[str(status)], 1)
        self.assertEqual(sum(by_status.values()), report["orders"])

        # Best sellers: tea (qty 3, rev 165k) > coffee (qty 3, rev 135k) > cake (qty 1, rev 32k)
        # Notice the 29 unpaid/rejected/cancelled croissants are excluded!
        self.assertEqual(len(report["top"]), 3)
        self.assertEqual(report["top"][0]["name"], "Matcha Latte")
        self.assertEqual(report["top"][0]["qty"], 3)
        self.assertEqual(report["top"][0]["revenue"], Decimal("165000.00"))
        self.assertEqual(report["top"][0]["pct"], 100)

        self.assertEqual(report["top"][1]["name"], "Salted Cream Coffee")
        self.assertEqual(report["top"][1]["qty"], 3)
        self.assertEqual(report["top"][1]["revenue"], Decimal("135000.00"))

        self.assertEqual(report["top"][2]["name"], "Butter Croissant")
        self.assertEqual(report["top"][2]["qty"], 1)
        self.assertEqual(report["top"][2]["revenue"], Decimal("32000.00"))

        self.assertEqual(report["top_item"], "Matcha Latte")
        self.assertEqual(report["top_sub"], "3 units sold")
        self.assertFalse(report["no_data"])
        self.assertFalse(report["no_paid_notice"])

    def test_grouped_by_order_created_at_and_local_timezone_boundaries(self):
        d1 = date(2026, 12, 15)
        d2 = date(2026, 12, 16)

        # Created on d1 23:55 local, paid on d2 00:05 local -> must count in d1, NOT d2
        self._create_order(
            status=OrderStatus.SERVED,
            created_at=self._local_dt(d1, 23, 55, 0),
            paid_at=self._local_dt(d2, 0, 5, 0),
            lines=[(self.coffee, 1)],  # 45k
            payment_status=PaymentStatus.SUCCESS,
        )
        # Created on d2 00:30 local (which is d1 17:30 UTC!) -> must count in d2, NOT d1
        self._create_order(
            status=OrderStatus.SERVED,
            created_at=self._local_dt(d2, 0, 30, 0),
            lines=[(self.tea, 1)],  # 55k
            payment_status=PaymentStatus.SUCCESS,
        )

        r_d1 = generate_sales_report(d1, d1)
        self.assertEqual(r_d1["total"], Decimal("45000.00"))
        self.assertEqual(r_d1["orders"], 1)

        r_d2 = generate_sales_report(d2, d2)
        self.assertEqual(r_d2["total"], Decimal("55000.00"))
        self.assertEqual(r_d2["orders"], 1)

    def test_uses_order_item_snapshot_after_menu_rename_or_deactivation(self):
        d = date(2026, 12, 18)
        self._create_order(
            status=OrderStatus.SERVED,
            created_at=self._local_dt(d, 10, 0),
            lines=[(self.coffee, 1)],
            payment_status=PaymentStatus.SUCCESS,
            item_name_override={self.coffee.item_id: "Legacy Salted Coffee"},
        )
        report = generate_sales_report(d, d)
        self.assertEqual(report["top"][0]["name"], "Legacy Salted Coffee")
        self.assertEqual(report["top_sub"], "1 unit sold")

    # --- Empty & no-paid states (UC15 A2) --------------------------------------

    def test_empty_period_shows_zero_totals_and_notice(self):
        self._login_as(self.manager)
        resp = self.client.get(
            reverse("management:reports"),
            {"preset": "custom", "from": "2026-01-01", "to": "2026-01-03"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["total"], ZERO_AMOUNT)
        self.assertEqual(resp.context["orders"], 0)
        self.assertEqual(resp.context["served"], 0)
        self.assertEqual(resp.context["values"], [0, 0, 0])
        self.assertEqual(resp.context["top"], [])
        self.assertTrue(resp.context["no_data"])
        self.assertContains(resp, "No orders found in this period")
        self.assertContains(resp, "0 ₫")

    def test_period_with_only_unpaid_orders_has_zero_revenue_and_best_sellers(self):
        d = date(2026, 12, 14)
        self._create_order(
            status=OrderStatus.REJECTED,
            created_at=self._local_dt(d, 11, 0),
            lines=[(self.coffee, 2)],
            payment_status=None,
        )
        self._create_order(
            status=OrderStatus.CANCELLED,
            created_at=self._local_dt(d, 12, 0),
            lines=[(self.tea, 1)],
            payment_status=PaymentStatus.CANCELLED,
        )

        self._login_as(self.manager)
        resp = self.client.get(
            reverse("management:reports_partial"),
            {"preset": "custom", "from": "2026-12-14", "to": "2026-12-14"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["orders"], 2)
        self.assertEqual(resp.context["total"], ZERO_AMOUNT)
        self.assertEqual(resp.context["top"], [])
        self.assertFalse(resp.context["no_data"])
        self.assertTrue(resp.context["no_paid_notice"])
        self.assertContains(resp, "No successful payments in this period")

    # --- Date validation (UC15 A1) ---------------------------------------------

    def test_parse_date_range_presets_and_errors(self):
        today = date(2026, 12, 22)

        r_default = parse_date_range({}, today=today)
        self.assertIsNone(r_default.error)
        self.assertEqual(r_default.preset, "7")
        self.assertEqual((r_default.start_date, r_default.end_date), (date(2026, 12, 16), today))

        r_today = parse_date_range({"preset": "today"}, today=today)
        self.assertEqual((r_today.start_date, r_today.end_date), (today, today))

        r_30 = parse_date_range({"preset": "30"}, today=today)
        self.assertEqual((r_30.start_date, r_30.end_date), (today - timedelta(days=29), today))

        r_reversed = parse_date_range({"preset": "custom", "from": "2026-12-20", "to": "2026-12-10"}, today=today)
        self.assertIsNotNone(r_reversed.error)

        r_bad = parse_date_range({"preset": "custom", "from": "not-a-date", "to": "2026-12-10"}, today=today)
        self.assertIsNotNone(r_bad.error)

        r_missing = parse_date_range({"preset": "custom", "from": "2026-12-10", "to": ""}, today=today)
        self.assertIsNotNone(r_missing.error)

        r_no_preset_reversed = parse_date_range({"from": "2026-12-20", "to": "2026-12-10"}, today=today)
        self.assertIsNotNone(r_no_preset_reversed.error)

        r_unknown_preset = parse_date_range({"preset": "year"}, today=today)
        self.assertIsNotNone(r_unknown_preset.error)

    def test_invalid_dates_show_message_not_error_page(self):
        self._login_as(self.manager)
        bad_queries = [
            {"preset": "custom", "from": "2026-12-25", "to": "2026-12-20"},
            {"preset": "custom", "from": "2026-02-30", "to": "2026-03-01"},
            {"preset": "custom", "from": "", "to": "2026-12-20"},
            {"preset": "custom", "from": "abc", "to": "xyz"},
            {"from": "2026-12-25", "to": "2026-12-20"},
            {"preset": "bogus"},
        ]
        for url_name in ("management:reports", "management:reports_partial"):
            url = reverse(url_name)
            for params in bad_queries:
                resp = self.client.get(url, params)
                self.assertEqual(resp.status_code, 200, (url_name, params))
                self.assertTrue(resp.context["error"], (url_name, params))
                self.assertContains(resp, "alert-danger")

    # --- Integration with seed_orders sample data ------------------------------

    def test_report_matches_seed_orders_database_totals(self):
        call_command("seed_demo", password="a-test-password", stdout=StringIO())
        call_command("seed_orders", stdout=StringIO())
        manager = StaffAccount.objects.get(username="manager.hoa")
        self._login_as(manager)

        resp = self.client.get(reverse("management:reports"), {"preset": "30"})
        self.assertEqual(resp.status_code, 200)

        today = timezone.localdate()
        start = today - timedelta(days=29)
        tz = timezone.get_current_timezone()
        start_dt = timezone.make_aware(datetime.combine(start, time.min), tz)
        end_dt = timezone.make_aware(datetime.combine(today + timedelta(days=1), time.min), tz)

        expected_revenue = sum(
            Payment.objects.filter(
                status=PaymentStatus.SUCCESS,
                order__created_at__gte=start_dt,
                order__created_at__lt=end_dt,
            ).values_list("amount", flat=True),
            ZERO_AMOUNT,
        )
        expected_orders = Order.objects.filter(created_at__gte=start_dt, created_at__lt=end_dt).count()

        self.assertGreater(expected_revenue, ZERO_AMOUNT)
        self.assertEqual(resp.context["total"], expected_revenue)
        self.assertEqual(resp.context["orders"], expected_orders)
        self.assertEqual(sum(n for _, n in resp.context["by_status"]), expected_orders)
        self.assertEqual(sum(resp.context["values"]), int(expected_revenue))
        self.assertContains(resp, "Orders by Status")

    def test_date_range_outside_limits_shows_message(self):
        self.client.cookies[auth.SESSION_COOKIE_NAME] = auth.create_staff_session(self.manager).session_id
        for query in ("from=2026-01-01&to=9999-12-31", "from=0001-01-01&to=2026-01-01",
                      "from=2024-01-01&to=2026-01-01"):
            resp = self.client.get(reverse("management:reports_partial") + "?" + query)
            self.assertEqual(resp.status_code, 200, query)
            self.assertTrue(resp.context["error"], query)
        ok = parse_date_range({"from": "2024-01-01", "to": "2024-12-31"})  # 366 days
        self.assertIsNone(ok.error)

    def test_chart_canvas_has_no_id(self):
        self.client.cookies[auth.SESSION_COOKIE_NAME] = auth.create_staff_session(self.manager).session_id
        resp = self.client.get(reverse("management:reports_partial") + "?preset=7")
        self.assertContains(resp, "<canvas data-rev-chart")
        self.assertNotContains(resp, 'id="revChart"')

    def test_top_items_are_limited_to_five_and_renamed_item_is_one_row(self):
        category = Category.objects.create(name="Limit")
        items = [MenuItem.objects.create(category=category, name=f"Item {i}", price=Decimal("1000"))
                 for i in range(7)]
        session = TableSession.objects.create(table_session_id="limit-session", table=self.table)

        def paid_order(key, lines):
            order = Order.objects.create(table=self.table, table_session=session, request_id=key,
                                         status=OrderStatus.SERVED, total_amount=Decimal("1000"))
            for item, name, qty in lines:
                OrderItem.objects.create(order=order, item=item, item_name_snapshot=name, quantity=qty,
                                         unit_price_snapshot=Decimal("1000"), subtotal=Decimal("1000") * qty)
            Payment.objects.create(order=order, method=PaymentMethod.CASH, amount=order.total_amount,
                                   status=PaymentStatus.SUCCESS)

        paid_order("limit-1", [(item, item.name, i + 1) for i, item in enumerate(items)])
        paid_order("limit-2", [(items[6], "Item 6 renamed", 1)])
        today = timezone.localdate()
        report = generate_sales_report(today, today)
        self.assertEqual(len(report["top"]), 5)
        self.assertEqual(report["top"][0]["name"], "Item 6 renamed")
        self.assertEqual(report["top"][0]["qty"], 8)


class SpeedCheckTests(TestCase):
    """tools/speed_check.py: refuses real databases, cleans up, and counts redirects as errors."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        spec = importlib.util.spec_from_file_location("speed_check", settings.BASE_DIR / "tools" / "speed_check.py")
        cls.speed = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.speed)

    def test_only_test_databases_are_accepted(self):
        self.assertFalse(self.speed.is_test_database("qrcafe"))
        self.assertFalse(self.speed.is_test_database(r"C:\test\db.sqlite3"))
        self.assertTrue(self.speed.is_test_database("qrcafe_loadtest"))
        self.assertTrue(self.speed.is_test_database("load_test.sqlite3"))
        self.assertFalse(self.speed.is_test_database("qrcafe_latest"))
        with mock.patch.dict(connection.settings_dict, {"NAME": "qrcafe"}):
            with self.assertRaises(SystemExit):
                self.speed.prepare_database(1, 1, "some-password")

    def test_prepare_twice_then_cleanup_leaves_nothing(self):
        call_command("seed_demo", password="some-password", stdout=StringIO())
        before = (Table.objects.count(), TableSession.objects.count(), StaffAccount.objects.count())
        with mock.patch.dict(connection.settings_dict, {"NAME": "qrcafe_test"}):
            self.speed.prepare_database(len_tables := before[0] + 2, 5, "some-password")
            prep = self.speed.prepare_database(len_tables, 5, "some-password")
        self.assertEqual(len(prep["customer_sessions"]), 5)
        self.speed.cleanup_database()
        self.assertEqual((Table.objects.count(), TableSession.objects.count(), StaffAccount.objects.count()), before)

    def test_redirect_and_client_error_are_failures(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302 if "menu" in self.path else 404)
                self.send_header("Location", "/ok/")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        prep = {"db_vendor": "sqlite", "customer_sessions": [("s", "d")], "item_ids": [1], "staff_tokens": {}}
        res = self.speed.run_benchmark(f"http://127.0.0.1:{server.server_port}", prep, 600, 1, 2)
        self.assertEqual(res["errors"], res["requests"])
        self.assertFalse(res["pass_p95"])
