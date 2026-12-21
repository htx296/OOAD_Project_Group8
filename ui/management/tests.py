from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from management.models import Category, MenuItem


class MenuModelTests(TestCase):
    def setUp(self):
        self.cat = Category.objects.create(name="Coffee", display_order=1, icon="bi-cup-hot")

    def test_menu_item_price_must_be_positive(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            MenuItem.objects.create(category=self.cat, name="Free Drink", price=Decimal("0.00"))

        with self.assertRaises(IntegrityError), transaction.atomic():
            MenuItem.objects.create(category=self.cat, name="Negative Drink", price=Decimal("-1000.00"))

    def test_category_name_unique(self):
        with self.assertRaises(IntegrityError):
            Category.objects.create(name="Coffee")

    def test_valid_menu_item_decimal_price(self):
        item = MenuItem.objects.create(
            category=self.cat,
            name="Salted Cream Coffee",
            price=Decimal("45000.00"),
            icon="bi-cup-hot-fill",
        )
        self.assertEqual(item.price, Decimal("45000.00"))
        self.assertTrue(item.is_available)
        self.assertTrue(item.is_active)
