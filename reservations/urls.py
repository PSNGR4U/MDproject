
from django.urls import path
from . import views

urlpatterns = [
    path("", views.create_reservation, name="create_reservation"),
    path("my/", views.my_reservations, name="my_reservations"),
]
