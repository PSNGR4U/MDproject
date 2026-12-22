
from django.urls import path
from . import views

urlpatterns = [
    path("", views.create_reservation, name="create_reservation"),
    path("my/", views.my_reservations, name="my_reservations"),
    path(
        "my/<int:pk>/",
        views.reservation_detail,
        name="reservation_detail"
    ),
    path(
        "my/<int:pk>/cancel/",
        views.cancel_reservation,
        name="cancel_reservation"
    ),
    path(
        "manager/",
        views.manager_dashboard,
        name="manager_dashboard"
    ),
    path("manager/timeline/", views.manager_timeline, name="manager_timeline"),
]
