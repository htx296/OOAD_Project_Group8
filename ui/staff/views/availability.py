"""Kitchen page: Available / Sold Out (UC09)."""
import copy

from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from config import mock_data as md
from config.nav import staff_context
from staff.auth import staff_required
from staff.views.common import _badges


ITEMS = {i["id"]: dict(i) for i in copy.deepcopy(md.MENU_ITEMS)}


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
