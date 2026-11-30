from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User, Vendor
from catalog.models import Schedule

from . import services
from .forms import ReservationForm
from .models import Reservation
from .services import ReservationError

customer_only = role_required(User.Role.CUSTOMER)
vendor_only = role_required(User.Role.VENDOR)


def _apply_status_filter(queryset, request):
    status = request.GET.get("status", "")
    if status in Reservation.Status.values:
        return queryset.filter(status=status), status
    return queryset, ""


def _involved_reservation(request, pk):
    """BR-33: only the customer or the owning vendor can open a reservation."""
    reservation = get_object_or_404(
        Reservation.objects.select_related(
            "customer", "schedule__vendor", "schedule__location"
        ),
        pk=pk,
    )
    is_customer = reservation.customer_id == request.user.id
    is_vendor = reservation.schedule.vendor.user_id == request.user.id
    if not (is_customer or is_vendor):
        raise Http404
    return reservation, is_customer, is_vendor


# ---------- Customer ----------

@customer_only
def my_reservations(request):
    qs = (
        Reservation.objects.filter(customer=request.user)
        .select_related("schedule__vendor", "schedule__location")
        .prefetch_related("items")
    )
    qs, status = _apply_status_filter(qs, request)
    return render(
        request,
        "reservations/my_reservations.html",
        {"reservations": qs, "status": status, "statuses": Reservation.Status.values},
    )


@customer_only
def reservation_create(request, schedule_id):
    schedule = get_object_or_404(
        Schedule.objects.select_related("vendor", "location"),
        pk=schedule_id,
        vendor__status=Vendor.Status.ACTIVE,
    )
    form = ReservationForm(
        request.POST or None,
        schedule=schedule,
        customer=request.user,
        initial={"pickup_time": schedule.start_time},
    )
    if request.method == "POST":
        if form.is_valid():
            try:
                reservation = services.create_reservation(
                    request.user,
                    schedule,
                    form.cleaned_data["pickup_time"],
                    form.cleaned_data["remarks"],
                    form.quantities,
                )
            except ReservationError as error:
                form.add_error(None, str(error))
            else:
                messages.success(
                    request, "Reservation created. The vendor will confirm it soon."
                )
                return redirect("reservation_detail", pk=reservation.pk)
        messages.error(request, "Please fix the errors below.")
    return render(
        request,
        "reservations/reservation_form.html",
        {"form": form, "schedule": schedule, "heading": "Reserve products"},
    )


@customer_only
def reservation_edit(request, pk):
    reservation = get_object_or_404(
        Reservation.objects.select_related("schedule__vendor", "schedule__location"),
        pk=pk,
        customer=request.user,
    )
    if reservation.status != Reservation.Status.PENDING:
        messages.error(request, "Only Pending reservations can be edited.")
        return redirect("reservation_detail", pk=pk)

    form = ReservationForm(
        request.POST or None,
        schedule=reservation.schedule,
        customer=request.user,
        reservation=reservation,
        initial={"pickup_time": reservation.pickup_time, "remarks": reservation.remarks},
    )
    if request.method == "POST":
        if form.is_valid():
            try:
                services.update_reservation(
                    reservation,
                    form.cleaned_data["pickup_time"],
                    form.cleaned_data["remarks"],
                    form.quantities,
                )
            except ReservationError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, "Reservation updated.")
                return redirect("reservation_detail", pk=pk)
        messages.error(request, "Please fix the errors below.")
    return render(
        request,
        "reservations/reservation_form.html",
        {
            "form": form,
            "schedule": reservation.schedule,
            "heading": f"Edit reservation #{reservation.pk}",
        },
    )


# ---------- Shared ----------

@login_required
def reservation_detail(request, pk):
    reservation, is_customer, is_vendor = _involved_reservation(request, pk)
    status = reservation.status
    context = {
        "reservation": reservation,
        "items": reservation.items.select_related("product"),
        "history": reservation.history.select_related("changed_by"),
        "is_customer": is_customer,
        "is_vendor": is_vendor,
        "can_edit": is_customer and status == Reservation.Status.PENDING,
        "can_cancel": is_customer
        and status in (Reservation.Status.PENDING, Reservation.Status.CONFIRMED),
        "vendor_actions": Reservation.ALLOWED_TRANSITIONS[status] if is_vendor else [],
    }
    return render(request, "reservations/reservation_detail.html", context)


@login_required
@require_POST
def reservation_status(request, pk):
    reservation, _, _ = _involved_reservation(request, pk)
    new_status = request.POST.get("status", "")
    try:
        services.change_status(reservation, new_status, request.user)
    except ReservationError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"Reservation is now {new_status}.")
    return redirect("reservation_detail", pk=pk)


# ---------- Vendor ----------

@vendor_only
def vendor_reservations(request):
    qs = (
        Reservation.objects.filter(schedule__vendor=request.user.vendor)
        .select_related("customer", "schedule__location")
        .prefetch_related("items")
    )
    qs, status = _apply_status_filter(qs, request)
    return render(
        request,
        "reservations/vendor_reservations.html",
        {"reservations": qs, "status": status, "statuses": Reservation.Status.values},
    )