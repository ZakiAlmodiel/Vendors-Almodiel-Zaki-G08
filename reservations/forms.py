from django import forms
from django.utils import timezone

from accounts.models import Vendor
from catalog.models import Product

from .services import MAX_ACTIVE, active_count


class ReservationForm(forms.Form):
    pickup_time = forms.TimeField(
        label="Pickup time",
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
    )
    remarks = forms.CharField(max_length=255, required=False, label="Remarks (optional)")

    def __init__(self, *args, schedule, customer, reservation=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.schedule = schedule
        self.customer = customer
        self.reservation = reservation
        self.quantities = {}

        # BR-19: only this vendor's products. BR-12: only available ones.
        self.products = list(
            Product.objects.filter(
                vendor=schedule.vendor,
                is_deleted=False,
                is_available=True,
                stock_quantity__gt=0,
            )
        )
        current = {}
        if reservation:
            current = {i.product_id: i.quantity for i in reservation.items.all()}

        # BR-24: one quantity field per product, so a product appears once.
        for p in self.products:
            self.fields[f"qty_{p.pk}"] = forms.IntegerField(
                required=False,
                min_value=0,
                max_value=p.stock_quantity,
                initial=current.get(p.pk, 0),
                error_messages={
                    "min_value": "Quantity cannot be negative.",
                    "max_value": f"Only {p.stock_quantity} in stock.",
                    "invalid": "Enter a whole number.",
                },
            )

    @property
    def item_rows(self):
        return [{"product": p, "field": self[f"qty_{p.pk}"]} for p in self.products]

    def clean(self):
        cleaned = super().clean()
        schedule = self.schedule

        if schedule.selling_date < timezone.localdate():  # BR-21
            raise forms.ValidationError(
                "This schedule is in the past and can no longer be reserved."
            )
        if schedule.vendor.status != Vendor.Status.ACTIVE:
            raise forms.ValidationError("This vendor is not active.")

        pickup = cleaned.get("pickup_time")
        if pickup and not (schedule.start_time <= pickup <= schedule.end_time):  # BR-22
            self.add_error(
                "pickup_time",
                f"Pickup time must be between {schedule.start_time:%I:%M %p} "
                f"and {schedule.end_time:%I:%M %p}.",
            )

        quantities = {}
        for p in self.products:
            qty = cleaned.get(f"qty_{p.pk}") or 0
            if qty > 0:
                quantities[p] = qty
        if not quantities and not self.errors:  # BR-20
            raise forms.ValidationError(
                "Choose at least one product (quantity of 1 or more)."
            )
        self.quantities = quantities

        if self.reservation is None and active_count(self.customer) >= MAX_ACTIVE:
            raise forms.ValidationError(
                f"You can only have {MAX_ACTIVE} active reservations "
                "(Pending or Confirmed) at a time."
            )
        return cleaned