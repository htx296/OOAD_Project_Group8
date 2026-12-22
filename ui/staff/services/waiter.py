"""Waiter rules: who serves which order (UC10)."""
from datetime import datetime, time, timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from ordering.models import Order, OrderStatus, ServiceEvent
from staff.models import RoleName, StaffAccount
from staff.services.common import _serialize_order_for_staff


def _on_duty_waiters():
    """Active Waiters with at least one valid, not expired session (= signed in somewhere)."""
    # One filter() call: both session conditions must hold for the SAME session row.
    return StaffAccount.objects.filter(
        role__role_name=RoleName.WAITER,
        is_active=True,
        sessions__is_valid=True,
        sessions__expires_at__gt=timezone.now(),
    )


def lock_active_waiters() -> None:
    """Lock every active Waiter account until the transaction ends. Call it inside transaction.atomic().

    Assignments then run one after the other: the second one counts the task the first one just gave.
    (Django uses READ COMMITTED on MySQL, so a query after the lock sees what was committed meanwhile.)
    Always locked in staff_id order. A transaction that also locks one account (UC14) calls this
    first, so two transactions never wait for each other (deadlock).
    """
    waiters = StaffAccount.objects.filter(role__role_name=RoleName.WAITER, is_active=True)
    for staff_id in list(waiters.order_by("staff_id").values_list("staff_id", flat=True)):
        # One row at a time by primary key: a query for all of them may scan and lock other accounts too.
        # .first() runs the query now; a queryset that is never read locks nothing.
        StaffAccount.objects.select_for_update().filter(staff_id=staff_id).first()


def assign_waiter_if_unassigned(order_id: int, exclude_staff_id: int | None = None) -> StaffAccount | None:
    """Assign an unassigned ServiceEvent to the on-duty Waiter with the fewest open tasks.

    ServiceEvent has no status column in the report ERD:
    - Unassigned: waiter IS NULL
    - Assigned: waiter IS NOT NULL AND served_at IS NULL
    - Served: served_at IS NOT NULL

    exclude_staff_id: never pick this person (used for a Waiter who is just leaving).
    """
    with transaction.atomic():
        # Lock the task, so two assignment attempts for it run one after the other.
        task = (
            ServiceEvent.objects.select_for_update()
            .filter(order_id=order_id, waiter__isnull=True, served_at__isnull=True)
            .first()
        )
        if task is None:
            return None  # no task, or somebody took it already

        lock_active_waiters()  # before counting: two orders that are Ready together get two Waiters
        candidate_ids = list(
            _on_duty_waiters()
            .exclude(staff_id=exclude_staff_id)  # exclude(staff_id=None) removes nobody
            .annotate(
                open_tasks=Count(
                    "service_events",
                    filter=Q(service_events__served_at__isnull=True),
                    distinct=True,
                )
            )
            .order_by("open_tasks", "staff_id")
            .values_list("staff_id", flat=True)
        )
        # The join on sessions can list a person once per session: keep the first, in order.
        for staff_id in dict.fromkeys(candidate_ids):
            chosen = _lock_if_on_duty(staff_id)
            if chosen is None:
                continue  # left a moment ago: try the next Waiter (UC10 A5)
            # Conditional UPDATE: it only succeeds while nobody else took the task first.
            # By primary key: a search by waiter IS NULL would also lock other orders' tasks (deadlock).
            updated = ServiceEvent.objects.filter(
                pk=task.pk,
                waiter__isnull=True,
                served_at__isnull=True,
            ).update(waiter=chosen, assigned_at=timezone.now())
            return chosen if updated else None
    return None


def _lock_if_on_duty(staff_id: int) -> StaffAccount | None:
    """Lock this account and return it if it still is an on-duty Waiter, else None."""
    account = StaffAccount.objects.select_for_update().filter(staff_id=staff_id).first()
    if account is None or not _on_duty_waiters().filter(staff_id=staff_id).exists():
        return None
    return account


def get_waiter_tasks(waiter: StaffAccount) -> dict:
    """Ready orders of this Waiter, plus Ready orders that have no Waiter yet (marked "unassigned")."""
    qs = (
        Order.objects.select_related("table", "service_event__waiter")
        .prefetch_related("items")
        .filter(status=OrderStatus.READY, service_event__served_at__isnull=True)
        # waiter__isnull=True is also true when the order has no ServiceEvent row at all (LEFT JOIN).
        .filter(Q(service_event__waiter=waiter) | Q(service_event__waiter__isnull=True))
        .order_by("ready_at", "order_id")
    )
    tasks = []
    for order in qs:
        task = _serialize_order_for_staff(order)
        # Without a ServiceEvent row Django raises an error that getattr(..., None) turns into None.
        event = getattr(order, "service_event", None)
        task["unassigned"] = event is None or event.waiter_id is None
        tasks.append(task)
    # Start and end of today computed in Python: MySQL date functions need time zone tables.
    day_start = timezone.make_aware(datetime.combine(timezone.localdate(), time.min))
    served_today = ServiceEvent.objects.filter(
        waiter=waiter,
        served_at__gte=day_start,
        served_at__lt=day_start + timedelta(days=1),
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


def _take_back_open_tasks(staff_id: int) -> list[int]:
    """Set this person's open tasks back to Unassigned. Return the order ids that were taken back."""
    with transaction.atomic():
        # Lock the rows first. confirm_served locks the same row, so a Waiter pressing
        # "Confirm Served" at this moment is either done before us (task is not open any more)
        # or waits until we finish (then it is refused).
        order_ids = list(
            ServiceEvent.objects.select_for_update()
            .filter(waiter_id=staff_id, served_at__isnull=True)
            .values_list("order_id", flat=True)
        )
        ServiceEvent.objects.filter(
            order_id__in=order_ids, waiter_id=staff_id, served_at__isnull=True
        ).update(waiter=None, assigned_at=None)
    return order_ids


def reassign_open_tasks(staff_id: int) -> int:
    """UC10: a Waiter is leaving. Return how many of their open tasks were taken back.

    Already called when someone logs out, is deactivated or changes role (staff/auth.py).
    Look at the open tasks (ServiceEvent without served_at), not at the role: after a change from
    Waiter to Cashier the person still has tasks. Do nothing while they are still signed in as an
    active Waiter on another device.
    """
    if _on_duty_waiters().filter(staff_id=staff_id).exists():
        return 0  # still signed in on another device: keep the tasks
    order_ids = _take_back_open_tasks(staff_id)
    for order_id in order_ids:
        # exclude_staff_id: the leaving person can never get the task straight back,
        # even if their session still looked valid at this moment.
        assign_waiter_if_unassigned(order_id, exclude_staff_id=staff_id)
    return len(order_ids)


def retry_waiting_orders() -> int:
    """UC10: runs every 15 seconds. Return how many Ready orders received a Waiter.

    First take back open tasks of Waiters without a valid session (a session ends after 12 hours
    without a log out). Then try every Ready order that has no Waiter, oldest first.
    """
    # 1. Open tasks whose Waiter is not on duty any more (session expired, deactivated, other role).
    #    Passing a queryset to __in becomes a SQL subquery, so this is a single query.
    leaving_ids = (
        ServiceEvent.objects.filter(waiter__isnull=False, served_at__isnull=True)
        .exclude(waiter__in=_on_duty_waiters())
        .values_list("waiter_id", flat=True)
        .distinct()
    )
    for staff_id in list(leaving_ids):
        _take_back_open_tasks(staff_id)

    # 2. Every Ready order without a Waiter (or without a ServiceEvent row yet), oldest first.
    waiting_ids = (
        Order.objects.filter(status=OrderStatus.READY)
        .filter(
            Q(service_event__isnull=True)
            | Q(service_event__waiter__isnull=True, service_event__served_at__isnull=True)
        )
        .order_by("ready_at", "order_id")
        .values_list("order_id", flat=True)
    )
    assigned = 0
    for order_id in list(waiting_ids):
        ServiceEvent.objects.get_or_create(order_id=order_id)  # the UPDATE in assign needs the row
        if assign_waiter_if_unassigned(order_id):
            assigned += 1
    return assigned
