"""Server-side staff authentication and RBAC backed by staff_sessions."""
from functools import wraps
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from staff.models import StaffAccount, StaffSession
from staff.services.waiter import reassign_open_tasks

logger = logging.getLogger(__name__)

SESSION_COOKIE_NAME = "staff_session_token"


def get_current_staff(request) -> StaffAccount | None:
    token = request.COOKIES.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    session = (
        StaffSession.objects.select_related("staff__role")
        .filter(
            session_id=token,
            is_valid=True,
            expires_at__gt=timezone.now(),
            staff__is_active=True,
        )
        .first()
    )
    return session.staff if session else None


def create_staff_session(staff: StaffAccount) -> StaffSession:
    token = secrets.token_urlsafe(32)
    expires_at = timezone.now() + timedelta(hours=settings.STAFF_SESSION_HOURS)
    return StaffSession.objects.create(
        session_id=token,
        staff=staff,
        expires_at=expires_at,
        is_valid=True,
    )


def invalidate_staff_session(token: str) -> int:
    """Log out of one browser. A Waiter's open tasks go to another Waiter."""
    session = StaffSession.objects.filter(session_id=token or "", is_valid=True).first()
    if not session:
        return 0
    ended = StaffSession.objects.filter(session_id=token, is_valid=True).update(is_valid=False)
    reassign_open_tasks(session.staff_id)
    return ended


def end_all_sessions(staff_id: int) -> None:
    """UC14: sign this person out everywhere.

    Call it after saving a deactivation, a role change or a new password, in one transaction:

        with transaction.atomic():
            staff = StaffAccount.objects.select_for_update().get(pk=staff_id)
            ... change and save ...
            end_all_sessions(staff_id)
    """
    StaffSession.objects.filter(staff_id=staff_id, is_valid=True).update(is_valid=False)
    reassign_open_tasks(staff_id)


def staff_required(*allowed_roles: str):
    """Require an active staff session and optionally restrict by Role.role_name."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            staff = get_current_staff(request)
            if staff is None:
                if request.headers.get("HX-Request"):
                    return HttpResponse(status=204, headers={"HX-Redirect": reverse("staff:login")})
                return redirect("staff:login")
            if allowed_roles and staff.role.role_name not in allowed_roles:
                logger.warning(
                    "Staff RBAC denied username=%s role=%s path=%s allowed=%s",
                    staff.username,
                    staff.role.role_name,
                    request.path,
                    ",".join(allowed_roles),
                )
                return HttpResponse("Forbidden", status=403)
            request.staff_user = staff
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator
