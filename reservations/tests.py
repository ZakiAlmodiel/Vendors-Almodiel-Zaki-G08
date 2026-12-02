from datetime import time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.testing import make_customer, make_vendor
from catalog.models import Location, Product, Schedule

from . import services
from .models import Reservation


class ReservationTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = make_customer("c1@test.com")
        cls.other_customer = make_customer("c2@test.com")
        cls.vendor_user, cls.vendor = make_vendor("v1@test.com", "Shop One")
        cls.other_vendor_user, cls.other_vendor = make_vendor("v2@test.com", "Shop Two")
        cls.location = Location.objects.create(vendor=cls.vendor, location_name="Gate")
        cls.schedule = Schedule.objects.create(
            vendor=cls.vendor,
            location=cls.location,
            selling_date=timezone.localdate() + timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(17, 0),
        )
        cls.product = Product.objects.create(
            vendor=cls.vendor, product_name="Siomai",
            price=Decimal("40.00"), stock_quantity=5,
        )

    def make_reservation(self, qty=2, customer=None):
        return services.create_reservation(
            customer or self.customer, self.schedule, time(10, 0), "", {self.product: qty}
        )

    def create_url(self):
        return reverse("reservation_create", args=[self.schedule.pk])

    def post_data(self, qty, pickup="10:00"):
        return {"pickup_time": pickup, "remarks": "", f"qty_{self.product.pk}": qty}


class ReservationCreateTests(ReservationTestBase):
    def test_valid_reservation_is_saved(self):
        self.client.force_login(self.customer)
        response = self.client.post(self.create_url(), self.post_data(2))
        reservation = Reservation.objects.get()
        self.assertRedirects(response, reverse("reservation_detail", args=[reservation.pk]))
        self.assertEqual(reservation.status, Reservation.Status.PENDING)
        self.assertEqual(reservation.items.get().unit_price, Decimal("40.00"))
        self.assertEqual(reservation.history.count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 5)  # stock moves only on Confirm

    def test_quantity_above_stock_is_rejected(self):
        self.client.force_login(self.customer)
        response = self.client.post(self.create_url(), self.post_data(99))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Only 5 in stock.")
        self.assertEqual(Reservation.objects.count(), 0)

    def test_reservation_needs_at_least_one_item(self):
        self.client.force_login(self.customer)
        response = self.client.post(self.create_url(), self.post_data(0))
        self.assertContains(response, "Choose at least one product")
        self.assertEqual(Reservation.objects.count(), 0)

    def test_pickup_time_outside_schedule_is_rejected(self):
        self.client.force_login(self.customer)
        response = self.client.post(self.create_url(), self.post_data(1, pickup="20:00"))
        self.assertContains(response, "Pickup time must be between")
        self.assertEqual(Reservation.objects.count(), 0)

    def test_past_schedule_cannot_be_reserved(self):
        past = Schedule.objects.create(
            vendor=self.vendor, location=self.location,
            selling_date=timezone.localdate() - timedelta(days=1),
            start_time=time(9, 0), end_time=time(17, 0),
        )
        self.client.force_login(self.customer)
        url = reverse("reservation_create", args=[past.pk])
        response = self.client.post(url, self.post_data(1))
        self.assertContains(response, "in the past")
        self.assertEqual(Reservation.objects.count(), 0)

    def test_fourth_active_reservation_is_rejected(self):
        for _ in range(3):
            self.make_reservation(qty=1)
        self.client.force_login(self.customer)
        response = self.client.post(self.create_url(), self.post_data(1))
        self.assertContains(response, "3 active reservations")
        self.assertEqual(Reservation.objects.count(), 3)

    def test_price_is_saved_at_reservation_time(self):
        reservation = self.make_reservation(qty=1)
        self.product.price = Decimal("99.00")
        self.product.save()
        self.assertEqual(reservation.items.get().unit_price, Decimal("40.00"))


class ReservationAccessTests(ReservationTestBase):
    def test_my_reservations_requires_login(self):
        url = reverse("my_reservations")
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_create_reservation_requires_login(self):
        response = self.client.post(self.create_url(), self.post_data(1))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Reservation.objects.count(), 0)

    def test_status_change_requires_login(self):
        reservation = self.make_reservation()
        response = self.client.post(
            reverse("reservation_status", args=[reservation.pk]), {"status": "Confirmed"}
        )
        self.assertEqual(response.status_code, 302)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.PENDING)

    def test_vendor_cannot_create_reservation(self):
        self.client.force_login(self.vendor_user)
        response = self.client.post(self.create_url(), self.post_data(1))
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)
        self.assertEqual(Reservation.objects.count(), 0)

    def test_vendor_cannot_open_customer_reservation_list(self):
        self.client.force_login(self.vendor_user)
        response = self.client.get(reverse("my_reservations"))
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)

    def test_other_customer_cannot_view_reservation(self):
        reservation = self.make_reservation()
        self.client.force_login(self.other_customer)
        response = self.client.get(reverse("reservation_detail", args=[reservation.pk]))
        self.assertEqual(response.status_code, 404)

    def test_other_customer_cannot_edit_reservation(self):
        reservation = self.make_reservation()
        self.client.force_login(self.other_customer)
        response = self.client.get(reverse("reservation_edit", args=[reservation.pk]))
        self.assertEqual(response.status_code, 404)

    def test_other_vendor_cannot_view_reservation(self):
        reservation = self.make_reservation()
        self.client.force_login(self.other_vendor_user)
        response = self.client.get(reverse("reservation_detail", args=[reservation.pk]))
        self.assertEqual(response.status_code, 404)

    def test_owner_vendor_can_view_reservation(self):
        reservation = self.make_reservation()
        self.client.force_login(self.vendor_user)
        response = self.client.get(reverse("reservation_detail", args=[reservation.pk]))
        self.assertEqual(response.status_code, 200)

    def test_unknown_reservation_id_returns_404(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse("reservation_detail", args=[99999]))
        self.assertEqual(response.status_code, 404)


class ReservationStatusTests(ReservationTestBase):
    def status_url(self, reservation):
        return reverse("reservation_status", args=[reservation.pk])

    def test_confirm_deducts_stock_and_records_history(self):
        reservation = self.make_reservation(qty=2)
        self.client.force_login(self.vendor_user)
        self.client.post(self.status_url(reservation), {"status": "Confirmed"})
        reservation.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.CONFIRMED)
        self.assertEqual(self.product.stock_quantity, 3)
        self.assertEqual(reservation.history.count(), 2)

    def test_cancelling_confirmed_reservation_restores_stock(self):
        reservation = self.make_reservation(qty=2)
        self.client.force_login(self.vendor_user)
        self.client.post(self.status_url(reservation), {"status": "Confirmed"})
        self.client.force_login(self.customer)
        self.client.post(self.status_url(reservation), {"status": "Cancelled"})
        reservation.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.CANCELLED)
        self.assertEqual(self.product.stock_quantity, 5)

    def test_other_vendor_cannot_change_status(self):
        reservation = self.make_reservation()
        self.client.force_login(self.other_vendor_user)
        response = self.client.post(self.status_url(reservation), {"status": "Confirmed"})
        self.assertEqual(response.status_code, 404)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.PENDING)

    def test_customer_cannot_confirm_own_reservation(self):
        reservation = self.make_reservation()
        self.client.force_login(self.customer)
        self.client.post(self.status_url(reservation), {"status": "Confirmed"})
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.PENDING)

    def test_invalid_status_transition_is_rejected(self):
        reservation = self.make_reservation()
        self.client.force_login(self.vendor_user)
        self.client.post(self.status_url(reservation), {"status": "Completed"})
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.PENDING)

    def test_status_change_by_get_is_not_allowed(self):
        reservation = self.make_reservation()
        self.client.force_login(self.vendor_user)
        response = self.client.get(self.status_url(reservation))
        self.assertEqual(response.status_code, 405)

    def test_customer_cannot_edit_confirmed_reservation(self):
        reservation = self.make_reservation()
        self.client.force_login(self.vendor_user)
        self.client.post(self.status_url(reservation), {"status": "Confirmed"})
        self.client.force_login(self.customer)
        response = self.client.get(reverse("reservation_edit", args=[reservation.pk]))
        self.assertRedirects(
            response,
            reverse("reservation_detail", args=[reservation.pk]),
            fetch_redirect_response=False,
        )

    def test_customer_can_edit_pending_reservation(self):
        reservation = self.make_reservation(qty=1)
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("reservation_edit", args=[reservation.pk]), self.post_data(3)
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(reservation.items.get().quantity, 3)