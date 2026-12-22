"""Day simulator: act as customer, kitchen, cashier, waiter or manager over HTTP, then check the data.

Only for a throw-away database whose name (for SQLite: the file name, not the folders) has "sim", "test" or
"load" as a word of its own, for example qrcafe_sim. The running server and this script must use the same database (same DB_* or SQLITE_PATH environment variables).

    python tools/day_sim.py <actor> <action> [args...]     # actor: c1..c9, kitchen, cashier, waiter, manager
    python tools/day_sim.py <actor> burst <n> <action> [args...]   # the same action n times at once
    python tools/day_sim.py <actor> raw GET|POST <path> [key=value ...]
    python tools/day_sim.py chaos --seconds 120 --threads 10 --seed 1
    python tools/day_sim.py check                          # data invariants and server errors

Use "-" to skip an argument. SIM_URL (server), SIM_PASSWORD (staff accounts), SIM_DIR (cookies, journal), SIM_SERVER_LOG.
"""
import html
import json
import os
import random
import re
import sys
import threading
import time
import uuid
from collections import Counter
from http.cookiejar import LWPCookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from django.db import connection, connections  # noqa: E402
from django.db.models import Count  # noqa: E402

from management.models import Category, MenuItem  # noqa: E402
from ordering.models import (CartItem, Order, OrderStatus, Payment, PaymentStatus, ServiceEvent,  # noqa: E402
                             Table, TableSession)
from staff.models import StaffAccount  # noqa: E402
from tools.speed_check import is_test_database  # noqa: E402

BASE = os.environ.get("SIM_URL", "http://127.0.0.1:8002")
SIM_DIR = Path(os.environ.get("SIM_DIR", "sim"))
STAFF = {"kitchen": "kitchen.tuan", "cashier": "cashier.minh", "waiter": "waiter.lan", "waiter2": "waiter.khoa",
         "manager": "manager.hoa"}
LOCK = threading.Lock()

if not is_test_database(str(connection.settings_dict["NAME"])):
    raise SystemExit("Refusing to run: the database name must have 'sim', 'test' or 'load' as a word.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Actor:
    def __init__(self, name):
        self.name = name
        SIM_DIR.mkdir(parents=True, exist_ok=True)
        self.jar = LWPCookieJar(str(SIM_DIR / f"{name}.cookies"))
        if Path(self.jar.filename).exists():
            self.jar.load(ignore_discard=True)
        self.opener = build_opener(HTTPCookieProcessor(self.jar), NoRedirect)
        self.quiet = False

    def cookie(self, key):
        return next((c.value for c in self.jar if c.name == key), "")

    def request(self, method, path, data=None, hx=True, follow=True):
        headers = {"User-Agent": "qrcafe-day-sim/1.0"}
        if hx and method == "POST" or path.endswith(("/list/", "/body/", "/tracker/", "/table/", "/items/", "/data/")):
            headers["HX-Request"] = "true"
        body = None
        if method == "POST":
            if not self.cookie("csrftoken"):
                self.request("GET", "/staff/login/", follow=False)
            headers["X-CSRFToken"] = self.cookie("csrftoken")
            body = urlencode(data or {}).encode()
        try:
            response = self.opener.open(Request(BASE + path.replace(" ", "%20"), body, headers, method=method), timeout=30)
        except HTTPError as error:
            response = error
        except Exception as exc:  # server down, timeout
            self.log(method, path, data, 0, str(exc))
            return 0, "", {}
        status, text = response.getcode(), response.read().decode("utf-8", "replace")
        headers_out = dict(response.headers)
        with LOCK:
            self.jar.save(ignore_discard=True)
        target = headers_out.get("Location") or headers_out.get("HX-Redirect")
        self.log(method, path, data, status, target or messages(text))
        if follow and target and method == "GET":
            return self.request("GET", target.replace(BASE, ""), follow=False)
        return status, text, headers_out

    def log(self, method, path, data, status, note):
        safe = {k: v for k, v in (data or {}).items() if k != "password"}
        entry = {"t": time.strftime("%H:%M:%S"), "actor": self.name, "method": method, "path": path,
                 "data": safe, "status": status, "note": note}
        with LOCK:
            with open(SIM_DIR / "journal.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            if not self.quiet or status >= 500 or status == 0:
                print(f"{self.name}: {method} {path} {safe or ''} -> {status} {note}")

    def login(self):
        password = os.environ.get("SIM_PASSWORD", "")
        self.request("GET", "/staff/login/")
        self.request("POST", "/staff/login/", {"username": STAFF[self.name], "password": password}, hx=False)


def messages(text):
    """The messages a person would notice on the page."""
    found = re.findall(r'<(?:div|p|span|strong)[^>]*class="[^"]*(?:alert|toast-body|invalid-feedback|title|flash)'
                       r'[^"]*"[^>]*>(.*?)</(?:div|p|span|strong)>', text, re.S)
    found += re.findall(r'data-(?:toast|message|flash)="([^"]+)"', text)
    clean = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", f)).split()) for f in found]
    return " | ".join(dict.fromkeys(c for c in clean if c))[:400]


def pick(values, given=None):
    values = list(values)
    if given is not None:
        return given
    return random.choice(values) if values else 0


def orders(*statuses):
    qs = Order.objects.filter(status__in=statuses) if statuses else Order.objects.all()
    return list(qs.order_by("-order_id").values_list("order_id", flat=True)[:15])


def my_session(a):
    return TableSession.objects.filter(pk=a.cookie("table_session")).first()


# ------------------------------------------------------------------ actions
def c_scan(a, table=None):
    tables = dict(Table.objects.values_list("table_number", "table_token"))
    number = table or random.choice(sorted(tables)[:5])   # few tables, so phones collide
    a.request("GET", f"/t/{tables.get(number, number)}/")


def c_menu(a, q=""):
    a.request("GET", "/menu/" + (f"?q={q}" if q else ""))


def c_item(a, item=None):
    a.request("GET", f"/menu/item/{pick(MenuItem.objects.values_list('pk', flat=True), item)}/")


def c_add(a, item=None, qty=None, note=None):
    a.request("POST", f"/cart/add/{pick(MenuItem.objects.values_list('pk', flat=True), item)}/",
              {"quantity": qty if qty is not None else random.choice([1, 1, 2, 3, 19, 20]),
               "note": note if note is not None else random.choice(["", "", "less sugar", "no ice", "x" * 200])},
              hx=random.random() < 0.7)


def cart_lines(a):
    return list(CartItem.objects.filter(cart__table_session_id=a.cookie("table_session"))
                .values_list("pk", flat=True))


def c_cart(a):
    a.request("GET", "/cart/")
    print("  cart lines:", cart_lines(a))


def c_update(a, line=None, delta=None):
    a.request("POST", f"/cart/update/{pick(cart_lines(a), line)}/", {"delta": delta or random.choice([1, -1, 25])})


def c_remove(a, line=None):
    a.request("POST", f"/cart/remove/{pick(cart_lines(a), line)}/")


def c_submit(a, request_id=None, total=None):
    data = {"request_id": request_id or str(uuid.uuid4())}
    if total:
        data["shown_total"] = total
    a.request("POST", "/cart/submit/", data, hx=False)


def my_orders(a):
    return list(Order.objects.filter(table_session_id=a.cookie("table_session")).values_list("pk", flat=True))


def c_pay(a, order=None, method=None):
    order_id = pick(my_orders(a), order)
    a.request("POST", f"/order/{order_id}/pay/", {"method": method or random.choice(["cash", "ewallet", "card"])},
              hx=False)


def c_status(a, order=None):
    a.request("GET", f"/order/{order}/status/" if order else "/order/status/")
    print("  my orders:", list(Order.objects.filter(table_session_id=a.cookie("table_session"))
                               .values_list("pk", "status")))


def c_tracker(a, order=None):
    a.request("GET", f"/order/{pick(orders(), order)}/status/tracker/")


def k_queue(a):
    a.request("GET", "/staff/kitchen/queue/list/")
    print("  pending:", orders(OrderStatus.PENDING), " paid/preparing:",
          list(Order.objects.filter(status__in=["Paid", "Preparing"]).values_list("pk", "status")[:15]))


def k_confirm(a, order=None):
    a.request("POST", f"/staff/kitchen/queue/{pick(orders('Pending'), order)}/confirm/")


def k_reject(a, order=None, reason=None):
    a.request("POST", "/staff/kitchen/queue/reject/",
              {"order_id": pick(orders("Pending"), order),
               "reason": reason if reason is not None else random.choice(["out of milk", "", "x" * 300])})


def k_advance(a, order=None, expected=None):
    order_id = pick(orders("Paid", "Preparing"), order)
    current = Order.objects.filter(pk=order_id).values_list("status", flat=True).first()
    a.request("POST", f"/staff/kitchen/prep/{order_id}/advance/",
              {"expected": expected or random.choice([current, current, current, "Paid", "Preparing"])})


def k_toggle(a, item=None, state=None):
    state = state or random.choice(["on", "on", "off"])
    a.request("POST", f"/staff/kitchen/availability/{pick(MenuItem.objects.values_list('pk', flat=True), item)}/toggle/",
              {"available": "on"} if state == "on" else {})


def s_list(a, q=""):
    a.request("GET", "/staff/cashier/body/" + (f"?q={q}" if q else ""))
    print("  waiting cash:", list(Order.objects.filter(status="Awaiting Payment", payment__method="Cash")
                                  .values_list("pk", flat=True)), " awaiting (no cash):",
          orders("Awaiting Payment"))


def s_confirm(a, order=None):
    a.request("POST", f"/staff/cashier/{pick(orders('Awaiting Payment', 'Paid'), order)}/confirm/")


def s_history(a, query=None):
    query = query if query is not None else random.choice(
        ["", "status=Pending", "status=Cancelled&table=02", "table=01", "q=1", "method=Cash", "date_to=1999-01-01"])
    a.request("GET", "/staff/history/list/?" + query)


def s_detail(a, order=None):
    a.request("GET", f"/staff/history/{pick(orders(), order)}/")


def s_release(a, table=None, confirmed=None):
    active = TableSession.objects.filter(is_active=True)
    table_id = pick(active.values_list("table_id", flat=True), table)
    if confirmed is None and random.random() < 0.6:
        confirmed = ",".join(str(pk) for pk in Order.objects.filter(
            table_session__in=active.filter(table_id=table_id), status__in=["Pending", "Awaiting Payment"])
            .values_list("pk", flat=True))
    a.request("POST", f"/staff/history/release/{table_id}/", {"confirmed": confirmed or ""})


def w_tasks(a):
    a.request("GET", "/staff/waiter/tasks/list/")
    print("  ready (order, waiter):", list(ServiceEvent.objects.filter(order__status="Ready")
                                           .values_list("order_id", "waiter__username")))


def w_serve(a, order=None):
    a.request("POST", f"/staff/waiter/tasks/{pick(orders('Ready'), order)}/serve/")


def w_logout(a):
    a.request("POST", "/staff/logout/", hx=False)


def m_items(a, query=""):
    a.request("GET", "/staff/manage/menu/items/" + (f"?{query}" if query else ""))


def m_save(a, item=None, price=None, name=None):
    category = pick(Category.objects.values_list("pk", flat=True))
    data = {"id": item or "", "name": name or f"Sim drink {random.randint(1, 999)}",
            "price": price if price is not None else random.choice(["45000", "0", "-1", "abc", "sNaN", "1.5"]),
            "category_id": category, "is_available": "on", "is_active": "on"}
    a.request("POST", "/staff/manage/menu/items/save/", data)


def m_price(a, item=None, price=None):
    row = MenuItem.objects.get(pk=pick(MenuItem.objects.values_list("pk", flat=True), item and int(item)))
    a.request("POST", "/staff/manage/menu/items/save/",
              {"id": row.pk, "name": row.name, "category_id": row.category_id, "is_active": "on",
               "is_available": "on" if row.is_available else "",
               "price": price or random.choice(["30000", "52000", "61000"])})


def m_item(a, action=None, item=None, to=None):
    action = action or random.choice(["available", "active", "delete"])
    pk = pick(MenuItem.objects.values_list("pk", flat=True), item)
    a.request("POST", f"/staff/manage/menu/items/{pk}/{action}/",
              {"to": to if to is not None else random.choice(["1", "1", "0"])})


def m_category(a, category=None, to=None):
    pk = pick(Category.objects.values_list("pk", flat=True), category)
    a.request("POST", f"/staff/manage/menu/categories/{pk}/toggle/", {"to": to or random.choice(["1", "1", "0"])})


def m_account(a, username="waiter.khoa", to=None):
    pk = StaffAccount.objects.get(username=username).pk
    a.request("POST", f"/staff/manage/accounts/{pk}/toggle/", {"to": to or random.choice(["1", "0"])})


def m_reports(a, query="preset=7"):
    a.request("GET", f"/staff/manage/reports/data/?{query}")


def badges(a):
    a.request("GET", "/staff/badges/")


ROLES = {
    "c": {"scan": c_scan, "menu": c_menu, "item": c_item, "add": c_add, "cart": c_cart, "update": c_update,
          "remove": c_remove, "submit": c_submit, "pay": c_pay, "status": c_status, "tracker": c_tracker},
    "kitchen": {"queue": k_queue, "confirm": k_confirm, "reject": k_reject, "advance": k_advance,
                "toggle": k_toggle, "badges": badges},
    "cashier": {"list": s_list, "confirm": s_confirm, "history": s_history, "detail": s_detail,
                "release": s_release, "badges": badges},
    "waiter": {"tasks": w_tasks, "serve": w_serve, "logout": w_logout, "badges": badges},
    "manager": {"items": m_items, "save": m_save, "price": m_price, "item": m_item, "category": m_category,
                "account": m_account, "reports": m_reports, "history": s_history, "release": s_release},
}


def role_of(name):
    return "c" if re.fullmatch(r"c\d+", name) else name.rstrip("2")


def act(actor, action, args):
    role = role_of(actor.name)
    if action == "raw":
        method, path, *pairs = args
        actor.request(method.upper(), path, dict(p.split("=", 1) for p in pairs))
        return
    if action == "login":
        actor.login()
        return
    if role != "c" and not actor.cookie("staff_session_token"):
        actor.login()
    ROLES[role][action](actor, *[None if a in ("", "-") else a for a in args])


def burst(actor_name, count, action, args):
    barrier = threading.Barrier(count)
    seed = random.random()

    def one():
        actor = Actor(actor_name)
        barrier.wait()
        try:
            random.seed(seed)   # the same choice in every copy: a real double click
            act(actor, action, args)
        finally:
            connections["default"].close()

    threads = [threading.Thread(target=one) for _ in range(count)]
    [t.start() for t in threads]
    [t.join() for t in threads]


# ------------------------------------------------------------------ random day
WEIGHTS = {"c": {"scan": 10, "menu": 3, "item": 3, "add": 18, "cart": 2, "update": 4, "remove": 2, "submit": 14,
                 "pay": 14, "status": 5, "tracker": 2},
           "kitchen": {"queue": 3, "confirm": 10, "reject": 2, "advance": 14, "toggle": 3, "badges": 1},
           "cashier": {"list": 3, "confirm": 10, "history": 4, "detail": 2, "release": 3},
           "waiter": {"tasks": 4, "serve": 10, "logout": 0.3, "badges": 1},
           "manager": {"items": 2, "save": 2, "price": 3, "item": 3, "category": 1, "account": 1, "reports": 2,
                       "release": 1}}


def chaos(seconds, threads, seed):
    names = ([f"c{i}" for i in range(1, max(2, threads - 4))]) + ["kitchen", "cashier", "waiter", "manager"]
    end, done = time.time() + seconds, Counter()

    def play(name, index):
        rng = random.Random(seed * 1000 + index)
        actor = Actor(name)
        actor.quiet = True
        weights = WEIGHTS[role_of(name)]
        while time.time() < end:
            action = rng.choices(list(weights), list(weights.values()))[0]
            try:
                if rng.random() < 0.06:   # double click / impatient refresh
                    burst(name, rng.randint(2, 5), action, [])
                    actor = Actor(name)
                    actor.quiet = True
                else:
                    act(actor, action, [])
                done[action] += 1
            except Exception as exc:
                print(f"harness error {name} {action}: {type(exc).__name__}: {exc}")
            time.sleep(rng.random() * 0.15)
        connections["default"].close()

    workers = [threading.Thread(target=play, args=(n, i)) for i, n in enumerate(names)]
    with open(os.devnull, "w", encoding="utf-8") as hidden:
        real, sys.stdout = sys.stdout, hidden
        try:
            [w.start() for w in workers]
            [w.join() for w in workers]
        finally:
            sys.stdout = real
    print("actions:", dict(done))


# ------------------------------------------------------------------ invariants
def check():
    broken = []
    paid_states = ["Paid", "Preparing", "Ready", "Served"]
    for o in Order.objects.prefetch_related("items").select_related("payment", "service_event"):
        payment = getattr(o, "payment", None)
        event = getattr(o, "service_event", None)
        paid = bool(payment and payment.status == PaymentStatus.SUCCESS)
        if o.status in paid_states and not paid:
            broken.append(f"order {o.pk} is {o.status} without a successful payment")
        if paid and o.status not in paid_states:
            broken.append(f"order {o.pk} has a successful payment but is {o.status}")
        if o.total_amount != sum(i.subtotal for i in o.items.all()):
            broken.append(f"order {o.pk} total {o.total_amount} differs from its lines")
        if payment and paid and payment.amount != o.total_amount:
            broken.append(f"order {o.pk} paid {payment.amount}, total {o.total_amount}")
        if o.status == "Served" and not (event and event.served_at):
            broken.append(f"order {o.pk} Served without served_at")
        if o.status == "Rejected" and not o.rejection_reason:
            broken.append(f"order {o.pk} Rejected without a reason")
        if o.status == "Awaiting Payment" and not o.payment_deadline:
            broken.append(f"order {o.pk} Awaiting Payment without a deadline")
    for row in TableSession.objects.filter(is_active=True).values("table__table_number").annotate(n=Count("pk")):
        if row["n"] > 1:
            broken.append(f"table {row['table__table_number']} has {row['n']} active visits")
    empty = TableSession.objects.filter(is_active=True, orders__isnull=True).values("locked_by").annotate(
        n=Count("pk"))
    broken += [f"one phone holds {r['n']} tables without any order" for r in empty if r["n"] > 1]
    for table in Table.objects.exclude(status="Inactive"):
        active = table.sessions.filter(is_active=True).exists()
        if table.status == "Occupied" and not active:   # the app never marks a table Occupied itself
            broken.append(f"table {table.table_number} is {table.status} but active visit={active}")
    for line in CartItem.objects.filter(quantity__gt=20):
        broken.append(f"cart line {line.pk} has quantity {line.quantity}")
    print("order statuses:", dict(Counter(Order.objects.values_list("status", flat=True))))
    print("payments:", dict(Counter(Payment.objects.values_list("method", "status"))))
    print(f"broken invariants: {len(broken)}")
    for text in broken[:30]:
        print("  -", text)
    journal = SIM_DIR / "journal.jsonl"
    if journal.exists():
        rows = [json.loads(x) for x in journal.read_text(encoding="utf-8").splitlines()]
        print(f"requests: {len(rows)}; statuses:", dict(Counter(r["status"] for r in rows)))
        for key, n in Counter((r["method"], re.sub(r"\d+", "N", r["path"]), r["status"])
                              for r in rows if r["status"] >= 500 or r["status"] == 0).most_common(15):
            print("  server error:", n, "x", key)
    log = Path(os.environ.get("SIM_SERVER_LOG", ""))
    if log.is_file():
        text = log.read_text(encoding="utf-8", errors="replace")
        errors = re.findall(r"^((?:[\w.]+\.)?\w*(?:Error|Exception|DoesNotExist|MultipleObjectsReturned): .{0,150})",
                            text, re.M)
        print("server log exceptions:", dict(Counter(errors).most_common(15)) or "none")


def main():
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    if args[0] == "check":
        check()
    elif args[0] == "chaos":
        options = dict(zip(args[1::2], args[2::2]))
        chaos(int(options.get("--seconds", 60)), int(options.get("--threads", 10)), int(options.get("--seed", 1)))
    else:
        name, action, rest = args[0], args[1], args[2:]
        if action == "burst":
            burst(name, int(rest[0]), rest[1], rest[2:])
        else:
            act(Actor(name), action, rest)


if __name__ == "__main__":
    main()
