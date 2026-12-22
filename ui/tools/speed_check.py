"""Load / speed check script for QR Code Cafe Ordering System (report §3.5).

Targets from report §3.5:
- 50 tables, 150 concurrent customer sessions
- Peak 300 requests/minute (5 req/s)
- 95% of requests answered in under 2.0 seconds (p95 < 2.0 s)
- Order history (UC12) and sales report (UC15) queries under 1.0 second

Usage (run against a live Gunicorn/WSGI server backed by MySQL 8 or SQLite):
    cd ui
    python tools/speed_check.py --base-url http://127.0.0.1:8000 --sessions 150 --rpm 300 --duration 60

Optional --prepare creates up to 50 tables and seeds demo data + 30 days of sample orders
in the configured Django database before measuring.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
import math
import os
from pathlib import Path
import random
import secrets
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener


UI_DIR = Path(__file__).resolve().parent.parent


def setup_django() -> None:
    if str(UI_DIR) not in sys.path:
        sys.path.insert(0, str(UI_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django

    django.setup()


def prepare_database(num_tables: int, num_sessions: int, password: str) -> dict:
    """Ensure 50 tables, 150 active customer sessions, and staff sessions exist in DB."""
    from django.core.management import call_command
    from django.db import connection
    from django.utils import timezone

    from management.models import MenuItem
    from ordering.models import Order, Table, TableSession
    from staff import auth
    from staff.models import StaffAccount

    if not Table.objects.exists():
        call_command("seed_demo", password=password)
    if not Order.objects.exists():
        call_command("seed_orders")

    existing_tables = {t.table_number: t for t in Table.objects.all()}
    for idx in range(1, num_tables + 1):
        num = f"{idx:02d}"
        if num not in existing_tables:
            token = f"tok_load_{idx:02d}_{secrets.token_hex(4)}"
            existing_tables[num] = Table.objects.create(
                table_number=num,
                table_token=token,
                qr_code_url=f"http://127.0.0.1:8000/t/{token}/",
            )

    tables = list(Table.objects.order_by("table_number")[:num_tables])
    now = timezone.now()

    # Create or reuse active customer sessions for load test (tagged with load_ prefix)
    load_sessions = list(
        TableSession.objects.filter(table_session_id__startswith="load_sess_", is_active=True)
        .order_by("table_session_id")[:num_sessions]
    )
    to_create = []
    for i in range(len(load_sessions), num_sessions):
        tbl = tables[i % len(tables)]
        dev = f"load_dev_{i:04d}"
        to_create.append(
            TableSession(
                table_session_id=f"load_sess_{i:04d}",
                table=tbl,
                is_active=True,
                locked_by=dev,
                started_at=now,
                last_activity=now,
            )
        )
    if to_create:
        TableSession.objects.bulk_create(to_create)
        load_sessions = list(
            TableSession.objects.filter(table_session_id__startswith="load_sess_", is_active=True)
            .order_by("table_session_id")[:num_sessions]
        )

    item_ids = list(MenuItem.objects.filter(is_active=True).values_list("item_id", flat=True))
    staff_tokens = {}
    for username in ("manager.hoa", "cashier.minh", "kitchen.tuan", "waiter.lan"):
        acct = StaffAccount.objects.filter(username=username, is_active=True).first()
        if acct:
            sess = auth.create_staff_session(acct)
            staff_tokens[username] = sess.session_id

    return {
        "db_vendor": connection.vendor,
        "db_name": str(connection.settings_dict.get("NAME", "")),
        "customer_sessions": [(s.table_session_id, s.locked_by) for s in load_sessions],
        "item_ids": item_ids,
        "staff_tokens": staff_tokens,
    }


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil(len(sorted_vals) * pct / 100.0) - 1))
    return sorted_vals[idx]


def run_benchmark(
    base_url: str,
    prep: dict,
    rpm: int,
    duration_s: int,
    concurrency: int,
) -> dict:
    base = base_url.rstrip("/")
    customer_sessions = prep["customer_sessions"]
    item_ids = prep["item_ids"] or [1]
    staff_tokens = prep["staff_tokens"]

    # Weighted mix representing realistic cafe traffic:
    # 70% customer reads (menu, item detail, cart, status), 30% staff polling & reporting (UC12, UC15)
    endpoints: list[tuple[str, str, str]] = [
        ("customer_menu", "customer", "/menu/"),
        ("customer_menu", "customer", "/menu/"),
        ("customer_menu", "customer", "/menu/"),
        ("customer_item", "customer", f"/menu/item/{item_ids[0]}/"),
        ("customer_cart", "customer", "/cart/"),
        ("customer_status", "customer", "/order/status/"),
        ("customer_status", "customer", "/order/status/"),
        ("kitchen_queue", "kitchen.tuan", "/staff/kitchen/queue/list/"),
        ("cashier_body", "cashier.minh", "/staff/cashier/body/"),
        ("uc12_history", "cashier.minh", "/staff/history/"),
        ("uc15_reports_7d", "manager.hoa", "/staff/manage/reports/data/?preset=7"),
        ("uc15_reports_30d", "manager.hoa", "/staff/manage/reports/data/?preset=30"),
    ]

    interval = 60.0 / max(1, rpm)
    total_target = max(1, int(round(rpm * duration_s / 60.0)))

    lock = threading.Lock()
    latencies_all: list[float] = []
    latencies_by_ep: dict[str, list[float]] = defaultdict(list)
    status_counts: dict[int, int] = defaultdict(int)
    errors: list[str] = []

    def do_one(req_idx: int) -> None:
        rng = random.Random(req_idx + 1000)
        ep_name, actor, path = rng.choice(endpoints)
        if ep_name == "customer_item":
            path = f"/menu/item/{rng.choice(item_ids)}/"

        headers = {"User-Agent": "qrcafe-speed-check/1.0"}
        if actor == "customer":
            sess_id, dev_tok = customer_sessions[req_idx % len(customer_sessions)]
            headers["Cookie"] = f"table_session={sess_id}; device_token={dev_tok}"
        else:
            tok = staff_tokens.get(actor, "")
            headers["Cookie"] = f"staff_session_token={tok}"

        opener = build_opener(HTTPCookieProcessor(CookieJar()))
        req = Request(base + path, headers=headers, method="GET")
        t0 = time.perf_counter()
        code = 0
        err_msg = None
        try:
            with opener.open(req, timeout=10) as resp:
                resp.read()
                code = resp.status
        except HTTPError as exc:
            code = exc.code
            if code >= 500:
                err_msg = f"{ep_name} HTTP {code}"
        except URLError as exc:
            err_msg = f"{ep_name} URLError: {exc.reason}"
        except Exception as exc:
            err_msg = f"{ep_name} {type(exc).__name__}: {exc}"
        elapsed = time.perf_counter() - t0

        with lock:
            latencies_all.append(elapsed)
            latencies_by_ep[ep_name].append(elapsed)
            status_counts[code] += 1
            if err_msg:
                errors.append(err_msg)

    t_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = []
        for i in range(total_target):
            target_t = t_start + i * interval
            sleep_for = target_t - time.perf_counter()
            if sleep_for > 0:
                time.sleep(sleep_for)
            futures.append(pool.submit(do_one, i))
        for fut in futures:
            fut.result()
    elapsed_total = time.perf_counter() - t_start

    latencies_all.sort()
    achieved_rpm = len(latencies_all) * 60.0 / max(elapsed_total, 0.001)
    p50 = percentile(latencies_all, 50)
    p95 = percentile(latencies_all, 95)
    p99 = percentile(latencies_all, 99)
    max_lat = latencies_all[-1] if latencies_all else 0.0

    per_ep = {}
    for ep, vals in sorted(latencies_by_ep.items()):
        vals.sort()
        per_ep[ep] = {
            "count": len(vals),
            "p50_ms": round(percentile(vals, 50) * 1000, 1),
            "p95_ms": round(percentile(vals, 95) * 1000, 1),
            "max_ms": round(vals[-1] * 1000, 1),
        }

    return {
        "db_vendor": prep["db_vendor"],
        "sessions": len(customer_sessions),
        "concurrency": concurrency,
        "requests": len(latencies_all),
        "duration_s": round(elapsed_total, 2),
        "achieved_rpm": round(achieved_rpm, 1),
        "status_counts": dict(status_counts),
        "errors": len(errors),
        "sample_errors": errors[:5],
        "p50_ms": round(p50 * 1000, 1),
        "p95_ms": round(p95 * 1000, 1),
        "p99_ms": round(p99 * 1000, 1),
        "max_ms": round(max_lat * 1000, 1),
        "per_endpoint": per_ep,
        "pass_p95": p95 < 2.0 and len(errors) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="QR Cafe load/speed check (§3.5 targets)")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Running server URL")
    parser.add_argument("--tables", type=int, default=50, help="Number of tables to ensure (default 50)")
    parser.add_argument("--sessions", type=int, default=150, help="Concurrent customer sessions (default 150)")
    parser.add_argument("--rpm", type=int, default=300, help="Target requests per minute (default 300)")
    parser.add_argument("--duration", type=int, default=60, help="Duration in seconds (default 60)")
    parser.add_argument("--concurrency", type=int, default=30, help="Worker thread pool size (default 30)")
    parser.add_argument("--seed-password", default="load-test-pass-123", help="Password if seed_demo is needed")
    args = parser.parse_args()

    setup_django()
    prep = prepare_database(args.tables, args.sessions, args.seed_password)
    print(
        f"Prepared DB={prep['db_vendor']} ({prep['db_name']}), "
        f"sessions={len(prep['customer_sessions'])}, target={args.rpm} rpm for {args.duration}s..."
    )
    res = run_benchmark(args.base_url, prep, args.rpm, args.duration, args.concurrency)

    print("\n=== SPEED CHECK SUMMARY ===")
    print(f"Database      : {res['db_vendor']}")
    print(f"Sessions      : {res['sessions']} concurrent customer sessions")
    print(f"Total requests: {res['requests']} in {res['duration_s']}s ({res['achieved_rpm']} rpm)")
    print(f"HTTP statuses : {res['status_counts']} (errors: {res['errors']})")
    print(
        f"Latency (ms)  : p50={res['p50_ms']}  p95={res['p95_ms']}  "
        f"p99={res['p99_ms']}  max={res['max_ms']}"
    )
    print("\nPer-endpoint latency (ms):")
    for ep, m in res["per_endpoint"].items():
        print(f"  {ep:<18} n={m['count']:<4} p50={m['p50_ms']:<7} p95={m['p95_ms']:<7} max={m['max_ms']}")
    print("\nResult (§3.5 target: p95 < 2000 ms, 0 errors):", "PASS" if res["pass_p95"] else "FAIL")
    if res["sample_errors"]:
        print("Sample errors:", res["sample_errors"])
    return 0 if res["pass_p95"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
