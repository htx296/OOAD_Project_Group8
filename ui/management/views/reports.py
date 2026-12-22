"""Sales report views (UC15 — V_SalesReportPage)."""
from django.shortcuts import render

from management.services.reports import PRESETS, get_report_context
from management.views.common import _ctx
from staff.auth import staff_required


@staff_required("Manager")
def reports(request):
    return render(
        request,
        "staff/manage/reports.html",
        _ctx(request, "reports", presets=PRESETS, **get_report_context(request.GET)),
    )


@staff_required("Manager")
def reports_partial(request):
    return render(
        request,
        "staff/manage/partials/report_body.html",
        get_report_context(request.GET),
    )
