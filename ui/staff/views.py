"""Staff operations views (Kitchen, Cashier, Waiter, History, Login) — prototype.

State lives in module-level dicts copied from config.mock_data so HTMX actions
(confirm / reject / toggle ...) visibly change the UI during a demo.
In the real system these call the Model package (M_Order, M_Payment ...).
"""
import copy
import logging

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from config import mock_data as md
from config.nav import staff_context
from staff import services as staff_svc
from staff.auth import (
    SESSION_COOKIE_NAME,
    create_staff_session,
    invalidate_staff_session,
    staff_required,
)
from staff.models import StaffAccount

logger = logging.getLogger(__name__)

NOW = "10:46"          # demo clock
NOW_MIN = 10 * 60 + 46


def _mins(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


# --- local demo state (retained only for Phase 2 stubs: kitchen_reject, availability, history_detail) ---
ORDERS = {o["id"]: o for o in copy.deepcopy(md.ORDERS + md.HISTORY_PAST)}
TODAY = "2026-12-19"
ITEMS = {i["id"]: dict(i) for i in copy.deepcopy(md.MENU_ITEMS)}


def _enrich(o):
    o = dict(o)
    o["date"] = o.get("date", TODAY)
    o["when"] = o["created"] if o["date"] == TODAY else f"{o['date'][8:]}/{o['date'][5:7]} {o['created']}"
    o["wait_min"] = max(NOW_MIN - _mins(o["created"]), 0)
    o["item_count"] = sum(q for _, q, _ in o["items"])
    o["summary"] = ", ".join(f"{q}× {n}" for n, q, _ in o["items"])
    return o


def _badges(staff_user=None):
    return staff_svc.get_staff_badges(staff_user)


# --- login -----------------------------------------------------------------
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
            role_name = acct.role.role_name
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
        # TODO Phase 2 (BL-04): nếu là Waiter thì trả task Assigned về Unassigned & reassign
    resp = redirect("staff:login")
    resp.delete_cookie(SESSION_COOKIE_NAME)
    return resp


def _manager_home():
    try:
        return reverse("management:menu")
    except Exception:
        return reverse("staff:login")


# --- kitchen: review (UC07) --------------------------------------------------
def _queue_ctx(request, **extra):
    return {"orders": staff_svc.get_pending_orders(), **extra}


@staff_required("Kitchen")
def kitchen_queue(request):
    ctx = staff_context(request, "queue", badges=_badges(request.staff_user), **_queue_ctx(request))
    return render(request, "staff/kitchen_queue.html", ctx)


@staff_required("Kitchen")
def kitchen_queue_partial(request):
    return render(request, "staff/partials/queue_list.html", _queue_ctx(request))


@require_POST
@staff_required("Kitchen")
def kitchen_confirm(request, order_id):
    ok, message = staff_svc.confirm_order(order_id)
    return render(
        request,
        "staff/partials/queue_list.html",
        _queue_ctx(request, flash=message, flash_type="success" if ok else "danger"),
    )


@require_POST
@staff_required("Kitchen")
def kitchen_reject(request):
    # TODO Phase 2 (BL-02): chuyển logic Reject sang DB
    try:
        order_id = int(request.POST.get("order_id", ""))
    except ValueError:
        return HttpResponse(status=400)
    reason = request.POST.get("reason", "").strip()
    o = ORDERS.get(order_id)
    if not reason:
        return render(request, "staff/partials/queue_list.html", _queue_ctx(request, flash="Enter a reason before rejecting — the customer sees it on their order status page.", flash_type="danger"))
    if o and o["status"] == "Pending":
        o["status"] = "Rejected"
        o["reason"] = reason
    return render(request, "staff/partials/queue_list.html", _queue_ctx(request, flash=f"Order #{order_id} rejected: {reason}", flash_type="secondary"))


# --- kitchen: preparation (UC08) ---------------------------------------------
def _prep_ctx(request=None):
    return staff_svc.get_prep_board()


@staff_required("Kitchen")
def kitchen_prep(request):
    return render(request, "staff/kitchen_prep.html", staff_context(request, "preparation", badges=_badges(request.staff_user), **_prep_ctx(request)))


@staff_required("Kitchen")
def kitchen_prep_partial(request):
    return render(request, "staff/partials/prep_board.html", _prep_ctx(request))


@require_POST
@staff_required("Kitchen")
def kitchen_prep_advance(request, order_id):
    ok, flash = staff_svc.advance_preparation(order_id)
    return render(
        request,
        "staff/partials/prep_board.html",
        {**_prep_ctx(), "flash": flash, "flash_type": "success" if ok else "danger"},
    )


# --- kitchen: availability (UC09) --------------------------------------------
def _avail_items(request):
    q = request.GET.get("q", "").strip().lower()
    cat = request.GET.get("cat", "")
    cats = {c["id"]: c for c in md.CATEGORIES}
    rows = []
    for i in ITEMS.values():
        if not i["is_active"]:
            continue
        if q and q not in i["name"].lower():
            continue
        if cat and str(i["category_id"]) != cat:
            continue
        rows.append({**i, "category": cats[i["category_id"]]["name"]})
    return rows


@staff_required("Kitchen")
def availability(request):
    # TODO Phase 2 (BL-03): chuyển availability sang DB + xóa menu cache
    ctx = staff_context(request, "availability", badges=_badges(request.staff_user),
                        items=_avail_items(request), categories=[c for c in md.CATEGORIES if c["is_active"]],
                        sold_out_count=sum(1 for i in ITEMS.values() if i["is_active"] and not i["is_available"]),
                        total_count=sum(1 for i in ITEMS.values() if i["is_active"]), f=request.GET)
    return render(request, "staff/availability.html", ctx)


@staff_required("Kitchen")
def availability_list(request):
    return render(request, "staff/partials/availability_list.html", {"items": _avail_items(request)})


@require_POST
@staff_required("Kitchen")
def availability_toggle(request, item_id):
    i = ITEMS.get(item_id)
    if not i:
        return HttpResponse("Item not found", status=404)
    i["is_available"] = request.POST.get("available") == "on"
    cat = next(c["name"] for c in md.CATEGORIES if c["id"] == i["category_id"])
    return render(request, "staff/partials/availability_card.html", {"i": {**i, "category": cat}})


# --- cashier (UC11) -----------------------------------------------------------
def _cashier_ctx(request=None):
    q = (request.GET.get("q", "") if request is not None else "").strip()
    return staff_svc.get_cashier_context(q)


@staff_required("Cashier", "Manager")
def cashier(request):
    return render(request, "staff/cashier.html", staff_context(request, "cashier", badges=_badges(request.staff_user), **_cashier_ctx(request)))


@staff_required("Cashier", "Manager")
def cashier_partial(request):
    return render(request, "staff/partials/cashier_body.html", _cashier_ctx(request))


@require_POST
@staff_required("Cashier", "Manager")
def cashier_confirm(request, order_id):
    ok, message = staff_svc.confirm_cash_payment(order_id, request.staff_user)
    return render(
        request,
        "staff/partials/cashier_body.html",
        {
            **_cashier_ctx(request),
            "flash": message,
            "flash_type": "success" if ok else "danger",
        },
    )


# --- history (UC12) -----------------------------------------------------------
_FLOW = ["Pending", "Awaiting Payment", "Paid", "Preparing", "Ready", "Served"]


def _timeline(o):
    start = _mins(o["created"])
    fmt = lambda m: f"{m // 60:02d}:{m % 60:02d}"
    ev = [("Pending", "Order submitted by customer", fmt(start))]
    st = o["status"]
    if st == "Rejected":
        ev.append(("Rejected", f"Rejected by Kitchen — {o.get('reason', '')}", fmt(start + 2)))
    elif st == "Cancelled":
        ev += [("Awaiting Payment", "Confirmed by Kitchen", fmt(start + 1)),
               ("Cancelled", f"System — {o.get('reason', '')}", fmt(start + 11))]
    else:
        offs = {"Awaiting Payment": 1, "Paid": 4, "Preparing": 6, "Ready": 12, "Served": 15}
        notes = {"Awaiting Payment": "Confirmed by Kitchen", "Paid": f"Payment received ({o['payment_method']})" if o["payment_method"] else "Paid",
                 "Preparing": "Kitchen started preparing", "Ready": f"Ready — assigned to waiter {o.get('waiter', 'Lan')}",
                 "Served": f"Served by {o.get('waiter', 'Lan')}"}
        for s in _FLOW[1:_FLOW.index(st) + 1]:
            ev.append((s, notes[s], fmt(start + offs[s])))
    return [{"status": s, "note": n, "time": t} for s, n, t in ev]


@require_POST
@staff_required("Cashier", "Manager")
def release_table(request, table_id):
    """UC12 'Release table': close active table_sessions and reset table status to Available."""
    staff_svc.release_table_lock(table_id)
    qs = request.POST.get("qs", "").lstrip("?")
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("staff:history") + (f"?{qs}" if qs else "")
    return resp


@staff_required("Cashier", "Manager")
def history(request):
    # TODO Phase 2 (BL-08): bộ lọc khoảng ngày nâng cao toàn bộ lịch sử
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    method = request.GET.get("method", "").strip()
    rows = staff_svc.get_today_history_orders(q=q, status=status, method=method)
    today_iso = timezone.localdate().isoformat()
    ctx = staff_context(
        request,
        "history",
        badges=_badges(request.staff_user),
        orders=rows,
        total_rows=len(rows),
        today_iso=today_iso,
        statuses=["Pending", "Awaiting Payment", "Paid", "Preparing", "Ready", "Served", "Rejected", "Cancelled"],
        methods=["Cash", "Bank card", "E-wallet"],
        f=request.GET,
        demo_empty=False,
        filtered=any((q, status, method)),
    )
    return render(request, "staff/history.html", ctx)


@staff_required("Cashier", "Manager")
def history_detail(request, order_id):
    from django.http import Http404
    detail = staff_svc.get_order_detail(order_id)
    if not detail:
        raise Http404
    ctx = staff_context(request, "history", badges=_badges(request.staff_user), **detail)
    return render(request, "staff/history_detail.html", ctx)


# --- waiter (UC10) ------------------------------------------------------------
def _waiter_ctx(request):
    return staff_svc.get_waiter_tasks(request.staff_user)


@staff_required("Waiter")
def waiter_tasks(request):
    return render(request, "staff/waiter_tasks.html", _waiter_ctx(request))


@staff_required("Waiter")
def waiter_tasks_partial(request):
    return render(request, "staff/partials/waiter_list.html", _waiter_ctx(request))


@require_POST
@staff_required("Waiter")
def waiter_serve(request, order_id):
    ok, flash = staff_svc.confirm_served(order_id, request.staff_user)
    return render(
        request,
        "staff/partials/waiter_list.html",
        {**_waiter_ctx(request), "flash": flash, "flash_type": "success" if ok else "danger"},
    )
