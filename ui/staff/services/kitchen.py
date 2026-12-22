"""Kitchen rules: review (UC07) and preparation (UC08)."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ordering.models import Order, OrderStatus, ServiceEvent, Table
from ordering.services import active_visit_ids, visit_is_active
from staff.services.common import _serialize_order_for_staff
from staff.services.waiter import assign_waiter_if_unassigned

MAX_REASON_LENGTH = 255  # same limit as Order.rejection_reason (a team decision)


def get_pending_orders() -> list[dict]:
    qs = (
        Order.objects.select_related("table", "service_event__waiter")
        .prefetch_related("items")
        .filter(status=OrderStatus.PENDING)
        .order_by("created_at", "order_id")
    )
    # A card of an ended visit cannot be confirmed (see confirm_order), so it says so.
    orders = list(qs)
    active = active_visit_ids([order.table_session_id for order in orders])
    return [
        {**_serialize_order_for_staff(order), "visit_ended": order.table_session_id not in active}
        for order in orders
    ]


def confirm_order(order_id: int) -> tuple[bool, str]:
    """UC07: Pending → Awaiting Payment, only while the customer's visit is still active."""
    pending = Order.objects.filter(order_id=order_id, status=OrderStatus.PENDING)
    ids = pending.values_list("table_id", "table_session_id").first()
    if not ids:
        return False, f"Order #{order_id} was already processed."
    table_id, session_id = ids
    with transaction.atomic():
        # Lock the table first, like submit_order and Release table: the visit cannot end while we confirm.
        Table.objects.select_for_update().get(pk=table_id)
        if not visit_is_active(session_id):
            return False, (f"Order #{order_id} cannot be confirmed: that table visit has ended, "
                           "so the customer cannot pay. Please reject it.")
        now = timezone.now()
        updated = pending.update(
            status=OrderStatus.AWAITING_PAYMENT,
            confirmed_at=now,
            payment_deadline=now + timedelta(minutes=settings.PAYMENT_WINDOW_MINUTES),
        )
    if updated == 0:
        return False, f"Order #{order_id} was already processed."
    return True, f"Order #{order_id} confirmed — customer can now pay."


def reject_order(order_id: int, reason: str) -> tuple[bool, str]:
    # A form sends a line break as CR LF; the textarea's maxlength counts it as one character.
    reason = (reason or "").replace("\r\n", "\n").strip()  # "   " counts as empty
    if not reason:
        session_id = Order.objects.filter(order_id=order_id).values_list("table_session_id", flat=True).first()
        if session_id and not visit_is_active(session_id):
            return False, "Enter a reason before rejecting."
        return False, "Enter a reason before rejecting — the customer sees it on their order status page."
    if len(reason) > MAX_REASON_LENGTH:
        return False, f"The reason is too long ({len(reason)} characters). Maximum is {MAX_REASON_LENGTH}."
    # One conditional UPDATE: it only matches while the order is still Pending, so if
    # another Kitchen user confirmed/rejected it a moment ago, 0 rows change.
    # (confirmed_at is not set: the history screen would then show "Confirmed by Kitchen".)
    updated = Order.objects.filter(
        order_id=order_id,
        status=OrderStatus.PENDING,
    ).update(
        status=OrderStatus.REJECTED,
        rejection_reason=reason,
    )
    if updated == 0:
        return False, f"Order #{order_id} was already processed."
    session_id = Order.objects.values_list("table_session_id", flat=True).get(order_id=order_id)
    if not visit_is_active(session_id):
        return True, f"Order #{order_id} rejected. That table visit has ended, so the customer cannot see the reason."
    return True, f"Order #{order_id} rejected — the customer can see the reason."


def get_prep_board() -> dict:
    qs = (
        Order.objects.select_related("table", "service_event__waiter")
        .prefetch_related("items")
        .filter(status__in=[OrderStatus.PAID, OrderStatus.PREPARING, OrderStatus.READY])
        .order_by("created_at", "order_id")
    )
    paid, preparing, ready = [], [], []
    for order in qs:
        data = _serialize_order_for_staff(order)
        if order.status == OrderStatus.PAID:
            paid.append(data)
        elif order.status == OrderStatus.PREPARING:
            preparing.append(data)
        elif order.status == OrderStatus.READY:
            ready.append(data)
    return {"paid": paid, "preparing": preparing, "ready": ready}


def advance_preparation(order_id: int, expected_status: str) -> tuple[bool, str | None]:
    """UC08: move the order one step forward from `expected_status`, the status shown on the pressed card.

    A stale card (A2) changes nothing: "Start Preparing" must never mark an order Ready.
    """
    became_ready = False
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(order_id=order_id).first()
        if not order:
            return False, "Order not found."
        now = timezone.now()
        if order.status != expected_status:
            return False, f"Order state already changed ({order.status})."
        if order.status == OrderStatus.PAID:
            order.status = OrderStatus.PREPARING
            order.preparing_at = now
            order.save(update_fields=["status", "preparing_at"])
            return True, None
        if order.status == OrderStatus.PREPARING:
            order.status = OrderStatus.READY
            order.ready_at = now
            order.save(update_fields=["status", "ready_at"])
            ServiceEvent.objects.get_or_create(order=order)
            became_ready = True
        else:
            return False, f"Order state already changed ({order.status})."

    if became_ready:
        waiter = assign_waiter_if_unassigned(order_id)
        if waiter:
            return True, f"Order #{order_id} is ready — assigned to waiter {waiter.full_name}."
        return True, f"Order #{order_id} is ready — waiting for an on-duty waiter."
    return True, None
