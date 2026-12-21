"""Seed initial demo/bootstrap data into the database and optionally export QR PNGs.

Usage (dev/staging only):
    python manage.py seed_demo --base-url http://127.0.0.1:8000 --qr-dir /tmp/qr --password <pw>
"""
import os
import secrets
from decimal import Decimal
from pathlib import Path

import qrcode
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from management.models import Category, MenuItem
from ordering.models import Table, TableStatus
from staff.models import Role, RoleName, StaffAccount

_ROLES = [
    (RoleName.KITCHEN, "Review pending orders, prepare paid orders, toggle item availability."),
    (RoleName.CASHIER, "Verify cash payments, view order history, release table locks."),
    (RoleName.WAITER, "Deliver ready orders to tables and confirm served."),
    (RoleName.MANAGER, "Full access to menu, staff accounts, reports, and cashier operations."),
]

_STAFF_ACCOUNTS = [
    ("manager.hoa", "Nguyen Thi Hoa", RoleName.MANAGER),
    ("cashier.minh", "Tran Van Minh", RoleName.CASHIER),
    ("kitchen.tuan", "Le Anh Tuan", RoleName.KITCHEN),
    ("waiter.lan", "Vo Ngoc Lan", RoleName.WAITER),
]

_CATEGORIES = [
    ("Coffee", "Espresso, drip coffee, and signature coffee drinks.", 1, "bi-cup-hot"),
    ("Tea", "Fruit tea, matcha, and milk tea.", 2, "bi-cup-straw"),
    ("Pastries", "Freshly baked croissants and desserts.", 3, "bi-cake2"),
]

# 10 items: 9 available, 1 Cappuccino sold out (matching MVP-04 plan).
_MENU_ITEMS = [
    ("Coffee", "Vietnamese Iced Milk Coffee", "Robusta drip coffee with condensed milk over ice.", Decimal("35000.00"), "bi-cup-hot-fill", True),
    ("Coffee", "Salted Cream Coffee", "Black coffee topped with a light salted cream foam.", Decimal("45000.00"), "bi-cup-hot-fill", True),
    ("Coffee", "Coconut Coffee", "Blended coconut milk ice with a shot of espresso.", Decimal("49000.00"), "bi-cup-hot-fill", True),
    ("Coffee", "Cappuccino", "Espresso, steamed milk and a thick layer of foam.", Decimal("50000.00"), "bi-cup-hot-fill", False),
    ("Coffee", "Americano", "Double espresso diluted with hot or iced water.", Decimal("38000.00"), "bi-cup-hot-fill", True),
    ("Tea", "Peach Orange Lemongrass Tea", "Black tea with peach slices, orange and lemongrass.", Decimal("45000.00"), "bi-cup-straw", True),
    ("Tea", "Matcha Latte", "Japanese matcha whisked with fresh milk.", Decimal("55000.00"), "bi-cup-straw", True),
    ("Tea", "Jasmine Milk Tea", "Jasmine green tea, fresh milk, brown sugar pearls.", Decimal("42000.00"), "bi-cup-straw", True),
    ("Pastries", "Butter Croissant", "Flaky all-butter croissant, baked every morning.", Decimal("32000.00"), "bi-cake2", True),
    ("Pastries", "Tiramisu", "Mascarpone cream layered with coffee-soaked biscuits.", Decimal("48000.00"), "bi-cake2-fill", True),
]


class Command(BaseCommand):
    help = "Idempotently seed roles, demo staff accounts, tables (with QR tokens), categories, and menu items."

    def add_arguments(self, parser):
        parser.add_argument(
            "--base-url",
            default="http://127.0.0.1:8000",
            help="Base URL prefix encoded into table QR codes (no trailing slash needed).",
        )
        parser.add_argument(
            "--qr-dir",
            default=None,
            help="Optional directory path to save PNG QR images (table_01.png .. table_10.png).",
        )
        parser.add_argument(
            "--password",
            default=None,
            help="Password for seeded demo staff accounts (or set SEED_DEMO_PASSWORD).",
        )

    def handle(self, *args, **options):
        base_url = options["base_url"].rstrip("/")
        qr_dir_opt = options["qr_dir"]
        raw_password = options["password"] or os.environ.get("SEED_DEMO_PASSWORD")
        generated_password = False

        if not raw_password:
            if not settings.DEBUG:
                raise CommandError("Provide --password or set SEED_DEMO_PASSWORD when DEBUG=False.")
            raw_password = secrets.token_urlsafe(12)
            generated_password = True

        if len(raw_password) < 8:
            raise CommandError("Seed password must be at least 8 characters long.")

        qr_dir = Path(qr_dir_opt) if qr_dir_opt else None
        if qr_dir is not None:
            qr_dir.mkdir(parents=True, exist_ok=True)

        created_tables = 0
        generated_qr_files = []

        with transaction.atomic():
            roles = {}
            for role_name, description in _ROLES:
                role, _ = Role.objects.get_or_create(
                    role_name=role_name,
                    defaults={"description": description},
                )
                roles[role_name] = role

            accounts = []
            for username, full_name, role_name in _STAFF_ACCOUNTS:
                acct, _ = StaffAccount.objects.get_or_create(
                    username=username,
                    defaults={
                        "full_name": full_name,
                        "role": roles[role_name],
                        "is_active": True,
                        "password_hash": "",
                    },
                )
                acct.full_name = full_name
                acct.role = roles[role_name]
                acct.is_active = True
                acct.set_password(raw_password)
                acct.save()
                accounts.append(acct)

            tables = []
            for num in range(1, 11):
                table_number = f"{num:02d}"
                token = secrets.token_urlsafe(12)
                table, created = Table.objects.get_or_create(
                    table_number=table_number,
                    defaults={
                        "table_token": token,
                        "qr_code_url": f"{base_url}/t/{token}/",
                        "status": TableStatus.AVAILABLE,
                    },
                )
                if created:
                    created_tables += 1
                else:
                    expected_url = f"{base_url}/t/{table.table_token}/"
                    if table.qr_code_url != expected_url:
                        table.qr_code_url = expected_url
                        table.save(update_fields=["qr_code_url"])
                tables.append(table)

            categories = {}
            for name, description, display_order, icon in _CATEGORIES:
                cat, _ = Category.objects.get_or_create(
                    name=name,
                    defaults={
                        "description": description,
                        "display_order": display_order,
                        "icon": icon,
                        "is_active": True,
                    },
                )
                categories[name] = cat

            for cat_name, item_name, desc, price, icon, is_available in _MENU_ITEMS:
                MenuItem.objects.get_or_create(
                    name=item_name,
                    category=categories[cat_name],
                    defaults={
                        "description": desc,
                        "price": price,
                        "icon": icon,
                        "is_available": is_available,
                        "is_active": True,
                    },
                )

        if qr_dir is not None:
            for table in tables:
                out_path = qr_dir / f"table_{table.table_number}.png"
                qrcode.make(table.qr_code_url).save(out_path)
                generated_qr_files.append(out_path)

        self.stdout.write(self.style.SUCCESS("Seed complete (idempotent DEMO/BOOTSTRAP data):"))
        self.stdout.write(f"  Roles: {Role.objects.count()} | StaffAccounts: {StaffAccount.objects.count()}")
        self.stdout.write(f"  Tables: {Table.objects.count()} (created {created_tables})")
        self.stdout.write(f"  Categories: {Category.objects.count()} | MenuItems: {MenuItem.objects.count()}")
        self.stdout.write("  Staff accounts:")
        for acct in accounts:
            self.stdout.write(f"    - {acct.username:<15} role={acct.role.role_name:<8} name={acct.full_name}")
        if generated_password:
            self.stdout.write(
                self.style.WARNING(
                    f"  Generated DEV-ONLY password (save now, not stored in source): {raw_password}"
                )
            )
        if generated_qr_files:
            self.stdout.write(f"  QR PNGs written to: {qr_dir} ({len(generated_qr_files)} files)")
            self.stdout.write(f"  Sample URL (Table {tables[0].table_number}): {tables[0].qr_code_url}")
