"""Customer views (prototype): read mock data, keep the cart in process memory.
In the real system these use the table session + Model package."""
import copy

from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from config import mock_data as md

_CART = copy.deepcopy(md.CART)
_LAST_REMOVED = {}          # last removed cart line + position, for the Undo toast
PAYMENT_SECONDS_LEFT = 581  # demo value: time left of the 10-minute payment window
ORDER_ID = 1052
STEPS = [("Pending", "bi-hourglass-split", "10:42", "Waiting for the kitchen to confirm"),
         ("Awaiting Payment", "bi-wallet2", "10:43", f"Confirmed by kitchen — pay within {md.PAYMENT_WINDOW_MINUTES} minutes"),
         ("Paid", "bi-cash-coin", "10:46", "Payment received"),
         ("Preparing", "bi-fire", "10:47", "The barista is making your drinks"),
         ("Ready", "bi-bell", "", "A waiter will bring it to your table"),
         ("Served", "bi-check2-circle", "", "Enjoy!")]


METHODS = [("cash", "bi-cash-stack", "Cash", "Pay at the counter — the cashier confirms"),
           ("ewallet", "bi-phone", "E-wallet", "MoMo / ZaloPay (simulated)"),
           ("card", "bi-credit-card-2-front", "Bank card", "Visa / Mastercard / ATM card (simulated)")]


def _items():
    return {i["id"]: i for i in md.MENU_ITEMS}


def _cat_active():
    return {c["id"] for c in md.CATEGORIES if c["is_active"]}


def _visible_items():
    ok = _cat_active()
    return [i for i in md.MENU_ITEMS if i["is_active"] and i["category_id"] in ok]


def _totals():
    return {"cart_lines": len(_CART), "cart_count": sum(l["quantity"] for l in _CART),
            "cart_total": sum(l["quantity"] * l["unit_price"] for l in _CART)}


def _ctx(**extra):
    return {"table": md.CURRENT_TABLE, **_totals(), **extra}


def scan(request, table_token):
    """UC01: QR scan starts the table session, then shows the menu."""
    if request.GET.get("demo") == "locked":     # another phone already holds the table lock
        return redirect("ordering:table_in_use")
    resp = redirect("ordering:contact")
    resp.set_cookie("table_session", md.CURRENT_TABLE["session_id"])  # real system: TableSession row
    return resp


def contact(request):
    """UC01 (optional step): customer may leave name + phone; both optional. Stored 7 days only."""
    if request.method == "POST":   # prototype: real system stores on the order, anonymised after 7 days
        return redirect("ordering:menu")
    return render(request, "customer/contact.html", {"table": md.CURRENT_TABLE, "retention_days": md.CONTACT_RETENTION_DAYS})


def table_in_use(request):
    """UC01 alternative flow: the table lock is held by the first phone (the Cashier releases it after the customer has paid and left; it also expires after 2 hours idle)."""
    return render(request, "customer/table_in_use.html", {"table": md.CURRENT_TABLE})


def menu(request):
    """UC02. Filters live in the query string: ?cat=<category id>&q=<search text>."""
    cats = [c for c in md.CATEGORIES if c["is_active"]]
    try:
        cat_id = int(request.GET.get("cat", ""))
    except ValueError:
        cat_id = None
    q = request.GET.get("q", "").strip()
    items = [i for i in _visible_items() if not q or q.lower() in i["name"].lower()]
    groups = [{"category": c, "items": [i for i in items if i["category_id"] == c["id"]]}
              for c in cats if cat_id in (None, c["id"])]
    return render(request, "customer/menu.html",
                  _ctx(groups=[g for g in groups if g["items"]], categories=cats, active_cat=cat_id, q=q))


def item_detail(request, item_id):
    item = _items().get(item_id)
    if not item or not item["is_active"]:
        return redirect("ordering:menu")
    try:
        qty = max(1, int(request.GET.get("qty", 1)))
    except ValueError:
        qty = 1
    return render(request, "customer/item_detail.html",
                  _ctx(item=item, qty=qty, note=request.GET.get("note", ""),
                       category=next(c for c in md.CATEGORIES if c["id"] == item["category_id"])))


def _cart_fragment(request, **extra):
    return render(request, "customer/partials/cart_body.html", _ctx(cart=_CART_VIEW(), oob=True, **extra))


def _CART_VIEW():
    return [{**l, "line_total": l["quantity"] * l["unit_price"], "icon": _items()[l["item_id"]]["icon"]} for l in _CART]


def cart(request):
    if request.GET.get("demo") == "empty":      # empty-state preview (nothing is deleted)
        return render(request, "customer/cart.html",
                      {"table": md.CURRENT_TABLE, "cart": [], "cart_lines": 0, "cart_count": 0, "cart_total": 0})
    return render(request, "customer/cart.html", _ctx(cart=_CART_VIEW()))


@require_POST
def cart_add(request, item_id):
    item = _items()[item_id]
    qty = max(1, int(request.POST.get("quantity", 1)))
    note = request.POST.get("note", "").strip()
    if item["is_available"]:
        for l in _CART:
            if l["item_id"] == item_id and l["note"] == note:
                l["quantity"] += qty
                break
        else:
            _CART.append({"item_id": item_id, "name": item["name"], "unit_price": item["price"], "quantity": qty, "note": note})
    if request.headers.get("HX-Request"):
        return render(request, "customer/partials/cart_bar.html",
                      _ctx(toast_msg=f"Added {qty} × {item['name']}" if item["is_available"] else f"{item['name']} is sold out"))
    return redirect("ordering:menu")


@require_POST
def cart_update(request, item_id):
    for l in _CART:
        if l["item_id"] == item_id:
            if "delta" in request.POST:
                l["quantity"] = max(1, l["quantity"] + int(request.POST["delta"]))
            if "note" in request.POST:
                l["note"] = request.POST["note"].strip()
    return _cart_fragment(request)


@require_POST
def cart_remove(request, item_id):
    pos = next((n for n, l in enumerate(_CART) if l["item_id"] == item_id), None)
    if pos is None:
        return _cart_fragment(request)
    _LAST_REMOVED.update(line=_CART.pop(pos), pos=pos)
    return _cart_fragment(request, toast_msg=f"Removed {_LAST_REMOVED['line']['name']}", undo_url=reverse("ordering:cart_restore"))


@require_POST
def cart_restore(request):
    """Undo for 'remove from cart' (destructive action → undo window)."""
    if _LAST_REMOVED:
        _CART.insert(_LAST_REMOVED["pos"], _LAST_REMOVED.pop("line"))
        _LAST_REMOVED.clear()
    return _cart_fragment(request, toast_msg="Item restored")


@require_POST
def cart_submit(request):
    return redirect("ordering:status_order", order_id=ORDER_ID)


def _order(order_id):
    return next((o for o in md.ORDERS if o["id"] == order_id), md.ORDERS[0])


def payment(request, order_id=ORDER_ID):
    order = {**_order(ORDER_ID), "status": "Awaiting Payment"}  # 1052 as confirmed by kitchen
    lines = [{"name": n, "qty": q, "note": note} for n, q, note in order["items"]]
    if request.method == "POST":
        return redirect("ordering:status_order", order_id=order_id)
    expired = request.GET.get("demo") == "expired"   # error state: deadline T passed → Cancelled
    if expired:
        order["status"] = "Cancelled"
    return render(request, "customer/payment.html",
                  _ctx(order=order, lines=lines, window=md.PAYMENT_WINDOW_MINUTES, methods=METHODS, method=request.GET.get("method", "cash"),
                       order_label=f"Order #{order['id']} · Table {order['table']}", seconds_left=0 if expired else PAYMENT_SECONDS_LEFT, expired=expired,
                       item_count=sum(l["qty"] for l in lines), line_count=len(lines)))


def _status_ctx(request, order_id):
    rejected = request.GET.get("demo") == "rejected"
    order = _order(1038) if rejected else _order(ORDER_ID)
    current = "Preparing"
    idx = [s[0] for s in STEPS].index(current)
    steps = [{"name": n, "icon": ic, "time": t, "hint": h,
              "state": "done" if i < idx else "current" if i == idx else "todo"} for i, (n, ic, t, h) in enumerate(STEPS)]
    lines = [{"name": n, "qty": q, "note": note} for n, q, note in order["items"]]
    return _ctx(order={**order, "status": "Rejected" if rejected else current}, steps=steps, lines=lines,
                rejected=rejected, payment_method="Cash", reason="Avocado out of stock", order_id=order["id"] if rejected else (order_id or ORDER_ID),
                table_number=order["table"] if rejected else None,
                table_label=f"Table {order['table'] if rejected else md.CURRENT_TABLE['number']}")


def status(request, order_id=None):
    if request.GET.get("demo") == "empty":      # no order yet in this table session
        return render(request, "customer/status.html", _ctx(order=None, empty=True, table_label=f"Table {md.CURRENT_TABLE['number']}"))
    return render(request, "customer/status.html", _status_ctx(request, order_id))


def status_tracker(request, order_id):
    return render(request, "customer/partials/tracker.html", _status_ctx(request, order_id))
