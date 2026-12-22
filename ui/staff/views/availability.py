"""Kitchen page: Available / Sold Out (UC09). The rules live in staff/services/availability.py."""
from django.shortcuts import render
from django.views.decorators.http import require_POST

from config.nav import staff_context
from staff.auth import staff_required
from staff.services import availability as rules
from staff.views.common import _badges


@staff_required("Kitchen")
def availability(request):
    sold_out_count, total_count = rules.get_counts()
    ctx = staff_context(
        request, "availability", badges=_badges(request.staff_user),
        items=rules.list_items(request.GET.get("q", ""), request.GET.get("cat", "")),
        categories=rules.list_categories(),
        sold_out_count=sold_out_count, total_count=total_count,
        f=request.GET,  # keeps the search box and drop-down filled in
    )
    return render(request, "staff/availability.html", ctx)


@staff_required("Kitchen")
def availability_list(request):
    # HTMX asks for this part while the Kitchen types in the search box.
    items = rules.list_items(request.GET.get("q", ""), request.GET.get("cat", ""))
    return render(request, "staff/partials/availability_list.html", {"items": items})


@require_POST  # a state change must never happen on GET (CSRF token is checked by Django)
@staff_required("Kitchen")
def availability_toggle(request, item_id):
    # An unchecked checkbox sends nothing, so only "on" means Available.
    item = rules.set_availability(item_id, request.POST.get("available") == "on")
    sold_out_count, _total = rules.get_counts()
    ctx = {"i": item, "sold_out_count": sold_out_count}
    if item is None:
        # UC09 A1: the Manager hid the item. Reject the change and send the list again.
        ctx.update(
            items=rules.list_items(request.POST.get("q", ""), request.POST.get("cat", "")),
            flash="That item is no longer on the menu, so nothing was changed. The list is up to date now.",
            flash_type="danger",
        )
    response = render(request, "staff/partials/availability_result.html", ctx)
    if item is None:
        response["HX-Retarget"] = "#avail-list"
        response["HX-Reswap"] = "innerHTML"
    return response
