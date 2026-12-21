import logging
from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse

from config.logging_filters import SensitiveDataFilter, redact_sensitive_text


class HealthzAndLoggingTests(TestCase):
    def test_healthz_returns_ok_when_db_healthy(self):
        resp = self.client.get(reverse("healthz"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"status": "ok"})

    def test_healthz_returns_503_on_database_error(self):
        with patch("config.health.connection.cursor", side_effect=DatabaseError("db down")):
            with self.assertLogs("config.health", level="ERROR"):
                resp = self.client.get(reverse("healthz"))
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json(), {"status": "error"})

    def test_sensitive_data_filter_redacts_secrets(self):
        samples = [
            ("login failed password=supersecret username=hoa", "supersecret"),
            ('{"session_token": "tok_xyz123", "device_token": "dev_999"}', "tok_xyz123"),
            ("cookie staff_session_token=abcDEF; session_id=sess_42", "abcDEF"),
        ]
        flt = SensitiveDataFilter()
        for msg, secret in samples:
            self.assertNotIn(secret, redact_sensitive_text(msg))
            rec = logging.LogRecord("test", logging.INFO, __file__, 1, msg, (), None)
            self.assertTrue(flt.filter(rec))
            self.assertNotIn(secret, rec.getMessage())
            self.assertIn("[REDACTED]", rec.getMessage())

    def test_sensitive_data_filter_handles_format_args(self):
        flt = SensitiveDataFilter()
        rec = logging.LogRecord(
            "test", logging.WARNING, __file__, 1, "auth user=%s password=%s", ("tuan", "p@ssw0rd"), None
        )
        self.assertTrue(flt.filter(rec))
        rendered = rec.getMessage()
        self.assertIn("user=tuan", rendered)
        self.assertNotIn("p@ssw0rd", rendered)
        self.assertIn("password=[REDACTED]", rendered)
