"""UC13 Manage Menu and Categories (Person 3)."""
import io
import re
import shutil
import tempfile
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from management.models import Category, MenuItem
from ordering.models import Cart, CartItem, Table, TableSession
from ordering.services import get_menu_groups
from staff.models import Role, RoleName, StaffAccount

PASSWORD = "SecretPass#99"
MEDIA = tempfile.mkdtemp(prefix="test_media_")


def picture(fmt="PNG", name="photo.png", size=(8, 8)):
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 120, 40)).save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def customer_item_names():
    _, groups = get_menu_groups(None, "")
    return {i["name"] for g in groups for i in g["items"]}


@override_settings(MEDIA_ROOT=MEDIA)
class MenuManagementTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        roles = {n: Role.objects.create(role_name=n) for n in (RoleName.MANAGER, RoleName.KITCHEN)}
        for username, role in (("manager.hoa", RoleName.MANAGER), ("kitchen.tuan", RoleName.KITCHEN)):
            acct = StaffAccount(username=username, full_name=username, role=roles[role])
            acct.set_password(PASSWORD)
            acct.save()
        self.coffee = Category.objects.create(name="Coffee", display_order=1)
        self.tea = Category.objects.create(name="Tea", display_order=2)
        self.latte = MenuItem.objects.create(category=self.coffee, name="Latte", price=Decimal("45000"))
        self.login("manager.hoa")

    def login(self, username):
        self.client.post(reverse("staff:login"), {"username": username, "password": PASSWORD})

    def save_item(self, **data):
        form = {"name": "Mocha", "price": "50000", "category_id": self.coffee.pk, "description": ""}
        form.update(data)
        return self.client.post(reverse("management:item_save"), form, HTTP_HX_REQUEST="true")

    # ---------- access
    def test_only_manager_can_open_or_change_the_menu(self):
        self.client.post(reverse("staff:logout"))
        self.login("kitchen.tuan")
        self.assertEqual(self.client.get(reverse("management:menu")).status_code, 403)
        self.assertEqual(self.save_item().status_code, 403)
        self.assertFalse(MenuItem.objects.filter(name="Mocha").exists())

    def test_page_lists_database_items(self):
        resp = self.client.get(reverse("management:menu"))
        self.assertContains(resp, "Latte")
        self.assertContains(resp, "Tea")

    # ---------- the two forms in the browser (what an HTTP test can see of them)
    def test_price_field_accepts_every_whole_price(self):
        resp = self.client.get(reverse("management:menu"))
        field = re.search(r'<input[^>]*id="if-price"[^>]*>', resp.content.decode()).group()
        self.assertIn('min="1"', field)
        self.assertIn('step="1"', field)  # the browser counts steps from min: step="1000" refused 45000
        self.assertContains(resp, 'data-price="45000"')  # what the edit form is filled with

    def test_save_forms_send_one_request_at_a_time(self):
        html = self.client.get(reverse("management:menu")).content.decode()
        for form_id in ("itemForm", "catForm"):
            with self.subTest(form=form_id):
                form = re.search(rf'<form id="{form_id}".*?</form>', html, re.S).group()
                self.assertIn('hx-sync="this:drop"', form)
                self.assertIn('hx-disabled-elt="find .btn-save"', form)
                self.assertIn("if (this.dataset.saved) event.preventDefault()", form)
                self.assertRegex(form, r'<button[^>]*btn-save')

    # ---------- S1 / S2 add and edit
    def test_new_item_appears_on_customer_menu(self):
        resp = self.save_item()
        self.assertEqual(resp["HX-Trigger"], "menuItemSaved")
        item = MenuItem.objects.get(name="Mocha")
        self.assertTrue(item.is_active and item.is_available)
        self.assertIn("Mocha", customer_item_names())

    def test_edit_changes_name_price_category(self):
        self.save_item(id=self.latte.pk, name="Iced Latte", price="47000", category_id=self.tea.pk, is_available="on", is_active="on")
        self.latte.refresh_from_db()
        self.assertEqual((self.latte.name, self.latte.price, self.latte.category_id),
                         ("Iced Latte", Decimal("47000"), self.tea.pk))

    def test_edit_can_reactivate_a_hidden_item(self):
        self.latte.is_active = False
        self.latte.save()
        self.save_item(id=self.latte.pk, name="Latte", is_available="on", is_active="on")
        self.latte.refresh_from_db()
        self.assertTrue(self.latte.is_active)
        self.assertIn("Latte", customer_item_names())

    def test_wrong_values_show_a_message_not_an_error_page(self):
        cases = [{"price": "0"}, {"price": "-1000"}, {"price": "abc"}, {"price": "4500.5"},
                 {"name": "   "}, {"category_id": "9999"}]
        for data in cases:
            with self.subTest(data=data):
                resp = self.save_item(**data)
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp["HX-Retarget"], "#itemForm-errors")
                self.assertContains(resp, "Please correct")
        self.assertFalse(MenuItem.objects.filter(name="Mocha").exists())

    # ---------- picture
    def test_real_picture_is_saved_under_a_new_name(self):
        self.save_item(image=picture())
        url = MenuItem.objects.get(name="Mocha").image_url
        self.assertTrue(url.startswith("/media/menu/") and url.endswith(".png"))
        self.assertNotIn("photo", url)

    def test_webp_and_jpeg_accepted(self):
        self.save_item(name="A", image=picture("WEBP", "a.webp"))
        self.save_item(name="B", image=picture("JPEG", "b.jpg"))
        self.assertTrue(MenuItem.objects.get(name="A").image_url.endswith(".webp"))
        self.assertTrue(MenuItem.objects.get(name="B").image_url.endswith(".jpg"))

    def test_text_file_renamed_to_jpg_is_refused(self):
        fake = SimpleUploadedFile("cat.jpg", b"this is only text", content_type="image/jpeg")
        resp = self.save_item(image=fake)
        self.assertContains(resp, "not a JPG, PNG or WebP")
        self.assertFalse(MenuItem.objects.filter(name="Mocha").exists())

    def test_other_picture_format_is_refused(self):
        resp = self.save_item(image=picture("GIF", "x.gif"))
        self.assertContains(resp, "not a JPG, PNG or WebP")

    def test_picture_over_2_mb_is_refused(self):
        big = SimpleUploadedFile("big.png", b"\x89PNG" + b"0" * (2 * 1024 * 1024), content_type="image/png")
        resp = self.save_item(image=big)
        self.assertContains(resp, "2 MB or smaller")

    def test_editing_without_picture_keeps_the_old_one(self):
        self.save_item(id=self.latte.pk, name="Latte", image=picture(), is_active="on")
        url = MenuItem.objects.get(pk=self.latte.pk).image_url
        self.save_item(id=self.latte.pk, name="Latte 2", is_active="on")
        self.assertEqual(MenuItem.objects.get(pk=self.latte.pk).image_url, url)

    # ---------- S3 delete / deactivate
    def action(self, item, action, **data):
        return self.client.post(reverse("management:item_action", args=[item.pk, action]), data,
                                HTTP_HX_REQUEST="true")

    def test_hidden_item_disappears_from_customer_menu(self):
        self.action(self.latte, "active", to="0")
        self.assertNotIn("Latte", customer_item_names())
        self.action(self.latte, "active", to="1")
        self.assertIn("Latte", customer_item_names())

    def test_unused_item_is_deleted(self):
        resp = self.action(self.latte, "delete")
        self.assertContains(resp, "deleted")
        self.assertFalse(MenuItem.objects.filter(pk=self.latte.pk).exists())

    def test_item_in_a_cart_is_only_deactivated(self):
        table = Table.objects.create(table_number="01", table_token="t01", qr_code_url="x")
        session = TableSession.objects.create(table_session_id="s01", table=table)
        cart = Cart.objects.create(table_session=session)
        CartItem.objects.create(cart=cart, item=self.latte, quantity=1, unit_price=self.latte.price)
        resp = self.action(self.latte, "delete")
        self.assertContains(resp, "deactivated instead")
        self.latte.refresh_from_db()
        self.assertFalse(self.latte.is_active)

    def test_sold_out_button_on_an_old_page_does_not_reverse_the_change(self):
        for _ in range(2):  # the same "Sold Out" button pressed from two pages
            self.action(self.latte, "available", to="0")
            self.latte.refresh_from_db()
            self.assertFalse(self.latte.is_available)
        self.action(self.latte, "available", to="1")
        self.latte.refresh_from_db()
        self.assertTrue(self.latte.is_available)

    def test_availability_button_sends_the_state_it_wants(self):
        self.assertContains(self.client.get(reverse("management:menu")), """hx-vals='{"to": "0"}'""")
        MenuItem.objects.filter(pk=self.latte.pk).update(is_available=False, is_active=False)
        self.assertContains(self.client.get(reverse("management:menu")), """hx-vals='{"to": "1"}'""", count=2)

    def test_item_action_without_a_state_changes_nothing(self):
        for action in ("active", "available"):
            for data in ({}, {"to": ""}, {"to": "yes"}):
                with self.subTest(action=action, data=data):
                    self.assertEqual(self.action(self.latte, action, **data).status_code, 400)
        self.latte.refresh_from_db()
        self.assertTrue(self.latte.is_active and self.latte.is_available)

    def test_price_that_is_not_a_number_shows_a_message(self):
        for price in ("sNaN", "NaN", "Infinity", "-Infinity"):
            with self.subTest(price=price):
                resp = self.save_item(price=price)
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp["HX-Retarget"], "#itemForm-errors")
        self.assertFalse(MenuItem.objects.filter(name="Mocha").exists())

    def test_strange_ids_do_not_break_the_page(self):
        for bad in ("\u00b2", "9" * 30, "9" * 5000):
            with self.subTest(bad=bad[:5]):
                for url in ("management:menu", "management:items_partial"):
                    self.assertEqual(self.client.get(reverse(url), {"category": bad}).status_code, 200)
                self.assertEqual(self.save_item(category_id=bad)["HX-Retarget"], "#itemForm-errors")
                self.assertEqual(self.save_item(id=bad, name=f"New {len(bad)}").status_code, 200)
                self.assertEqual(self.save_category(f"Cat {len(bad)}", bad).status_code, 200)

    def test_get_request_changes_nothing(self):
        self.assertEqual(self.client.get(reverse("management:item_action", args=[self.latte.pk, "delete"])).status_code, 405)
        self.assertTrue(MenuItem.objects.filter(pk=self.latte.pk).exists())

    # ---------- S4 categories
    def save_category(self, name, pk=""):
        return self.client.post(reverse("management:category_save"), {"name": name, "id": pk}, HTTP_HX_REQUEST="true")

    def test_add_and_rename_category(self):
        self.assertEqual(self.save_category("Juice")["HX-Trigger"], "categorySaved")
        self.save_category("Fresh Juice", Category.objects.get(name="Juice").pk)
        self.assertTrue(Category.objects.filter(name="Fresh Juice").exists())

    def test_duplicate_or_empty_category_name_shows_a_message(self):
        for name in ("Coffee", "coffee ", ""):
            with self.subTest(name=name):
                resp = self.save_category(name)
                self.assertEqual(resp["HX-Retarget"], "#catForm-errors")
        self.assertEqual(Category.objects.count(), 2)

    def test_renaming_a_category_to_its_own_name_is_allowed(self):
        resp = self.save_category("Coffee", self.coffee.pk)
        self.assertEqual(resp["HX-Trigger"], "categorySaved")

    def test_category_button_on_an_old_page_does_not_reverse_the_change(self):
        url = reverse("management:category_toggle", args=[self.coffee.pk])
        for _ in range(2):  # the same "Deactivate" button pressed from two pages
            self.client.post(url, {"to": "0"}, HTTP_HX_REQUEST="true")
        self.coffee.refresh_from_db()
        self.assertFalse(self.coffee.is_active)
        self.assertEqual(self.client.post(url, HTTP_HX_REQUEST="true").status_code, 400)

    # ---------- report fixes
    def test_huge_or_cut_off_pictures_show_a_message(self):
        buf = io.BytesIO()
        Image.new("1", (20000, 10000)).save(buf, "PNG")  # tiny file, 200 million pixels
        bomb = SimpleUploadedFile("big.png", buf.getvalue())
        buf = io.BytesIO()
        Image.effect_noise((200, 200), 80).convert("RGB").save(buf, "JPEG")
        cut = SimpleUploadedFile("cut.jpg", buf.getvalue()[:len(buf.getvalue()) // 2])
        for upload in (bomb, cut):
            with self.subTest(upload.name):
                resp = self.save_item(image=upload)
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp["HX-Retarget"], "#itemForm-errors")
        self.assertFalse(MenuItem.objects.filter(name="Mocha").exists())

    def test_editing_keeps_the_sold_out_set_after_the_form_was_opened(self):
        MenuItem.objects.filter(pk=self.latte.pk).update(is_available=False)  # the Kitchen, meanwhile
        form = {"id": self.latte.pk, "name": "Latte", "is_available": "on", "is_active": "on",
                "was_available": "1", "was_active": "1"}
        self.save_item(**form)
        self.latte.refresh_from_db()
        self.assertFalse(self.latte.is_available)
        # A switch the Manager did move is saved.
        self.save_item(**{**form, "was_available": "0"})
        self.latte.refresh_from_db()
        self.assertTrue(self.latte.is_available)

    def test_new_item_follows_the_switches_of_the_add_form(self):
        self.save_item(was_available="1", was_active="1", is_active="on")  # Available switched off
        item = MenuItem.objects.get(name="Mocha")
        self.assertTrue(item.is_active)
        self.assertFalse(item.is_available)

    def test_line_breaks_count_as_one_character_in_the_description(self):
        text = "\r\n".join(["a" * 99, "b" * 100])  # 200 characters in the textarea
        self.assertNotIn("HX-Retarget", self.save_item(description=text))
        self.assertEqual(len(MenuItem.objects.get(name="Mocha").description), 200)

    def test_delete_button_is_enabled_for_an_ordered_item(self):
        table = Table.objects.create(table_number="1", table_token="t1")
        session = TableSession.objects.create(table_session_id="s1", table=table)
        cart = Cart.objects.create(table_session=session)
        CartItem.objects.create(cart=cart, item=self.latte, quantity=1, unit_price=self.latte.price)
        resp = self.client.get(reverse("management:items_partial"))
        self.assertContains(resp, 'aria-label="Delete Latte"')
        self.assertNotContains(resp, "aria-disabled")

    def test_invalid_id_is_refused_instead_of_creating_a_row(self):
        items, categories = MenuItem.objects.count(), Category.objects.count()
        for bad in ("\u00b2", "abc", "-1", "1.5", "9" * 25):
            with self.subTest(bad=bad):
                response = self.save_item(id=bad)
                self.assertContains(response, "This item no longer exists. Reload the page.")
                self.assertEqual(response["HX-Retarget"], "#itemForm-errors")
                response = self.save_category("Juice", bad)
                self.assertContains(response, "This category no longer exists. Reload the page.")
                self.assertEqual(response["HX-Retarget"], "#catForm-errors")
        self.assertEqual((MenuItem.objects.count(), Category.objects.count()), (items, categories))

    def test_empty_id_still_creates(self):
        self.save_item(id="")
        self.save_category("Juice", "")
        self.assertTrue(MenuItem.objects.filter(name="Mocha").exists())
        self.assertTrue(Category.objects.filter(name="Juice").exists())

    def test_hiding_a_category_hides_its_items(self):
        self.client.post(reverse("management:category_toggle", args=[self.coffee.pk]), {"to": "0"}, HTTP_HX_REQUEST="true")
        self.assertNotIn("Latte", customer_item_names())
        self.client.post(reverse("management:category_toggle", args=[self.coffee.pk]), {"to": "1"}, HTTP_HX_REQUEST="true")
        self.assertIn("Latte", customer_item_names())
