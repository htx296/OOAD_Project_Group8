"""The work that must happen even when nobody clicks anything. Run it in a second terminal."""
import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from ordering.services import delete_old_contacts, expire_unpaid_orders, release_idle_tables
from staff.services.waiter import retry_waiting_orders

logger = logging.getLogger(__name__)
JOBS = [expire_unpaid_orders, release_idle_tables, retry_waiting_orders, delete_old_contacts]


def run_all_jobs():
    """Run every job once. One failing job does not stop the others. Returns the names that failed."""
    failed = []
    for job in JOBS:
        close_old_connections()
        try:
            job()
        except Exception:
            logger.exception("The job %s failed", job.__name__)
            failed.append(job.__name__)
        finally:
            close_old_connections()
    return failed


class Command(BaseCommand):
    help = "Cancel unpaid orders, free idle tables, assign Waiters and delete old contact data, every 15 seconds."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="run every job one time and stop")

    def handle(self, *args, **options):
        if options["once"]:
            failed = run_all_jobs()
            if failed:
                raise CommandError("These jobs failed: " + ", ".join(failed))
            self.stdout.write("All jobs ran once.")
            return
        scheduler = BlockingScheduler()
        scheduler.add_job(run_all_jobs, "interval", seconds=15, max_instances=1, coalesce=True)
        self.stdout.write("Jobs run every 15 seconds. Press Ctrl+C to stop.")
        try:
            scheduler.start()
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")
