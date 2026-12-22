"""UC14 Manage Staff Accounts (Person 3)."""
from django.test import Client, TestCase
from django.urls import reverse

from staff.auth import SESSION_COOKIE_NAME
from staff.models import Role, RoleName, StaffAccount, StaffSession

PASSWORD = "SecretPass#99"


class StaffAccountTests(TestCase):
    def setUp(self):
        self.roles = {n: Role.objects.create(role_name=n)
                      for n in (RoleName.MANAGER, RoleName.CASHIER, RoleName.KITCHEN, RoleName.WAITER)}
        self.hoa = self.make("manager.hoa", "Nguyen Thi Hoa", RoleName.MANAGER)
        self.lan = self.make("waiter.lan", "Vo Ngoc Lan", RoleName.WAITER)
        self.login(self.client, "manager.hoa")

    def make(self, username, name, role, active=True):
        acct = StaffAccount(username=username, full_name=name, role=self.roles[role], is_active=active)
        acct.set_password(PASSWORD)
        acct.save()
        return acct

    def login(self, client, username, password=PASSWORD):
        return client.post(reverse("staff:login"), {"username": username, "password": password})

    def lan_client(self):
        c = Client()
        self.login(c, "waiter.lan")
        self.assertIsNotNone(c.cookies.get(SESSION_COOKIE_NAME))
        return c

    def create(self, **data):
        form = {"full_name": "Hoang Thi Linh", "username": "waiter.linh", "staff_role": "Waiter", "password": "LinhPass#2026"}
        form.update(data)
        return self.client.post(reverse("management:account_create"), form, HTTP_HX_REQUEST="true")

    def edit(self, acct, **data):
        form = {"full_name": acct.full_name, "username": acct.username, "staff_role": acct.role.role_name, "password": ""}
        form.update(data)
        return self.client.post(reverse("management:account_edit", args=[acct.pk]), form, HTTP_HX_REQUEST="true")

    def toggle(self, acct, to):
        return self.client.post(reverse("management:account_toggle", args=[acct.pk]), {"to": to}, HTTP_HX_REQUEST="true")

    def test_toggle_without_a_state_changes_nothing(self):
        for to in ("", "yes"):
            with self.subTest(to=to):
                self.assertEqual(self.toggle(self.lan, to).status_code, 400)
                self.lan.refresh_from_db()
                self.assertTrue(self.lan.is_active)

    def test_every_role_gets_the_menu_numbers(self):
        response = self.lan_client().get(reverse("staff:nav_badges"), HTTP_HX_REQUEST="true")
        self.assertContains(response, 'id="badge-side-tasks"')

    # ---------- access and list
    def test_non_manager_is_denied(self):
        c = self.lan_client()
        self.assertEqual(c.get(reverse("management:accounts")).status_code, 403)
        self.assertEqual(c.post(reverse("management:account_create"), {}).status_code, 403)

    def test_table_after_create_is_not_filtered_by_the_new_role(self):
        resp = self.create()
        self.assertContains(resp, "manager.hoa")   # the Manager row is still listed

    def test_list_and_search(self):
        resp = self.client.get(reverse("management:accounts_partial"), {"q": "lan"})
        self.assertContains(resp, "waiter.lan")
        self.assertNotContains(resp, "manager.hoa")

    # ---------- create
    def test_create_saves_hashed_password_and_small_letters(self):
        resp = self.create(username="Waiter.Linh")
        self.assertEqual(resp["HX-Trigger"], "closeAccountModal")
        acct = StaffAccount.objects.get(username="waiter.linh")
        self.assertNotEqual(acct.password_hash, "LinhPass#2026")
        self.assertTrue(acct.check_password("LinhPass#2026"))
        self.assertNotContains(resp, "LinhPass#2026")
        c = Client()
        self.login(c, "WAITER.LINH", "LinhPass#2026")
        self.assertIsNotNone(c.cookies.get(SESSION_COOKIE_NAME))

    def test_create_errors_keep_modal_and_never_echo_password(self):
        cases = [{"username": "Waiter.Lan"}, {"full_name": " "}, {"password": "short"},
                 {"staff_role": "Boss"}, {"username": "bad name!"}]
        for data in cases:
            with self.subTest(data=data):
                resp = self.create(**data)
                self.assertEqual(resp["HX-Retarget"], "#accAction-body")
                self.assertContains(resp, "is-invalid")
                self.assertNotContains(resp, "LinhPass#2026")
        self.assertFalse(StaffAccount.objects.filter(username="waiter.linh").exists())

    # ---------- edit
    def test_edit_keeps_password_when_left_empty(self):
        c = self.lan_client()
        self.edit(self.lan, full_name="Vo Ngoc Lan Anh")
        self.lan.refresh_from_db()
        self.assertEqual(self.lan.full_name, "Vo Ngoc Lan Anh")
        self.assertTrue(self.lan.check_password(PASSWORD))
        self.assertEqual(c.get(reverse("staff:waiter_tasks")).status_code, 200)  # still signed in

    def test_edit_username_to_one_already_used_is_refused(self):
        resp = self.edit(self.lan, username="manager.hoa")
        self.assertContains(resp, "already used")

    def test_new_password_signs_the_person_out(self):
        c = self.lan_client()
        resp = self.edit(self.lan, password="NewLanPass#1")
        self.assertContains(resp, "signed out")
        self.assertFalse(StaffSession.objects.filter(staff=self.lan, is_valid=True).exists())
        self.assertNotEqual(c.get(reverse("staff:waiter_tasks")).status_code, 200)
        self.lan.refresh_from_db()
        self.assertTrue(self.lan.check_password("NewLanPass#1"))

    def test_role_change_signs_the_person_out(self):
        c = self.lan_client()
        self.edit(self.lan, staff_role="Cashier")
        self.lan.refresh_from_db()
        self.assertEqual(self.lan.role.role_name, "Cashier")
        self.assertNotEqual(c.get(reverse("staff:waiter_tasks")).status_code, 200)

    # ---------- deactivate
    def test_deactivated_person_is_signed_out_and_cannot_log_in(self):
        c = self.lan_client()
        resp = self.toggle(self.lan, "0")
        self.assertContains(resp, "deactivated")
        self.assertNotEqual(c.get(reverse("staff:waiter_tasks")).status_code, 200)
        self.assertIsNone(Client().post(reverse("staff:login"), {"username": "waiter.lan", "password": PASSWORD})
                          .cookies.get(SESSION_COOKIE_NAME))
        self.toggle(self.lan, "1")
        self.lan.refresh_from_db()
        self.assertTrue(self.lan.is_active)

    def test_manager_cannot_deactivate_themselves(self):
        resp = self.toggle(self.hoa, "0")
        self.assertContains(resp, "can&#x27;t deactivate your own")
        self.hoa.refresh_from_db()
        self.assertTrue(self.hoa.is_active)

    def test_manager_cannot_remove_own_manager_role(self):
        resp = self.edit(self.hoa, staff_role="Cashier")
        self.assertEqual(resp["HX-Retarget"], "#accAction-body")
        self.hoa.refresh_from_db()
        self.assertEqual(self.hoa.role.role_name, "Manager")

    def test_last_active_manager_cannot_be_deactivated_or_demoted(self):
        # Hoa is signed in; Minh is the other Manager. Hoa removes Minh: allowed while Hoa stays.
        minh = self.make("manager.minh", "Tran Van Minh", RoleName.MANAGER)
        self.toggle(minh, "0")
        minh.refresh_from_db()
        self.assertFalse(minh.is_active)
        # Now Hoa is the last active Manager. Signed in as Minh is impossible (deactivated),
        # so check the rule directly through the service with another acting Manager id.
        from management.services import accounts as svc
        with self.assertRaises(svc.AccountError):
            svc.set_active(self.hoa.pk, False, actor_id=minh.pk)
        _, errors, _ = svc.update_account(self.hoa.pk, {"full_name": "Nguyen Thi Hoa", "username": "manager.hoa",
                                                        "role": "Cashier"}, actor_id=minh.pk)
        self.assertIn("last active Manager", errors["general"])

    def test_own_new_password_redirects_to_login(self):
        resp = self.edit(self.hoa, password="HoaNewPass#7")
        self.assertEqual(resp.status_code, 204)
        self.assertEqual(resp["HX-Redirect"], reverse("staff:login"))
