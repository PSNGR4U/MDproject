
from django.contrib import admin
from .models import Reservation


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "customer_name",
        "phone",
        "reservation_date",
        "reservation_time",
        "guests_count",
        "status",
        "user",
    )

    list_filter = ("status", "reservation_date")
    search_fields = ("customer_name", "phone", "user__username")
    ordering = ("reservation_date", "reservation_time")
