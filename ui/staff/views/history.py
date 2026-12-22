"""Orders & Transactions (UC12)."""
import json
from urllib.parse import urlencode

from django.contrib import messages
from django.http import Http404, HttpResponse, QueryDict
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from config.nav import staff_context
from staff.auth import staff_required
from staff.models import RoleName
from staff.services import history as history_rules
from staff.views.common import _badges


def _history_params(params):
    fields = (*history_rules.FILTER_FIELDS, "page")
    return {field: params[field] for field in fields if field in params and params[field]}


def _history_url(params):
    query = urlencode(params)
    return reverse("staff:history") + (f"?{query}" if query else "")


def _release_values(params, visit, unpaid_ids):
    """What a Release table button sends: the visit and the unpaid orders the Cashier saw."""
    return json.dumps({"qs": urlencode(params), "visit": visit, "confirmed": ",".join(map(str, unpaid_ids))})


def _history_context(params):
    context = history_rules.get_history_orders(params)
    context["history_qs"] = urlencode(params)
    for order in context["orders"]:
        if order["table_locked"]:
            order["release_values"] = _release_values(params, order["visit"], order["unpaid_ids"])
    for table in context.get("locked_tables", []):
        table["release_values"] = _release_values(params, table["visit"], table["unpaid_ids"])
    if context["errors"]:
        return context

    page = context["page_obj"]
    if page.has_previous():
        context["previous_url"] = _history_url({**params, "page": page.previous_page_number()})
    if page.has_next():
        context["next_url"] = _history_url({**params, "page": page.next_page_number()})
    if context["refresh"]:
        # Only what the user chose: without a chosen date the list moves on to the new day after midnight.
        context["refresh_url"] = reverse("staff:history_partial") + "?" + urlencode({"page": "1", **params})
    return context


@staff_required("Cashier", "Manager")
def history(request):
    context = _history_context(_history_params(request.GET))
    return render(
        request,
        "staff/history.html",
        staff_context(request, "history", badges=_badges(request.staff_user), **context),
    )


@staff_required("Cashier", "Manager")
def history_partial(request):
    return render(request, "staff/partials/history_body.html", _history_context(_history_params(request.GET)))


@require_POST
@staff_required("Cashier", "Manager")
def release_table(request, table_id):
    params = _history_params(QueryDict(request.POST.get("qs", "").lstrip("?")))
    result = history_rules.release_table_lock(
        table_id, visit=request.POST.get("visit", ""), confirmed=request.POST.get("confirmed", ""),
    )
    if result is None:
        raise Http404
    is_htmx = request.headers.get("HX-Request")
    if not result["released"]:
        warning = {
            "release_warning": True,
            "release_table_id": table_id,
            "release_table_number": result["table_number"],
            "new_visit": result["new_visit"],
            "unpaid_ids": result["unpaid_ids"],
            "release_values": _release_values(params, result["visit"], result["unpaid_ids"]),
        }
        if is_htmx:
            return render(request, "staff/partials/history_body.html", warning)
        context = _history_context(params)
        context.update(warning)
        return render(
            request,
            "staff/history.html",
            staff_context(request, "history", badges=_badges(request.staff_user), **context),
        )
    number = result["table_number"]
    messages.success(request, f"Table {number} was already released." if result["already_released"]
                     else f"Table {number} released.")
    if is_htmx:
        return HttpResponse(status=204, headers={"HX-Redirect": _history_url(params)})
    return redirect(_history_url(params))


@staff_required("Cashier", "Manager")
def history_detail(request, order_id):
    detail = history_rules.get_order_detail(
        order_id, include_contact=request.staff_user.role.role_name == RoleName.MANAGER,
    )
    if detail is None:
        raise Http404
    detail["history_url"] = _history_url(_history_params(request.GET))
    ctx = staff_context(request, "history", badges=_badges(request.staff_user), **detail)
    return render(request, "staff/history_detail.html", ctx)
