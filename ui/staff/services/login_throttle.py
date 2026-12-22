"""Temporary lockout after repeated failed staff logins.

Counted per username and client address, so guessing from outside does not lock the cafe out.
Customers on the cafe Wi-Fi share its address, so a browser that has signed in before keeps a
signed cookie and has a count of its own.

The counts are in the database: the gunicorn processes do not share memory.
"""
import hashlib
import ipaddress
import secrets
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from staff.models import LoginThrottle

_SALT = "staff.login.device"
_DEVICE_COOKIE_AGE = 180 * 24 * 3600


def client_ip(request) -> str:
    remote = request.META.get("REMOTE_ADDR", "")
    if remote in settings.LOGIN_TRUSTED_PROXIES:
        # X-Forwarded-For is not used: nginx appends to it, so its start is whatever the client sent.
        forwarded = request.META.get("HTTP_X_REAL_IP", "").strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return remote


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _cookie_name(username: str) -> str:
    return "staff_device_" + _digest(username)[:16]  # one per username: staff may share a tablet


def _known_device(request, username: str) -> str | None:
    try:
        value = signing.loads(request.COOKIES.get(_cookie_name(username), ""),
                              salt=_SALT, max_age=_DEVICE_COOKIE_AGE)
    except signing.BadSignature:
        return None
    return value["device"] if value.get("username") == username else None


def key_for(request, username: str) -> str:
    """The count this attempt belongs to."""
    device = _known_device(request, username)
    if device:
        source = "device:" + device
    else:
        source = client_ip(request)
        try:
            address = ipaddress.ip_address(source)
        except ValueError:
            pass
        else:
            if address.version == 6:  # one subscriber normally has a whole /64 to rotate through
                source = str(ipaddress.ip_network(f"{source}/64", strict=False))
    return _digest(f"{source}\n{username}")


def register_attempt(key: str) -> bool:
    """Count one attempt. False means locked out: do not check the password."""
    now = timezone.now()
    _, created = LoginThrottle.objects.get_or_create(key=key)
    if created:
        LoginThrottle.objects.filter(expires_at__lte=now).delete()  # keeps the table small
    with transaction.atomic():
        row = LoginThrottle.objects.filter(key=key)
        row.filter(expires_at__lte=now).update(attempts=0, expires_at=None)
        row.update(attempts=F("attempts") + 1)  # locks the row until the transaction ends
        attempts = row.values_list("attempts", flat=True).first() or 0
        if attempts > settings.LOGIN_MAX_FAILURES:
            return False  # the lock is not extended: it ends on time even if the guessing goes on
        row.update(expires_at=now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES))
    return True


def clear(key: str) -> None:
    LoginThrottle.objects.filter(key=key).delete()


def remember_device(response, username: str) -> None:
    response.set_cookie(
        _cookie_name(username),
        signing.dumps({"username": username, "device": secrets.token_urlsafe(16)}, salt=_SALT),
        max_age=_DEVICE_COOKIE_AGE,
        httponly=True,
        samesite="Lax",
        secure=not settings.DEBUG,
    )
