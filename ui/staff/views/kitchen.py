"""Kitchen pages: review (UC07) and preparation (UC08)."""
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from config.nav import staff_context
from staff.services import kitchen as kitchen_rules
from staff.auth import staff_required
from staff.views.common import _badges


def _queue_ctx(request, **extra):
    return {"orders": kitchen_rules.get_pending_orders(), **extra}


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
    ok, message = kitchen_rules.confirm_order(order_id)
    return render(
        request,
        "staff/partials/queue_list.html",
        _queue_ctx(request, flash=message, flash_type="success" if ok else "danger"),
    )


@require_POST
@staff_required("Kitchen")
def kitchen_reject(request):
    try:
        order_id = int(request.POST.get("order_id", ""))
    except ValueError:
        return HttpResponse(status=400)  # the form always sends a number, so this is a bad request
    ok, message = kitchen_rules.reject_order(order_id, request.POST.get("reason", ""))
    return render(
        request,
        "staff/partials/queue_list.html",
        _queue_ctx(request, flash=message, flash_type="success" if ok else "danger"),
    )


def _prep_ctx(request=None):
    return kitchen_rules.get_prep_board()


@staff_required("Kitchen")
def kitchen_prep(request):
    return render(request, "staff/kitchen_prep.html", staff_context(request, "preparation", badges=_badges(request.staff_user), **_prep_ctx(request)))


@staff_required("Kitchen")
def kitchen_prep_partial(request):
    return render(request, "staff/partials/prep_board.html", _prep_ctx(request))


@require_POST
@staff_required("Kitchen")
def kitchen_prep_advance(request, order_id):
    ok, flash = kitchen_rules.advance_preparation(order_id, request.POST.get("expected", ""))
    return render(
        request,
        "staff/partials/prep_board.html",
        {**_prep_ctx(), "flash": flash, "flash_type": "success" if ok else "danger"},
    )
