"""Customer views backed by database via ordering.services."""
import uuid
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from ordering import services as svc
from ordering.models import Order, OrderStatus, PaymentMethod, PaymentStatus, Table

TERMINAL_STATUSES = {
    OrderStatus.SERVED,
    OrderStatus.REJECTED,
    OrderStatus.CANCELLED,
}

STEP_DEFS = [
    (OrderStatus.PENDING, "bi-hourglass-split", "Waiting for the kitchen to confirm"),
    (OrderStatus.AWAITING_PAYMENT, "bi-wallet2", "Confirmed by kitchen — pay within {window} minutes"),
    (OrderStatus.PAID, "bi-cash-coin", "Payment received"),
    (OrderStatus.PREPARING, "bi-fire", "The barista is making your drinks"),
    (OrderStatus.READY, "bi-bell", "A waiter will bring it to your table"),
    (OrderStatus.SERVED, "bi-check2-circle", "Enjoy!"),
]

METHODS = [("cash", "bi-cash-stack", "Cash", "Pay at the counter — the cashier confirms"),
           ("ewallet", "bi-phone", "E-wallet", "MoMo / ZaloPay (simulated)"),
           ("card", "bi-credit-card-2-front", "Bank card", "Visa / Mastercard / ATM card (simulated)")]


def _held_tables_ctx(session):
    """For the "You still have an order at Table …" notice in base_customer.html."""
    held = svc.other_visits_with_orders(session)
    return {
        "held_tables": [{"number": h["table__table_number"], "token": h["table__table_token"]} for h in held],
        # Going back ends a visit without orders, and its unsent cart with it.
        "leaving_loses_cart": bool(held) and not Order.objects.filter(table_session=session).exists(),
    }


def _session_ctx(session, **extra):
    summary = svc.get_cart_summary(session)
    return {
        "table": svc.serialize_table(session),
        "cart_lines": summary["cart_lines"],
        "cart_count": summary["cart_count"],
        "cart_total": summary["cart_total"],
        **_held_tables_ctx(session),
        **extra,
    }


def scan(request, table_token):
    """UC01: QR scan acquires/resumes the table lock using SELECT ... FOR UPDATE."""
    device_token = request.COOKIES.get(svc.DEVICE_TOKEN_COOKIE)
    try:
        lock_status, table, session, out_token = svc.acquire_table_lock(device_token, table_token)
    except Table.DoesNotExist:
        return render(request, "customer/invalid_qr.html", {"table": {"number": "—"}}, status=404)

    if lock_status == "LOCKED_BY_OTHER":
        return redirect(f"{reverse('ordering:table_in_use')}?table={table.table_number}")

    # A new visit first offers the contact page. The same phone scanning again goes on with the menu.
    resp = redirect("ordering:contact" if lock_status == "ACQUIRED" else "ordering:menu")
    resp.set_cookie(
        svc.TABLE_SESSION_COOKIE,
        session.table_session_id,
        httponly=True,
        samesite="Lax",
        secure=not settings.DEBUG,
    )
    resp.set_cookie(
        svc.DEVICE_TOKEN_COOKIE,
        out_token,
        httponly=True,
        samesite="Lax",
        secure=not settings.DEBUG,
        max_age=svc.DEVICE_TOKEN_MAX_AGE,
    )
    return resp


@svc.require_table_session
def contact(request):
    """UC01 (optional step): customer may leave name + phone; both optional. Stored 7 days only."""
    # Start with what is already saved, so sending the page again does not delete it.
    name, phone, error = request.table_session.contact_name or "", request.table_session.contact_phone or "", None
    if request.method == "POST":
        name, phone = request.POST.get("name", ""), request.POST.get("phone", "")
        error = svc.save_contact(request.table_session, name, phone)
        if not error:
            return redirect("ordering:menu")
    return render(
        request,
        "customer/contact.html",
        {
            "table": svc.serialize_table(request.table_session),
            "retention_days": svc.CONTACT_RETENTION_DAYS,
            "max_name": svc.MAX_CONTACT_NAME_LEN,
            "name": name,
            "phone": phone,
            "error": error,
            **_held_tables_ctx(request.table_session),
        },
    )


def table_in_use(request):
    """UC01 alternative flow: the table lock is held by the first phone (the Cashier releases it after the customer has paid and left; it also expires after 2 hours idle)."""
    table_number = request.GET.get("table", "").strip() or "—"
    return render(request, "customer/table_in_use.html", {"table": {"number": table_number}})


def session_expired(request):
    """UC01: shown when a table session has expired, been released, or failed device validation."""
    return render(request, "customer/session_expired.html", {"table": {"number": "—"}})


@svc.require_table_session
def menu(request):
    """UC02. Filters live in the query string: ?cat=<category id>&q=<search text>."""
    session = request.table_session
    try:
        cat_id = int(request.GET.get("cat", ""))
    except ValueError:
        cat_id = None
    q = request.GET.get("q", "").strip()
    cats, groups = svc.get_menu_groups(cat_id, q)
    return render(
        request,
        "customer/menu.html",
        _session_ctx(session, groups=groups, categories=cats, active_cat=cat_id, q=q),
    )


@svc.require_table_session
def item_detail(request, item_id):
    session = request.table_session
    item, category = svc.get_active_menu_item(item_id)
    if not item:
        return redirect("ordering:menu")
    try:
        qty = max(1, min(svc.MAX_ITEM_QTY, int(request.GET.get("qty", 1))))
    except ValueError:
        qty = 1
    return render(
        request,
        "customer/item_detail.html",
        _session_ctx(session, item=item, qty=qty, note=request.GET.get("note", ""), category=category),
    )


def _cart_fragment(request, session, **extra):
    summary = svc.get_cart_summary(session)
    return render(
        request,
        "customer/partials/cart_body.html",
        {
            "table": svc.serialize_table(session),
            "cart": summary["cart_items"],
            "cart_lines": summary["cart_lines"],
            "cart_count": summary["cart_count"],
            "cart_total": summary["cart_total"],
            "request_id": str(uuid.uuid4()),
            "oob": True,
            **extra,
        },
    )


def _render_cart(request, session, error_msg=None):
    summary = svc.get_cart_summary(session)
    return render(
        request,
        "customer/cart.html",
        {
            "table": svc.serialize_table(session),
            "cart": summary["cart_items"],
            "cart_lines": summary["cart_lines"],
            "cart_count": summary["cart_count"],
            "cart_total": summary["cart_total"],
            "request_id": str(uuid.uuid4()),
            "error_msg": error_msg,
            **_held_tables_ctx(session),
        },
    )


@svc.require_table_session
def cart(request):
    return _render_cart(request, request.table_session)


@require_POST
@svc.require_table_session
def cart_add(request, item_id):
    session = request.table_session
    try:
        qty = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        return HttpResponse("Invalid quantity", status=400)
    if not (1 <= qty <= svc.MAX_ITEM_QTY):
        return HttpResponse(f"Quantity must be between 1 and {svc.MAX_ITEM_QTY}", status=400)
    note = request.POST.get("note", "")
    ok, toast_msg = svc.add_to_cart(session, item_id, qty, note)
    if request.headers.get("HX-Request"):
        return render(request, "customer/partials/cart_bar.html",
                      _session_ctx(session, toast_msg=toast_msg, toast_kind="success" if ok else "error"))
    # The item page posts a plain form: keep the message for the next page.
    if ok:
        messages.success(request, toast_msg)
        return redirect("ordering:menu")
    messages.error(request, toast_msg)
    # item_detail fills the form with these again. Defaults are left out of the address.
    typed = {key: value for key, value, usual in (("qty", qty, 1), ("note", note, "")) if value != usual}
    url = reverse("ordering:item_detail", args=[item_id])
    return redirect(f"{url}?{urlencode(typed)}" if typed else url)  # goes on to the menu if the item is hidden


@require_POST
@svc.require_table_session
def cart_update(request, cart_item_id):
    session = request.table_session
    delta = None
    if "delta" in request.POST:
        try:
            delta = int(request.POST["delta"])
        except (TypeError, ValueError):
            return HttpResponse("Invalid delta", status=400)
    note = request.POST.get("note") if "note" in request.POST else None
    error = svc.update_cart_item(session, cart_item_id, delta=delta, note=note)
    return _cart_fragment(request, session, error_msg=error)


@require_POST
@svc.require_table_session
def cart_remove(request, cart_item_id):
    session = request.table_session
    removed_name = svc.remove_cart_item(session, cart_item_id)
    if not removed_name:
        return _cart_fragment(request, session)
    return _cart_fragment(request, session, toast_msg=f"Removed {removed_name}")


@require_POST
@svc.require_table_session
def cart_submit(request):
    session = request.table_session
    request_id = request.POST.get("request_id", "")
    order, error_msg = svc.submit_order(session, request_id, request.POST.get("shown_total"))
    if error_msg:
        return _render_cart(request, session, error_msg=error_msg)
    return redirect("ordering:status_order", order_id=order.order_id)


@svc.require_table_session
def payment(request, order_id):
    session = request.table_session
    if svc.is_order_at_another_table(session, order_id):
        return redirect("ordering:status")  # shows the way back to that table

    order = get_object_or_404(
        Order.objects.select_related("table", "payment").prefetch_related("items"),
        order_id=order_id,
        table_session=session,
    )
    if request.method == "POST":
        raw_method = request.POST.get("method", "")
        try:
            outcome, order = svc.process_customer_payment(session, order_id, raw_method)
        except ValueError:
            return HttpResponse("Invalid payment method", status=400)
        except Order.DoesNotExist:
            return HttpResponse("Order not found", status=404)
        if outcome == "EXPIRED":
            return redirect("ordering:payment", order_id=order.order_id)
        if outcome == "FAILED":
            return HttpResponse("Payment failed", status=502)
        return redirect("ordering:status_order", order_id=order.order_id)

    expired = svc.lazy_expire_if_needed(order)
    if order.status not in (OrderStatus.AWAITING_PAYMENT, OrderStatus.CANCELLED):
        return redirect("ordering:status_order", order_id=order.order_id)

    seconds_left = 0
    if order.payment_deadline and not expired:
        seconds_left = max(0, int((order.payment_deadline - timezone.now()).total_seconds()))

    selected_method = request.GET.get("method", "")
    if selected_method not in svc.PAYMENT_METHOD_MAP:
        try:
            selected_method = svc.PAYMENT_METHOD_REVERSE_MAP.get(order.payment.method, "cash")
        except ObjectDoesNotExist:
            selected_method = "cash"

    lines = [
        {"name": li.item_name_snapshot, "qty": li.quantity, "note": li.notes or ""}
        for li in order.items.all()
    ]
    order_ctx = {
        "id": order.order_id,
        "table": order.table.table_number,
        "status": order.status,
        "total": order.total_amount,
    }
    return render(
        request,
        "customer/payment.html",
        _session_ctx(
            session,
            order=order_ctx,
            lines=lines,
            window=settings.PAYMENT_WINDOW_MINUTES,
            methods=METHODS,
            method=selected_method,
            order_label=f"Order #{order.order_id} · Table {order.table.table_number}",
            seconds_left=seconds_left,
            expired=expired,
            item_count=sum(l["qty"] for l in lines),
            line_count=len(lines),
        ),
    )


def _fmt_hhmm(dt) -> str:
    return timezone.localtime(dt).strftime("%H:%M") if dt else ""


def _tracker(order):
    """Everything the status page shows about one order."""
    svc.lazy_expire_if_needed(order)

    payment_obj = None
    try:
        payment_obj = order.payment
    except ObjectDoesNotExist:
        pass

    paid_at = payment_obj.paid_at if payment_obj and payment_obj.status == PaymentStatus.SUCCESS else None
    payment_method = payment_obj.get_method_display() if payment_obj else None
    cash_pending = bool(
        payment_obj
        and payment_obj.method == PaymentMethod.CASH
        and payment_obj.status == PaymentStatus.PENDING
        and order.status == OrderStatus.AWAITING_PAYMENT
    )

    step_times = {
        OrderStatus.PENDING: _fmt_hhmm(order.created_at),
        OrderStatus.AWAITING_PAYMENT: _fmt_hhmm(order.confirmed_at),
        OrderStatus.PAID: _fmt_hhmm(paid_at),
        OrderStatus.PREPARING: _fmt_hhmm(order.preparing_at),
        OrderStatus.READY: _fmt_hhmm(order.ready_at),
        OrderStatus.SERVED: _fmt_hhmm(order.served_at),
    }

    rejected = order.status == OrderStatus.REJECTED
    cancelled = order.status == OrderStatus.CANCELLED
    is_terminal = order.status in TERMINAL_STATUSES
    can_pay = order.status == OrderStatus.AWAITING_PAYMENT

    step_order = [s[0] for s in STEP_DEFS]
    idx = step_order.index(order.status) if order.status in step_order else -1
    steps = []
    for i, (name, icon, hint_tpl) in enumerate(STEP_DEFS):
        if order.status == OrderStatus.SERVED:
            state = "done"
        elif i < idx:
            state = "done"
        elif i == idx:
            state = "current"
        else:
            state = "todo"
        steps.append(
            {
                "name": name,
                "icon": icon,
                "time": step_times.get(name, ""),
                "hint": hint_tpl.format(window=settings.PAYMENT_WINDOW_MINUTES),
                "state": state,
            }
        )

    lines = [
        {"name": li.item_name_snapshot, "qty": li.quantity, "note": li.notes or ""}
        for li in order.items.all()
    ]
    order_ctx = {
        "id": order.order_id,
        "table": order.table.table_number,
        "status": order.status,
        "created": _fmt_hhmm(order.created_at),
        "total": order.total_amount,
    }
    return {
        "order": order_ctx,
        "steps": steps,
        "lines": lines,
        "rejected": rejected,
        "cancelled": cancelled,
        "is_terminal": is_terminal,
        "can_pay": can_pay,
        "cash_pending": cash_pending,
        "payment_method": payment_method,
        "reason": order.rejection_reason or "",
    }


@svc.require_table_session
def status(request, order_id=None):
    """UC06: all orders of this visit, newest first. An order_id opens the page at that order."""
    session = request.table_session
    if order_id is not None and svc.is_order_at_another_table(session, order_id):
        return redirect("ordering:status")
    orders = list(
        Order.objects.select_related("table", "payment")
        .prefetch_related("items")
        .filter(table_session=session)
        .order_by("-created_at", "-order_id")
    )
    if order_id is not None and order_id not in [order.order_id for order in orders]:
        raise Http404("Order not found")
    trackers = [_tracker(order) for order in orders]
    for t in trackers:
        # Only a served order starts closed. A rejected one stays open, so the reason is visible.
        t["open"] = t["order"]["status"] != OrderStatus.SERVED or t["order"]["id"] == (order_id or orders[0].order_id)
    return render(
        request,
        "customer/status.html",
        _session_ctx(session, trackers=trackers, empty=not orders, table_label=f"Table {session.table.table_number}"),
    )


@svc.require_table_session
def status_tracker(request, order_id):
    session = request.table_session
    order = (
        Order.objects.select_related("table", "payment").prefetch_related("items")
        .filter(order_id=order_id, table_session=session)
        .first()
    )
    if not order:
        # A tab left open from another table: leave for My Orders instead of failing every 5 seconds.
        if request.headers.get("HX-Request"):
            return HttpResponse(status=204, headers={"HX-Redirect": reverse("ordering:status")})
        raise Http404("Order not found")
    return render(request, "customer/partials/tracker.html", {"t": _tracker(order), "refresh": True})
