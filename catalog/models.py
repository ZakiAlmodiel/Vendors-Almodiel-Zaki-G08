from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q

from accounts.models import Vendor


class Product(models.Model):
    vendor = models.ForeignKey(
        Vendor, on_delete=models.PROTECT, related_name="products"
    )
    product_name = models.CharField(max_length=100)
    description = models.CharField(max_length=255, blank=True)
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01"), message="Price must be greater than 0.")
        ],
    )
    stock_quantity = models.PositiveIntegerField(default=0)
    is_available = models.BooleanField(default=True)
    is_deleted = models.BooleanField(default=False)  # soft delete (BR-13)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["product_name"]
        constraints = [
            # ISS-01: only products that are not deleted must have unique names.
            models.UniqueConstraint(
                fields=["vendor", "product_name"],
                condition=Q(is_deleted=False),
                name="uniq_vendor_product_name",
            ),
            models.CheckConstraint(
                condition=Q(price__gt=0), name="product_price_gt_0"
            ),
        ]

    def save(self, *args, **kwargs):
        # BR-12: stock of 0 means Not Available.
        if self.stock_quantity == 0:
            self.is_available = False
        super().save(*args, **kwargs)

    @property
    def can_reserve(self):
        return self.is_available and not self.is_deleted and self.stock_quantity > 0

    def __str__(self):
        return self.product_name


class Location(models.Model):
    vendor = models.ForeignKey(
        Vendor, on_delete=models.PROTECT, related_name="locations"
    )
    location_name = models.CharField(max_length=100)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["location_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["vendor", "location_name"], name="uniq_vendor_location_name"
            ),
        ]

    def __str__(self):
        return self.location_name


class Schedule(models.Model):
    vendor = models.ForeignKey(
        Vendor, on_delete=models.PROTECT, related_name="schedules"
    )
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="schedules"
    )
    selling_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        ordering = ["selling_date", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="schedule_end_after_start",
            ),
        ]

    @property
    def has_reservations(self):
        # "reservations" is added by the reservations app (next branch).
        # getattr keeps this working before that app exists.
        manager = getattr(self, "reservations", None)
        return manager.exists() if manager is not None else False

    def __str__(self):
        return (
            f"{self.selling_date} {self.start_time:%H:%M}-{self.end_time:%H:%M} "
            f"@ {self.location.location_name}"
        )