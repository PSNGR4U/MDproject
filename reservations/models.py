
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


    start_at = models.DateTimeField()
    end_at = models.DateTimeField()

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
            models.CheckConstraint(
                check=models.Q(end_at__gt=models.F("start_at")),
                name="reservation_end_after_start"
            ),
        ]
        ordering = ["start_at"]


class Table(models.Model):
    number = models.PositiveIntegerField(unique=True)
    capacity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.CheckConstraint(
                check=models.Q(number__gte=1),
                name="table_number_min_1"
            ),
            models.CheckConstraint(
                check=models.Q(capacity__gte=1),
                name="table_capacity_min_1"
            ),
        ]

    def __str__(self):
        return f"Table {self.number} ({self.capacity} seats)"


class ReservationTable(models.Model):
    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name="reservation_tables"
    )
    table = models.ForeignKey(
        Table,
        on_delete=models.PROTECT,
        related_name="table_reservations"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["reservation", "table"],
                name="unique_reservation_table"
            ),
        ]

    def __str__(self):
        return f"Reservation #{self.reservation_id} - Table {self.table.number}"


class RestaurantSchedule(models.Model):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    weekday = models.PositiveSmallIntegerField(
        choices=Weekday.choices,
        unique=True
    )
    opens_at = models.TimeField()
    closes_at = models.TimeField()
    is_closed = models.BooleanField(default=False)

    class Meta:
        ordering = ["weekday"]

    def __str__(self):
        return self.get_weekday_display()


class ScheduleException(models.Model):
    date = models.DateField(unique=True)

    is_closed = models.BooleanField(default=False)

    opens_at = models.TimeField(
        null=True,
        blank=True
    )

    closes_at = models.TimeField(
        null=True,
        blank=True
    )

    reason = models.CharField(
        max_length=200,
        blank=True
    )

    class Meta:
        ordering = ["date"]
        verbose_name = "Schedule exception"
        verbose_name_plural = "Schedule exceptions"

    def __str__(self):
        if self.is_closed:
            return f"{self.date} - Closed"

        return f"{self.date} - {self.opens_at} to {self.closes_at}"


class ReservationAllocationLock(models.Model):
    lock_version = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Reservation allocation lock"
        verbose_name_plural = "Reservation allocation locks"

class ReservationNotification(models.Model):
    class Event(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name="notifications"
    )

    event = models.CharField(
        max_length=20,
        choices=Event.choices
    )

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"{self.get_event_display()} notification "
            f"for Reservation #{self.reservation_id}"
        )