
from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator


class Reservation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reservations"
    )

    customer_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)

    reservation_date = models.DateField()
    reservation_time = models.TimeField()

    guests_count = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Reservation #{self.id} - {self.customer_name}"

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=models.Q(guests_count__gte=1),
                name="reservation_guests_min_1"
            ),
        ]
        ordering = ["reservation_date", "reservation_time"]
