
from django.contrib import admin

from .models import (
    Reservation,
    ReservationTable,
    RestaurantSchedule,
    Table,
    ScheduleException,
)


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "customer_name",
        "phone",
        "start_at",
        "end_at",
        "guests_count",
        "status",
        "user",
    )
    list_filter = ("status", "start_at")
    search_fields = ("customer_name", "phone", "user__username")
    ordering = ("start_at",)

@admin.register(Table)
class TableAdmin(admin.ModelAdmin):
    list_display = (
        "number",
        "capacity",
        "is_active",
    )
    list_filter = ("is_active",)
    search_fields = ("number",)
    ordering = ("number",)


@admin.register(ReservationTable)
class ReservationTableAdmin(admin.ModelAdmin):
    list_display = (
        "reservation",
        "table",
    )
    list_filter = ("table",)


@admin.register(RestaurantSchedule)
class RestaurantScheduleAdmin(admin.ModelAdmin):
    list_display = (
        "weekday",
        "opens_at",
        "closes_at",
        "is_closed",
    )
    list_filter = ("is_closed",)
    ordering = ("weekday",)


@admin.register(ScheduleException)
class ScheduleExceptionAdmin(admin.ModelAdmin):
    list_display = (
        "date",
        "is_closed",
        "opens_at",
        "closes_at",
        "reason",
    )

    list_filter = ("is_closed",)
    search_fields = ("reason",)
    ordering = ("date",)
    date_hierarchy = "date"
