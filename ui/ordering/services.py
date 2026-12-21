"""Customer ordering domain services (MVP-06+).

Section layout to minimize merge conflicts:
- Session & table lock (MVP-06 basic; MVP-12 upgrades to SELECT FOR UPDATE)
- Menu browsing (MVP-06)
- Cart management (MVP-06)
"""
from datetime import timedelta
from decimal import Decimal
from functools import wraps
import logging
import secrets

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from management.models import Category, MenuItem
from ordering.models import (
    Cart,
    CartItem,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Table,
    TableSession,
    TableStatus,
)
from ordering.payment_gateway import SimulatedPaymentGatewayStub

PAYMENT_METHOD_MAP = {
    "cash": PaymentMethod.CASH,
    "ewallet": PaymentMethod.EWALLET,
    "card": PaymentMethod.BANK_CARD,
}
PAYMENT_METHOD_REVERSE_MAP = {db_val: ui_val for ui_val, db_val in PAYMENT_METHOD_MAP.items()}

logger = logging.getLogger(__name__)

TABLE_SESSION_COOKIE = "table_session"
DEVICE_TOKEN_COOKIE = "device_token"
DEVICE_TOKEN_MAX_AGE = 30 * 24 * 3600  # 30 days
SESSION_TOUCH_INTERVAL_SECONDS = 60
MAX_ITEM_QTY = 20
MAX_NOTE_LEN = 255
ZERO_AMOUNT = Decimal("0.00")


def normalize_note(raw: str | None) -> str:
    """Always persist normalized notes as '' (never None) so line merging is deterministic."""
    return (raw or "").strip()[:MAX_NOTE_LEN]


# ------------------------------------------------------------ Session (basic)
def get_active_table_session(request) -> TableSession | None:
    """Validate both table_session and device_token against an active non-expired session."""
    sid = request.COOKIES.get(TABLE_SESSION_COOKIE)
    device_token = request.COOKIES.get(DEVICE_TOKEN_COOKIE)
    if not sid or not device_token:
        return None
    session = (
        TableSession.objects.select_related("table")
        .filter(
            table_session_id=sid,
            is_active=True,
            locked_by=device_token,
        )
        .first()
    )
    if not session:
        return None

    now = timezone.now()
    cutoff = now - timedelta(minutes=settings.TABLE_LOCK_TIMEOUT_MINUTES)
    if session.last_activity <= cutoff:
        with transaction.atomic():
            TableSession.objects.filter(
                table_session_id=session.table_session_id,
                is_active=True,
            ).update(is_active=False, locked_by=None, ended_at=now)
            has_other_active = TableSession.objects.filter(
                table_id=session.table_id,
                is_active=True,
            ).exists()
            if not has_other_active and session.table.status == TableStatus.OCCUPIED:
                Table.objects.filter(
                    table_id=session.table_id,
                    status=TableStatus.OCCUPIED,
                ).update(status=TableStatus.AVAILABLE)
        return None

    # Throttle last_activity writes to avoid hitting the DB on every 5s HTMX poll.
    if (now - session.last_activity).total_seconds() > SESSION_TOUCH_INTERVAL_SECONDS:
        session.last_activity = now
        session.save(update_fields=["last_activity"])
    return session


def require_table_session(view_func):
    """Require a valid active table session matching the device_token cookie."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        session = get_active_table_session(request)
        if not session:
            expired_url = reverse("ordering:session_expired")
            if request.headers.get("HX-Request"):
                resp = HttpResponse(status=204, headers={"HX-Redirect": expired_url})
            else:
                resp = redirect(expired_url)
            resp.delete_cookie(TABLE_SESSION_COOKIE)
            return resp
        request.table_session = session
        return view_func(request, *args, **kwargs)

    return wrapper


def acquire_table_lock(
    device_token: str | None,
    table_token: str,
) -> tuple[str, Table, TableSession | None, str]:
    """Acquire or resume a table lock atomically using SELECT ... FOR UPDATE.

    Returns (status, table, session, device_token) where status is one of:
    - "ACQUIRED": new session created for this device
    - "RESUMED": existing active session resumed by the same lock holder
    - "LOCKED_BY_OTHER": another device currently holds the active lock

    Raises Table.DoesNotExist if table_token is unknown or table is Inactive.
    """
    with transaction.atomic():
        table = (
            Table.objects.select_for_update()
            .exclude(status=TableStatus.INACTIVE)
            .filter(table_token=table_token)
            .first()
        )
        if not table:
            raise Table.DoesNotExist("Table not found or inactive")

        now = timezone.now()
        cutoff = now - timedelta(minutes=settings.TABLE_LOCK_TIMEOUT_MINUTES)

        # Lazy-expire idle sessions past the 2-hour safety-net timeout.
        # TODO Phase 2 (BL-01): bổ sung APScheduler dọn nền.
        TableSession.objects.filter(
            table=table,
            is_active=True,
            last_activity__lte=cutoff,
        ).update(is_active=False, locked_by=None, ended_at=now)

        active = (
            TableSession.objects.filter(table=table, is_active=True)
            .order_by("-started_at")
            .first()
        )
        if active:
            if device_token and active.locked_by == device_token:
                active.last_activity = now
                active.save(update_fields=["last_activity"])
                if table.status != TableStatus.OCCUPIED:
                    table.status = TableStatus.OCCUPIED
                    table.save(update_fields=["status"])
                return "RESUMED", table, active, device_token
            return "LOCKED_BY_OTHER", table, None, ""

        new_device_token = device_token or secrets.token_urlsafe(32)
        session = TableSession.objects.create(
            table_session_id=secrets.token_urlsafe(32),
            table=table,
            locked_by=new_device_token,
            is_active=True,
            last_activity=now,
        )
        table.status = TableStatus.OCCUPIED
        table.save(update_fields=["status"])
        return "ACQUIRED", table, session, new_device_token


def serialize_table(session: TableSession) -> dict:
    return {
        "id": session.table.table_id,
        "number": session.table.table_number,
        "session_id": session.table_session_id,
    }


# ----------------------------------------------------------------------- Menu
def serialize_category(category: Category) -> dict:
    return {
        "id": category.category_id,
        "name": category.name,
        "icon": category.icon,
        "is_active": category.is_active,
    }


def serialize_menu_item(item: MenuItem) -> dict:
    return {
        "id": item.item_id,
        "category_id": item.category_id,
        "name": item.name,
        "description": item.description or "",
        "price": item.price,
        "image_url": item.image_url or "",
        "icon": item.icon,
        "is_available": item.is_available,
        "is_active": item.is_active,
    }


def get_menu_groups(cat_id: int | None, q: str) -> tuple[list[dict], list[dict]]:
    cats = list(Category.objects.filter(is_active=True).order_by("display_order", "category_id"))
    items_qs = MenuItem.objects.filter(is_active=True, category__is_active=True).order_by("item_id")
    if cat_id is not None:
        items_qs = items_qs.filter(category_id=cat_id)
    q_clean = (q or "").strip()
    if q_clean:
        items_qs = items_qs.filter(name__icontains=q_clean)
    items = list(items_qs)

    grouped: dict[int, list[dict]] = {}
    for item in items:
        grouped.setdefault(item.category_id, []).append(serialize_menu_item(item))

    serialized_cats = [serialize_category(c) for c in cats]
    groups = [
        {"category": serialize_category(c), "items": grouped[c.category_id]}
        for c in cats
        if (cat_id in (None, c.category_id)) and c.category_id in grouped
    ]
    return serialized_cats, groups


def get_active_menu_item(item_id: int) -> tuple[dict, dict] | tuple[None, None]:
    item = (
        MenuItem.objects.select_related("category")
        .filter(item_id=item_id, is_active=True, category__is_active=True)
        .first()
    )
    if not item:
        return None, None
    return serialize_menu_item(item), serialize_category(item.category)


# ----------------------------------------------------------------------- Cart
def get_cart_summary(session: TableSession) -> dict:
    cart = Cart.objects.filter(table_session=session).first()
    if not cart:
        return {
            "cart_items": [],
            "cart_lines": 0,
            "cart_count": 0,
            "cart_total": ZERO_AMOUNT,
        }

    lines = list(
        CartItem.objects.select_related("item")
        .filter(cart=cart)
        .order_by("cart_item_id")
    )
    cart_items = []
    cart_count = 0
    cart_total = ZERO_AMOUNT
    for line in lines:
        line_total = line.unit_price * line.quantity
        cart_count += line.quantity
        cart_total += line_total
        cart_items.append(
            {
                "cart_item_id": line.cart_item_id,
                "item_id": line.item_id,
                "name": line.item.name,
                "unit_price": line.unit_price,
                "quantity": line.quantity,
                "note": line.notes or "",
                "line_total": line_total,
                "icon": line.item.icon,
            }
        )
    return {
        "cart_items": cart_items,
        "cart_lines": len(cart_items),
        "cart_count": cart_count,
        "cart_total": cart_total,
    }


def add_to_cart(session: TableSession, item_id: int, qty: int, note: str | None) -> tuple[bool, str]:
    if not (1 <= qty <= MAX_ITEM_QTY):
        return False, f"Quantity must be between 1 and {MAX_ITEM_QTY}"
    clean_note = normalize_note(note)

    item = (
        MenuItem.objects.select_related("category")
        .filter(item_id=item_id, is_active=True, category__is_active=True)
        .first()
    )
    if not item or not item.is_available:
        return False, "Item is sold out or unavailable"

    with transaction.atomic():
        cart, _ = Cart.objects.get_or_create(table_session=session)
        line = CartItem.objects.filter(cart=cart, item=item, notes=clean_note).first()
        if line:
            line.quantity = min(MAX_ITEM_QTY, line.quantity + qty)
            line.unit_price = item.price
            line.save(update_fields=["quantity", "unit_price"])
        else:
            CartItem.objects.create(
                cart=cart,
                item=item,
                quantity=qty,
                notes=clean_note,
                unit_price=item.price,
            )
    return True, f"Added {qty} × {item.name}"


def update_cart_item(
    session: TableSession,
    cart_item_id: int,
    delta: int | None = None,
    note: str | None = None,
) -> bool:
    line = (
        CartItem.objects.select_related("cart")
        .filter(cart_item_id=cart_item_id, cart__table_session=session)
        .first()
    )
    if not line:
        return False
    update_fields = []
    if delta is not None:
        line.quantity = max(1, min(MAX_ITEM_QTY, line.quantity + delta))
        update_fields.append("quantity")
    if note is not None:
        line.notes = normalize_note(note)
        update_fields.append("notes")
    if update_fields:
        line.save(update_fields=update_fields)
    return True


def remove_cart_item(session: TableSession, cart_item_id: int) -> str | None:
    line = (
        CartItem.objects.select_related("item")
        .filter(cart_item_id=cart_item_id, cart__table_session=session)
        .first()
    )
    if not line:
        return None
    name = line.item.name
    line.delete()
    return name


# ---------------------------------------------------------------------- Order
def submit_order(session: TableSession, request_id: str | None) -> tuple[Order | None, str | None]:
    """Atomically convert the active session cart into a Pending Order with snapshots.

    Uses UNIQUE orders.request_id for idempotent double-submit protection.
    """
    req_id = (request_id or "").strip()
    if not req_id or len(req_id) > 64:
        return None, "Invalid order request. Please refresh your cart and try again."

    existing = Order.objects.filter(request_id=req_id, table_session=session).first()
    if existing:
        return existing, None

    try:
        with transaction.atomic():
            cart = Cart.objects.select_for_update().filter(table_session=session).first()
            if not cart:
                return None, "Your cart is empty."

            lines = list(
                CartItem.objects.select_related("item__category")
                .filter(cart=cart)
                .order_by("cart_item_id")
            )
            if not lines:
                return None, "Your cart is empty."

            for line in lines:
                if not (line.item.is_active and line.item.is_available and line.item.category.is_active):
                    return (
                        None,
                        f"{line.item.name} is no longer available. Please remove it from your cart.",
                    )

            total = ZERO_AMOUNT
            pending_items = []
            for line in lines:
                unit_price = line.item.price
                subtotal = unit_price * line.quantity
                total += subtotal
                pending_items.append(
                    (
                        line.item,
                        line.item.name,
                        unit_price,
                        line.quantity,
                        normalize_note(line.notes),
                        subtotal,
                    )
                )

            order = Order.objects.create(
                table=session.table,
                table_session=session,
                request_id=req_id,
                status=OrderStatus.PENDING,
                total_amount=total,
            )
            OrderItem.objects.bulk_create(
                [
                    OrderItem(
                        order=order,
                        item=item,
                        item_name_snapshot=name,
                        unit_price_snapshot=unit_price,
                        quantity=qty,
                        notes=notes,
                        subtotal=subtotal,
                    )
                    for item, name, unit_price, qty, notes, subtotal in pending_items
                ]
            )
            CartItem.objects.filter(cart=cart).delete()
            return order, None
    except IntegrityError:
        existing = Order.objects.filter(request_id=req_id, table_session=session).first()
        if existing:
            return existing, None
        logger.warning(
            "Order request_id collision across sessions table_session=%s",
            session.table_session_id,
        )
        return None, "This order request could not be processed. Please refresh your cart and try again."


# -------------------------------------------------------------------- Payment
def lazy_expire_if_needed(order: Order) -> bool:
    """Cancel an overdue Awaiting Payment order lazily on access.

    TODO Phase 2 (BL-01): bổ sung APScheduler quét nền mỗi 15 giây.
    """
    now = timezone.now()
    if (
        order.status == OrderStatus.AWAITING_PAYMENT
        and order.payment_deadline
        and now >= order.payment_deadline
    ):
        with transaction.atomic():
            updated = Order.objects.filter(
                order_id=order.order_id,
                status=OrderStatus.AWAITING_PAYMENT,
                payment_deadline__lte=now,
            ).update(status=OrderStatus.CANCELLED)
            if updated:
                Payment.objects.filter(
                    order_id=order.order_id,
                    status=PaymentStatus.PENDING,
                ).update(status=PaymentStatus.CANCELLED)
                order.status = OrderStatus.CANCELLED
                return True
    return order.status == OrderStatus.CANCELLED


def process_customer_payment(
    session: TableSession,
    order_id: int,
    raw_method: str,
) -> tuple[str, Order]:
    """Process customer payment selection atomically with 1 order = 1 payment."""
    method = PAYMENT_METHOD_MAP.get(raw_method)
    if not method:
        raise ValueError("Invalid payment method")

    with transaction.atomic():
        order = (
            Order.objects.select_for_update()
            .select_related("table")
            .filter(order_id=order_id, table_session=session)
            .first()
        )
        if not order:
            raise Order.DoesNotExist("Order not found for this table session")
        if order.status == OrderStatus.PAID:
            return "ALREADY_PAID", order
        if order.status != OrderStatus.AWAITING_PAYMENT:
            return "INVALID_STATE", order

        now = timezone.now()
        if order.payment_deadline and now >= order.payment_deadline:
            order.status = OrderStatus.CANCELLED
            order.save(update_fields=["status"])
            Payment.objects.filter(order=order, status=PaymentStatus.PENDING).update(
                status=PaymentStatus.CANCELLED
            )
            return "EXPIRED", order

        if method == PaymentMethod.CASH:
            Payment.objects.update_or_create(
                order=order,
                defaults={
                    "method": PaymentMethod.CASH,
                    "amount": order.total_amount,
                    "status": PaymentStatus.PENDING,
                    "transaction_ref": None,
                    "confirmed_by_staff": None,
                    "paid_at": None,
                },
            )
            return "CASH_PENDING", order

        result = SimulatedPaymentGatewayStub().charge(order.order_id, order.total_amount, method)
        if result.success:
            Payment.objects.update_or_create(
                order=order,
                defaults={
                    "method": method,
                    "amount": order.total_amount,
                    "status": PaymentStatus.SUCCESS,
                    "transaction_ref": result.ref,
                    "confirmed_by_staff": None,
                    "paid_at": now,
                },
            )
            order.status = OrderStatus.PAID
            order.save(update_fields=["status"])
            return "PAID", order
        return "FAILED", order


# ------------------------------------------------- Work without a click (run_jobs)
def expire_unpaid_orders() -> int:
    """UC05: cancel every Awaiting Payment order after its payment_deadline. Return how many."""
    # TODO Person 2: same rule as lazy_expire_if_needed, for all orders. Also cancel the pending payment.
    return 0


def release_idle_tables() -> int:
    """UC01: end visits after TABLE_LOCK_TIMEOUT_MINUTES without activity, free the table. Return how many."""
    # TODO Person 2: same rule as get_active_table_session, for all tables.
    return 0


def delete_old_contacts() -> int:
    """UC01: delete name and phone 7 days after contact_saved_at. Return how many."""
    # TODO Person 2
    return 0
