from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from accounts.models import Vendor
from catalog.models import Product

from .models import Reservation, ReservationItem, ReservationStatusHistory

MAX_ACTIVE = 3  # BR-23


class ReservationError(Exception):
    """A business rule was broken. The message is safe to show to the user."""


def active_count(customer):
    return Reservation.objects.filter(
        customer=customer,
        status__in=[Reservation.Status.PENDING, Reservation.Status.CONFIRMED],
    ).count()


def _record(reservation, old_status, new_status, user):
    # BR-31: every status change is recorded.
    ReservationStatusHistory.objects.create(
        reservation=reservation,
        old_status=old_status,
        new_status=new_status,
        changed_by=user,
    )


def _check_rules(schedule, pickup_time, quantities):
    """Re-check the main rules inside the transaction (never trust the form alone)."""
    if schedule.selling_date < timezone.localdate():  # BR-21
        raise ReservationError("This schedule is in the past and can no longer be reserved.")
    if schedule.vendor.status != Vendor.Status.ACTIVE:  # BR-07
        raise ReservationError("This vendor is not active.")
    if not (schedule.start_time <= pickup_time <= schedule.end_time):  # BR-22
        raise ReservationError("Pickup time must be within the schedule hours.")
    if not quantities:  # BR-20
        raise ReservationError("A reservation needs at least one item.")


def _add_items(reservation, quantities, keep_prices=None):
    keep_prices = keep_prices or {}
    vendor_id = reservation.schedule.vendor_id
    for product, qty in quantities.items():
        fresh = Product.objects.select_for_update().get(pk=product.pk)
        if fresh.vendor_id != vendor_id:  # BR-19
            raise ReservationError("All items must be from the same vendor.")
        if qty < 1:  # BR-20
            raise ReservationError("Quantity must be at least 1.")
        if not fresh.can_reserve or qty > fresh.stock_quantity:
            raise ReservationError(f"Not enough stock for {fresh.product_name}.")
        ReservationItem.objects.create(
            reservation=reservation,
            product=fresh,
            quantity=qty,
            # BR-25: the price is saved at reservation time.
            unit_price=keep_prices.get(fresh.pk, fresh.price),
        )


@transaction.atomic
def create_reservation(customer, schedule, pickup_time, remarks, quantities):
    # Lock the customer row so two requests at once cannot both pass the limit.
    get_user_model().objects.select_for_update().get(pk=customer.pk)

    _check_rules(schedule, pickup_time, quantities)
    if active_count(customer) >= MAX_ACTIVE:  # BR-23
        raise ReservationError(
            f"You can only have {MAX_ACTIVE} active reservations at a time."
        )
    reservation = Reservation.objects.create(
        customer=customer,
        schedule=schedule,
        pickup_time=pickup_time,
        remarks=remarks,
    )
    _add_items(reservation, quantities)
    _record(reservation, "", Reservation.Status.PENDING, customer)
    return reservation


@transaction.atomic
def update_reservation(reservation, pickup_time, remarks, quantities):
    reservation = Reservation.objects.select_for_update().get(pk=reservation.pk)
    if reservation.status != Reservation.Status.PENDING:  # BR-28
        raise ReservationError("Only Pending reservations can be edited.")
    _check_rules(reservation.schedule, pickup_time, quantities)

    old_prices = {i.product_id: i.unit_price for i in reservation.items.all()}
    reservation.items.all().delete()
    reservation.pickup_time = pickup_time
    reservation.remarks = remarks
    reservation.save()
    _add_items(reservation, quantities, old_prices)
    return reservation


@transaction.atomic
def change_status(reservation, new_status, user):
    reservation = (
        Reservation.objects.select_for_update()
        .select_related("schedule__vendor")
        .get(pk=reservation.pk)
    )
    old_status = reservation.status

    if new_status not in Reservation.ALLOWED_TRANSITIONS.get(old_status, []):  # BR-27
        raise ReservationError(f"A {old_status} reservation cannot be changed to {new_status}.")

    is_vendor = reservation.schedule.vendor.user_id == user.id
    is_customer = reservation.customer_id == user.id
    if is_vendor:
        pass  # BR-29: the owning vendor can confirm, complete, or cancel.
    elif is_customer:
        if new_status != Reservation.Status.CANCELLED:  # BR-28
            raise ReservationError("Customers can only cancel a reservation.")
    else:
        raise ReservationError("You are not allowed to change this reservation.")

    # BR-30: stock moves when a reservation is confirmed or un-confirmed.
    items = list(reservation.items.all())
    if new_status == Reservation.Status.CONFIRMED:
        for item in items:
            product = Product.objects.select_for_update().get(pk=item.product_id)
            if product.stock_quantity < item.quantity:
                raise ReservationError(f"Not enough stock for {product.product_name}.")
            product.stock_quantity -= item.quantity
            product.save()  # Product.save() marks it Not Available at 0 stock
    elif (
        old_status == Reservation.Status.CONFIRMED
        and new_status == Reservation.Status.CANCELLED
    ):
        for item in items:
            product = Product.objects.select_for_update().get(pk=item.product_id)
            was_empty = product.stock_quantity == 0
            product.stock_quantity += item.quantity
            if was_empty and not product.is_deleted:
                product.is_available = True
            product.save()

    reservation.status = new_status
    reservation.save()
    _record(reservation, old_status, new_status, user)
    return reservation