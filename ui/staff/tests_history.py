import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from html.parser import HTMLParser
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from ordering.models import (
    Order,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Table,
    TableSession,
    TableStatus,
)
from staff.auth import SESSION_COOKIE_NAME, create_staff_session
from staff.models import Role, RoleName, StaffAccount


class HistoryMarkup(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.tags = []
        self.feed(response.content.decode(response.charset))

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def matching(self, tag=None, **expected):
        return [
            attrs
            for element, attrs in self.tags
            if (tag is None or tag == element)
            and all(attrs.get(key) == value for key, value in expected.items())
        ]


class OrderHistoryTests(TestCase):
    local_zone = ZoneInfo("Asia/Ho_Chi_Minh")
    today = date(2026, 9, 17)
    yesterday = today - timedelta(days=1)

    @classmethod
    def setUpTestData(cls):
        cls.accounts = {}
        for role_name in RoleName:
            role = Role.objects.create(role_name=role_name)
            cls.accounts[role_name] = StaffAccount.objects.create(
                username=role_name.lower(), full_name=f"{role_name} History", role=role,
            )

    def setUp(self):
        self.enterContext(timezone.override(self.local_zone))
        self.now = self.local_at(self.today, 12)
        self.enterContext(patch("django.utils.timezone.now", return_value=self.now))
        self.login_as(RoleName.CASHIER)
        self.history_url = reverse("staff:history")
        self.visit = self.make_visit("05", is_active=False)

    def local_at(self, day, hour=0, minute=0):
        return datetime.combine(day, time(hour, minute), self.local_zone)

    def login_as(self, role):
        session = create_staff_session(self.accounts[role])
        self.client.cookies[SESSION_COOKIE_NAME] = session.pk
        return session

    def make_visit(self, number, **fields):
        table_key = uuid4().hex
        table = Table.objects.create(
            table_number=number, table_token=table_key, qr_code_url=f"/t/{table_key}/",
            status=TableStatus.OCCUPIED,
        )
        fields.setdefault("last_activity", self.now)
        return TableSession.objects.create(
            table=table, table_session_id=uuid4().hex, locked_by=uuid4().hex, **fields,
        )

    def make_order(self, *, visit=None, created_at=None, status=OrderStatus.PENDING, **fields):
        visit = visit or self.visit
        return Order.objects.create(
            table=visit.table, table_session=visit, request_id=uuid4().hex,
            created_at=created_at or self.now, status=status,
            total_amount=Decimal("30000.00"), **fields,
        )

    def assert_rows(self, response, *orders):
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.context["orders"]], [order.pk for order in orders])

    def query_values(self, query):
        return {key: values[-1] for key, values in parse_qs(query, keep_blank_values=True).items()}

    def assert_query_link(self, target, path, filters):
        url = urlsplit(target)
        self.assertEqual((url.scheme, url.netloc, url.path, url.fragment), ("", "", path, ""))
        self.assertEqual(self.query_values(url.query), filters)

    def live_targets(self, response, partial_url):
        return [
            attrs["hx-get"] for attrs in HistoryMarkup(response).matching()
            if urlsplit(attrs.get("hx-get", "")).path == partial_url
        ]

    def test_today_defaults_and_local_date_range_use_datetime_edges(self):
        start = self.local_at(self.yesterday)
        end = self.local_at(self.today + timedelta(days=1))
        self.make_order(created_at=start - timedelta(microseconds=1))
        old_start = self.make_order(created_at=start)
        old_half_hour = self.make_order(created_at=self.local_at(self.yesterday, 0, 30))
        today_start = self.make_order(created_at=self.local_at(self.today))
        today_end = self.make_order(created_at=end - timedelta(microseconds=1))
        self.make_order(created_at=end)

        for filters in ({}, {"date_from": "", "date_to": ""}, {"date_from": self.today.isoformat()}):
            with self.subTest(filters=filters):
                self.assert_rows(self.client.get(self.history_url, filters), today_end, today_start)

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.history_url, {"date_from": self.yesterday.isoformat()})
        self.assert_rows(response, today_end, today_start, old_half_hour, old_start)
        self.assertContains(response, "16/09 00:30")
        self.assertContains(response, 'id="history-results"')
        bounded_sql = [query["sql"] for query in queries if "CREATED_AT" in query["sql"].upper()]
        self.assertTrue(bounded_sql)
        for sql in bounded_sql:
            self.assertNotRegex(sql.upper(), r"DATE\s*\(|DJANGO_DATETIME_CAST_DATE|CAST\s*\([^)]*\bAS DATE\b")
        self.assertTrue(any(
            '"created_at" >=' in sql.replace("`", '"') and '"created_at" < ' in sql.replace("`", '"')
            for sql in bounded_sql
        ))

        old_only = self.client.get(self.history_url, {
            "date_from": self.yesterday.isoformat(), "date_to": self.yesterday.isoformat(),
        })
        self.assert_rows(old_only, old_half_hour, old_start)

    def test_impossible_years_show_a_message(self):
        self.make_order()
        for value in (date.min.isoformat(), date.max.isoformat()):
            response = self.client.get(self.history_url, {"date_to": value, "date_from": value})
            self.assert_rows(response)
            self.assertContains(response, "Enter a valid From date")

    def test_order_table_status_and_payment_filters(self):
        other_visit = self.make_visit("15", is_active=False)
        cash = self.make_order(order_id=1234, status=OrderStatus.PAID)
        card = self.make_order(order_id=5678, status=OrderStatus.PAID)
        elsewhere = self.make_order(visit=other_visit, order_id=9123, status=OrderStatus.PAID)
        pending = self.make_order(order_id=4567)
        for order, method in ((cash, PaymentMethod.CASH), (card, PaymentMethod.BANK_CARD),
                              (elsewhere, PaymentMethod.CASH)):
            Payment.objects.create(order=order, method=method, amount=order.total_amount)

        for filters, expected in (
            ({"q": "23"}, (elsewhere, cash)),
            ({"q": "#1234"}, (cash,)),
            ({"table": "5"}, (card, pending, cash)),
            ({"table": "05"}, (card, pending, cash)),
            ({"table": "table 5"}, (card, pending, cash)),
            ({"table": "5", "status": OrderStatus.PAID, "method": "Cash"}, (cash,)),
            ({"table": "5", "status": OrderStatus.PAID, "method": "CASH"}, (cash,)),
        ):
            with self.subTest(filters=filters):
                self.assert_rows(self.client.get(self.history_url, filters), *expected)

    def test_invalid_filters_show_empty_results_and_keep_input(self):
        self.make_order()
        partial_url = reverse("staff:history_partial")
        for filters, message in (
            ({"date_from": "17/09/2026"}, "Enter a valid From date"),
            ({"date_from": "2026-9-17"}, "Enter a valid From date"),
            ({"date_to": "2026-02-30"}, "Enter a valid To date"),
            (
                {"date_from": self.today.isoformat(), "date_to": self.yesterday.isoformat()},
                "The From date must be on or before the To date.",
            ),
            ({"status": "Unknown status"}, "Choose a valid order status."),
            ({"method": "Unknown method"}, "Choose a valid payment method."),
        ):
            with self.subTest(filters=filters):
                response = self.client.get(self.history_url, filters)
                self.assert_rows(response)
                self.assertTrue(response.context["errors"])
                self.assertContains(response, message)
                for field, value in filters.items():
                    self.assertEqual(response.context["f"][field], value)
                    self.assertContains(response, value)
                self.assertNotContains(response, f'hx-get="{partial_url}')

    def test_paginated_results_preserve_filters_in_links_and_live_requests(self):
        self.visit.is_active = True
        self.visit.save(update_fields=["is_active"])
        orders = [
            self.make_order(created_at=self.now - timedelta(seconds=index))
            for index in range(103)
        ]
        filters = {
            "date_from": self.yesterday.isoformat(), "date_to": self.today.isoformat(),
            "table": "table 5", "status": OrderStatus.PENDING.value, "page": "2",
        }
        response = self.client.get(self.history_url, filters)
        self.assert_rows(response, *orders[50:100])
        self.assertEqual(response.context["page_obj"].paginator.count, 103)
        self.assertContains(response, "51–100 of 103")
        self.assertContains(response, "Previous")
        self.assertContains(response, "Next")
        release_url = reverse("staff:release_table", args=[self.visit.table_id])
        self.assertNotContains(response, f'hx-post="{release_url}"')

        markup = HistoryMarkup(response)
        pagination = [
            attrs["href"] for attrs in markup.matching("a")
            if "page" in self.query_values(urlsplit(attrs.get("href", "")).query)
            and urlsplit(attrs["href"]).path in ("", self.history_url)
        ]
        paginated_filters = [self.query_values(urlsplit(link).query) for link in pagination]
        self.assertIn({**filters, "page": "1"}, paginated_filters)
        self.assertIn({**filters, "page": "3"}, paginated_filters)

        partial_url = reverse("staff:history_partial")
        self.assertEqual(partial_url, self.history_url + "list/")
        live_targets = self.live_targets(response, partial_url)
        self.assertTrue(live_targets)
        for target in live_targets:
            self.assert_query_link(target, partial_url, filters)
        results, = markup.matching(id="history-results")
        self.assertEqual(results["hx-trigger"], "every 5s, historyRetry")
        notice, = markup.matching(id="history-refresh-error")
        self.assertIn("hidden", notice)
        self.assertTrue(markup.matching("button", id="history-retry"))
        self.assertContains(response, "Try again")
        self.assertContains(response, 'id="confirmModal"')

        fragment = self.client.get(live_targets[0], HTTP_HX_REQUEST="true")
        self.assertTemplateUsed(fragment, "staff/partials/history_body.html")
        self.assert_rows(fragment, *orders[50:100])
        self.assertNotContains(fragment, "<!DOCTYPE html>")
        next_refresh = self.live_targets(fragment, partial_url)
        self.assertTrue(next_refresh)
        for target in next_refresh:
            self.assert_query_link(target, partial_url, filters)

        invalid = self.client.get(self.history_url, {**filters, "page": "not-a-number"})
        oversized = self.client.get(self.history_url, {**filters, "page": "9999999999999999999999"})
        self.assert_rows(invalid, *orders[:50])
        self.assertContains(invalid, f'hx-post="{release_url}"', count=1)
        self.assertEqual(oversized.status_code, 200)
        self.assertTrue(oversized.context["orders"])
        self.assertLessEqual(len(oversized.context["orders"]), 50)

    def test_live_refresh_is_absent_when_range_excludes_today(self):
        response = self.client.get(self.history_url, {
            "date_from": self.yesterday.isoformat(), "date_to": self.yesterday.isoformat(),
        })
        self.assert_rows(response)
        self.assertNotContains(response, f'hx-get="{reverse("staff:history_partial")}')

    def test_history_access_and_expired_htmx_session(self):
        partial_url = reverse("staff:history_partial")
        order = self.make_order()
        detail_url = reverse("staff:history_detail", args=[order.pk])
        for role in (RoleName.KITCHEN, RoleName.WAITER):
            self.login_as(role)
            for target in (self.history_url, partial_url, detail_url):
                with self.subTest(role=role, target=target):
                    self.assertEqual(self.client.get(target, HTTP_HX_REQUEST="true").status_code, 403)
            release_url = reverse("staff:release_table", args=[order.table_id])
            self.assertEqual(self.client.post(release_url, HTTP_HX_REQUEST="true").status_code, 403)

        session = self.login_as(RoleName.CASHIER)
        session.expires_at = self.now - timedelta(seconds=1)
        session.save(update_fields=["expires_at"])
        response = self.client.get(partial_url, HTTP_HX_REQUEST="true")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.headers["HX-Redirect"], reverse("staff:login"))

    def test_release_button_tracks_newest_matching_today_row_and_active_visit(self):
        cutoff = self.now - timedelta(minutes=settings.TABLE_LOCK_TIMEOUT_MINUTES)
        active = self.make_visit("06", last_activity=cutoff + timedelta(seconds=1))
        previous_visit = TableSession.objects.create(
            table=active.table, table_session_id=uuid4().hex, is_active=False,
        )
        self.make_order(visit=previous_visit, created_at=self.now - timedelta(minutes=9))
        expired = self.make_visit("07", last_activity=cutoff)
        closed = self.make_visit("08", is_active=False)
        pending = self.make_order(visit=active, created_at=self.now - timedelta(minutes=8))
        awaiting = self.make_order(visit=active, status=OrderStatus.AWAITING_PAYMENT,
                                   created_at=self.now - timedelta(minutes=7))
        older_paid = self.make_order(visit=active, status=OrderStatus.PAID,
                                      created_at=self.now - timedelta(minutes=6))
        newest_paid = self.make_order(visit=active, status=OrderStatus.PAID,
                                       created_at=self.now - timedelta(minutes=5))
        for status in (OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.SERVED,
                       OrderStatus.REJECTED, OrderStatus.CANCELLED):
            self.make_order(visit=active, status=status)
        self.make_order(visit=expired, status=OrderStatus.PAID)
        self.make_order(visit=closed, status=OrderStatus.PAID)
        self.make_order(visit=active, status=OrderStatus.PAID,
                        created_at=self.local_at(self.yesterday, 23))

        response = self.client.get(self.history_url, {
            "status": OrderStatus.PAID, "date_from": self.yesterday.isoformat(),
        })
        locked = [row for row in response.context["orders"] if row["table_locked"]]
        self.assertEqual([row["id"] for row in locked], [newest_paid.pk])
        self.assertCountEqual(locked[0]["unpaid_ids"], [pending.pk, awaiting.pk])
        release_url = reverse("staff:release_table", args=[active.table_id])
        button, = HistoryMarkup(response).matching("button", **{"hx-post": release_url})
        for order in (pending, awaiting):
            self.assertIn(f"#{order.pk}", button.get("data-confirm", ""))
        self.assertNotIn(older_paid.pk, locked[0]["unpaid_ids"])

        old_only = self.client.get(self.history_url, {
            "date_from": self.yesterday.isoformat(), "date_to": self.yesterday.isoformat(),
        })
        self.assertNotContains(old_only, f'hx-post="{release_url}"')

    def test_release_rechecks_new_orders_and_requires_explicit_confirmation(self):
        visit = self.make_visit("06")
        paid = self.make_order(visit=visit, status=OrderStatus.PAID)
        filters = {"status": OrderStatus.PAID.value, "table": "6", "page": "1"}
        release_url = reverse("staff:release_table", args=[visit.table_id])
        initial = self.client.get(self.history_url, filters)
        self.assert_rows(initial, paid)
        initial_button, = HistoryMarkup(initial).matching("button", **{"hx-post": release_url})
        self.assertFalse(initial_button.get("data-confirm"))
        self.assertEqual(initial_button.get("hx-swap"), "innerHTML")
        pending = self.make_order(visit=visit, created_at=self.now + timedelta(seconds=1))

        response = self.client.post(release_url, {"qs": urlencode(filters)}, HTTP_HX_REQUEST="true")
        self.assertContains(response, f"#{pending.pk}")
        self.assertContains(response, "Release table")
        self.assertNotIn("HX-Redirect", response.headers)
        buttons = HistoryMarkup(response).matching(
            "button", **{"hx-post": release_url, "hx-target": "#history-release-warning"},
        )
        repeat, = [json.loads(button["hx-vals"]) for button in buttons if "hx-vals" in button]
        self.assertEqual(repeat["confirmed"], str(pending.pk))
        self.assertEqual(self.query_values(repeat["qs"]), filters)
        visit.refresh_from_db()
        self.assertTrue(visit.is_active)
        self.assertEqual(visit.table.status, TableStatus.OCCUPIED)

        confirmed = self.client.post(release_url, repeat, HTTP_HX_REQUEST="true")
        self.assertEqual(confirmed.status_code, 204)
        self.assert_query_link(confirmed.headers["HX-Redirect"], self.history_url, filters)
        visit.refresh_from_db()
        self.assertFalse(visit.is_active)
        self.assertIsNone(visit.locked_by)
        self.assertEqual(visit.ended_at, self.now)
        self.assertEqual(visit.table.status, TableStatus.AVAILABLE)

    def release_button(self, table_id):
        """What the Release table button on the list sends."""
        url = reverse("staff:release_table", args=[table_id])
        button, = HistoryMarkup(self.client.get(self.history_url)).matching("button", **{"hx-post": url})
        return url, json.loads(button["hx-vals"])

    def test_confirming_one_order_does_not_confirm_a_newer_one(self):
        visit = self.make_visit("06")
        first = self.make_order(visit=visit)
        url, values = self.release_button(visit.table_id)
        self.assertEqual(values["confirmed"], str(first.pk))
        self.assertNotIn(visit.pk, json.dumps(values))      # that is the customer's cookie
        second = self.make_order(visit=visit)
        response = self.client.post(url, values, HTTP_HX_REQUEST="true")
        self.assertContains(response, f"#{second.pk}")
        visit.refresh_from_db()
        self.assertTrue(visit.is_active)

    def test_old_button_does_not_release_the_next_customer(self):
        visit = self.make_visit("06")
        self.make_order(visit=visit, status=OrderStatus.PAID)
        url, values = self.release_button(visit.table_id)
        TableSession.objects.filter(pk=visit.pk).update(is_active=False)
        next_visit = TableSession.objects.create(
            table=visit.table, table_session_id=uuid4().hex, last_activity=self.now,
            started_at=self.now + timedelta(seconds=1),
        )
        response = self.client.post(url, values, HTTP_HX_REQUEST="true")
        self.assertContains(response, "Another customer is using table 06 now.")
        next_visit.refresh_from_db()
        self.assertTrue(next_visit.is_active)
        button, = HistoryMarkup(response).matching("button", **{"hx-post": url})
        self.assertEqual(self.client.post(url, json.loads(button["hx-vals"]), HTTP_HX_REQUEST="true").status_code, 204)

    def test_detail_ends_with_rejected_or_cancelled(self):
        for status, reason, note in ((OrderStatus.REJECTED, "No milk", "Rejected by Kitchen: No milk"),
                                     (OrderStatus.CANCELLED, "", "Cancelled: Payment deadline expired")):
            order = self.make_order(status=status, rejection_reason=reason)
            response = self.client.get(reverse("staff:history_detail", args=[order.pk]))
            self.assertEqual(response.context["timeline"][-1], {"status": status, "note": note, "time": ""})

    def test_list_without_chosen_dates_moves_on_after_midnight(self):
        target, = self.live_targets(self.client.get(self.history_url), reverse("staff:history_partial"))
        tomorrow = self.now + timedelta(days=1)
        order = self.make_order(created_at=tomorrow)
        with patch("django.utils.timezone.now", return_value=tomorrow):
            self.login_as(RoleName.CASHIER)
            response = self.client.get(target, HTTP_HX_REQUEST="true")
        self.assert_rows(response, order)
        self.assertTrue(response.context["refresh"])

    def test_release_without_unpaid_orders_and_untrusted_query(self):
        visit = self.make_visit("06")
        for status in (OrderStatus.PAID, OrderStatus.PREPARING, OrderStatus.READY,
                       OrderStatus.SERVED, OrderStatus.REJECTED, OrderStatus.CANCELLED):
            self.make_order(visit=visit, status=status)
        release_url = reverse("staff:release_table", args=[visit.table_id])
        query_text = "'><em>search</em>\r\n"
        query = urlencode({"q": query_text, "next": "https://example.invalid/"})
        response = self.client.post(release_url, {"qs": query}, HTTP_HX_REQUEST="true")
        self.assertEqual(response.status_code, 204)
        self.assert_query_link(response.headers["HX-Redirect"], self.history_url, {"q": query_text})
        visit.refresh_from_db()
        self.assertFalse(visit.is_active)

        unpaid_visit = self.make_visit("07")
        self.make_order(visit=unpaid_visit)
        warning_url = reverse("staff:release_table", args=[unpaid_visit.table_id])
        warning = self.client.post(warning_url, {"qs": query}, HTTP_HX_REQUEST="true")
        self.assertNotContains(warning, "<em>search</em>")
        self.assertNotIn("HX-Redirect", warning.headers)
        button, = HistoryMarkup(warning).matching("button", **{"hx-post": warning_url})
        self.assertEqual(self.query_values(json.loads(button["hx-vals"])["qs"]), {"q": query_text})

    def test_old_detail_preserves_filters_and_limits_contact_to_manager(self):
        contact_name = "<b>History Guest</b>"
        contact_phone = "<tag>12345</tag>"
        visit = self.make_visit("06", contact_name=contact_name, contact_phone=contact_phone)
        order = self.make_order(
            visit=visit, status=OrderStatus.READY, created_at=self.local_at(self.yesterday, 9, 10),
            confirmed_at=self.local_at(self.yesterday, 9, 15),
            ready_at=self.local_at(self.yesterday, 10, 20),
        )
        confirmer = StaffAccount.objects.create(
            username="payment.confirmer", full_name="Shift Payment Confirmer",
            role=self.accounts[RoleName.CASHIER].role,
        )
        Payment.objects.create(
            order=order, method=PaymentMethod.CASH, amount=order.total_amount,
            status=PaymentStatus.SUCCESS, confirmed_by_staff=confirmer,
            paid_at=self.local_at(self.yesterday, 9, 18),
        )
        for _ in range(50):
            self.make_order(visit=visit)
        filters = {"table": "6", "date_from": self.yesterday.isoformat(), "page": "2"}
        listing = self.client.get(self.history_url, filters)
        detail_path = reverse("staff:history_detail", args=[order.pk])
        detail_links = [attrs["href"] for attrs in HistoryMarkup(listing).matching("a")
                        if urlsplit(attrs.get("href", "")).path == detail_path]
        detail_link, = detail_links
        self.assert_query_link(detail_link, detail_path, filters)

        response = self.client.get(detail_link)
        self.assertContains(response, "16/09")
        self.assertNotContains(response, "09:10 today")
        self.assertEqual([event["time"] for event in response.context["timeline"] if event["time"]],
                         ["09:10", "09:15", "09:18", "10:20"])
        self.assertContains(response, confirmer.full_name)
        for key, value in (("contact_name", contact_name), ("contact_phone", contact_phone)):
            self.assertNotIn(key, response.context)
            self.assertNotContains(response, escape(value))
        back_link, = HistoryMarkup(response).matching("a", **{"aria-label": "Back to History"})
        self.assert_query_link(back_link["href"], self.history_url, filters)

        self.login_as(RoleName.MANAGER)
        manager_response = self.client.get(detail_link)
        for key, value in (("contact_name", contact_name), ("contact_phone", contact_phone)):
            self.assertEqual(manager_response.context[key], value)
            self.assertContains(manager_response, escape(value))
            self.assertNotContains(manager_response, value)

    def test_history_query_count_does_not_grow_with_rows_and_locked_tables(self):
        first_visit = self.make_visit("06")
        self.make_order(visit=first_visit)
        with CaptureQueriesContext(connection) as small:
            response = self.client.get(self.history_url)
        self.assertEqual(response.status_code, 200)

        for table_number in range(10, 20):
            visit = self.make_visit(str(table_number))
            self.make_order(visit=visit)
            self.make_order(visit=visit, status=OrderStatus.PAID)

        with CaptureQueriesContext(connection) as large:
            response = self.client.get(self.history_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["orders"]), 21)
        self.assertLessEqual(len(large), len(small))

    def test_locked_table_without_a_listed_order_can_still_be_released(self):
        visit = self.make_visit("42")
        response = self.client.get(self.history_url)
        self.assertContains(response, "Release table 42")
        self.make_order(visit=visit, status=OrderStatus.SERVED)
        response = self.client.get(self.history_url)
        self.assertNotContains(response, "Tables in use without an order in this list")
        response = self.client.get(self.history_url, {"status": OrderStatus.PENDING, "table": "42"})
        self.assertContains(response, "Release table 42")

    def test_locked_table_block_follows_the_filters(self):
        self.make_visit("42")
        self.make_visit("43")

        def shown(**params):
            response = self.client.get(self.history_url, params)
            return [t["table"] for t in response.context["locked_tables"]]

        self.assertEqual(shown(), ["42", "43"])
        for table in ("42", "042", "Table 42"):
            self.assertEqual(shown(table=table), ["42"])
        self.assertEqual(shown(table="42", status=OrderStatus.CANCELLED, method="Cash", q="1"), ["42"])
        self.assertEqual(shown(table="05"), [])
        for params in ({"status": OrderStatus.CANCELLED}, {"method": "Cash"}, {"q": "1"}):
            with self.subTest(params=params):
                self.assertEqual(shown(**params), [])

    def test_unusable_to_date_is_reported_only_on_to(self):
        for value in ("1999-01-01", "0", "2026-13-01"):
            with self.subTest(value=value):
                response = self.client.get(self.history_url, {"date_to": value})
                self.assertEqual(list(response.context["errors"]), ["date_to"])

    def test_release_shows_a_message_and_says_when_already_released(self):
        visit = self.make_visit("43")
        url = reverse("staff:release_table", args=[visit.table_id])
        for message in ("Table 43 released.", "Table 43 was already released."):
            response = self.client.post(url, HTTP_HX_REQUEST="true")
            self.assertEqual(response.status_code, 204)
            page = self.client.get(response.headers["HX-Redirect"])
            self.assertEqual([str(m) for m in page.context["messages"]], [message])

    def test_only_a_past_to_date_is_not_a_range_error(self):
        response = self.client.get(self.history_url, {"date_to": self.yesterday.isoformat()})
        self.assertEqual(response.context["errors"], {})

    def test_table_filter_is_a_dropdown(self):
        self.make_visit("44")
        response = self.client.get(self.history_url)
        self.assertContains(response, "All Tables")
        self.assertContains(response, '<option value="44" >44</option>', html=True)

    def test_cashier_table_search_is_not_answered_only_with_an_order(self):
        order = self.make_order(status=OrderStatus.PAID)
        Table.objects.create(table_number=f"0{order.pk}", table_token="tok-clash", qr_code_url="x")
        response = self.client.get(reverse("staff:cashier"), {"q": f"0{order.pk}"})
        self.assertContains(response, f"No cash order is waiting for table 0{order.pk}. Order #{order.pk} is Paid")

    def test_cashier_search_says_the_state_of_an_order_not_waiting_for_cash(self):
        order = self.make_order(status=OrderStatus.PAID)
        response = self.client.get(reverse("staff:cashier"), {"q": f"#{order.pk}"})
        self.assertContains(response, f"Order #{order.pk} is Paid")
