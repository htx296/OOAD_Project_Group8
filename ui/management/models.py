from django.db import models
from django.db.models import Q


class Category(models.Model):
    category_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(null=True, blank=True)
    display_order = models.IntegerField(default=0)
    icon = models.CharField(max_length=50, default="bi-tag", blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "categories"
        ordering = ["display_order", "category_id"]

    def __str__(self):
        return self.name


class MenuItem(models.Model):
    item_id = models.AutoField(primary_key=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        db_column="category_id",
        related_name="items",
    )
    name = models.CharField(max_length=120)
    description = models.TextField(null=True, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    image_url = models.CharField(max_length=255, null=True, blank=True)
    icon = models.CharField(max_length=50, default="bi-cup-hot-fill", blank=True)
    is_available = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(null=True, blank=True, auto_now=True)

    class Meta:
        db_table = "menu_items"
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0), name="chk_menu_items_price_gt_0"),
        ]

    def __str__(self):
        return self.name
