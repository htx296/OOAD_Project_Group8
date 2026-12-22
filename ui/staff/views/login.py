"""Staff login and log out."""
import logging

from django.conf import settings
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from staff.auth import SESSION_COOKIE_NAME, create_staff_session, invalidate_staff_session
from staff.models import StaffAccount
from staff.services.waiter import retry_waiting_orders


logger = logging.getLogger(__name__)


_ROLE_HOME = {"Kitchen": "staff:kitchen_queue", "Cashier": "staff:cashier",
              "Waiter": "staff:waiter_tasks", "Manager": "management:menu"}


def login(request):
    """V_LoginPage — authenticate against staff_accounts and create staff_sessions row."""
    error = False
    if request.method == "POST":
        username = request.POST.get("username", "").strip().lower()
        password = request.POST.get("password", "")
        acct = (
            StaffAccount.objects.select_related("role")
            .filter(username=username, is_active=True)
            .first()
        )
        if acct and password and acct.check_password(password):
            sess = create_staff_session(acct)
            # End the session this browser had: its cookie is replaced below, so nobody could log it out.
            # After the new one exists, so the same Waiter keeps their tasks.
            invalidate_staff_session(request.COOKIES.get(SESSION_COOKIE_NAME))
            role_name = acct.role.role_name
            if role_name == "Waiter":
                retry_waiting_orders()  # UC10: waiting orders are assigned now, not at the next retry
            target = _manager_home() if role_name == "Manager" else reverse(_ROLE_HOME[role_name])
            resp = redirect(target)
            resp.set_cookie(
                SESSION_COOKIE_NAME,
                sess.session_id,
                httponly=True,
                samesite="Lax",
                secure=not settings.DEBUG,
                max_age=settings.STAFF_SESSION_HOURS * 3600,
            )
            return resp
        logger.warning("Failed staff login attempt username=%s", username)
        error = True
    return render(request, "staff/login.html", {"error": error})


@require_POST
def logout(request):
    """Invalidate the current staff session and clear the auth cookie."""
    token = request.COOKIES.get(SESSION_COOKIE_NAME)
    if token:
        invalidate_staff_session(token)
    resp = redirect("staff:login")
    resp.delete_cookie(SESSION_COOKIE_NAME)
    return resp


def _manager_home():
    try:
        return reverse("management:menu")
    except Exception:
        return reverse("staff:login")
