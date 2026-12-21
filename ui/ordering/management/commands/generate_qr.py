"""Regenerate QR code URLs and PNG images for all non-inactive tables.

Usage:
    python manage.py generate_qr --base-url https://staging.example.com --output-dir ui/qr_codes
"""
import os
from pathlib import Path

import qrcode
from django.conf import settings
from django.core.management.base import BaseCommand

from ordering.models import Table, TableStatus


class Command(BaseCommand):
    help = "Update qr_code_url and export table_<table_number>.png QR codes for active/occupied tables."

    def add_arguments(self, parser):
        parser.add_argument(
            "--base-url",
            default=os.environ.get("APP_BASE_URL", "http://localhost:8000"),
            help="Base URL prefix encoded in QR codes (defaults to APP_BASE_URL or http://localhost:8000).",
        )
        parser.add_argument(
            "--output-dir",
            default=str(settings.BASE_DIR / "qr_codes"),
            help="Directory to write QR PNG files (defaults to ui/qr_codes/).",
        )

    def handle(self, *args, **options):
        base_url = options["base_url"].rstrip("/")
        output_dir = Path(options["output_dir"])
        output_dir.mkdir(parents=True, exist_ok=True)

        tables = list(
            Table.objects.exclude(status=TableStatus.INACTIVE).order_by("table_number")
        )
        updated_count = 0
        for table in tables:
            expected_url = f"{base_url}/t/{table.table_token}/"
            if table.qr_code_url != expected_url:
                table.qr_code_url = expected_url
                table.save(update_fields=["qr_code_url"])
                updated_count += 1
            out_path = output_dir / f"table_{table.table_number}.png"
            qrcode.make(expected_url).save(out_path)

        self.stdout.write(
            self.style.SUCCESS(
                f"Generated {len(tables)} QR code(s) in {output_dir} (updated {updated_count} URL(s))."
            )
        )
