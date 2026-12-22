from django.contrib.auth.hashers import check_password as django_check_password
from django.contrib.auth.hashers import make_password
from django.db import models
from django.utils import timezone


class RoleName(models.TextChoices):
    MANAGER = "Manager", "Manager"
    CASHIER = "Cashier", "Cashier"
    KITCHEN = "Kitchen", "Kitchen"
    WAITER = "Waiter", "Waiter"


class Role(models.Model):
    role_id = models.AutoField(primary_key=True)
    role_name = models.CharField(max_length=30, unique=True, choices=RoleName.choices)
    description = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = "roles"

    def __str__(self):
        return self.role_name


class StaffAccount(models.Model):
    staff_id = models.AutoField(primary_key=True)
    username = models.CharField(max_length=50, unique=True)
    password_hash = models.CharField(max_length=255)
    full_name = models.CharField(max_length=100)
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        db_column="role_id",
        related_name="staff_accounts",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(null=True, blank=True, auto_now=True)

    class Meta:
        db_table = "staff_accounts"

    def __str__(self):
        return f"{self.username} ({self.role.role_name})"

    def set_password(self, raw_password: str) -> None:
        self.password_hash = make_password(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return django_check_password(raw_password, self.password_hash)


class LoginThrottle(models.Model):
    """Login attempts counted for one username and client. In the database so all workers share it."""

    key = models.CharField(max_length=64, primary_key=True)  # SHA-256, see services/login_throttle.py
    attempts = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)  # the count is forgotten then

    class Meta:
        db_table = "staff_login_throttles"


class StaffSession(models.Model):
    session_id = models.CharField(max_length=64, primary_key=True)
    staff = models.ForeignKey(
        StaffAccount,
        on_delete=models.CASCADE,
        db_column="staff_id",
        related_name="sessions",
    )
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    is_valid = models.BooleanField(default=True)

    class Meta:
        db_table = "staff_sessions"
        indexes = [
            models.Index(fields=["staff"], name="idx_staff_sessions_staff"),
        ]

    def __str__(self):
        return f"Session({self.staff_id}, valid={self.is_valid})"
