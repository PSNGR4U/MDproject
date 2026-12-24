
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
    path(
    "manager/schedule/",
    views.manager_schedule,
    name="manager_schedule"
    ),
    path(
    "manager/schedule/<int:pk>/edit/",
    views.manager_edit_schedule_exception,
    name="manager_edit_schedule_exception"
    ),
    path(
    "manager/schedule/<int:pk>/delete/",
    views.manager_delete_schedule_exception,
    name="manager_delete_schedule_exception"
    ),
    path(
    "manager/reservations/",
    views.manager_reservations,
    name="manager_reservations"
    ),
    path(
    "manager/reservations/<int:pk>/confirm/",
    views.manager_confirm_reservation,
    name="manager_confirm_reservation"
    ),
    path(
    "manager/reservations/<int:pk>/cancel/",
    views.manager_cancel_reservation,
    name="manager_cancel_reservation"
    ),
    path(
    "manager/reservations/<int:pk>/tables/",
    views.manager_assign_tables,
    name="manager_assign_tables"
    ),
    path("manager/tables/", views.manager_tables, name="manager_tables"),
    path("manager/tables/create/", views.manager_table_create, name="manager_table_create"),
    path("manager/tables/<int:pk>/edit/", views.manager_table_edit, name="manager_table_edit"),
    path("manager/tables/<int:pk>/toggle-status/", views.manager_table_toggle_status, name="manager_table_toggle_status"),
]
