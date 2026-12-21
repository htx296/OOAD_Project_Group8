"""Staff operations domain services (MVP-07+).

Section layout to minimize merge conflicts:
- Presenter / badges (MVP-07)
- Kitchen queue (MVP-07)
- Cashier cash verification (MVP-08)
- Kitchen preparation & Waiter assignment/serving (MVP-09)
"""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from ordering.models import (
    Order,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    ServiceEvent,
    Table,
    TableSession,
    TableStatus,
)
from staff.models import RoleName, StaffAccount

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


# -------------------------------------------------------------- Kitchen queue
def get_pending_orders() -> list[dict]:
    qs = (
        Order.objects.select_related("table", "service_event__waiter")
        .prefetch_related("items")
        .filter(status=OrderStatus.PENDING)
        .order_by("created_at", "order_id")
    )
    return [_serialize_order_for_staff(order) for order in qs]


def confirm_order(order_id: int) -> tuple[bool, str]:
    now = timezone.now()
    deadline = now + timedelta(minutes=settings.PAYMENT_WINDOW_MINUTES)
    updated = Order.objects.filter(
        order_id=order_id,
        status=OrderStatus.PENDING,
    ).update(
        status=OrderStatus.AWAITING_PAYMENT,
        confirmed_at=now,
        payment_deadline=deadline,
    )
    if updated == 0:
        return False, f"Order #{order_id} was already processed."
    return True, f"Order #{order_id} confirmed — customer can now pay."


# -------------------------------------------------- Cashier cash verification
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


# ----------------------------------------- Kitchen prep & Waiter fulfillment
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


def assign_waiter_if_unassigned(order_id: int) -> StaffAccount | None:
    """Assign an unassigned ServiceEvent to the on-duty Waiter with the fewest open tasks.

    ServiceEvent has no status column in the report ERD:
    - Unassigned: waiter IS NULL
    - Assigned: waiter IS NOT NULL AND served_at IS NULL
    - Served: served_at IS NOT NULL
    """
    now = timezone.now()
    chosen = (
        StaffAccount.objects.filter(
            role__role_name=RoleName.WAITER,
            is_active=True,
            sessions__is_valid=True,
            sessions__expires_at__gt=now,
        )
        .distinct()
        .annotate(
            open_tasks=Count(
                "service_events",
                filter=Q(service_events__served_at__isnull=True),
                distinct=True,
            )
        )
        .order_by("open_tasks", "staff_id")
        .first()
    )
    if not chosen:
        return None
    updated = ServiceEvent.objects.filter(
        order_id=order_id,
        waiter__isnull=True,
        served_at__isnull=True,
    ).update(waiter=chosen, assigned_at=now)
    return chosen if updated else None


def advance_preparation(order_id: int) -> tuple[bool, str | None]:
    became_ready = False
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(order_id=order_id).first()
        if not order:
            return False, "Order not found."
        now = timezone.now()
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


def get_waiter_tasks(waiter: StaffAccount) -> dict:
    qs = (
        Order.objects.select_related("table", "service_event__waiter")
        .prefetch_related("items")
        .filter(
            status=OrderStatus.READY,
            service_event__waiter=waiter,
            service_event__served_at__isnull=True,
        )
        .order_by("ready_at", "order_id")
    )
    tasks = [_serialize_order_for_staff(order) for order in qs]
    served_today = ServiceEvent.objects.filter(
        waiter=waiter,
        served_at__date=timezone.localdate(),
    ).count()
    return {
        "tasks": tasks,
        "served_today": served_today,
        "user": {"name": waiter.full_name, "role": waiter.role.role_name},
    }


def confirm_served(order_id: int, waiter: StaffAccount) -> tuple[bool, str]:
    with transaction.atomic():
        ev = (
            ServiceEvent.objects.select_for_update()
            .select_related("order__table")
            .filter(order_id=order_id)
            .first()
        )
        if not ev or ev.waiter_id != waiter.staff_id:
            return False, "You are not assigned to this order."
        if ev.served_at is not None:
            return True, "Already marked as served."
        if ev.order.status != OrderStatus.READY:
            return False, "Order is not Ready."
        now = timezone.now()
        ev.served_at = now
        ev.save(update_fields=["served_at"])
        ev.order.status = OrderStatus.SERVED
        ev.order.served_at = now
        ev.order.save(update_fields=["status", "served_at"])
    return True, f"Order #{order_id} (Table {ev.order.table.table_number}) marked as served."


# ------------------------------------------- Today history & Release table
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
