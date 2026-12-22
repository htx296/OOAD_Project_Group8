"""Cashier rules: cash payments (UC11)."""
from datetime import datetime, time, timedelta

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from ordering.models import Order, OrderStatus, Payment, PaymentMethod, PaymentStatus, Table
from ordering.services import active_visit_ids, expire_unpaid_orders
from staff.models import StaffAccount
from staff.services.common import ZERO_AMOUNT, _serialize_order_for_staff


def _cash_match(order_dict: dict, q: str) -> bool:
    """Search by table number or order ID: '5', '05', 'table 5', '#1049', '1049'."""
    needle = q.lower().replace("table", "").replace("#", "").strip()
    if not needle:
        return True
    tbl = order_dict["table"]
    return needle == tbl.lstrip("0") or needle == tbl or needle in str(order_dict["id"])


def _why_not_waiting(q: str) -> str:
    """UC11 A1: say what state an order is in when its ID is not waiting for cash."""
    number = q.lstrip("#").strip()
    if not (number.isascii() and number.isdecimal() and len(number) < 19):
        return ""
    # "05" or "5" may also mean a table: then say that first, so the order state is not read as the answer.
    table = None
    if not q.startswith("#"):
        table = next((n for n in Table.objects.values_list("table_number", flat=True)
                      if q in (n, n.lstrip("0"))), None)
    prefix = f"No cash order is waiting for table {table}. " if table else ""
    order = Order.objects.filter(order_id=int(number)).first()
    if not order:
        return ""
    if order.status == OrderStatus.AWAITING_PAYMENT:
        return f"{prefix}Order #{order.pk} is Awaiting Payment, but the customer has not chosen cash."
    return f"{prefix}Order #{order.pk} is {order.status}, so it is not waiting for cash."


def get_cashier_context(q: str = "") -> dict:
    expire_unpaid_orders()   # so the list never shows an order that can no longer be paid

    qs = (
        Order.objects.select_related("table", "service_event__waiter", "payment")
        .prefetch_related("items")
        .filter(status=OrderStatus.AWAITING_PAYMENT, payment__method=PaymentMethod.CASH)
        .order_by("payment_deadline", "order_id")
    )
    orders = list(qs)
    # A released table does not cancel its cash order: the customer may be at the counter, so say it and let the
    # Cashier decide.
    active = active_visit_ids([order.table_session_id for order in orders])
    all_cash = [
        {**_serialize_order_for_staff(order), "visit_ended": order.table_session_id not in active}
        for order in orders
    ]
    q_clean = (q or "").strip()

    # Start of today and of tomorrow, calculated here: MySQL needs extra setup for __date.
    today = timezone.localdate()
    start = timezone.make_aware(datetime.combine(today, time.min))
    end = timezone.make_aware(datetime.combine(today + timedelta(days=1), time.min))
    today_cash = Payment.objects.filter(
        method=PaymentMethod.CASH,
        status=PaymentStatus.SUCCESS,
        paid_at__gte=start,
        paid_at__lt=end,
    )
    collected = today_cash.aggregate(total=Sum("amount"))["total"] or ZERO_AMOUNT

    cash_orders = [o for o in all_cash if _cash_match(o, q_clean)]
    return {
        "q": q_clean,
        "cash_orders": cash_orders,
        "not_waiting": "" if cash_orders else _why_not_waiting(q_clean),
        "kpi_awaiting": len(all_cash),
        "kpi_confirmed": today_cash.count(),
        "kpi_collected": collected,
    }


def confirm_cash_payment(order_id: int, staff: StaffAccount) -> tuple[bool, str]:
    with transaction.atomic():
        order = (
            Order.objects.select_for_update()
            .select_related("payment")
            .filter(order_id=order_id)
            .first()
        )
        if not order:
            return False, "Order not found."
        payment = getattr(order, "payment", None)
        paid_with = payment if payment and payment.status == PaymentStatus.SUCCESS else None
        if paid_with and paid_with.method != PaymentMethod.CASH:
            # Never a success message: the Cashier must not think this cash was recorded.
            return False, (f"Order #{order_id} is {order.status}, already paid by "
                           f"{paid_with.get_method_display()}. No cash was recorded.")
        if order.status == OrderStatus.PAID and paid_with:
            return True, f"Order #{order_id} was already confirmed."
        if order.status != OrderStatus.AWAITING_PAYMENT:
            return False, f"Order #{order_id} is {order.status}."

        now = timezone.now()
        if order.payment_deadline and now >= order.payment_deadline:
            order.status = OrderStatus.CANCELLED
            order.save(update_fields=["status"])
            Payment.objects.filter(order=order, status=PaymentStatus.PENDING).update(
                status=PaymentStatus.CANCELLED
            )
            return False, f"Order #{order_id} expired and was cancelled."

        if payment is None or payment.method != PaymentMethod.CASH:
            return False, "Order is not awaiting cash payment."

        payment.status = PaymentStatus.SUCCESS
        payment.confirmed_by_staff = staff
        payment.paid_at = now
        payment.save(update_fields=["status", "confirmed_by_staff", "paid_at", "updated_at"])
        order.status = OrderStatus.PAID
        order.save(update_fields=["status"])

    return True, f"Cash payment for order #{order_id} confirmed — sent to the kitchen."
