from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .models import Vendor
from .testing import PASSWORD, make_customer, make_vendor

User = get_user_model()
STRONG = "Vend0rs!Secure#26"


def register_data(**over):
    data = {
        "first_name": "New", "last_name": "User", "email": "new@test.com",
        "contact_number": "", "role": "Customer", "business_name": "",
        "password1": STRONG, "password2": STRONG,
    }
    data.update(over)
    return data


class AccountTests(TestCase):
    def test_register_customer_with_hashed_password(self):
        response = self.client.post(reverse("register"), register_data())
        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(email="new@test.com")
        self.assertNotEqual(user.password, STRONG)
        self.assertTrue(user.check_password(STRONG))

    def test_register_vendor_creates_vendor_profile(self):
        data = register_data(email="shop@test.com", role="Vendor", business_name="Brew Stand")
        self.client.post(reverse("register"), data)
        self.assertTrue(Vendor.objects.filter(business_name="Brew Stand").exists())

    def test_register_vendor_without_business_name_is_rejected(self):
        data = register_data(email="shop@test.com", role="Vendor", business_name="")
        response = self.client.post(reverse("register"), data)
        self.assertContains(response, "Business name is required for vendors.")
        self.assertFalse(User.objects.filter(email="shop@test.com").exists())

    def test_register_duplicate_email_is_rejected(self):
        make_customer("new@test.com")
        response = self.client.post(reverse("register"), register_data())
        self.assertContains(response, "already exists")
        self.assertEqual(User.objects.filter(email="new@test.com").count(), 1)

    def test_register_password_mismatch_is_rejected(self):
        response = self.client.post(reverse("register"), register_data(password2="Different!Pass#1"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email="new@test.com").exists())

    def test_login_with_wrong_password_shows_error(self):
        make_customer("c1@test.com")
        response = self.client.post(
            reverse("login"), {"username": "c1@test.com", "password": "wrong-password"}
        )
        self.assertContains(response, "Please enter a correct")

    def test_login_redirects_each_role_to_its_dashboard(self):
        make_customer("c1@test.com")
        make_vendor("v1@test.com")
        self.client.post(reverse("login"), {"username": "c1@test.com", "password": PASSWORD})
        response = self.client.get(reverse("dashboard"))
        self.assertRedirects(response, reverse("customer_dashboard"))
        self.client.post(reverse("logout"))
        self.client.post(reverse("login"), {"username": "v1@test.com", "password": PASSWORD})
        response = self.client.get(reverse("dashboard"))
        self.assertRedirects(response, reverse("vendor_dashboard"))

    def test_logout_requires_post_and_ends_session(self):
        user = make_customer()
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertEqual(self.client.post(reverse("logout")).status_code, 302)
        response = self.client.get(reverse("profile"))
        self.assertEqual(response.status_code, 302)

    def test_customer_blocked_from_vendor_dashboard(self):
        self.client.force_login(make_customer())
        response = self.client.get(reverse("vendor_dashboard"))
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)

    def test_vendor_blocked_from_customer_dashboard(self):
        user, _ = make_vendor()
        self.client.force_login(user)
        response = self.client.get(reverse("customer_dashboard"))
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)

    def test_profile_requires_login(self):
        url = reverse("profile")
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_profile_edit_changes_only_own_profile(self):
        me = make_customer("me@test.com")
        other = make_customer("other@test.com")
        self.client.force_login(me)
        data = {"first_name": "Changed", "last_name": "Name",
                "email": "me@test.com", "contact_number": "09171234567"}
        self.client.post(reverse("profile_edit"), data)
        me.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(me.first_name, "Changed")
        self.assertEqual(other.first_name, "Cus")

    def test_profile_edit_rejects_email_used_by_another_account(self):
        make_customer("taken@test.com")
        me = make_customer("me@test.com")
        self.client.force_login(me)
        data = {"first_name": "Me", "last_name": "User",
                "email": "taken@test.com", "contact_number": ""}
        response = self.client.post(reverse("profile_edit"), data)
        self.assertContains(response, "already used by another account")

    def test_vendor_without_profile_gets_403_page(self):
        ghost = User.objects.create_user(
            email="ghost@test.com", password=PASSWORD,
            first_name="G", last_name="H", role=User.Role.VENDOR,
        )
        self.client.force_login(ghost)
        response = self.client.get(reverse("product_list"))
        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, "403.html")

    def test_unknown_url_uses_custom_404_page(self):
        response = self.client.get("/this-page-does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")

    def test_post_without_csrf_token_is_rejected(self):
        user = make_customer()
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(user)
        response = strict.post(reverse("profile_edit"), {"first_name": "Hack"})
        self.assertEqual(response.status_code, 403)