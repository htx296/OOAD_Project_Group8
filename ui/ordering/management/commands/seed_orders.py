"""Add sample orders in every status, so nobody has to wait for another person's screen."""
import random
import secrets
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from management.models import MenuItem
from ordering.models import (Cart, Notification, Order, OrderItem, OrderStatus as S, Payment, PaymentMethod,
                             PaymentStatus, ServiceEvent, Table, TableSession, TableStatus)
from staff.models import StaffAccount

# status, table, minutes ago, payment method. Tables 01 and 02 stay free for scanning.
OPEN_ORDERS = [
    (S.PENDING, "03", 6, None), (S.PENDING, "04", 3, None), (S.PENDING, "05", 1, None),
    (S.AWAITING_PAYMENT, "06", 4, PaymentMethod.CASH), (S.AWAITING_PAYMENT, "07", 2, None),
    (S.AWAITING_PAYMENT, "03", 25, PaymentMethod.CASH),   # too late: expire_unpaid_orders must cancel it
    (S.PAID, "08", 12, PaymentMethod.CASH), (S.PAID, "04", 9, PaymentMethod.EWALLET),
    (S.PREPARING, "09", 18, PaymentMethod.BANK_CARD),
    (S.READY, "10", 24, PaymentMethod.CASH), (S.READY, "05", 22, PaymentMethod.EWALLET),   # no Waiter yet
    (S.SERVED, "06", 45, PaymentMethod.CASH), (S.REJECTED, "07", 40, None), (S.CANCELLED, "08", 38, None),
]
PAID = {S.PAID, S.PREPARING, S.READY, S.SERVED}
CONFIRMED = PAID | {S.AWAITING_PAYMENT, S.CANCELLED}
NOTES = ["", "", "Less sugar", "No ice"]


def uses_local_file():
    """True for SQLite: that database is only a file on this laptop."""
    return connection.vendor == "sqlite"


class Command(BaseCommand):
    help = "Add sample orders for today and the last 30 days. Run seed_demo first."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true",
                            help="DELETE all orders, carts and table visits first (menu and accounts stay)")
        parser.add_argument("--confirm", metavar="DATABASE_NAME",
                            help="needed with --reset on MySQL, because other people may use that database")

    @transaction.atomic
    def handle(self, *args, **options):
        self.items = list(MenuItem.objects.order_by("item_id"))
        self.cashier = StaffAccount.objects.filter(username="cashier.minh").first()
        lan = StaffAccount.objects.filter(username="waiter.lan").first()
        self.tables = {t.table_number: t for t in Table.objects.all()}
        if not (self.items and self.cashier and lan and "10" in self.tables):
            raise CommandError("Run seed_demo first.")

        if options["reset"]:
            name = connection.settings_dict["NAME"]
            if not uses_local_file() and options["confirm"] != name:
                raise CommandError(f"This deletes all orders in the MySQL database '{name}'. "
                                   f"If you are sure, add --confirm {name}")
            for model in (Notification, ServiceEvent, Payment, OrderItem, Order, Cart, TableSession):
                model.objects.all().delete()
            Table.objects.filter(status=TableStatus.OCCUPIED).update(status=TableStatus.AVAILABLE)
        elif Order.objects.exists():
            raise CommandError("There are orders already. Add --reset to delete them and start again.")

        # A second Waiter, with the same password as Lan, to test how tasks are divided.
        khoa, _ = StaffAccount.objects.get_or_create(username="waiter.khoa", defaults={
            "full_name": "Dang Minh Khoa", "role": lan.role, "password_hash": lan.password_hash})
        self.waiters = [lan, khoa]
        self.rnd = random.Random(8)          # the same orders every time
        self.now = timezone.now()

        for days in range(30, 0, -1):
            for n in range(self.rnd.randint(3, 6)):
                created = self.now - timedelta(days=days, minutes=n * 7)
                table = self.tables[f"{self.rnd.randint(1, 10):02d}"]
                visit = self.visit(table, created, ended=created + timedelta(hours=1))
                status = self.rnd.choice([S.SERVED] * 8 + [S.CANCELLED, S.REJECTED])
                self.order(visit, status, created, self.rnd.choice(PaymentMethod.values))
        # Contact data older than 7 days (delete_old_contacts must delete it) and newer.
        for days, person in ((8, "Old Contact"), (2, "New Contact")):
            visit = TableSession.objects.filter(started_at__lte=self.now - timedelta(days=days)).latest("started_at")
            visit.contact_name, visit.contact_phone, visit.contact_saved_at = person, "0900000000", visit.started_at
            visit.save()

        visits = {}
        for status, number, minutes, method in sorted(OPEN_ORDERS, key=lambda o: -o[2]):
            created = self.now - timedelta(minutes=minutes)
            if number not in visits:
                visits[number] = self.visit(self.tables[number], created)
                Table.objects.filter(table_number=number).update(status=TableStatus.OCCUPIED)
            self.order(visits[number], status, created, method)

        self.stdout.write(self.style.SUCCESS(f"{Order.objects.count()} sample orders are ready."))
        self.stdout.write("Tables 01 and 02 are free for scanning. Second Waiter: waiter.khoa (same password as waiter.lan).")
        self.stdout.write("Unpaid orders pass their 10 minutes quickly. For fresh ones: seed_orders --reset")

    def visit(self, table, started, ended=None):
        return TableSession.objects.create(
            table_session_id=secrets.token_urlsafe(32), table=table, started_at=started, ended_at=ended,
            last_activity=ended or self.now, is_active=ended is None,
            locked_by=None if ended else secrets.token_urlsafe(32))

    def order(self, visit, status, created, method):
        def after(minutes):
            return min(created + timedelta(minutes=minutes), self.now)

        lines = [(item, self.rnd.randint(1, 3)) for item in self.rnd.sample(self.items, self.rnd.randint(1, 3))]
        confirmed = after(1) if status in CONFIRMED else None
        order = Order.objects.create(
            table=visit.table, table_session=visit, request_id=secrets.token_urlsafe(16), status=status,
            total_amount=sum(item.price * quantity for item, quantity in lines), created_at=created,
            confirmed_at=confirmed, payment_deadline=confirmed and confirmed + timedelta(minutes=10),
            preparing_at=after(6) if status in (S.PREPARING, S.READY, S.SERVED) else None,
            ready_at=after(12) if status in (S.READY, S.SERVED) else None,
            served_at=after(15) if status == S.SERVED else None,
            rejection_reason="We ran out of milk" if status == S.REJECTED else None)
        OrderItem.objects.bulk_create([
            OrderItem(order=order, item=item, item_name_snapshot=item.name, unit_price_snapshot=item.price,
                      quantity=quantity, notes=self.rnd.choice(NOTES), subtotal=item.price * quantity)
            for item, quantity in lines])
        if status in PAID or (status == S.AWAITING_PAYMENT and method):
            paid = status in PAID
            cash = method == PaymentMethod.CASH
            Payment.objects.create(
                order=order, method=method, amount=order.total_amount,
                status=PaymentStatus.SUCCESS if paid else PaymentStatus.PENDING, paid_at=after(4) if paid else None,
                confirmed_by_staff=self.cashier if paid and cash else None,
                transaction_ref=f"SIM-{method}-{order.pk}" if paid and not cash else None)
        if status == S.READY:
            ServiceEvent.objects.create(order=order)
        elif status == S.SERVED:
            ServiceEvent.objects.create(order=order, waiter=self.rnd.choice(self.waiters),
                                        assigned_at=order.ready_at, served_at=order.served_at)
