"""Waiter page (UC10)."""
from django.shortcuts import render
from django.views.decorators.http import require_POST

from staff.services import waiter as waiter_rules
from staff.auth import staff_required


def _waiter_ctx(request):
    return waiter_rules.get_waiter_tasks(request.staff_user)


@staff_required("Waiter")
def waiter_tasks(request):
    return render(request, "staff/waiter_tasks.html", _waiter_ctx(request))


@staff_required("Waiter")
def waiter_tasks_partial(request):
    return render(request, "staff/partials/waiter_list.html", _waiter_ctx(request))


@require_POST
@staff_required("Waiter")
def waiter_serve(request, order_id):
    ok, flash = waiter_rules.confirm_served(order_id, request.staff_user)
    return render(
        request,
        "staff/partials/waiter_list.html",
        {**_waiter_ctx(request), "flash": flash, "flash_type": "success" if ok else "danger"},
    )
