"""The sample orders, the job runner and the settings that everyone depends on."""
import os
import subprocess
import sys
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.conf import settings
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.utils import timezone

from ordering.management.commands import run_jobs, seed_orders
from ordering.models import Order, OrderStatus, PaymentStatus, ServiceEvent, TableSession
from staff import auth
from staff.models import StaffAccount, StaffSession


class SampleOrdersTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", password="a-test-password", stdout=StringIO())
        call_command("seed_orders", stdout=StringIO())

    def test_there_is_an_open_order_in_every_status(self):
        recent = Order.objects.filter(created_at__gte=timezone.now() - timedelta(hours=2))
        self.assertEqual(set(recent.values_list("status", flat=True)), set(OrderStatus.values))
        self.assertTrue(recent.filter(status="Awaiting Payment", payment_deadline__lt=timezone.now()).exists())

    def test_the_data_follows_the_rules(self):
        paid = {"Paid", "Preparing", "Ready", "Served"}
        for order in Order.objects.select_related("payment", "table_session").prefetch_related("items"):
            self.assertEqual(order.total_amount, sum(line.subtotal for line in order.items.all()))
            payment = getattr(order, "payment", None)
            self.assertEqual(payment is not None and payment.status == PaymentStatus.SUCCESS, order.status in paid)
            self.assertLessEqual(order.table_session.started_at, order.created_at)
        self.assertFalse(ServiceEvent.objects.filter(order__status="Ready", waiter__isnull=False).exists())
        self.assertFalse(TableSession.objects.filter(is_active=True, table__table_number__in=["01", "02"]).exists())

    def test_running_again_needs_reset(self):
        count = Order.objects.count()
        with self.assertRaises(CommandError):
            call_command("seed_orders", stdout=StringIO())
        with mock.patch.object(seed_orders, "uses_local_file", return_value=False), self.assertRaises(CommandError):
            call_command("seed_orders", reset=True, stdout=StringIO())
        self.assertEqual(Order.objects.count(), count)
        call_command("seed_orders", reset=True, confirm=str(self.database_name()), stdout=StringIO())
        self.assertEqual(Order.objects.count(), count)

    def database_name(self):
        from django.db import connection
        return connection.settings_dict["NAME"]

    def test_staff_pages_open_with_the_sample_orders(self):
        pages = {"kitchen.tuan": ["kitchen/queue/", "kitchen/prep/", "kitchen/availability/"],
                 "cashier.minh": ["cashier/", "history/"], "waiter.khoa": ["waiter/tasks/"],
                 "manager.hoa": ["manage/menu/", "manage/accounts/", "manage/reports/"]}
        for username, paths in pages.items():
            session = auth.create_staff_session(StaffAccount.objects.get(username=username))
            self.client.cookies[auth.SESSION_COOKIE_NAME] = session.session_id
            for path in paths:
                self.assertEqual(self.client.get(f"/staff/{path}").status_code, 200, path)


class EndAllSessionsTests(TestCase):
    def test_signs_out_everywhere_and_passes_the_tasks_on(self):
        call_command("seed_demo", password="a-test-password", stdout=StringIO())
        lan = StaffAccount.objects.get(username="waiter.lan")
        for _ in range(2):
            auth.create_staff_session(lan)
        with mock.patch.object(auth, "reassign_open_tasks") as reassign:
            auth.end_all_sessions(lan.pk)
        reassign.assert_called_once_with(lan.pk)
        self.assertFalse(StaffSession.objects.filter(staff=lan, is_valid=True).exists())


class RunJobsTests(TestCase):
    def test_a_failed_job_is_reported_and_the_others_still_run(self):
        broken, good = mock.Mock(side_effect=ValueError, __name__="broken"), mock.Mock(__name__="good")
        with mock.patch.object(run_jobs, "JOBS", [broken, good]), \
                mock.patch.object(run_jobs, "close_old_connections"), \
                self.assertLogs(run_jobs.logger, "ERROR"), self.assertRaises(CommandError):
            call_command("run_jobs", "--once", stdout=StringIO())
        good.assert_called_once()


class SecretKeyTests(TestCase):
    def test_refuses_to_start_without_a_secret_key(self):
        env = {**os.environ, "DJANGO_DEBUG": "False", "DJANGO_SECRET_KEY": "", "DJANGO_SETTINGS_MODULE": "config.settings"}
        result = subprocess.run([sys.executable, "-c", "from django.conf import settings; settings.DEBUG"],
                                cwd=settings.BASE_DIR, env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY", result.stderr)
