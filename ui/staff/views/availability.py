"""Kitchen page: Available / Sold Out (UC09). The rules live in staff/services/availability.py."""
from django.http import HttpResponse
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
    if item is None:
        return HttpResponse("Item not found", status=404)
    return render(request, "staff/partials/availability_card.html", {"i": item})
