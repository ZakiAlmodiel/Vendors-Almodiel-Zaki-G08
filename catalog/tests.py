from datetime import time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.testing import make_customer, make_vendor
from reservations import services

from .models import Location, Product, Schedule


class CatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = make_customer("c1@test.com")
        cls.vendor_user, cls.vendor = make_vendor("v1@test.com", "Shop One")
        cls.other_vendor_user, cls.other_vendor = make_vendor("v2@test.com", "Shop Two")
        cls.location = Location.objects.create(vendor=cls.vendor, location_name="Gate")
        cls.tomorrow = timezone.localdate() + timedelta(days=1)
        cls.schedule = Schedule.objects.create(
            vendor=cls.vendor, location=cls.location, selling_date=cls.tomorrow,
            start_time=time(9, 0), end_time=time(17, 0),
        )

    def product_data(self, **over):
        data = {
            "product_name": "Siomai", "description": "", "price": "40.00",
            "stock_quantity": "5", "is_available": "on",
        }
        data.update(over)
        return data

    def schedule_data(self, **over):
        data = {
            "location": self.location.pk,
            "selling_date": self.tomorrow.isoformat(),
            "start_time": "10:00", "end_time": "12:00",
        }
        data.update(over)
        return data

    # ----- login and role checks -----
    def test_product_list_requires_login(self):
        url = reverse("product_list")
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_customer_cannot_open_vendor_pages(self):
        self.client.force_login(self.customer)
        for name in ("product_list", "location_list", "schedule_list"):
            response = self.client.get(reverse(name))
            self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)

    # ----- products -----
    def test_valid_product_is_saved(self):
        self.client.force_login(self.vendor_user)
        response = self.client.post(reverse("product_create"), self.product_data())
        self.assertRedirects(response, reverse("product_list"))
        self.assertTrue(Product.objects.filter(vendor=self.vendor, product_name="Siomai").exists())

    def test_price_zero_is_rejected(self):
        self.client.force_login(self.vendor_user)
        response = self.client.post(reverse("product_create"), self.product_data(price="0"))
        self.assertContains(response, "Price must be greater than 0.")
        self.assertEqual(Product.objects.count(), 0)

    def test_negative_stock_is_rejected(self):
        self.client.force_login(self.vendor_user)
        response = self.client.post(
            reverse("product_create"), self.product_data(stock_quantity="-1")
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Product.objects.count(), 0)

    def test_duplicate_product_name_is_rejected(self):
        Product.objects.create(vendor=self.vendor, product_name="Siomai", price=Decimal("40"))
        self.client.force_login(self.vendor_user)
        response = self.client.post(reverse("product_create"), self.product_data())
        self.assertContains(response, "You already have a product with this name.")
        self.assertEqual(Product.objects.count(), 1)

    def test_deleted_product_name_can_be_reused(self):  # ISS-01
        product = Product.objects.create(
            vendor=self.vendor, product_name="Siomai", price=Decimal("40")
        )
        self.client.force_login(self.vendor_user)
        self.client.post(reverse("product_delete", args=[product.pk]))
        product.refresh_from_db()
        self.assertTrue(product.is_deleted)
        response = self.client.post(reverse("product_create"), self.product_data())
        self.assertRedirects(response, reverse("product_list"))
        self.assertEqual(Product.objects.filter(product_name="Siomai").count(), 2)

    def test_product_delete_by_get_is_not_allowed(self):
        product = Product.objects.create(
            vendor=self.vendor, product_name="Siomai", price=Decimal("40")
        )
        self.client.force_login(self.vendor_user)
        response = self.client.get(reverse("product_delete", args=[product.pk]))
        self.assertEqual(response.status_code, 405)

    def test_vendor_cannot_edit_another_vendors_product(self):
        product = Product.objects.create(
            vendor=self.vendor, product_name="Siomai", price=Decimal("40")
        )
        self.client.force_login(self.other_vendor_user)
        response = self.client.get(reverse("product_edit", args=[product.pk]))
        self.assertEqual(response.status_code, 404)

    def test_vendor_cannot_delete_another_vendors_product(self):
        product = Product.objects.create(
            vendor=self.vendor, product_name="Siomai", price=Decimal("40")
        )
        self.client.force_login(self.other_vendor_user)
        response = self.client.post(reverse("product_delete", args=[product.pk]))
        self.assertEqual(response.status_code, 404)
        product.refresh_from_db()
        self.assertFalse(product.is_deleted)

    def test_zero_stock_product_is_marked_not_available(self):
        product = Product.objects.create(
            vendor=self.vendor, product_name="Milk Tea", price=Decimal("60"), stock_quantity=0
        )
        self.assertFalse(product.is_available)

    # ----- schedules -----
    def test_overlapping_schedule_is_rejected(self):
        self.client.force_login(self.vendor_user)
        response = self.client.post(reverse("schedule_create"), self.schedule_data())
        self.assertContains(response, "overlaps")
        self.assertEqual(Schedule.objects.count(), 1)

    def test_past_schedule_date_is_rejected(self):
        self.client.force_login(self.vendor_user)
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        response = self.client.post(
            reverse("schedule_create"), self.schedule_data(selling_date=yesterday)
        )
        self.assertContains(response, "cannot be in the past")

    def test_end_time_before_start_time_is_rejected(self):
        self.client.force_login(self.vendor_user)
        later = (self.tomorrow + timedelta(days=1)).isoformat()
        response = self.client.post(
            reverse("schedule_create"),
            self.schedule_data(selling_date=later, start_time="15:00", end_time="14:00"),
        )
        self.assertContains(response, "End time must be later than start time.")

    def test_schedule_with_reservations_cannot_be_deleted(self):
        product = Product.objects.create(
            vendor=self.vendor, product_name="Siomai", price=Decimal("40"), stock_quantity=5
        )
        services.create_reservation(
            self.customer, self.schedule, time(10, 0), "", {product: 1}
        )
        self.client.force_login(self.vendor_user)
        self.client.post(reverse("schedule_delete", args=[self.schedule.pk]))
        self.assertTrue(Schedule.objects.filter(pk=self.schedule.pk).exists())

    # ----- browsing -----
    def test_inactive_vendor_is_hidden_from_customers(self):
        self.vendor.status = "Inactive"
        self.vendor.save()
        self.client.force_login(self.customer)
        response = self.client.get(reverse("vendor_detail", args=[self.vendor.pk]))
        self.assertEqual(response.status_code, 404)