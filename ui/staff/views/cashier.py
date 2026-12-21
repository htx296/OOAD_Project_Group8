"""Cashier page: cash payments (UC11)."""
from django.shortcuts import render
from django.views.decorators.http import require_POST

from config.nav import staff_context
from staff.services import cashier as cashier_rules
from staff.auth import staff_required
from staff.views.common import _badges


def _cashier_ctx(request=None):
    q = (request.GET.get("q", "") if request is not None else "").strip()
    return cashier_rules.get_cashier_context(q)


@staff_required("Cashier", "Manager")
def cashier(request):
    return render(request, "staff/cashier.html", staff_context(request, "cashier", badges=_badges(request.staff_user), **_cashier_ctx(request)))


@staff_required("Cashier", "Manager")
def cashier_partial(request):
    return render(request, "staff/partials/cashier_body.html", _cashier_ctx(request))


@require_POST
@staff_required("Cashier", "Manager")
def cashier_confirm(request, order_id):
    ok, message = cashier_rules.confirm_cash_payment(order_id, request.staff_user)
    return render(
        request,
        "staff/partials/cashier_body.html",
        {
            **_cashier_ctx(request),
            "flash": message,
            "flash_type": "success" if ok else "danger",
        },
    )
