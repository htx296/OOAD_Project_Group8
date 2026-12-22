"""Staff operations views (Kitchen, Cashier, Waiter, History, Login) — prototype.

State lives in module-level dicts copied from config.mock_data so HTMX actions
(confirm / reject / toggle ...) visibly change the UI during a demo.
In the real system these call the Model package (M_Order, M_Payment ...).
"""
import copy

from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from config import mock_data as md
from config.nav import staff_context

NOW = "10:46"          # demo clock
NOW_MIN = 10 * 60 + 46


def _mins(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


# --- local demo state ------------------------------------------------------
_EXTRA = [
    {"id": 1047, "table": "06", "status": "Paid", "created": "10:33", "total": 62000, "payment_method": "Bank card",
     "items": [("Jasmine Milk Tea", 1, "Less ice"), ("Butter Croissant", 1, "")]},
    {"id": 1048, "table": "10", "status": "Paid", "created": "10:35", "total": 105000, "payment_method": "E-wallet",
     "items": [("Cappuccino", 1, ""), ("Tiramisu", 1, "No cocoa on top"), ("Matcha Latte", 1, "")]},
    {"id": 1044, "table": "02", "status": "Preparing", "created": "10:26", "total": 87000, "payment_method": "Cash",
     "items": [("Coconut Coffee", 1, ""), ("Avocado Smoothie", 1, "Less sweet")]},
    {"id": 1041, "table": "05", "status": "Served", "created": "10:14", "total": 52000, "payment_method": "Bank card", "waiter": "Khoa",
     "items": [("Mango Passion Smoothie", 1, "")]},
    {"id": 1039, "table": "09", "status": "Served", "created": "10:05", "total": 94000, "payment_method": "Cash", "waiter": "Lan",
     "items": [("Vietnamese Iced Milk Coffee", 2, ""), ("Butter Croissant", 1, "")]},
    {"id": 1037, "table": "04", "status": "Served", "created": "09:58", "total": 135000, "payment_method": "E-wallet", "waiter": "Khoa",
     "items": [("Salted Cream Coffee", 3, "")]},
    {"id": 1035, "table": "01", "status": "Served", "created": "09:48", "total": 48000, "payment_method": "Cash", "waiter": "Lan",
     "items": [("Tiramisu", 1, "")]},
]
ORDERS = {o["id"]: o for o in copy.deepcopy(md.ORDERS + _EXTRA + md.HISTORY_PAST)}
TODAY = "2026-12-19"
READY_AGO = {1043: 2, 1042: 5}
ITEMS = {i["id"]: dict(i) for i in copy.deepcopy(md.MENU_ITEMS)}
LOCKED_TABLES = {}   # table -> True while its table session lock is held (UC01); the Cashier releases it (UC12)
STATE = {"served_today": 14, "cash_confirmed": 18, "cash_collected": 2350000, "rejected": {}}


def _enrich(o):
    o = dict(o)
    o["date"] = o.get("date", TODAY)
    o["when"] = o["created"] if o["date"] == TODAY else f"{o['date'][8:]}/{o['date'][5:7]} {o['created']}"
    o["wait_min"] = max(NOW_MIN - _mins(o["created"]), 0)
    o["item_count"] = sum(q for _, q, _ in o["items"])
    o["summary"] = ", ".join(f"{q}× {n}" for n, q, _ in o["items"])
    o["ready_ago"] = READY_AGO.get(o["id"], 3)
    if "deadline_left" in o:
        m, s = o["deadline_left"].split(":")
        o["deadline_secs"] = int(m) * 60 + int(s)
    return o


def _demo_empty(request):
    """?demo=empty renders every list with zero rows (empty-state screenshots)."""
    return request.GET.get("demo") == "empty"


def _demo_qs(request):
    return "?demo=empty" if _demo_empty(request) else ""


def _by_status(status, **kw):
    rows = [_enrich(o) for o in ORDERS.values() if o["status"] == status
            and all(o.get(k) == v for k, v in kw.items())]
    return sorted(rows, key=lambda o: o["created"])


def _badges():
    cash = [o for o in ORDERS.values() if o["status"] == "Awaiting Payment" and o["payment_method"] == "Cash"]
    return {
        "queue": len(_by_status("Pending")) or None,
        "preparation": (len(_by_status("Paid")) + len(_by_status("Preparing"))) or None,
        "cashier": len(cash) or None,
        "tasks": len(_by_status("Ready", waiter="Lan")) or None,
    }


# --- login -----------------------------------------------------------------
_ROLE_HOME = {"Kitchen": "staff:kitchen_queue", "Cashier": "staff:cashier",
              "Waiter": "staff:waiter_tasks", "Manager": "management:menu"}


def login(request):
    """V_LoginPage — role inferred from the mock username (prototype only)."""
    error = request.GET.get("demo") == "error"
    if request.method == "POST":
        username = request.POST.get("username", "").strip().lower()
        password = request.POST.get("password", "")
        acct = next((s for s in md.STAFF if s["username"] == username and s["is_active"]), None)
        if acct and password:
            return redirect(_ROLE_HOME[acct["role"]] if acct["role"] != "Manager" else _manager_home())
        error = True
    return render(request, "staff/login.html", {"error": error, "demo_accounts": [s for s in md.STAFF if s["is_active"]]})


def _manager_home():
    try:
        return reverse("management:menu")
    except Exception:
        return reverse("staff:login")


# --- kitchen: review (UC07) --------------------------------------------------
def _queue_ctx(request, **extra):
    return {"orders": [] if _demo_empty(request) else _by_status("Pending"), "demo_qs": _demo_qs(request), **extra}


def kitchen_queue(request):
    ctx = staff_context("Kitchen", "queue", badges=_badges(), **_queue_ctx(request))
    return render(request, "staff/kitchen_queue.html", ctx)


def kitchen_queue_partial(request):
    return render(request, "staff/partials/queue_list.html", _queue_ctx(request))


@require_POST
def kitchen_confirm(request, order_id):
    o = ORDERS.get(order_id)
    if o and o["status"] == "Pending":
        o["status"] = "Awaiting Payment"
    return render(request, "staff/partials/queue_list.html", _queue_ctx(request, flash=f"Order #{order_id} confirmed — customer can now pay."))


@require_POST
def kitchen_reject(request):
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
    if request is not None and _demo_empty(request):
        return {"paid": [], "preparing": [], "ready": [], "demo_qs": "?demo=empty"}
    return {"paid": _by_status("Paid"), "preparing": _by_status("Preparing"), "ready": _by_status("Ready"), "demo_qs": ""}


def kitchen_prep(request):
    return render(request, "staff/kitchen_prep.html", staff_context("Kitchen", "preparation", badges=_badges(), **_prep_ctx(request)))


def kitchen_prep_partial(request):
    return render(request, "staff/partials/prep_board.html", _prep_ctx(request))


@require_POST
def kitchen_prep_advance(request, order_id):
    o = ORDERS.get(order_id)
    flash = None
    if o and o["status"] == "Paid":
        o["status"] = "Preparing"
    elif o and o["status"] == "Preparing":
        o["status"] = "Ready"
        o["waiter"] = "Lan"          # auto-assignment (UC08 postcondition)
        READY_AGO[order_id] = 0
        flash = f"Order #{order_id} is ready — assigned to waiter Lan."
    return render(request, "staff/partials/prep_board.html", {**_prep_ctx(), "flash": flash, "demo_qs": ""})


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


def availability(request):
    ctx = staff_context("Kitchen", "availability", badges=_badges(),
                        items=_avail_items(request), categories=[c for c in md.CATEGORIES if c["is_active"]],
                        sold_out_count=sum(1 for i in ITEMS.values() if i["is_active"] and not i["is_available"]),
                        total_count=sum(1 for i in ITEMS.values() if i["is_active"]), f=request.GET)
    return render(request, "staff/availability.html", ctx)


def availability_list(request):
    return render(request, "staff/partials/availability_list.html", {"items": _avail_items(request)})


@require_POST
def availability_toggle(request, item_id):
    i = ITEMS[item_id]
    i["is_available"] = request.POST.get("available") == "on"
    cat = next(c["name"] for c in md.CATEGORIES if c["id"] == i["category_id"])
    return render(request, "staff/partials/availability_card.html", {"i": {**i, "category": cat}})


# --- cashier (UC11) -----------------------------------------------------------
def _cash_match(o, q):
    """Search by table number or order ID: '5', '05', 'table 5', '#1049', '1049'."""
    q = q.lower().replace("table", "").replace("#", "").strip()
    if not q:
        return True
    return q == o["table"].lstrip("0") or q == o["table"] or q in str(o["id"])


def _cashier_ctx(request=None):
    if request is not None and _demo_empty(request):
        return {"cash_orders": [], "other_orders": [], "kpi_awaiting": 0, "kpi_confirmed": 0, "kpi_collected": 0, "demo_qs": "?demo=empty"}
    awaiting = _by_status("Awaiting Payment")
    q = (request.GET.get("q", "") if request is not None else "").strip()
    return {
        "q": q,
        "cash_orders": [o for o in awaiting if o["payment_method"] == "Cash" and _cash_match(o, q)],
        "other_orders": [o for o in awaiting if o["payment_method"] != "Cash"],
        "kpi_awaiting": len([o for o in awaiting if o["payment_method"] == "Cash"]),
        "kpi_confirmed": STATE["cash_confirmed"],
        "kpi_collected": STATE["cash_collected"],
        "demo_qs": "",
    }


def cashier(request):
    return render(request, "staff/cashier.html", staff_context("Cashier", "cashier", badges=_badges(), **_cashier_ctx(request)))


def cashier_partial(request):
    return render(request, "staff/partials/cashier_body.html", _cashier_ctx(request))


@require_POST
def cashier_confirm(request, order_id):
    o = ORDERS.get(order_id)
    flash = None
    if o and o["status"] == "Awaiting Payment" and o["payment_method"] == "Cash":
        o["status"] = "Paid"
        STATE["cash_confirmed"] += 1
        STATE["cash_collected"] += o["total"]
        flash = f"Cash payment for order #{order_id} confirmed — sent to the kitchen."
    return render(request, "staff/partials/cashier_body.html", {**_cashier_ctx(), "flash": flash})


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


HISTORY_FILTERS = ("q", "table", "status", "method", "date_from", "date_to")


def _history_rows(request):
    q = request.GET.get("q", "").strip().lstrip("#")
    status = request.GET.get("status", "")
    method = request.GET.get("method", "")
    table = request.GET.get("table", "")
    d_from = request.GET.get("date_from") or TODAY
    d_to = request.GET.get("date_to") or TODAY
    if d_from > d_to:
        d_from, d_to = d_to, d_from
    rows = [] if _demo_empty(request) else [_enrich(o) for o in ORDERS.values()]
    rows = [o for o in rows if d_from <= o["date"] <= d_to]
    if q:
        rows = [o for o in rows if q in str(o["id"])]
    if table:
        rows = [o for o in rows if o["table"] == table]
    if status:
        rows = [o for o in rows if o["status"] == status]
    if method:
        rows = [o for o in rows if o["payment_method"] == method]
    return sorted(rows, key=lambda o: (o["date"], o["id"]), reverse=True)


_PAID = ("Paid", "Preparing", "Ready", "Served")
_OPEN = ("Pending", "Awaiting Payment")   # neither paid (Success) nor Rejected/Cancelled


def _mark_release(rows):
    """Mark the newest order of every table with an active session (In use + Release table, UC12)."""
    today = [o for o in ORDERS.values() if o.get("date", TODAY) == TODAY]
    for o in today:
        if NOW_MIN - _mins(o["created"]) < 120:
            LOCKED_TABLES.setdefault(o["table"], True)     # the session starts at the first scan
    newest, open_order = {}, {}
    for o in sorted(today, key=lambda o: o["id"]):
        newest[o["table"]] = o["id"]
        if o["status"] in _OPEN:
            open_order[o["table"]] = o["id"]
    for o in rows:
        o["table_locked"] = newest.get(o["table"]) == o["id"] and LOCKED_TABLES.get(o["table"], False)
        o["open_order"] = open_order.get(o["table"])
    return rows


@require_POST
def release_table(request, table):
    """UC12 'Release table': M_TableSession.endSession(); a new scan creates a new session (2 h idle expiry is the safety net)."""
    LOCKED_TABLES[table] = False
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("staff:history") + (("?" + request.POST.get("qs")) if request.POST.get("qs") else "") 
    return resp


def history(request):
    role = "Manager" if request.GET.get("as") == "manager" else "Cashier"
    rows = _mark_release(_history_rows(request))
    ctx = staff_context(role, "history", badges=_badges(), orders=rows, total_rows=len(rows),
                        statuses=["Pending", "Awaiting Payment", "Paid", "Preparing", "Ready", "Served", "Rejected", "Cancelled"],
                        methods=["Cash", "Bank card", "E-wallet"], f=request.GET, demo_empty=_demo_empty(request),
                        filtered=any(request.GET.get(k) for k in HISTORY_FILTERS),
                        tables=[f"{n:02d}" for n in range(1, 13)])
    return render(request, "staff/history.html", ctx)


def history_detail(request, order_id):
    from django.http import Http404
    o = ORDERS.get(order_id)
    if not o:
        raise Http404
    o = _enrich(o)
    lines = [{"name": n, "qty": q, "note": note, "unit": next((i["price"] for i in md.MENU_ITEMS if i["name"] == n), 0)} for n, q, note in o["items"]]
    for ln in lines:
        ln["subtotal"] = ln["unit"] * ln["qty"]
    paid = o["status"] in ("Paid", "Preparing", "Ready", "Served")
    payment = {"method": o["payment_method"] or "—", "amount": o["total"],
               "status": "Paid" if paid else ("Failed / expired" if o["status"] == "Cancelled" else "Not paid"),
               "ref": f"TXN-{o['id']}-{o['table']}" if paid and o["payment_method"] != "Cash" else ("Cashier counter" if paid else "—")}
    ctx = staff_context("Cashier", "history", badges=_badges(), o=o, lines=lines, payment=payment, timeline=_timeline(o))
    return render(request, "staff/history_detail.html", ctx)


# --- waiter (UC10) ------------------------------------------------------------
def _waiter_ctx(request=None):
    demo = request.GET.get("demo") if request is not None else None
    tasks = [] if demo == "empty" else sorted(_by_status("Ready", waiter="Lan"), key=lambda o: -o["ready_ago"])  # ?demo=empty → empty state
    return {"tasks": tasks, "served_today": STATE["served_today"], "demo": demo,
            "user": {"name": "Vo Ngoc Lan", "role": "Waiter"}}


def waiter_tasks(request):
    return render(request, "staff/waiter_tasks.html", _waiter_ctx(request))


def waiter_tasks_partial(request):
    return render(request, "staff/partials/waiter_list.html", _waiter_ctx(request))


@require_POST
def waiter_serve(request, order_id):
    o = ORDERS.get(order_id)
    flash = None
    if o and o["status"] == "Ready":
        o["status"] = "Served"
        STATE["served_today"] += 1
        flash = f"Order #{order_id} (Table {o['table']}) marked as served."
    return render(request, "staff/partials/waiter_list.html", {**_waiter_ctx(), "flash": flash})
