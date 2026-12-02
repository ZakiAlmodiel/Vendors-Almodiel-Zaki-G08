from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from .models import User, Vendor


def role_required(role):
    """Logged-in users only, and only if their role matches.

    A Vendor account without a vendor profile gets a 403 page
    instead of crashing the view.
    """
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if request.user.role != role:
                messages.error(request, "You do not have access to that page.")
                return redirect("dashboard")
            if (
                role == User.Role.VENDOR
                and not Vendor.objects.filter(user=request.user).exists()
            ):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator