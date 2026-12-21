"""Cashier rules: cash payments (UC11)."""
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from ordering.models import Order, OrderStatus, Payment, PaymentMethod, PaymentStatus
from staff.models import StaffAccount
from staff.services.common import ZERO_AMOUNT, _serialize_order_for_staff


def _cash_match(order_dict: dict, q: str) -> bool:
    """Search by table number or order ID: '5', '05', 'table 5', '#1049', '1049'."""
    needle = q.lower().replace("table", "").replace("#", "").strip()
    if not needle:
        return True
    tbl = order_dict["table"]
    return needle == tbl.lstrip("0") or needle == tbl or needle in str(order_dict["id"])


def get_cashier_context(q: str = "") -> dict:
    # Lazily expire overdue awaiting-payment orders before building the cashier board.
    # TODO Phase 2 (BL-01): bổ sung APScheduler quét nền.
    now = timezone.now()
    overdue_ids = list(
        Order.objects.filter(
            status=OrderStatus.AWAITING_PAYMENT,
            payment_deadline__isnull=False,
            payment_deadline__lte=now,
        ).values_list("order_id", flat=True)
    )
    if overdue_ids:
        with transaction.atomic():
            Order.objects.filter(
                order_id__in=overdue_ids,
                status=OrderStatus.AWAITING_PAYMENT,
                payment_deadline__lte=now,
            ).update(status=OrderStatus.CANCELLED)
            Payment.objects.filter(
                order_id__in=overdue_ids,
                status=PaymentStatus.PENDING,
            ).update(status=PaymentStatus.CANCELLED)

    qs = (
        Order.objects.select_related("table", "service_event__waiter", "payment")
        .prefetch_related("items")
        .filter(status=OrderStatus.AWAITING_PAYMENT, payment__method=PaymentMethod.CASH)
        .order_by("payment_deadline", "order_id")
    )
    all_cash = [_serialize_order_for_staff(order) for order in qs]
    q_clean = (q or "").strip()

    today = timezone.localdate()
    today_cash = Payment.objects.filter(
        method=PaymentMethod.CASH,
        status=PaymentStatus.SUCCESS,
        paid_at__date=today,
    )
    collected = today_cash.aggregate(total=Sum("amount"))["total"] or ZERO_AMOUNT

    return {
        "q": q_clean,
        "cash_orders": [o for o in all_cash if _cash_match(o, q_clean)],
        "other_orders": [],
        "kpi_awaiting": len(all_cash),
        "kpi_confirmed": today_cash.count(),
        "kpi_collected": collected,
        "demo_qs": "",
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
        if order.status == OrderStatus.PAID:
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

        try:
            payment = order.payment
        except ObjectDoesNotExist:
            return False, "Order is not awaiting cash payment."
        if payment.method != PaymentMethod.CASH:
            return False, "Order is not awaiting cash payment."

        payment.status = PaymentStatus.SUCCESS
        payment.confirmed_by_staff = staff
        payment.paid_at = now
        payment.save(update_fields=["status", "confirmed_by_staff", "paid_at", "updated_at"])
        order.status = OrderStatus.PAID
        order.save(update_fields=["status"])

    return True, f"Cash payment for order #{order_id} confirmed — sent to the kitchen."
