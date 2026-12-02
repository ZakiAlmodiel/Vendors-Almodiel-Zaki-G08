from decimal import Decimal
from django.db import models
from django.db.models import Q
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from catalog.models import Product, Schedule


class Reservation(models.Model):
    class Status(models.TextChoices):
        PENDING = "Pending", "Pending"
        CONFIRMED = "Confirmed", "Confirmed"
        COMPLETED = "Completed", "Completed"
        CANCELLED = "Cancelled", "Cancelled"

    # BR-27: the only allowed status changes.
    ALLOWED_TRANSITIONS = {
        "Pending": ["Confirmed", "Cancelled"],
        "Confirmed": ["Completed", "Cancelled"],
        "Completed": [],
        "Cancelled": [],
    }

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reservations"
    )
    schedule = models.ForeignKey(
        Schedule, on_delete=models.PROTECT, related_name="reservations"
    )
    pickup_time = models.TimeField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    remarks = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def vendor(self):
        return self.schedule.vendor

    @property
    def total(self):
        return sum((item.subtotal for item in self.items.all()), Decimal("0"))

    def __str__(self):
        return f"Reservation #{self.pk}"


class ReservationItem(models.Model):
    reservation = models.ForeignKey(
        Reservation, on_delete=models.PROTECT, related_name="items"
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="reservation_items"
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )  # BR-25

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["reservation", "product"], name="uniq_reservation_product"
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="item_quantity_gte_1"
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gt=0), name="item_unit_price_gt_0"
            ),
        ]

    @property
    def subtotal(self):
        return self.quantity * self.unit_price


class ReservationStatusHistory(models.Model):
    reservation = models.ForeignKey(
        Reservation, on_delete=models.PROTECT, related_name="history"
    )
    old_status = models.CharField(max_length=10, blank=True)
    new_status = models.CharField(max_length=10)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="status_changes"
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["changed_at", "id"]