"""UC09 Update Item Availability: Kitchen marks items Available / Sold Out.

Test plan (what each group protects):
- service rules   : listing, search, category filter, hidden items, counts, set_availability
- views           : the real DB is used, toggle saves, 404 for unknown item
- authorization   : Kitchen only, POST only, CSRF checked
- cross-feature   : once Sold Out, a customer can neither add the item nor order it
"""
from decimal import Decimal

from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from management.models import Category, MenuItem
from ordering.models import CartItem, Order, Table
from staff.auth import SESSION_COOKIE_NAME
from staff.models import Role, RoleName, StaffAccount
from staff.services import availability as rules

PASSWORD = "KitchenPass#1"  # test-only value, the account exists only in the test database


def make_staff(username, role_name):
    """Create a staff account with the given role (roles are created on demand)."""
    role, _ = Role.objects.get_or_create(role_name=role_name)
    acct = StaffAccount(username=username, full_name=username, role=role)
    acct.set_password(PASSWORD)
    acct.save()
    return acct


def login(client, username):
    client.post(reverse("staff:login"), {"username": username, "password": PASSWORD})


class AvailabilityTestBase(TestCase):
    def setUp(self):
        make_staff("kitchen.tuan", RoleName.KITCHEN)
        self.kitchen = Client()
        login(self.kitchen, "kitchen.tuan")

        self.coffee_cat = Category.objects.create(name="Coffee", display_order=1)
        self.tea_cat = Category.objects.create(name="Tea", display_order=2)
        self.latte = MenuItem.objects.create(category=self.coffee_cat, name="Latte", price=Decimal("45000"))
        self.mocha = MenuItem.objects.create(
            category=self.coffee_cat, name="Mocha", price=Decimal("50000"), is_available=False
        )
        self.green_tea = MenuItem.objects.create(category=self.tea_cat, name="Green Tea", price=Decimal("30000"))


class AvailabilityServiceTests(AvailabilityTestBase):
    def names(self, **kwargs):
        return [i["name"] for i in rules.list_items(**kwargs)]

    def test_list_shows_db_items_with_category_name(self):
        items = rules.list_items()
        self.assertEqual([i["name"] for i in items], ["Latte", "Mocha", "Green Tea"])
        self.assertEqual(items[0]["category"], "Coffee")
        self.assertEqual(items[0]["price"], Decimal("45000"))
        self.assertFalse(items[1]["is_available"])

    def test_search_is_case_insensitive_and_trimmed(self):
        self.assertEqual(self.names(q="  LAT "), ["Latte"])
        self.assertEqual(self.names(q="nothing like this"), [])

    def test_search_treats_percent_as_plain_text(self):
        # Boundary: LIKE wildcards typed by the user must not match everything.
        self.assertEqual(self.names(q="%"), [])

    def test_category_filter(self):
        self.assertEqual(self.names(cat=str(self.tea_cat.category_id)), ["Green Tea"])

    def test_search_and_category_combine(self):
        self.assertEqual(self.names(q="tea", cat=str(self.coffee_cat.category_id)), [])
        self.assertEqual(self.names(q="o", cat=str(self.coffee_cat.category_id)), ["Mocha"])

    def test_category_number_too_big_for_the_database_is_ignored(self):
        everything = rules.list_items()
        for bad in ("9" * 30, "\u00b2", "9" * 5000):
            with self.subTest(bad=bad[:5]):
                self.assertEqual(rules.list_items("", bad), everything)

    def test_garbage_category_is_ignored(self):
        self.assertEqual(len(self.names(cat="abc")), 3)
        self.assertEqual(len(self.names(cat="")), 3)

    def test_inactive_item_is_hidden(self):
        MenuItem.objects.filter(pk=self.latte.pk).update(is_active=False)
        self.assertNotIn("Latte", self.names())

    def test_hiding_a_category_hides_its_items_and_filter_entry(self):
        Category.objects.filter(pk=self.tea_cat.pk).update(is_active=False)
        self.assertEqual(self.names(), ["Latte", "Mocha"])
        self.assertEqual([c["name"] for c in rules.list_categories()], ["Coffee"])

    def test_categories_in_display_order(self):
        self.assertEqual([c["name"] for c in rules.list_categories()], ["Coffee", "Tea"])

    def test_counts_only_active_items(self):
        self.assertEqual(rules.get_counts(), (1, 3))  # Mocha is sold out
        MenuItem.objects.filter(pk=self.mocha.pk).update(is_active=False)
        self.assertEqual(rules.get_counts(), (0, 2))  # a hidden item is not counted

    def test_counts_when_menu_is_empty(self):
        MenuItem.objects.all().delete()
        self.assertEqual(rules.get_counts(), (0, 0))

    def test_set_availability_saves_both_ways(self):
        result = rules.set_availability(self.latte.item_id, False)
        self.assertEqual(result["name"], "Latte")
        self.assertFalse(result["is_available"])
        self.latte.refresh_from_db()
        self.assertFalse(self.latte.is_available)

        rules.set_availability(self.latte.item_id, True)
        self.latte.refresh_from_db()
        self.assertTrue(self.latte.is_available)

    def test_set_availability_is_idempotent(self):
        rules.set_availability(self.latte.item_id, False)
        self.assertIsNotNone(rules.set_availability(self.latte.item_id, False))  # same state is not an error

    def test_set_availability_updates_only_that_item(self):
        rules.set_availability(self.latte.item_id, False)
        self.green_tea.refresh_from_db()
        self.assertTrue(self.green_tea.is_available)

    def test_set_availability_unknown_item_returns_none(self):
        self.assertIsNone(rules.set_availability(999999, False))

    def test_set_availability_refuses_hidden_item_or_category(self):
        Category.objects.filter(pk=self.tea_cat.pk).update(is_active=False)
        self.assertIsNone(rules.set_availability(self.green_tea.item_id, False))
        self.green_tea.refresh_from_db()
        self.assertTrue(self.green_tea.is_available)  # unchanged


class AvailabilityViewTests(AvailabilityTestBase):
    def test_page_shows_real_items_counts_and_categories(self):
        resp = self.kitchen.get(reverse("staff:availability"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([i["name"] for i in resp.context["items"]], ["Latte", "Mocha", "Green Tea"])
        self.assertEqual(resp.context["sold_out_count"], 1)
        self.assertEqual(resp.context["total_count"], 3)
        self.assertEqual([c["name"] for c in resp.context["categories"]], ["Coffee", "Tea"])
        self.assertContains(resp, "Latte")

    def test_page_keeps_filter_values(self):
        resp = self.kitchen.get(reverse("staff:availability"), {"q": "tea", "cat": str(self.tea_cat.category_id)})
        self.assertEqual([i["name"] for i in resp.context["items"]], ["Green Tea"])
        self.assertEqual(resp.context["f"]["q"], "tea")

    def test_list_partial_filters(self):
        resp = self.kitchen.get(reverse("staff:availability_list"), {"q": "moc"}, HTTP_HX_REQUEST="true")
        self.assertContains(resp, "Mocha")
        self.assertNotContains(resp, "Latte")

    def test_list_partial_empty_state(self):
        resp = self.kitchen.get(reverse("staff:availability_list"), {"q": "zzz"})
        self.assertContains(resp, "No Items Found")

    def test_item_name_is_escaped(self):
        # XSS check: Django templates must escape a name typed by the Manager.
        MenuItem.objects.create(category=self.tea_cat, name="<script>alert(1)</script>", price=Decimal("1000"))
        resp = self.kitchen.get(reverse("staff:availability_list"))
        self.assertNotContains(resp, "<script>alert(1)</script>")
        self.assertContains(resp, "&lt;script&gt;")

    def test_toggle_to_sold_out_and_back_is_saved(self):
        url = reverse("staff:availability_toggle", args=[self.latte.item_id])

        resp = self.kitchen.post(url, {}, HTTP_HX_REQUEST="true")  # unchecked switch sends nothing
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Sold Out")
        self.latte.refresh_from_db()
        self.assertFalse(self.latte.is_available)
        self.assertEqual(self.kitchen.get(reverse("staff:availability")).context["sold_out_count"], 2)

        resp = self.kitchen.post(url, {"available": "on"}, HTTP_HX_REQUEST="true")
        self.assertContains(resp, "Available")
        self.latte.refresh_from_db()
        self.assertTrue(self.latte.is_available)

    def test_toggle_unknown_item_refreshes_the_list(self):
        resp = self.kitchen.post(reverse("staff:availability_toggle", args=[999999]), {"available": "on"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["HX-Retarget"], "#avail-list")
        self.assertContains(resp, "no longer on the menu")

    def test_toggle_hidden_item_is_refused_and_list_reloads_with_filters(self):
        # UC09 A1: reject the change and refresh the list.
        Category.objects.filter(pk=self.tea_cat.pk).update(is_active=False)
        resp = self.kitchen.post(reverse("staff:availability_toggle", args=[self.green_tea.item_id]), {"q": "lat"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["HX-Reswap"], "innerHTML")
        self.assertEqual([i["name"] for i in resp.context["items"]], ["Latte"])
        self.assertContains(resp, 'id="sold-out-badge"')
        self.green_tea.refresh_from_db()
        self.assertTrue(self.green_tea.is_available)

    def test_toggle_updates_the_sold_out_count_in_the_header(self):
        resp = self.kitchen.post(reverse("staff:availability_toggle", args=[self.latte.item_id]), {})
        self.assertContains(resp, 'hx-swap-oob="true">2&nbsp;sold&nbsp;out')

    def test_choosing_the_current_status_writes_nothing(self):
        before = MenuItem.objects.get(pk=self.latte.pk).updated_at
        self.assertIsNotNone(rules.set_availability(self.latte.item_id, True))
        self.assertEqual(MenuItem.objects.get(pk=self.latte.pk).updated_at, before)

    def test_superscript_digit_category_does_not_crash(self):
        resp = self.kitchen.get(reverse("staff:availability_list"), {"cat": "\u00b2"})
        self.assertEqual(resp.status_code, 200)

    def test_list_has_a_heading_per_category(self):
        resp = self.kitchen.get(reverse("staff:availability_list"))
        self.assertContains(resp, "<h2", count=2)

    def test_toggle_needs_post(self):
        resp = self.kitchen.get(reverse("staff:availability_toggle", args=[self.latte.item_id]))
        self.assertEqual(resp.status_code, 405)

    def test_page_query_count_does_not_grow_with_items(self):
        # N+1 guard: compare the query count before and after adding many items.
        url = reverse("staff:availability")
        with CaptureQueriesContext(connection) as before:
            self.kitchen.get(url)
        for n in range(10):
            MenuItem.objects.create(category=self.tea_cat, name=f"Extra {n}", price=Decimal("1000"))
        with CaptureQueriesContext(connection) as after:
            self.kitchen.get(url)
        self.assertEqual(len(after), len(before))


class AvailabilityAuthorizationTests(AvailabilityTestBase):
    def urls(self):
        return [
            ("get", reverse("staff:availability")),
            ("get", reverse("staff:availability_list")),
            ("post", reverse("staff:availability_toggle", args=[self.latte.item_id])),
        ]

    def test_anonymous_is_redirected_to_login(self):
        anon = Client()
        for method, url in self.urls():
            resp = getattr(anon, method)(url)
            self.assertRedirects(resp, reverse("staff:login"), fetch_redirect_response=False)
        self.latte.refresh_from_db()
        self.assertTrue(self.latte.is_available)

    def test_other_roles_get_403_and_cannot_change_anything(self):
        for role in (RoleName.CASHIER, RoleName.WAITER, RoleName.MANAGER):
            username = f"{role.lower()}.test"
            make_staff(username, role)
            client = Client()
            login(client, username)
            for method, url in self.urls():
                self.assertEqual(getattr(client, method)(url).status_code, 403, f"{role} {method} {url}")
        self.latte.refresh_from_db()
        self.assertTrue(self.latte.is_available)

    def test_toggle_requires_csrf_token(self):
        token = self.kitchen.cookies[SESSION_COOKIE_NAME].value
        strict = Client(enforce_csrf_checks=True)  # the default test client skips the CSRF check
        strict.cookies[SESSION_COOKIE_NAME] = token
        resp = strict.post(reverse("staff:availability_toggle", args=[self.latte.item_id]), {})
        self.assertEqual(resp.status_code, 403)
        self.latte.refresh_from_db()
        self.assertTrue(self.latte.is_available)


class SoldOutBlocksCustomerTests(AvailabilityTestBase):
    """UC09 + UC03/UC04: the rule itself lives in ordering/services.py."""

    def setUp(self):
        super().setUp()
        self.table = Table.objects.create(
            table_number="07", table_token="tok_av_07", qr_code_url="http://localhost:8000/t/tok_av_07/"
        )
        self.customer = Client()
        self.customer.get(reverse("ordering:scan", args=[self.table.table_token]))  # opens the table session

    def add(self, item):
        return self.customer.post(reverse("ordering:cart_add", args=[item.item_id]), {"quantity": 1, "note": ""})

    def mark_sold_out(self, item):
        url = reverse("staff:availability_toggle", args=[item.item_id])
        self.assertEqual(self.kitchen.post(url, {}, HTTP_HX_REQUEST="true").status_code, 200)

    def test_customer_cannot_add_item_after_kitchen_marks_it_sold_out(self):
        self.mark_sold_out(self.latte)
        self.add(self.latte)
        self.assertFalse(CartItem.objects.filter(item=self.latte).exists())
        self.add(self.green_tea)  # other items still work
        self.assertTrue(CartItem.objects.filter(item=self.green_tea).exists())

    def test_customer_cannot_submit_order_with_item_sold_out_after_adding(self):
        self.add(self.latte)
        self.add(self.green_tea)
        self.assertEqual(CartItem.objects.count(), 2)

        self.mark_sold_out(self.latte)  # Kitchen runs out while it is in the cart
        resp = self.customer.post(reverse("ordering:cart_submit"), {"request_id": "req-av-001"})

        self.assertEqual(Order.objects.count(), 0)  # nothing was ordered
        self.assertContains(resp, "no longer available")

    def test_item_can_be_ordered_again_after_it_is_available_again(self):
        self.mark_sold_out(self.latte)
        self.add(self.latte)
        self.assertFalse(CartItem.objects.filter(item=self.latte).exists())

        self.kitchen.post(
            reverse("staff:availability_toggle", args=[self.latte.item_id]), {"available": "on"}, HTTP_HX_REQUEST="true"
        )
        self.add(self.latte)
        self.assertTrue(CartItem.objects.filter(item=self.latte).exists())
        self.customer.post(reverse("ordering:cart_submit"), {"request_id": "req-av-002"})
        self.assertEqual(Order.objects.count(), 1)
