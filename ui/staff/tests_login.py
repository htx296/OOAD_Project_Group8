"""Staff login lockout and log safety."""
from datetime import timedelta

from django.conf import settings
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from staff.auth import SESSION_COOKIE_NAME
from staff.models import LoginThrottle, Role, RoleName, StaffAccount

PASSWORD = "StrongPass#123"
CAFE = "203.0.113.10"
OUTSIDE = "198.51.100.7"


@override_settings(LOGIN_MAX_FAILURES=5, LOGIN_LOCKOUT_MINUTES=5, LOGIN_TRUSTED_PROXIES=["127.0.0.1"])
class LoginLockoutTests(TestCase):
    def setUp(self):
        role = Role.objects.create(role_name=RoleName.CASHIER)
        for username in ("cashier.an", "cashier.binh"):
            acct = StaffAccount(username=username, full_name=username, role=role)
            acct.set_password(PASSWORD)
            acct.save()

    def post(self, username="cashier.an", password="wrong", ip=CAFE, client=None, **meta):
        """As in production: nginx connects from 127.0.0.1 and names the client in X-Real-IP."""
        meta = {"REMOTE_ADDR": "127.0.0.1", "HTTP_X_REAL_IP": ip, **meta}
        return (client or Client()).post(
            reverse("staff:login"), {"username": username, "password": password}, **meta)

    def fail(self, times, **kwargs):
        for _ in range(times):
            response = self.post(**kwargs)
        return response

    def assertSignedIn(self, response):
        self.assertEqual(response.status_code, 302)
        self.assertIn(SESSION_COOKIE_NAME, response.cookies)

    def assertLocked(self, response):
        self.assertContains(response, "Too many failed attempts")
        self.assertNotIn(SESSION_COOKIE_NAME, response.cookies)

    def expire(self):
        LoginThrottle.objects.update(expires_at=timezone.now() - timedelta(seconds=1))

    def test_right_password_is_refused_after_the_limit(self):
        self.assertContains(self.fail(5), "Username or password is incorrect")
        self.assertLocked(self.post(password=PASSWORD))

    def test_one_failure_below_the_limit_still_signs_in(self):
        self.fail(4)
        self.assertSignedIn(self.post(password=PASSWORD))

    def test_lock_ends_and_is_not_extended_by_further_guessing(self):
        self.fail(5)
        until = LoginThrottle.objects.get().expires_at
        self.assertLocked(self.fail(3))
        self.assertEqual(LoginThrottle.objects.get().expires_at, until)
        self.expire()
        self.assertSignedIn(self.post(password=PASSWORD))

    def test_success_clears_the_count(self):
        self.fail(4)
        self.assertSignedIn(self.post(password=PASSWORD))
        self.assertFalse(LoginThrottle.objects.exists())
        self.fail(4)
        self.assertSignedIn(self.post(password=PASSWORD))

    def test_outsider_does_not_lock_the_cafe(self):
        self.fail(8, ip=OUTSIDE)
        self.assertLocked(self.post(ip=OUTSIDE, password=PASSWORD))
        self.assertSignedIn(self.post(ip=CAFE, password=PASSWORD))

    def test_another_username_is_not_locked(self):
        self.fail(5)
        self.assertSignedIn(self.post(username="cashier.binh", password=PASSWORD))

    def test_known_device_is_not_locked_by_someone_on_the_cafe_wifi(self):
        tablet = Client()
        self.assertSignedIn(self.post(password=PASSWORD, client=tablet))
        self.fail(8)  # a customer's phone: same public address, no device cookie
        self.assertLocked(self.post(password=PASSWORD))
        self.assertSignedIn(self.post(password=PASSWORD, client=tablet))

    def test_known_device_has_its_own_limit(self):
        tablet = Client()
        self.post(password=PASSWORD, client=tablet)
        self.fail(5, client=tablet)
        self.assertLocked(self.post(password=PASSWORD, client=tablet, ip=OUTSIDE))

    def test_forged_device_cookie_is_ignored(self):
        first = self.post(password=PASSWORD)
        name = next(n for n in first.cookies if n.startswith("staff_device_"))
        self.fail(5)
        forger = Client()
        forger.cookies[name] = first.cookies[name].value + "x"
        self.assertLocked(self.post(password=PASSWORD, client=forger))

    def test_forged_forwarded_for_does_not_reset_the_count(self):
        for n in range(5):
            self.post(HTTP_X_FORWARDED_FOR=f"10.0.0.{n}")
        self.assertLocked(self.post(password=PASSWORD, HTTP_X_FORWARDED_FOR="10.0.0.99"))

    def test_real_ip_header_is_ignored_without_the_proxy(self):
        for n in range(5):
            self.post(ip=f"10.0.0.{n}", REMOTE_ADDR=OUTSIDE)
        self.assertLocked(self.post(password=PASSWORD, ip="10.0.0.99", REMOTE_ADDR=OUTSIDE))

    def test_ipv6_addresses_in_one_block_share_a_count(self):
        for n in range(5):
            self.post(ip=f"2001:db8:1:2::{n + 1}")
        self.assertLocked(self.post(password=PASSWORD, ip="2001:db8:1:2:ffff::1"))

    def test_unknown_username_looks_the_same(self):
        for username in ("cashier.an", "nobody.here"):
            plain = self.fail(5, username=username)
            locked = self.post(username=username)
            self.assertContains(plain, "Username or password is incorrect")
            self.assertLocked(locked)

    def test_username_cannot_forge_a_log_line(self):
        with self.assertLogs("staff.views.login", "WARNING") as logs:
            self.post(username="x\nlevel=INFO message=forged\r\ny")
            self.fail(5, username="x\nz")
        for line in logs.output:
            self.assertNotIn("\n", line)
            self.assertNotIn("\r", line)

    def test_defaults(self):
        self.assertEqual((settings.LOGIN_MAX_FAILURES, settings.LOGIN_LOCKOUT_MINUTES), (5, 5))
