from django.contrib.auth import get_user_model

from .models import Vendor

User = get_user_model()
PASSWORD = "Test@12345"


def make_customer(email="customer@test.com"):
    return User.objects.create_user(
        email=email, password=PASSWORD,
        first_name="Cus", last_name="Tomer", role=User.Role.CUSTOMER,
    )


def make_vendor(email="vendor@test.com", business="Test Vendor"):
    user = User.objects.create_user(
        email=email, password=PASSWORD,
        first_name="Ven", last_name="Dor", role=User.Role.VENDOR,
    )
    vendor = Vendor.objects.create(user=user, business_name=business)
    return user, vendor