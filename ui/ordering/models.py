from django.db import models
from django.db.models import Q
from django.utils import timezone


class TableStatus(models.TextChoices):
    AVAILABLE = "Available", "Available"
    OCCUPIED = "Occupied", "Occupied"
    INACTIVE = "Inactive", "Inactive"


class OrderStatus(models.TextChoices):
    PENDING = "Pending", "Pending"
    AWAITING_PAYMENT = "Awaiting Payment", "Awaiting Payment"
    PAID = "Paid", "Paid"
    PREPARING = "Preparing", "Preparing"
    READY = "Ready", "Ready"
    SERVED = "Served", "Served"
    REJECTED = "Rejected", "Rejected"
    CANCELLED = "Cancelled", "Cancelled"


class PaymentMethod(models.TextChoices):
    CASH = "CASH", "Cash"
    EWALLET = "EWALLET", "E-wallet"
    BANK_CARD = "BANK_CARD", "Bank card"


class PaymentStatus(models.TextChoices):
    PENDING = "Pending", "Pending"
    SUCCESS = "Success", "Success"
    CANCELLED = "Cancelled", "Cancelled"


class RecipientType(models.TextChoices):
    CUSTOMER = "Customer", "Customer"
    KITCHEN = "Kitchen", "Kitchen"
    CASHIER = "Cashier", "Cashier"
    WAITER = "Waiter", "Waiter"


class Table(models.Model):
    table_id = models.AutoField(primary_key=True)
    table_number = models.CharField(max_length=20, unique=True)
    table_token = models.CharField(max_length=64, unique=True)
    qr_code_url = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=TableStatus.choices, default=TableStatus.AVAILABLE)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "tables"

    def __str__(self):
        return f"Table {self.table_number}"


class TableSession(models.Model):
    table_session_id = models.CharField(max_length=64, primary_key=True)
    table = models.ForeignKey(
        Table,
        on_delete=models.PROTECT,
        db_column="table_id",
        related_name="sessions",
    )
    contact_name = models.CharField(max_length=100, null=True, blank=True)
    contact_phone = models.CharField(max_length=20, null=True, blank=True)
    contact_saved_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    is_active = models.BooleanField(default=True)
    locked_by = models.CharField(max_length=64, null=True, blank=True)
    last_activity = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "table_sessions"
        indexes = [
            models.Index(fields=["table", "is_active"], name="idx_table_sessions_tbl_act"),
        ]

    def __str__(self):
        return f"TableSession({self.table.table_number}, active={self.is_active})"


class Cart(models.Model):
    cart_id = models.AutoField(primary_key=True)
    table_session = models.OneToOneField(
        TableSession,
        on_delete=models.CASCADE,
        db_column="table_session_id",
        related_name="cart",
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "carts"

    def __str__(self):
        return f"Cart({self.table_session_id})"


class CartItem(models.Model):
    cart_item_id = models.AutoField(primary_key=True)
    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        db_column="cart_id",
        related_name="items",
    )
    item = models.ForeignKey(
        "management.MenuItem",
        on_delete=models.PROTECT,
        db_column="item_id",
        related_name="cart_items",
    )
    quantity = models.IntegerField()
    notes = models.CharField(max_length=255, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = "cart_items"
        indexes = [
            models.Index(fields=["cart"], name="idx_cart_items_cart"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="chk_cart_items_qty_gt_0"),
        ]

    def __str__(self):
        return f"{self.quantity}x {self.item_id} (cart {self.cart_id})"


class Order(models.Model):
    order_id = models.AutoField(primary_key=True)
    table = models.ForeignKey(
        Table,
        on_delete=models.PROTECT,
        db_column="table_id",
        related_name="orders",
    )
    table_session = models.ForeignKey(
        TableSession,
        on_delete=models.PROTECT,
        db_column="table_session_id",
        related_name="orders",
    )
    request_id = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=30, choices=OrderStatus.choices, default=OrderStatus.PENDING)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    rejection_reason = models.CharField(max_length=255, null=True, blank=True)
    payment_deadline = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    preparing_at = models.DateTimeField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    served_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "orders"
        indexes = [
            models.Index(fields=["status", "created_at"], name="idx_orders_status_created"),
            models.Index(fields=["table_session"], name="idx_orders_table_session"),
        ]

    def __str__(self):
        return f"Order #{self.order_id} ({self.status})"


class OrderItem(models.Model):
    order_item_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        db_column="order_id",
        related_name="items",
    )
    item = models.ForeignKey(
        "management.MenuItem",
        on_delete=models.PROTECT,
        db_column="item_id",
        related_name="order_items",
    )
    item_name_snapshot = models.CharField(max_length=120)
    unit_price_snapshot = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.IntegerField()
    notes = models.CharField(max_length=255, null=True, blank=True)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = "order_items"
        indexes = [
            models.Index(fields=["order"], name="idx_order_items_order"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="chk_order_items_qty_gt_0"),
        ]

    def __str__(self):
        return f"{self.quantity}x {self.item_name_snapshot} (order #{self.order_id})"


class Payment(models.Model):
    payment_id = models.AutoField(primary_key=True)
    order = models.OneToOneField(
        Order,
        on_delete=models.PROTECT,
        db_column="order_id",
        related_name="payment",
    )
    method = models.CharField(max_length=30, choices=PaymentMethod.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)
    confirmed_by_staff = models.ForeignKey(
        "staff.StaffAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="confirmed_by_staff_id",
        related_name="confirmed_payments",
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    transaction_ref = models.CharField(max_length=100, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "payments"

    def __str__(self):
        return f"Payment({self.order_id}, {self.method}, {self.status})"


class ServiceEvent(models.Model):
    service_event_id = models.AutoField(primary_key=True)
    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        db_column="order_id",
        related_name="service_event",
    )
    waiter = models.ForeignKey(
        "staff.StaffAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="waiter_id",
        related_name="service_events",
    )
    assigned_at = models.DateTimeField(null=True, blank=True)
    served_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "service_events"
        indexes = [
            models.Index(fields=["waiter", "served_at"], name="idx_service_events_waiter_srv"),
        ]

    @property
    def status(self) -> str:
        if self.served_at is not None:
            return "Served"
        if self.waiter_id is not None:
            return "Assigned"
        return "Unassigned"

    def __str__(self):
        return f"ServiceEvent(order #{self.order_id}, {self.status})"


class Notification(models.Model):
    # TODO Phase 2: quyết định giữ/bỏ UI inbox thông báo (docs/01_phase1_analysis.md §5.A.6)
    notification_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        db_column="order_id",
        related_name="notifications",
    )
    recipient_type = models.CharField(max_length=20, choices=RecipientType.choices)
    recipient_id = models.CharField(max_length=64, null=True, blank=True)
    message = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "notifications"

    def __str__(self):
        return f"Notification({self.recipient_type}, order #{self.order_id})"
