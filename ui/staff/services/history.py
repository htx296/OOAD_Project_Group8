"""Order history and Release table (UC12)."""
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.utils import timezone

from ordering.models import Order, OrderStatus, PaymentMethod, PaymentStatus, Table, TableSession, TableStatus
from staff.services.common import _serialize_order_for_staff


_PAID_STATUSES = {
    OrderStatus.PAID,
    OrderStatus.PREPARING,
    OrderStatus.READY,
    OrderStatus.SERVED,
}


_HISTORY_METHOD_MAP = {
    "Cash": PaymentMethod.CASH,
    "E-wallet": PaymentMethod.EWALLET,
    "Bank card": PaymentMethod.BANK_CARD,
}


def get_today_history_orders(q: str = "", status: str = "", method: str = "") -> list[dict]:
    """Minimal DB-backed order list for today with table lock status (MVP-12).

    TODO Phase 2 (BL-08): bộ lọc khoảng ngày nâng cao toàn bộ lịch sử & history_detail DB.
    """
    now = timezone.now()
    today = timezone.localdate()
    cutoff = now - timedelta(minutes=settings.TABLE_LOCK_TIMEOUT_MINUTES)

    locked_table_ids = set(
        TableSession.objects.filter(
            is_active=True,
            last_activity__gt=cutoff,
        ).values_list("table_id", flat=True)
    )

    qs = (
        Order.objects.select_related("table", "payment", "service_event__waiter")
        .prefetch_related("items")
        .filter(created_at__date=today)
        .order_by("-created_at", "-order_id")
    )
    if status:
        qs = qs.filter(status=status)
    db_method = _HISTORY_METHOD_MAP.get(method)
    if db_method:
        qs = qs.filter(payment__method=db_method)

    q_clean = (q or "").strip().lstrip("#")
    rows = []
    marked_tables: set[int] = set()
    for order in qs:
        if q_clean and q_clean not in str(order.order_id):
            continue
        payment_method = ""
        try:
            if order.payment:
                payment_method = order.payment.get_method_display()
        except ObjectDoesNotExist:
            pass
        is_locked = False
        if order.table_id in locked_table_ids and order.table_id not in marked_tables:
            is_locked = True
            marked_tables.add(order.table_id)
        data = _serialize_order_for_staff(order)
        data.update(
            {
                "when": data["created"],
                "payment_method": payment_method,
                "table_locked": is_locked,
                "unpaid": order.status not in _PAID_STATUSES,
            }
        )
        rows.append(data)
    return rows


def release_table_lock(table_id: int) -> tuple[bool, int]:
    """Close all active sessions for a table and mark it Available atomically."""
    with transaction.atomic():
        table = Table.objects.select_for_update().filter(table_id=table_id).first()
        if not table:
            return False, 0
        now = timezone.now()
        closed = TableSession.objects.filter(table=table, is_active=True).update(
            is_active=False,
            locked_by=None,
            ended_at=now,
        )
        if table.status != TableStatus.INACTIVE:
            table.status = TableStatus.AVAILABLE
            table.save(update_fields=["status"])
        return True, closed


def _fmt_hhmm(dt) -> str:
    return timezone.localtime(dt).strftime("%H:%M") if dt else ""


def get_order_detail(order_id: int) -> dict | None:
    """Return DB-backed order detail, payment record, and timestamped timeline."""
    order = (
        Order.objects.select_related("table", "payment__confirmed_by_staff", "service_event__waiter")
        .prefetch_related("items")
        .filter(order_id=order_id)
        .first()
    )
    if not order:
        return None

    data = _serialize_order_for_staff(order)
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

    payment_obj = None
    try:
        payment_obj = order.payment
    except ObjectDoesNotExist:
        pass

    if payment_obj:
        if payment_obj.status == PaymentStatus.SUCCESS:
            ref = payment_obj.transaction_ref or (
                f"Cashier: {payment_obj.confirmed_by_staff.full_name}"
                if payment_obj.confirmed_by_staff_id
                else "Cashier counter"
            )
            pay_status = "Paid"
        elif payment_obj.status == PaymentStatus.CANCELLED:
            ref = payment_obj.transaction_ref or "—"
            pay_status = "Cancelled / expired"
        else:
            ref = payment_obj.transaction_ref or "Awaiting cashier counter"
            pay_status = "Pending"
        payment = {
            "method": payment_obj.get_method_display(),
            "amount": payment_obj.amount,
            "status": pay_status,
            "ref": ref,
        }
    else:
        payment = {
            "method": "—",
            "amount": order.total_amount,
            "status": "Cancelled / expired" if order.status == OrderStatus.CANCELLED else "Not paid",
            "ref": "—",
        }

    timeline = [{"status": OrderStatus.PENDING, "note": "Order submitted by customer", "time": _fmt_hhmm(order.created_at)}]
    if order.confirmed_at:
        timeline.append({"status": OrderStatus.AWAITING_PAYMENT, "note": "Confirmed by Kitchen", "time": _fmt_hhmm(order.confirmed_at)})
    if order.status == OrderStatus.REJECTED:
        timeline.append({"status": OrderStatus.REJECTED, "note": f"Rejected by Kitchen — {data['reason']}", "time": ""})
    elif order.status == OrderStatus.CANCELLED:
        timeline.append({"status": OrderStatus.CANCELLED, "note": f"System — {data['reason']}", "time": ""})
    else:
        if payment_obj and payment_obj.status == PaymentStatus.SUCCESS and payment_obj.paid_at:
            timeline.append({"status": OrderStatus.PAID, "note": f"Payment received ({payment['method']})", "time": _fmt_hhmm(payment_obj.paid_at)})
        if order.preparing_at:
            timeline.append({"status": OrderStatus.PREPARING, "note": "Kitchen started preparing", "time": _fmt_hhmm(order.preparing_at)})
        if order.ready_at:
            waiter_label = data["waiter"] if data["waiter"] != "Unassigned" else "unassigned waiter"
            timeline.append({"status": OrderStatus.READY, "note": f"Ready — assigned to {waiter_label}", "time": _fmt_hhmm(order.ready_at)})
        if order.served_at:
            waiter_label = data["waiter"] if data["waiter"] != "Unassigned" else "waiter"
            timeline.append({"status": OrderStatus.SERVED, "note": f"Served by {waiter_label}", "time": _fmt_hhmm(order.served_at)})

    return {"o": data, "lines": lines, "payment": payment, "timeline": timeline}
