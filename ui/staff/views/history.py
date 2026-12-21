"""Orders & Transactions (UC12)."""
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from config.nav import staff_context
from staff.services import history as history_rules
from staff.auth import staff_required
from staff.views.common import _badges


@require_POST
@staff_required("Cashier", "Manager")
def release_table(request, table_id):
    """UC12 'Release table': close active table_sessions and reset table status to Available."""
    history_rules.release_table_lock(table_id)
    qs = request.POST.get("qs", "").lstrip("?")
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("staff:history") + (f"?{qs}" if qs else "")
    return resp


@staff_required("Cashier", "Manager")
def history(request):
    # TODO Phase 2 (BL-08): bộ lọc khoảng ngày nâng cao toàn bộ lịch sử
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    method = request.GET.get("method", "").strip()
    rows = history_rules.get_today_history_orders(q=q, status=status, method=method)
    today_iso = timezone.localdate().isoformat()
    ctx = staff_context(
        request,
        "history",
        badges=_badges(request.staff_user),
        orders=rows,
        total_rows=len(rows),
        today_iso=today_iso,
        statuses=["Pending", "Awaiting Payment", "Paid", "Preparing", "Ready", "Served", "Rejected", "Cancelled"],
        methods=["Cash", "Bank card", "E-wallet"],
        f=request.GET,
        demo_empty=False,
        filtered=any((q, status, method)),
    )
    return render(request, "staff/history.html", ctx)


@staff_required("Cashier", "Manager")
def history_detail(request, order_id):
    from django.http import Http404
    detail = history_rules.get_order_detail(order_id)
    if not detail:
        raise Http404
    ctx = staff_context(request, "history", badges=_badges(request.staff_user), **detail)
    return render(request, "staff/history_detail.html", ctx)
