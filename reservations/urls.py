from django.urls import path

from . import views

urlpatterns = [
    path("", views.my_reservations, name="my_reservations"),
    path("manage/", views.vendor_reservations, name="vendor_reservations"),
    path("new/<int:schedule_id>/", views.reservation_create, name="reservation_create"),
    path("<int:pk>/", views.reservation_detail, name="reservation_detail"),
    path("<int:pk>/edit/", views.reservation_edit, name="reservation_edit"),
    path("<int:pk>/status/", views.reservation_status, name="reservation_status"),
]