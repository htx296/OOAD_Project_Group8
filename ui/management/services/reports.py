"""Sales report rules (UC15 — C_ReportController / M_SalesReport)."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone

from ordering.models import Order, OrderItem, OrderStatus, Payment, PaymentStatus

ZERO_AMOUNT = Decimal("0.00")

PRESETS = [
    ("today", "Today"),
    ("7", "7 days"),
    ("30", "30 days"),
    ("custom", "Custom"),
]
_PRESET_DAYS = {"today": 0, "7": 6, "30": 29}

# Limits of a custom period: one bar per day is drawn, and date arithmetic must not overflow.
MIN_REPORT_DATE = date(2000, 1, 1)
MAX_REPORT_DATE = date(2100, 12, 31)
MAX_RANGE_DAYS = 366
TOP_ITEMS_LIMIT = 5

STATUS_ORDER = [
    OrderStatus.PENDING,
    OrderStatus.AWAITING_PAYMENT,
    OrderStatus.PAID,
    OrderStatus.PREPARING,
    OrderStatus.READY,
    OrderStatus.SERVED,
    OrderStatus.REJECTED,
    OrderStatus.CANCELLED,
]


@dataclass(frozen=True)
class DateRangeResult:
    preset: str
    start_date: date | None
    end_date: date | None
    from_raw: str
    to_raw: str
    error: str | None = None


def parse_date_range(params, today: date | None = None) -> DateRangeResult:
    """Validate and resolve preset or custom start/end dates (UC15 step 2 & A1)."""
    today = today or timezone.localdate()
    raw_preset = (params.get("preset") or "").strip()
    raw_from = (params.get("from") or "").strip()
    raw_to = (params.get("to") or "").strip()

    if not raw_preset:
        if raw_from or raw_to:
            raw_preset = "custom"
        else:
            raw_preset = "7"

    if raw_preset in _PRESET_DAYS:
        end_date = today
        start_date = today - timedelta(days=_PRESET_DAYS[raw_preset])
        return DateRangeResult(
            preset=raw_preset,
            start_date=start_date,
            end_date=end_date,
            from_raw=start_date.isoformat(),
            to_raw=end_date.isoformat(),
        )

    if raw_preset == "custom":
        if not raw_from or not raw_to:
            return DateRangeResult(
                preset="custom",
                start_date=None,
                end_date=None,
                from_raw=raw_from,
                to_raw=raw_to,
                error="Please select both a start date and an end date.",
            )
        try:
            start_date = date.fromisoformat(raw_from)
            end_date = date.fromisoformat(raw_to)
        except ValueError:
            return DateRangeResult(
                preset="custom",
                start_date=None,
                end_date=None,
                from_raw=raw_from,
                to_raw=raw_to,
                error="Invalid date format. Please select valid start and end dates.",
            )
        if start_date < MIN_REPORT_DATE or end_date > MAX_REPORT_DATE:
            error = (f"Dates must be between {MIN_REPORT_DATE:%d/%m/%Y} and {MAX_REPORT_DATE:%d/%m/%Y}. "
                     "Please select a valid period.")
        elif start_date > end_date:
            error = "Start date must be on or before end date. Please select a valid period."
        elif (end_date - start_date).days + 1 > MAX_RANGE_DAYS:
            error = f"The period can be at most {MAX_RANGE_DAYS} days. Please select a shorter period."
        else:
            error = None
        if error:
            return DateRangeResult(
                preset="custom",
                start_date=None,
                end_date=None,
                from_raw=raw_from,
                to_raw=raw_to,
                error=error,
            )
        return DateRangeResult(
            preset="custom",
            start_date=start_date,
            end_date=end_date,
            from_raw=start_date.isoformat(),
            to_raw=end_date.isoformat(),
        )

    return DateRangeResult(
        preset=raw_preset,
        start_date=None,
        end_date=None,
        from_raw=raw_from,
        to_raw=raw_to,
        error="Invalid reporting period selected. Please choose a valid period.",
    )


def _local_day_bounds(start_date: date, end_date: date) -> tuple[datetime, datetime]:
    """Build timezone-aware [start, end) boundaries in Python so MySQL needs no timezone tables."""
    tz = timezone.get_current_timezone()
    start_dt = timezone.make_aware(datetime.combine(start_date, time.min), tz)
    end_dt = timezone.make_aware(datetime.combine(end_date + timedelta(days=1), time.min), tz)
    return start_dt, end_dt


def _to_chart_number(amount: Decimal) -> int | float:
    return int(amount) if amount == amount.to_integral_value() else float(amount)


def generate_sales_report(start_date: date, end_date: date) -> dict:
    """Compile real UC15 metrics for orders created between start_date and end_date (inclusive).

    Rules (docs/06_team_tasks.md §4 & §8, report §3.2 UC15):
    - Group by orders.created_at using Python local-day bounds.
    - Total revenue, daily revenue and best sellers count ONLY orders with a Success payment.
    - Rejected, Cancelled and unpaid orders are excluded from revenue and best sellers.
    - Order counts by status include all orders created in the period.
    """
    tz = timezone.get_current_timezone()
    start_dt, end_dt = _local_day_bounds(start_date, end_date)

    # 1. Order counts by status
    status_rows = (
        Order.objects.filter(created_at__gte=start_dt, created_at__lt=end_dt)
        .values("status")
        .annotate(count=Count("order_id"))
    )
    counts_map = {row["status"]: row["count"] for row in status_rows}
    by_status = [(str(status), counts_map.get(status, 0)) for status in STATUS_ORDER]
    total_orders = sum(count for _, count in by_status)
    served_orders = counts_map.get(OrderStatus.SERVED, 0)

    # 2. Total revenue and daily revenue (Success payments only, bucketed by orders.created_at)
    day_count = (end_date - start_date).days + 1
    daily_map: dict[date, Decimal] = {
        start_date + timedelta(days=offset): ZERO_AMOUNT for offset in range(day_count)
    }
    paid_rows = Payment.objects.filter(
        status=PaymentStatus.SUCCESS,
        order__created_at__gte=start_dt,
        order__created_at__lt=end_dt,
    ).exclude(
        order__status__in=[OrderStatus.REJECTED, OrderStatus.CANCELLED]
    ).values_list("order__created_at", "amount")

    total_revenue = ZERO_AMOUNT
    paid_order_count = 0
    for created_at, amount in paid_rows:
        day = timezone.localtime(created_at, tz).date()
        if day in daily_map:
            daily_map[day] += amount
        total_revenue += amount
        paid_order_count += 1

    label_fmt = "%d/%m" if start_date.year == end_date.year else "%d/%m/%y"
    labels = [day.strftime(label_fmt) for day in daily_map]
    values = [_to_chart_number(amount) for amount in daily_map.values()]

    # 3. Top-selling items (Success payments only, ranked by quantity sold).
    # Grouped by menu item, so a renamed item stays one row under its latest name in the period.
    sold = OrderItem.objects.filter(
        order__created_at__gte=start_dt,
        order__created_at__lt=end_dt,
        order__payment__status=PaymentStatus.SUCCESS,
    ).exclude(order__status__in=[OrderStatus.REJECTED, OrderStatus.CANCELLED])
    top_rows = list(
        sold.values("item_id")
        .annotate(qty=Sum("quantity"), revenue=Sum("subtotal"))
        .order_by("-qty", "-revenue", "item_id")[:TOP_ITEMS_LIMIT]
    )
    max_qty = top_rows[0]["qty"] if top_rows else 1
    top = [
        {
            "name": sold.filter(item_id=row["item_id"])
            .order_by("-order__created_at", "-order_item_id")
            .values_list("item_name_snapshot", flat=True)[0],
            "qty": row["qty"] or 0,
            "revenue": row["revenue"] or ZERO_AMOUNT,
            "pct": round((row["qty"] or 0) * 100 / max_qty) if max_qty else 0,
        }
        for row in top_rows
    ]

    if top:
        top_item = top[0]["name"]
        top_qty = top[0]["qty"]
        top_sub = "1 unit sold" if top_qty == 1 else f"{top_qty} units sold"
    else:
        top_item = "—"
        top_sub = "No paid items"

    return {
        "range_label": f"{start_date:%d/%m/%Y} – {end_date:%d/%m/%Y}",
        "daily_revenue": daily_map,
        "labels": labels,
        "values": values,
        "total": total_revenue,
        "orders": total_orders,
        "served": served_orders,
        "paid_orders": paid_order_count,
        "by_status": by_status,
        "top_item": top_item,
        "top_sub": top_sub,
        "top": top,
        "no_data": total_orders == 0,
        "no_paid_notice": total_orders > 0 and paid_order_count == 0,
    }


def get_report_context(params, today: date | None = None) -> dict:
    """Build template context for V_SalesReportPage (full page or HTMX partial)."""
    dr = parse_date_range(params, today=today)
    base = {
        "preset": dr.preset,
        "from_iso": dr.from_raw,
        "to_iso": dr.to_raw,
        "error": dr.error,
    }
    if dr.error or dr.start_date is None or dr.end_date is None:
        return base
    return {**base, **generate_sales_report(dr.start_date, dr.end_date)}
