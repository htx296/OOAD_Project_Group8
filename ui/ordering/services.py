"""Customer ordering domain services (MVP-06+).

Section layout to minimize merge conflicts:
- Session & table lock (MVP-06 basic; MVP-12 upgrades to SELECT FOR UPDATE)
- Menu browsing (MVP-06)
- Cart management (MVP-06)
"""
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from functools import wraps
import hashlib
import logging
import re
import secrets

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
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
# One cart is one order. No real table needs more; the limits stop a runaway or hostile phone.
MAX_CART_LINES = 50
MAX_ORDER_CUPS = 100
# The largest amount DECIMAL(10,2) holds: the type of orders.total_amount, payments.amount and subtotal.
MAX_ORDER_TOTAL = Decimal("99999999.99")
MAX_NOTE_LEN = 255
ZERO_AMOUNT = Decimal("0.00")
CONTACT_RETENTION_DAYS = 7
MAX_CONTACT_NAME_LEN = 60
MIN_PHONE_DIGITS = 7
PHONE_PATTERN = re.compile(r"\+?[0-9][0-9 .()-]{6,18}")
# Pages that refresh by themselves: they do not prove that somebody is still using the phone.
AUTOMATIC_PAGES = {"ordering:status_tracker"}


def normalize_note(raw: str | None) -> str:
    """Always persist normalized notes as '' (never None) so line merging is deterministic."""
    return (raw or "").strip()[:MAX_NOTE_LEN]


# ------------------------------------------------------------ Session (basic)
def _idle_cutoff(now):
    return now - timedelta(minutes=settings.TABLE_LOCK_TIMEOUT_MINUTES)


def active_visit_ids(session_ids) -> set[str]:
    """Which visits were not released and were used within TABLE_LOCK_TIMEOUT_MINUTES."""
    return set(TableSession.objects.filter(
        pk__in=session_ids, is_active=True, last_activity__gt=_idle_cutoff(timezone.now()),
    ).values_list("pk", flat=True))


def visit_is_active(session_id: str) -> bool:
    return session_id in active_visit_ids([session_id])


def _free_table_if_unused(table: Table) -> None:
    """Make an Occupied table Available again when no visit is left on it. The caller has locked the row."""
    still_used = TableSession.objects.filter(table=table, is_active=True).exists()
    if table.status == TableStatus.OCCUPIED and not still_used:
        table.status = TableStatus.AVAILABLE
        table.save(update_fields=["status"])


def _end_idle_visit(session: TableSession) -> bool:
    """End one visit after 2 hours without activity and free its table. False if it was used meanwhile."""
    now = timezone.now()
    with transaction.atomic():
        # Lock the table first, like acquire_table_lock, so a new scan and this function take turns.
        table = Table.objects.select_for_update().get(pk=session.table_id)
        ended = TableSession.objects.filter(
            pk=session.pk, is_active=True, last_activity__lte=_idle_cutoff(now),
        ).update(is_active=False, locked_by=None, ended_at=now)
        if not ended:
            return False
        _free_table_if_unused(table)
        return True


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
    if session.last_activity <= _idle_cutoff(now):
        _end_idle_visit(session)
        return None

    # Save the time at most once a minute, and only when the customer did something.
    automatic = request.resolver_match.view_name in AUTOMATIC_PAGES
    if not automatic and (now - session.last_activity).total_seconds() > SESSION_TOUCH_INTERVAL_SECONDS:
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


@contextmanager
def _one_scan_at_a_time(device_token: str | None):
    """Let the scans of one phone run one after another, so it cannot end up holding two tables.

    Two scans on different tables lock different rows, so row locks cannot do this. MySQL has a named lock
    for it; SQLite lets only one transaction write anyway.
    """
    if connection.vendor != "mysql" or not device_token:
        yield
        return
    name = "qrcafe-scan-" + hashlib.sha256(device_token.encode()).hexdigest()[:40]
    with connection.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK(%s, 5)", [name])
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT RELEASE_LOCK(%s)", [name])


def acquire_table_lock(
    device_token: str | None,
    table_token: str,
) -> tuple[str, Table, TableSession | None, str]:
    """Acquire or resume a table lock atomically using SELECT ... FOR UPDATE.

    Returns (status, table, session, device_token) where status is one of:
    - "ACQUIRED": new session created for this device
    - "RESUMED": existing active session resumed by the same lock holder
    - "LOCKED_BY_OTHER": another device currently holds the active lock

    When the device obtains a different table, its visits without any order are ended.

    Raises Table.DoesNotExist if table_token is unknown or table is Inactive.
    """
    with _one_scan_at_a_time(device_token):
        return _lock_table(device_token, table_token)


def _lock_table(device_token: str | None, table_token: str) -> tuple[str, Table, TableSession | None, str]:
    usable = Table.objects.exclude(status=TableStatus.INACTIVE).filter(table_token=table_token)
    table_id = usable.values_list("pk", flat=True).first()
    if table_id is None:
        raise Table.DoesNotExist("Table not found or inactive")
    other_ids = set()
    if device_token:
        other_ids = set(
            TableSession.objects.filter(locked_by=device_token, is_active=True)
            .exclude(table_id=table_id)
            .values_list("table_id", flat=True)
        )

    with transaction.atomic():
        # One row at a time, always in id order: two phones swapping tables cannot deadlock on MySQL.
        locked = {pk: Table.objects.select_for_update().get(pk=pk) for pk in sorted(other_ids | {table_id})}
        table = locked[table_id]
        if table.status == TableStatus.INACTIVE:
            raise Table.DoesNotExist("Table not found or inactive")

        now = timezone.now()
        cutoff = _idle_cutoff(now)

        # Lazy-expire idle sessions past the 2-hour safety-net timeout.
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
                _end_visits_without_orders(device_token, [locked[pk] for pk in other_ids], now)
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
        _end_visits_without_orders(new_device_token, [locked[pk] for pk in other_ids], now)
        return "ACQUIRED", table, session, new_device_token


def _end_visits_without_orders(device_token: str, tables: list[Table], now) -> None:
    """End this device's visits on these (locked) tables that never got an order. Their unsent cart is lost."""
    for table in tables:
        ended = TableSession.objects.filter(
            table=table, is_active=True, locked_by=device_token, orders__isnull=True,
        ).values_list("pk", flat=True)
        if TableSession.objects.filter(pk__in=list(ended)).update(is_active=False, locked_by=None, ended_at=now):
            _free_table_if_unused(table)


def save_contact(session: TableSession, name: str, phone: str) -> str | None:
    """UC01: save the optional name and phone. Return a message if something is wrong."""
    name, phone = name.strip(), phone.strip()
    if len(name) > MAX_CONTACT_NAME_LEN:
        return f"The name can have at most {MAX_CONTACT_NAME_LEN} characters."
    if phone and (not PHONE_PATTERN.fullmatch(phone) or sum(c.isdigit() for c in phone) < MIN_PHONE_DIGITS):
        return "Enter a phone number such as 0901 234 567, or leave it empty."
    TableSession.objects.filter(pk=session.pk, is_active=True).update(
        contact_name=name or None,
        contact_phone=phone or None,
        contact_saved_at=timezone.now() if name or phone else None,
    )
    return None


def other_visits_with_orders(session: TableSession) -> list[dict]:
    """The same phone's other tables that it still holds because of an order there.

    Such a visit is never ended by scanning another table, so the customer must be told about it.
    Only visits locked by this phone's device token are read.
    """
    if not session.locked_by:
        return []
    return list(
        TableSession.objects.filter(
            locked_by=session.locked_by, is_active=True, orders__isnull=False,
            last_activity__gt=_idle_cutoff(timezone.now()),
        )
        .exclude(table_id=session.table_id)
        .exclude(table__status=TableStatus.INACTIVE)  # its QR code no longer works
        .values("table__table_number", "table__table_token")
        .distinct()
        .order_by("table__table_number")
    )


def is_order_at_another_table(session: TableSession, order_id: int) -> bool:
    """True if this order belongs to another table this phone still holds."""
    return Order.objects.filter(
        order_id=order_id, table_session__locked_by=session.locked_by, table_session__is_active=True,
    ).exclude(table_session=session).exists() if session.locked_by else False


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


def _lock_cart(session: TableSession) -> Cart | None:
    """Lock this visit's cart until the transaction ends; call it before reading any cart line.

    Every change of the lines takes this lock, so two taps cannot both work from the same old lines.
    submit_order takes the table first and then the cart; do not lock a table while holding this.
    """
    return Cart.objects.select_for_update().filter(table_session=session).first()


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

    # Create the cart before the transaction: two first adds that insert it inside one can deadlock on MySQL.
    Cart.objects.get_or_create(table_session=session)
    with transaction.atomic():
        cart = _lock_cart(session)
        line = CartItem.objects.filter(cart=cart, item=item, notes=clean_note).first()
        if not line and CartItem.objects.filter(cart=cart).count() >= MAX_CART_LINES:
            return False, f"Your cart already has {MAX_CART_LINES} lines, the most for one order. Nothing was added."
        line_room = MAX_ITEM_QTY - (line.quantity if line else 0)
        order_room = MAX_ORDER_CUPS - _cups_in(cart)
        added = max(0, min(qty, line_room, order_room))
        if line:
            line.quantity += added
            line.unit_price = item.price
            line.save(update_fields=["quantity", "unit_price"])
        elif added:
            CartItem.objects.create(
                cart=cart,
                item=item,
                quantity=added,
                notes=clean_note,
                unit_price=item.price,
            )
    if not added:
        if line_room <= 0:
            return False, f"{item.name} is already at the limit of {MAX_ITEM_QTY} in your cart. Nothing was added."
        return False, f"Your cart is at the limit of {MAX_ORDER_CUPS} items for one order. Nothing was added."
    if added < qty:
        limit = (f"{MAX_ITEM_QTY} per cart line" if line_room <= order_room
                 else f"{MAX_ORDER_CUPS} items for one order")
        return True, f"Added only {added} × {item.name}: the limit is {limit}."
    return True, f"Added {qty} × {item.name}"


def _cups_in(cart: Cart) -> int:
    return CartItem.objects.filter(cart=cart).aggregate(total=Sum("quantity"))["total"] or 0


def update_cart_item(
    session: TableSession,
    cart_item_id: int,
    delta: int | None = None,
    note: str | None = None,
) -> str | None:
    """Change the quantity or the note of one line. Return a message if the quantity is not allowed."""
    with transaction.atomic():
        cart = _lock_cart(session)
        line = CartItem.objects.filter(cart_item_id=cart_item_id, cart=cart).first() if cart else None
        if not line:
            return None
        error = None
        update_fields = []
        if delta is not None:
            if not 1 <= line.quantity + delta <= MAX_ITEM_QTY:
                error = f"Quantity must be between 1 and {MAX_ITEM_QTY}."
            elif delta > 0 and _cups_in(cart) + delta > MAX_ORDER_CUPS:
                error = f"One order can have at most {MAX_ORDER_CUPS} items."
            else:
                line.quantity += delta
                update_fields.append("quantity")
        if note is not None:
            line.notes = normalize_note(note)
            update_fields.append("notes")
        if update_fields:
            line.save(update_fields=update_fields)
        return error


def remove_cart_item(session: TableSession, cart_item_id: int) -> str | None:
    with transaction.atomic():
        cart = _lock_cart(session)
        line = (
            CartItem.objects.select_related("item").filter(cart_item_id=cart_item_id, cart=cart).first()
            if cart else None
        )
        if not line:
            return None
        name = line.item.name
        line.delete()
        return name


# ---------------------------------------------------------------------- Order
def submit_order(
    session: TableSession, request_id: str | None, shown_total: str | None = None,
) -> tuple[Order | None, str | None]:
    """Atomically convert the active session cart into a Pending Order with snapshots.

    Uses UNIQUE orders.request_id for idempotent double-submit protection.
    shown_total is the total on the page the customer submitted, such as "90000.00".
    """
    req_id = (request_id or "").strip()
    if not req_id or len(req_id) > 64:
        return None, "Invalid order request. Please refresh your cart and try again."

    existing = Order.objects.filter(request_id=req_id, table_session=session).first()
    if existing:
        return existing, None

    try:
        with transaction.atomic():
            # Lock the table first, like Release table does: then either the Cashier sees this order,
            # or we see that the visit has ended. Never an order on an ended visit.
            Table.objects.select_for_update().get(pk=session.table_id)
            if not TableSession.objects.filter(pk=session.pk, is_active=True).exists():
                return None, "Your visit has ended. Please scan the QR code on your table again."

            cart = _lock_cart(session)
            if not cart:
                return None, "Your cart is empty."

            # The same form may have been sent twice, and the first one finished while we waited.
            existing = Order.objects.filter(request_id=req_id, table_session=session).first()
            if existing:
                return existing, None

            lines = list(
                CartItem.objects.select_related("item__category")
                .filter(cart=cart)
                .order_by("cart_item_id")
            )
            if not lines:
                return None, "Your cart is empty."

            # A cart filled before these limits existed can still be larger.
            if len(lines) > MAX_CART_LINES or sum(line.quantity for line in lines) > MAX_ORDER_CUPS:
                return (
                    None,
                    f"One order can have at most {MAX_CART_LINES} lines and {MAX_ORDER_CUPS} items. "
                    "Please remove some, then submit again.",
                )

            for line in lines:
                if not (line.item.is_active and line.item.is_available and line.item.category.is_active):
                    return (
                        None,
                        f"{line.item.name} is no longer available. Please remove it from your cart.",
                    )

            # The customer must see a new price before ordering: update the cart and ask again.
            changed = [line for line in lines if line.unit_price != line.item.price]
            if changed:
                for line in changed:
                    line.unit_price = line.item.price
                    line.save(update_fields=["unit_price"])
                names = ", ".join(dict.fromkeys(line.item.name for line in changed))
                return None, f"The price changed: {names}. Check the new total, then submit again."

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

            # An old page (Back button, second tab) may still show another total.
            if shown_total is not None and shown_total != f"{total:.2f}":
                return None, "Your cart or a price changed. Check the new total, then submit again."

            # No line is larger than the total, so this also keeps every subtotal and the payment in range.
            # SQLite would store a larger number and then fail on every page that reads it.
            if total > MAX_ORDER_TOTAL:
                return (
                    None,
                    "This order's total is too large to place. Please remove some items or ask our staff.",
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
    """Cancel this order if its payment time is over. Return True if the order is Cancelled."""
    now = timezone.now()
    if (
        order.status == OrderStatus.AWAITING_PAYMENT
        and order.payment_deadline
        and now >= order.payment_deadline
    ):
        with transaction.atomic():
            # Only an order that is still unpaid is cancelled; a payment that was faster wins.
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
        order.refresh_from_db(fields=["status"])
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
    late = Order.objects.filter(status=OrderStatus.AWAITING_PAYMENT, payment_deadline__lte=timezone.now())
    return sum(lazy_expire_if_needed(order) for order in late)


def release_idle_tables() -> int:
    """UC01: end visits after TABLE_LOCK_TIMEOUT_MINUTES without activity, free the table. Return how many."""
    idle = TableSession.objects.filter(is_active=True, last_activity__lte=_idle_cutoff(timezone.now()))
    return sum(_end_idle_visit(session) for session in idle)


def delete_old_contacts() -> int:
    """UC01: delete name and phone 7 days after contact_saved_at. Return how many."""
    limit = timezone.now() - timedelta(days=CONTACT_RETENTION_DAYS)
    return TableSession.objects.filter(contact_saved_at__lte=limit).update(
        contact_name=None, contact_phone=None, contact_saved_at=None)
