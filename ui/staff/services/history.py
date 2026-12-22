"""Order history and Release table (UC12)."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import CharField, OuterRef, Subquery
from django.db.models.functions import Cast
from django.utils import timezone

from ordering.models import Order, OrderStatus, PaymentMethod, PaymentStatus, Table, TableSession, TableStatus
from staff.services.common import _serialize_order_for_staff


FILTER_FIELDS = ("date_from", "date_to", "q", "table", "status", "method")
_METHODS = {label: value for value, label in PaymentMethod.choices}
_UNPAID = (OrderStatus.PENDING, OrderStatus.AWAITING_PAYMENT)


def _parse_day(value):
    """The date written as YYYY-MM-DD, or None if it is not a usable date."""
    try:
        day = date.fromisoformat(value)
    except ValueError:
        return None
    return day if day.isoformat() == value and 2000 <= day.year <= 2100 else None


def _parse_dates(filters, errors):
    dates = {}
    for field, label in (("date_from", "From"), ("date_to", "To")):
        day = _parse_day(filters[field])
        if day:
            dates[field] = day
        else:
            errors[field] = f"Enter a valid {label} date in YYYY-MM-DD format."
    if len(dates) == 2 and dates["date_from"] > dates["date_to"]:
        errors["range"] = "The From date must be on or before the To date."
    return dates


def _date_range(orders, first, last):
    """Orders created from the start of the first day to the end of the last day, in local time."""
    # Compare timestamps directly so MySQL does not need time zone tables.
    start = timezone.make_aware(datetime.combine(first, time.min))
    end = timezone.make_aware(datetime.combine(last + timedelta(days=1), time.min))
    return orders.filter(created_at__gte=start, created_at__lt=end)


def _order_number(filters):
    return filters["q"].strip().lstrip("#")


def _table_text(filters):
    table = filters["table"].strip()
    return table[6:].strip() if table.lower().startswith("table ") else table


def _filter_table(rows, filters):
    """Filter rows that have a `table` (orders, visits) by the Table box."""
    table = _table_text(filters)
    if not table:
        return rows
    if table.isascii() and table.isdecimal():
        number = table.lstrip("0") or "0"
        return rows.filter(table__table_number__regex=rf"^0*{number}$")
    return rows.filter(table__table_number__iexact=table)


def _filter_orders(orders, filters, status, method):
    q = _order_number(filters)
    if q:
        orders = orders.alias(order_number=Cast("order_id", CharField())).filter(order_number__contains=q)
    orders = _filter_table(orders, filters)
    if status:
        orders = orders.filter(status=status)
    if method:
        orders = orders.filter(payment__method=method)
    return orders


def _locked_visits(now):
    cutoff = now - timedelta(minutes=settings.TABLE_LOCK_TIMEOUT_MINUTES)
    return TableSession.objects.filter(is_active=True, last_activity__gt=cutoff)


def _visit_mark(visit):
    """Says which visit a button belongs to. The visit's id is the customer's cookie, so never show that."""
    return visit.started_at.isoformat()


def _unpaid_orders(visit_ids):
    return (
        Order.objects.filter(table_session_id__in=visit_ids, status__in=_UNPAID)
        .order_by("order_id")
        .values_list("table_session_id", "order_id")
    )


def _lock_warnings(page, now):
    candidates = {order.table_id for order in page if getattr(order, "newest_today_id", None) == order.pk}
    if not candidates:
        return {}
    visits = {visit.pk: visit for visit in _locked_visits(now).filter(table_id__in=candidates)}
    warnings = {visit.table_id: {"visit": _visit_mark(visit), "unpaid_ids": []} for visit in visits.values()}
    for visit_id, order_id in _unpaid_orders(visits):
        warnings[visits[visit_id].table_id]["unpaid_ids"].append(order_id)
    return warnings


def _locked_tables_without_row(listed_today, filters, status, method, now):
    """Locked tables with no order of today in the list: they still need a Release table button.

    With a table filter only that table is shown. The other filters ask about orders, so without a
    table filter the block is left out when one of them is set.
    """
    locked = _locked_visits(now)
    if _table_text(filters):
        locked = _filter_table(locked, filters)
    elif status or method or _order_number(filters):
        return []
    visits = {
        visit.pk: visit
        for visit in locked
        .exclude(table_id__in=listed_today.values("table_id"))
        .select_related("table")
        .order_by("table__table_number", "started_at")
    }
    tables = {
        visit.table_id: {
            "table": visit.table.table_number, "table_id": visit.table_id,
            "visit": _visit_mark(visit), "unpaid_ids": [],
        }
        for visit in visits.values()
    }
    for visit_id, order_id in _unpaid_orders(visits):
        tables[visits[visit_id].table_id]["unpaid_ids"].append(order_id)
    return list(tables.values())


def get_history_orders(params) -> dict:
    """Validate the filters and return one page of matching orders."""
    now = timezone.now()
    today = timezone.localdate(now)
    today_iso = today.isoformat()
    filters = {field: params.get(field, "") for field in FILTER_FIELDS}
    filters["date_to"] = filters["date_to"] or today_iso
    if not filters["date_from"]:
        # Only "To" was chosen: a past day must not clash with the default "From" of today.
        # An unusable "To" is reported on its own, not copied into "From".
        filters["date_from"] = min(today, _parse_day(filters["date_to"]) or today).isoformat()
    errors = {}
    dates = _parse_dates(filters, errors)
    status = filters["status"].strip()
    method_input = filters["method"].strip()
    method = _METHODS.get(method_input, method_input)
    if status and status not in OrderStatus.values:
        errors["status"] = "Choose a valid order status."
    if method and method not in PaymentMethod.values:
        errors["method"] = "Choose a valid payment method."

    context = {
        "f": filters,
        "today_iso": today_iso,
        "statuses": OrderStatus.values,
        "methods": _METHODS,
        "table_numbers": sorted(
            Table.objects.values_list("table_number", flat=True), key=lambda n: (len(n), n),
        ),
        "errors": errors,
        "filtered": any(params.get(field) for field in FILTER_FIELDS),
        "orders": [],
        "total_rows": 0,
        "refresh": False,
    }
    if errors:
        return context

    first, last = dates["date_from"], dates["date_to"]
    refresh = first <= today <= last
    orders = _date_range(Order.objects.order_by("-created_at", "-order_id"), first, last)
    orders = _filter_orders(orders, filters, status, method)
    if refresh:
        # Find the newest match across pages so a table has only one release button.
        newest_today = _date_range(orders.filter(table_id=OuterRef("table_id")), today, today)
        orders = orders.annotate(newest_today_id=Subquery(newest_today.values("pk")[:1]))
    page = Paginator(orders.select_related("table", "payment"), 50).get_page(params.get("page", 1))
    warnings = _lock_warnings(page, now)
    for order in page:
        created = timezone.localtime(order.created_at)
        payment = getattr(order, "payment", None)
        locked = order.table_id in warnings and order.newest_today_id == order.pk
        context["orders"].append({
            "id": order.pk,
            "table": order.table.table_number,
            "table_id": order.table_id,
            "status": order.status,
            "payment_method": payment.get_method_display() if payment else "",
            "total": order.total_amount,
            "when": created.strftime("%H:%M" if created.date() == today else "%d/%m %H:%M"),
            "table_locked": locked,
            "unpaid_ids": warnings[order.table_id]["unpaid_ids"] if locked else [],
            "visit": warnings[order.table_id]["visit"] if locked else "",
        })
    if refresh:
        context["locked_tables"] = _locked_tables_without_row(
            _date_range(orders, today, today), filters, status, method, now,
        )
    context.update(page_obj=page, total_rows=page.paginator.count, refresh=refresh)
    return context


def release_table_lock(table_id: int, *, visit: str = "", confirmed: str = "") -> dict | None:
    """Release the table, or say why the Cashier must confirm first.

    visit and confirmed come from the button: which visit it showed, and which unpaid orders it named ("12,13").
    """
    with transaction.atomic():
        # Scanning and submitting lock this row first too, so nothing changes while we check.
        table = Table.objects.select_for_update().filter(pk=table_id).first()
        if not table:
            return None
        now = timezone.now()
        current = list(_locked_visits(now).filter(table=table))
        result = {"table_number": table.table_number, "released": False}
        if current:
            unpaid_ids = [order_id for _, order_id in _unpaid_orders([v.pk for v in current])]
            new_visit = bool(visit) and visit != _visit_mark(current[0])
            not_named = {str(order_id) for order_id in unpaid_ids} - set(confirmed.split(","))
            if new_visit or not_named:
                return {**result, "visit": _visit_mark(current[0]), "new_visit": new_visit, "unpaid_ids": unpaid_ids}

        result["already_released"] = not current
        TableSession.objects.filter(table=table, is_active=True).update(
            is_active=False,
            locked_by=None,
            ended_at=now,
        )
        if table.status != TableStatus.INACTIVE:
            table.status = TableStatus.AVAILABLE
            table.save(update_fields=["status"])
        return {**result, "released": True}


def _fmt_hhmm(dt) -> str:
    return timezone.localtime(dt).strftime("%H:%M")


def get_order_detail(order_id: int, *, include_contact: bool = False) -> dict | None:
    """Return the order detail, payment record, and timestamped timeline."""
    orders = Order.objects.select_related("table", "payment__confirmed_by_staff", "service_event__waiter")
    if include_contact:
        orders = orders.select_related("table_session")
    order = orders.prefetch_related("items").filter(pk=order_id).first()
    if not order:
        return None

    data = _serialize_order_for_staff(order)
    data["date"] = timezone.localdate(order.created_at)
    data["reason"] = order.rejection_reason or ""
    if order.status == OrderStatus.CANCELLED and not data["reason"]:
        data["reason"] = "Payment deadline expired"

    lines = [
        {
            "name": li.item_name_snapshot,
            "qty": li.quantity,
            "note": li.notes or "",
            "unit": li.unit_price_snapshot,
            "subtotal": li.subtotal,
        }
        for li in order.items.all()
    ]

    payment_obj = getattr(order, "payment", None)
    payment = {"method": "—", "amount": order.total_amount, "status": "Not paid", "ref": "—"}
    if payment_obj:
        paid = payment_obj.status == PaymentStatus.SUCCESS
        payment.update(
            method=payment_obj.get_method_display(),
            amount=payment_obj.amount,
            status="Paid" if paid else payment_obj.status,
            ref=payment_obj.transaction_ref or "—",
        )
        if paid and payment_obj.method == PaymentMethod.CASH and payment_obj.confirmed_by_staff:
            payment["confirmed_by"] = payment_obj.confirmed_by_staff.full_name
    elif order.status == OrderStatus.CANCELLED:
        payment["status"] = "Cancelled"

    waiter = data["waiter"]
    ready_note = "Ready for service" if waiter == "Unassigned" else f"Ready — assigned to {waiter}"
    served_note = "Served by waiter" if waiter == "Unassigned" else f"Served by {waiter}"
    events = [
        (order.created_at, OrderStatus.PENDING, "Order submitted by customer"),
        (order.confirmed_at, OrderStatus.AWAITING_PAYMENT, "Confirmed by Kitchen"),
        (payment_obj.paid_at if payment_obj else None, OrderStatus.PAID, f"Payment received ({payment['method']})"),
        (order.preparing_at, OrderStatus.PREPARING, "Kitchen started preparing"),
        (order.ready_at, OrderStatus.READY, ready_note),
        (order.served_at, OrderStatus.SERVED, served_note),
    ]
    timeline = [
        {"status": status, "note": note, "time": _fmt_hhmm(dt)}
        for dt, status, note in events
        if dt is not None
    ]
    # The database does not store when an order was rejected or cancelled.
    if order.status == OrderStatus.REJECTED:
        timeline.append({"status": order.status, "note": f"Rejected by Kitchen: {data['reason']}", "time": ""})
    elif order.status == OrderStatus.CANCELLED:
        timeline.append({"status": order.status, "note": f"Cancelled: {data['reason']}", "time": ""})

    detail = {"o": data, "lines": lines, "payment": payment, "timeline": timeline}
    if include_contact:
        detail.update(
            contact_name=order.table_session.contact_name,
            contact_phone=order.table_session.contact_phone,
        )
    return detail
