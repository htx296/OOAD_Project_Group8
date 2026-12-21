"""Sales report (UC15)."""
from datetime import date, timedelta
import csv
import random

from django.http import HttpResponse
from django.shortcuts import render

from config import mock_data as md
from management.views.common import _ctx
from staff.auth import staff_required


def _daily_30():
    """30-day series ending 19/12: 23 synthetic days + the 7 real ones from mock_data."""
    rnd = random.Random(7)
    end = date(2026, 12, 19)
    real = {(end - timedelta(days=6 - i)): v for i, (_, v) in enumerate(md.SALES_DAILY)}
    out = []
    for n in range(29, -1, -1):
        d = end - timedelta(days=n)
        out.append((d, real.get(d) or int(rnd.uniform(2.8e6, 5.0e6) / 10000) * 10000))
    return out


def _report_ctx(request):
    p = request.GET
    preset = p.get("preset", "7")
    end = date(2026, 12, 19)
    if preset == "custom" and p.get("from") and p.get("to"):
        start, end = date.fromisoformat(p["from"]), date.fromisoformat(p["to"])
    else:
        start = end - timedelta(days={"today": 0, "7": 6, "30": 29}.get(preset, 6))
    series = [(d, v) for d, v in _daily_30() if start <= d <= end] or [(end, 0)]
    total = sum(v for _, v in series)
    base_total = sum(v for _, v in md.SALES_DAILY)
    ratio = total / base_total
    orders = round(md.REPORT_ORDERS["orders"] * ratio)
    served = round(md.REPORT_ORDERS["served"] * ratio)
    top = [(n, round(q * ratio), round(r * ratio)) for n, q, r in md.TOP_ITEMS]
    maxq = max(q for _, q, _ in top) or 1
    return {
        "preset": preset, "from_iso": start.isoformat(), "to_iso": end.isoformat(),
        "range_label": f"{start:%d/%m/%Y} – {end:%d/%m/%Y}",
        "labels": [f"{d:%d/%m}" for d, _ in series], "values": [v for _, v in series],
        "total": total, "orders": orders, "served": served, "aov": round(total / orders / 1000) * 1000 if orders else 0,
        "top_item": top[0][0], "top_sub": f"{top[0][1]} units sold", "top": [{"name": n, "qty": q, "revenue": r, "pct": round(q * 100 / maxq)} for n, q, r in top],
    }


@staff_required("Manager")
def reports(request):
    return render(request, "staff/manage/reports.html", _ctx(
        request, "reports", presets=[("today", "Today"), ("7", "7 days"), ("30", "30 days"), ("custom", "Custom")], **_report_ctx(request)))


@staff_required("Manager")
def reports_partial(request):
    return render(request, "staff/manage/partials/report_body.html", _report_ctx(request))


@staff_required("Manager")
def reports_export(request):
    c = _report_ctx(request)
    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = 'attachment; filename="sales_report.csv"'
    w = csv.writer(resp)
    w.writerow(["date", "revenue_vnd"])
    w.writerows(zip(c["labels"], c["values"]))
    return resp
