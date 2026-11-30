from django import forms
from django.utils import timezone

from .models import Location, Product, Schedule


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ("product_name", "description", "price", "stock_quantity", "is_available")
        labels = {
            "product_name": "Product name",
            "stock_quantity": "Stock quantity",
            "is_available": "Available for reservation",
        }

    def __init__(self, *args, vendor, **kwargs):
        super().__init__(*args, **kwargs)
        self.vendor = vendor

    def clean_product_name(self):
        name = self.cleaned_data["product_name"].strip()
        clash = Product.objects.filter(
            vendor=self.vendor, product_name__iexact=name
        ).exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError(
                "You already have a product with this name (removed products also count)."
            )
        return name


class LocationForm(forms.ModelForm):
    class Meta:
        model = Location
        fields = ("location_name", "description")
        labels = {"location_name": "Location name"}

    def __init__(self, *args, vendor, **kwargs):
        super().__init__(*args, **kwargs)
        self.vendor = vendor

    def clean_location_name(self):
        name = self.cleaned_data["location_name"].strip()
        clash = Location.objects.filter(
            vendor=self.vendor, location_name__iexact=name
        ).exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("You already have a location with this name.")
        return name


class ScheduleForm(forms.ModelForm):
    class Meta:
        model = Schedule
        fields = ("location", "selling_date", "start_time", "end_time")
        widgets = {
            "selling_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "start_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "end_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        }

    def __init__(self, *args, vendor, **kwargs):
        super().__init__(*args, **kwargs)
        self.vendor = vendor
        # BR-16: only this vendor's own locations can be chosen.
        self.fields["location"].queryset = Location.objects.filter(
            vendor=vendor, is_active=True
        )
        self.fields["location"].empty_label = "Select a location"

    def clean(self):
        cleaned = super().clean()
        date = cleaned.get("selling_date")
        start = cleaned.get("start_time")
        end = cleaned.get("end_time")

        if date and date < timezone.localdate():
            self.add_error("selling_date", "Selling date cannot be in the past.")

        if start and end:
            if end <= start:
                self.add_error("end_time", "End time must be later than start time.")
            elif date:
                overlap = Schedule.objects.filter(
                    vendor=self.vendor,
                    selling_date=date,
                    start_time__lt=end,
                    end_time__gt=start,
                ).exclude(pk=self.instance.pk)
                if overlap.exists():
                    raise forms.ValidationError(
                        "This overlaps with another of your schedules on the same date."
                    )
        return cleaned

    def save(self, commit=True):
        self.instance.vendor = self.vendor
        return super().save(commit=commit)