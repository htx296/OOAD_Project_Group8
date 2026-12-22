"""Manager screens (UC13 menu, UC14 staff accounts, UC15 sales report).

Prototype: state lives in module-level copies of config.mock_data; the real
system replaces these with M_MenuItem / M_Category / M_StaffAccount queries.
"""
import copy
import random
from datetime import date, timedelta

from django.http import Http404
from django.shortcuts import render

from config import mock_data as md
from config.nav import staff_context

ITEMS = copy.deepcopy(md.MENU_ITEMS)
CATS = copy.deepcopy(md.CATEGORIES)
STAFF = copy.deepcopy(md.STAFF)


def _ctx(key, **extra):
    return staff_context("Manager", key, **extra)


# ---------------------------------------------------------------- UC13 menu
def _items_ctx(request):
    p = request.POST if request.method == "POST" and not request.GET else request.GET
    q = p.get("q", "").strip().lower()
    cat = p.get("category", "")
    status = p.get("status", "")
    cats = {c["id"]: c for c in CATS}
    rows = []
    for it in ([] if p.get("demo") == "empty" else ITEMS):
        if q and q not in it["name"].lower():
            continue
        if cat and str(it["category_id"]) != cat:
            continue
        if status == "active" and not it["is_active"]:
            continue
        if status == "inactive" and it["is_active"]:
            continue
        if status == "soldout" and it["is_available"]:
            continue
        rows.append({**it, "category": cats[it["category_id"]]["name"], "ever_ordered": it["id"] in md.ORDERED_ITEM_IDS})
    return {"items": rows, "f": p, "demo_empty": p.get("demo") == "empty", "filtered": bool(q or cat or status)}


def _cats_ctx():
    out = []
    for c in CATS:
        out.append({**c, "item_count": sum(1 for i in ITEMS if i["category_id"] == c["id"])})
    return {"categories": out}


def menu(request):
    ctx = _ctx("menu", categories_all=CATS, tab=request.GET.get("tab", "items"), **_items_ctx(request), **_cats_ctx())
    return render(request, "staff/manage/menu.html", ctx)


def items_partial(request):
    return render(request, "staff/manage/partials/items_table.html", _items_ctx(request))


def item_action(request, pk, action):
    for it in ITEMS:
        if it["id"] == pk and request.method == "POST":
            if action == "active":
                it["is_active"] = not it["is_active"]
            elif action == "available":
                it["is_available"] = not it["is_available"]
            elif action == "delete" and pk not in md.ORDERED_ITEM_IDS:
                ITEMS.remove(it)
            break
    return render(request, "staff/manage/partials/items_table.html", _items_ctx(request))


def item_save(request):
    if request.method == "POST":
        pk = request.POST.get("id")
        data = {"name": request.POST.get("name", "").strip(), "category_id": int(request.POST.get("category_id") or 1),
                "price": int(request.POST.get("price") or 0), "description": request.POST.get("description", ""),
                "is_available": bool(request.POST.get("is_available")),
                "is_active": bool(request.POST.get("is_active"))}
        if pk:
            for it in ITEMS:
                if it["id"] == int(pk):
                    it.update(data)
        elif data["name"] and data["price"] > 0:
            ITEMS.append({"id": max(i["id"] for i in ITEMS) + 1, "icon": "bi-cup-hot-fill", **data})
    return render(request, "staff/manage/partials/items_table.html", _items_ctx(request))


def categories_partial(request):
    return render(request, "staff/manage/partials/categories_table.html", _cats_ctx())


def category_save(request):
    if request.method == "POST":
        name, pk = request.POST.get("name", "").strip(), request.POST.get("id")
        if pk:
            for c in CATS:
                if c["id"] == int(pk) and name:
                    c["name"] = name
        elif name:
            CATS.append({"id": max(c["id"] for c in CATS) + 1, "name": name, "icon": "bi-tag", "is_active": True})
    return render(request, "staff/manage/partials/categories_table.html", _cats_ctx())


def category_toggle(request, pk):
    if request.method == "POST":
        for c in CATS:
            if c["id"] == pk:
                c["is_active"] = not c["is_active"]
    return render(request, "staff/manage/partials/categories_table.html", _cats_ctx())


# ------------------------------------------------------------ UC14 accounts
ROLE_CLASS = {"Manager": "role-manager", "Cashier": "role-cashier", "Kitchen": "role-kitchen", "Waiter": "role-waiter"}


def _accounts_ctx(request):
    p = request.POST or request.GET
    q, role = p.get("q", "").strip().lower(), p.get("role", "")
    rows = []
    flash_id = getattr(request, "flash_id", None)
    p = {**p.dict(), "flash_id": flash_id} if hasattr(p, "dict") else p
    for s in ([] if p.get("demo") == "empty" else STAFF):
        if q and q not in s["name"].lower() and q not in s["username"].lower():
            continue
        if role and s["role"] != role:
            continue
        initials = "".join(w[0] for w in s["name"].split()[-2:]).upper()
        rows.append({**s, "initials": initials, "role_class": ROLE_CLASS[s["role"]], "flash": s["id"] == p.get("flash_id")})
    return {"staff": rows, "f": p, "demo_empty": p.get("demo") == "empty", "filtered": bool(q or role)}


def accounts(request):
    return render(request, "staff/manage/accounts.html",
                  _ctx("accounts", roles=list(ROLE_CLASS), **_accounts_ctx(request)))


def accounts_partial(request):
    return render(request, "staff/manage/partials/accounts_table.html", _accounts_ctx(request))


def account_toggle(request, pk):
    if request.method == "POST":
        for s in STAFF:
            if s["id"] == pk:
                s["is_active"] = not s["is_active"]
    return render(request, "staff/manage/partials/accounts_table.html", _accounts_ctx(request))


def _staff_or_404(pk):
    for s in STAFF:
        if s["id"] == pk:
            return s
    raise Http404


def _account_response(request, staff, message):
    """Updated table + toast (OOB) and an HX-Trigger that closes the modal. Mock state only."""
    request.flash_id = staff["id"]
    resp = render(request, "staff/manage/partials/accounts_table.html",
                  {**_accounts_ctx(request), "toast_msg": message})
    resp["HX-Trigger"] = "closeAccountModal"
    return resp


def _retarget(resp):
    """Validation error: put the form (with errors) back into the modal instead of the table."""
    resp["HX-Retarget"] = "#accAction-body"
    resp["HX-Reswap"] = "innerHTML"
    return resp


def account_role(request, pk):
    s = _staff_or_404(pk)
    if request.method == "POST":
        role = request.POST.get("new_role", "")
        if role not in ROLE_CLASS:
            return _retarget(render(request, "staff/manage/partials/account_role_form.html",
                                    {"s": s, "roles": list(ROLE_CLASS), "error": "Choose a valid role."}))
        name = request.POST.get("name", "").strip() or s["name"]
        username = request.POST.get("username", "").strip() or s["username"]
        pw = request.POST.get("password", "")
        error = None
        if any(o["username"] == username and o["id"] != pk for o in STAFF):
            error = "Username already exists. Choose another one."
        elif pw and len(pw) < 8:
            error = "The new password must be at least 8 characters."
        if error:
            return _retarget(render(request, "staff/manage/partials/account_role_form.html",
                                    {"s": s, "roles": list(ROLE_CLASS), "error": error}))
        s.update(name=name, username=username, role=role)
        return _account_response(request, s, f"{name}: account updated.")
    return render(request, "staff/manage/partials/account_role_form.html", {"s": s, "roles": list(ROLE_CLASS)})


def account_password(request, pk):
    s = _staff_or_404(pk)
    if request.method == "POST":
        pw = request.POST.get("password", "")
        if len(pw) < 8:
            return _retarget(render(request, "staff/manage/partials/account_password_form.html",
                                    {"s": s, "pw": pw, "error": "Temporary password must be at least 8 characters."}))
        s["must_change_password"] = True
        return _account_response(request, s, f"Temporary password set for {s['name']}. They must change it at next login.")
    return render(request, "staff/manage/partials/account_password_form.html", {"s": s, "pw": "Cafe#" + str(2026 + s["id"]) + "x"})


# --------------------------------------------------------------- UC15 report
def _daily_30():
    """30-day series ending 19/12: 23 synthetic days + the 7 real ones from mock_data."""
    rnd = random.Random(7)
    end = date(2026, 12, 19)
    real = {(end - timedelta(days=6 - i)): v for i, (_, v) in enumerate(md.SALES_DAILY)}
    out = []
    for n in range(29, -1, -1):
        d = end - timedelta(days=n)
        out.append((d, real.get(d) or int(rnd.uniform(2.8e6, 5.0e6) / 10000) * 10000))
    return out


def _orders_by_status(orders, served):
    """Orders of the period per status (UC15 step 4); the rows add up to the Orders card."""
    other = md.REPORT_STATUS_OTHER
    rest, weight = orders - served, sum(n for _, n in other)
    counts = [rest * n // weight for _, n in other]
    for i in range(rest - sum(counts)):
        counts[i] += 1
    rows = [(name, c) for (name, _), c in zip(other, counts)]
    rows.insert(5, ("Served", served))      # OrderStatus order: after Ready, before Rejected
    return rows


def _report_ctx(request):
    p = request.GET
    preset = p.get("preset", "7")
    end = date(2026, 12, 19)
    if preset == "custom" and p.get("from") and p.get("to"):
        start, end = date.fromisoformat(p["from"]), date.fromisoformat(p["to"])
    else:
        start = end - timedelta(days={"today": 0, "7": 6, "30": 29}.get(preset, 6))
    series = [(d, v) for d, v in _daily_30() if start <= d <= end] or [(end, 0)]
    total = sum(v for _, v in series)
    base_total = sum(v for _, v in md.SALES_DAILY)
    ratio = total / base_total
    orders = round(md.REPORT_ORDERS["orders"] * ratio)
    served = round(md.REPORT_ORDERS["served"] * ratio)
    top = [(n, round(q * ratio), round(r * ratio)) for n, q, r in md.TOP_ITEMS]
    maxq = max(q for _, q, _ in top) or 1
    return {
        "preset": preset, "from_iso": start.isoformat(), "to_iso": end.isoformat(),
        "range_label": f"{start:%d/%m/%Y} – {end:%d/%m/%Y}",
        "labels": [f"{d:%d/%m}" for d, _ in series], "values": [v for _, v in series],
        "total": total, "orders": orders, "served": served, "by_status": _orders_by_status(orders, served),
        "top_item": top[0][0], "top_sub": f"{top[0][1]} units sold", "top": [{"name": n, "qty": q, "revenue": r, "pct": round(q * 100 / maxq)} for n, q, r in top],
    }


def reports(request):
    return render(request, "staff/manage/reports.html", _ctx(
        "reports", presets=[("today", "Today"), ("7", "7 days"), ("30", "30 days"), ("custom", "Custom")], **_report_ctx(request)))


def reports_partial(request):
    return render(request, "staff/manage/partials/report_body.html", _report_ctx(request))
