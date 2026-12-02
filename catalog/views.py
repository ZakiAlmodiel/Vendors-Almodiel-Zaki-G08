from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.db.models import Count, Q

from accounts.decorators import role_required
from accounts.models import User, Vendor

from .forms import LocationForm, ProductForm, ScheduleForm
from .models import Location, Product, Schedule

vendor_only = role_required(User.Role.VENDOR)
customer_only = role_required(User.Role.CUSTOMER)


# ---------- Products (vendor) ----------

@vendor_only
def product_list(request):
    products = Product.objects.filter(vendor=request.user.vendor, is_deleted=False)
    return render(request, "catalog/product_list.html", {"products": products})


@vendor_only
def product_create(request):
    vendor = request.user.vendor
    form = ProductForm(request.POST or None, vendor=vendor)
    if request.method == "POST":
        if form.is_valid():
            product = form.save(commit=False)
            product.vendor = vendor
            product.save()
            messages.success(request, "Product added.")
            return redirect("product_list")
        messages.error(request, "Please fix the errors below.")
    return render(
        request,
        "catalog/form_page.html",
        {"form": form, "title": "Add product", "cancel_name": "product_list"},
    )


@vendor_only
def product_edit(request, pk):
    vendor = request.user.vendor
    # BR-08: a vendor can only reach their own products.
    product = get_object_or_404(Product, pk=pk, vendor=vendor, is_deleted=False)
    form = ProductForm(request.POST or None, instance=product, vendor=vendor)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Product updated.")
            return redirect("product_list")
        messages.error(request, "Please fix the errors below.")
    return render(
        request,
        "catalog/form_page.html",
        {"form": form, "title": "Edit product", "cancel_name": "product_list"},
    )


@vendor_only
@require_POST
def product_delete(request, pk):
    product = get_object_or_404(
        Product, pk=pk, vendor=request.user.vendor, is_deleted=False
    )
    product.is_deleted = True  # soft delete (BR-13)
    product.save()
    messages.success(request, "Product removed.")
    return redirect("product_list")


# ---------- Locations (vendor) ----------

@vendor_only
def location_list(request):
    locations = Location.objects.filter(vendor=request.user.vendor)
    return render(request, "catalog/location_list.html", {"locations": locations})


@vendor_only
def location_create(request):
    vendor = request.user.vendor
    form = LocationForm(request.POST or None, vendor=vendor)
    if request.method == "POST":
        if form.is_valid():
            location = form.save(commit=False)
            location.vendor = vendor
            location.save()
            messages.success(request, "Location added.")
            return redirect("location_list")
        messages.error(request, "Please fix the errors below.")
    return render(
        request,
        "catalog/form_page.html",
        {"form": form, "title": "Add location", "cancel_name": "location_list"},
    )


@vendor_only
def location_edit(request, pk):
    vendor = request.user.vendor
    location = get_object_or_404(Location, pk=pk, vendor=vendor)
    form = LocationForm(request.POST or None, instance=location, vendor=vendor)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Location updated.")
            return redirect("location_list")
        messages.error(request, "Please fix the errors below.")
    return render(
        request,
        "catalog/form_page.html",
        {"form": form, "title": "Edit location", "cancel_name": "location_list"},
    )


@vendor_only
@require_POST
def location_toggle(request, pk):
    location = get_object_or_404(Location, pk=pk, vendor=request.user.vendor)
    location.is_active = not location.is_active
    location.save()
    state = "activated" if location.is_active else "deactivated"
    messages.success(request, f"Location {state}.")
    return redirect("location_list")


# ---------- Schedules (vendor) ----------

@vendor_only
def schedule_list(request):
    schedules = (
        Schedule.objects.filter(vendor=request.user.vendor)
        .select_related("location")
        .annotate(reservation_total=Count("reservations"))  # one query, no N+1
    )
    return render(request, "catalog/schedule_list.html", {"schedules": schedules})

@vendor_only
def schedule_create(request):
    vendor = request.user.vendor
    form = ScheduleForm(request.POST or None, vendor=vendor)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Schedule added.")
            return redirect("schedule_list")
        messages.error(request, "Please fix the errors below.")
    return render(
        request,
        "catalog/form_page.html",
        {"form": form, "title": "Add schedule", "cancel_name": "schedule_list"},
    )


@vendor_only
def schedule_edit(request, pk):
    vendor = request.user.vendor
    schedule = get_object_or_404(Schedule, pk=pk, vendor=vendor)
    if schedule.has_reservations:
        messages.error(request, "This schedule already has reservations and cannot be edited.")
        return redirect("schedule_list")
    form = ScheduleForm(request.POST or None, instance=schedule, vendor=vendor)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Schedule updated.")
            return redirect("schedule_list")
        messages.error(request, "Please fix the errors below.")
    return render(
        request,
        "catalog/form_page.html",
        {"form": form, "title": "Edit schedule", "cancel_name": "schedule_list"},
    )


@vendor_only
@require_POST
def schedule_delete(request, pk):
    schedule = get_object_or_404(Schedule, pk=pk, vendor=request.user.vendor)
    if schedule.has_reservations:
        messages.error(request, "This schedule has reservations and cannot be deleted.")
    else:
        schedule.delete()
        messages.success(request, "Schedule deleted.")
    return redirect("schedule_list")


# ---------- Browse vendors (customer) ----------

@customer_only
def vendor_list(request):
    q = request.GET.get("q", "").strip()
    vendors = Vendor.objects.filter(status=Vendor.Status.ACTIVE)  # BR-07
    if q:
        vendors = vendors.filter(
            Q(business_name__icontains=q)
            | Q(products__product_name__icontains=q, products__is_deleted=False)
        ).distinct()
    return render(request, "catalog/vendor_list.html", {"vendors": vendors, "q": q})


@customer_only
def vendor_detail(request, pk):
    vendor = get_object_or_404(Vendor, pk=pk, status=Vendor.Status.ACTIVE)
    products = vendor.products.filter(is_deleted=False)
    schedules = vendor.schedules.filter(
        selling_date__gte=timezone.localdate()
    ).select_related("location")
    return render(
        request,
        "catalog/vendor_detail.html",
        {"vendor": vendor, "products": products, "schedules": schedules},
    )