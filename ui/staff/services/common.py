"""What several staff screens need: order details for a page, and the numbers in the menu."""
from decimal import Decimal

from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone

from ordering.models import Order, OrderStatus, PaymentMethod, ServiceEvent
from staff.models import StaffAccount


ZERO_AMOUNT = Decimal("0.00")


def _format_mmss(seconds: int) -> str:
    m, s = divmod(max(0, int(seconds)), 60)
    return f"{m:02d}:{s:02d}"


def _serialize_order_for_staff(order: Order) -> dict:
    """Return the dict shape expected by existing staff partials."""
    now = timezone.now()
    local_created = timezone.localtime(order.created_at)
    items = [(li.item_name_snapshot, li.quantity, li.notes or "") for li in order.items.all()]
    item_count = sum(qty for _, qty, _ in items)

    deadline_secs = 0
    if order.payment_deadline:
        deadline_secs = max(0, int((order.payment_deadline - now).total_seconds()))

    ready_ago = 0
    if order.ready_at:
        ready_ago = max(0, int((now - order.ready_at).total_seconds() // 60))

    waiter_name = "Unassigned"
    try:
        ev = order.service_event
        if ev.waiter_id and ev.waiter:
            waiter_name = ev.waiter.full_name
    except ObjectDoesNotExist:
        pass

    return {
        "id": order.order_id,
        "table": order.table.table_number,
        "table_id": order.table_id,
        "status": order.status,
        "created": local_created.strftime("%H:%M"),
        "wait_min": max(0, int((now - order.created_at).total_seconds() // 60)),
        "items": items,
        "item_count": item_count,
        "total": order.total_amount,
        "summary": ", ".join(f"{qty}× {name}" for name, qty, _ in items),
        "deadline_secs": deadline_secs,
        "deadline_left": _format_mmss(deadline_secs),
        "ready_ago": ready_ago,
        "waiter": waiter_name,
    }


def get_staff_badges(staff_user: StaffAccount | None = None) -> dict:
    queue_count = Order.objects.filter(status=OrderStatus.PENDING).count()
    prep_count = Order.objects.filter(status__in=[OrderStatus.PAID, OrderStatus.PREPARING]).count()
    cashier_count = Order.objects.filter(
        status=OrderStatus.AWAITING_PAYMENT,
        payment__method=PaymentMethod.CASH,
    ).count()
    tasks_count = 0
    if staff_user is not None:
        tasks_count = ServiceEvent.objects.filter(
            waiter=staff_user,
            served_at__isnull=True,
            order__status=OrderStatus.READY,
        ).count()
    return {
        "queue": queue_count or None,
        "preparation": prep_count or None,
        "cashier": cashier_count or None,
        "tasks": tasks_count or None,
    }
