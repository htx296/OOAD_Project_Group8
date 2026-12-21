"""Menu and categories (UC13)."""
import copy

from django.shortcuts import render

from config import mock_data as md
from management.views.common import _ctx
from staff.auth import staff_required


# TODO Phase 2 (BL-05/BL-06/BL-09): chuyển CRUD menu/accounts/reports sang DB
ITEMS = copy.deepcopy(md.MENU_ITEMS)


CATS = copy.deepcopy(md.CATEGORIES)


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


@staff_required("Manager")
def menu(request):
    ctx = _ctx(request, "menu", categories_all=CATS, tab=request.GET.get("tab", "items"), **_items_ctx(request), **_cats_ctx())
    return render(request, "staff/manage/menu.html", ctx)


@staff_required("Manager")
def items_partial(request):
    return render(request, "staff/manage/partials/items_table.html", _items_ctx(request))


@staff_required("Manager")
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


@staff_required("Manager")
def item_save(request):
    if request.method == "POST":
        pk = request.POST.get("id")
        data = {"name": request.POST.get("name", "").strip(), "category_id": int(request.POST.get("category_id") or 1),
                "price": int(request.POST.get("price") or 0), "description": request.POST.get("description", ""),
                "is_available": bool(request.POST.get("is_available"))}
        if pk:
            for it in ITEMS:
                if it["id"] == int(pk):
                    it.update(data)
        elif data["name"] and data["price"] > 0:
            ITEMS.append({"id": max(i["id"] for i in ITEMS) + 1, "is_active": True, "icon": "bi-cup-hot-fill", **data})
    return render(request, "staff/manage/partials/items_table.html", _items_ctx(request))


@staff_required("Manager")
def categories_partial(request):
    return render(request, "staff/manage/partials/categories_table.html", _cats_ctx())


@staff_required("Manager")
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


@staff_required("Manager")
def category_toggle(request, pk):
    if request.method == "POST":
        for c in CATS:
            if c["id"] == pk:
                c["is_active"] = not c["is_active"]
    return render(request, "staff/manage/partials/categories_table.html", _cats_ctx())
