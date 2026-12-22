
from datetime import datetime, timedelta

from django import forms
from django.utils import timezone

from .models import Reservation, RestaurantSchedule, Table, ReservationTable


class ReservationForm(forms.ModelForm):
    reservation_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"})
    )

    reservation_time = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time"})
    )

    class Meta:
        model = Reservation
        fields = [
            "customer_name",
            "phone",
            "reservation_date",
            "reservation_time",
            "guests_count",
        ]

    def clean_customer_name(self):
        name = self.cleaned_data["customer_name"].strip()

        if not name:
            raise forms.ValidationError("Name cannot be empty.")

        return name

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()

        if not phone:
            raise forms.ValidationError("Phone cannot be empty.")

        return phone

    def clean_reservation_date(self):
        reservation_date = self.cleaned_data["reservation_date"]

        if reservation_date < timezone.localdate():
            raise forms.ValidationError(
                "Reservation date cannot be in the past."
            )

        return reservation_date

    def clean_guests_count(self):
        guests_count = self.cleaned_data["guests_count"]

        if guests_count < 1:
            raise forms.ValidationError(
                "At least one guest is required."
            )

        return guests_count

    def clean(self):
        cleaned_data = super().clean()

        reservation_date = cleaned_data.get("reservation_date")
        reservation_time = cleaned_data.get("reservation_time")

        if not reservation_date or not reservation_time:
            return cleaned_data

        # Reservation start and end
        start = datetime.combine(
            reservation_date,
            reservation_time
        )

        start_at = timezone.make_aware(
            start,
            timezone.get_current_timezone()
        )

        end_at = start_at + timedelta(hours=2)

        # Minimum notice: 1 hour
        now = timezone.now()

        if start_at < now + timedelta(hours=1):
            self.add_error(
                "reservation_time",
                "Reservations must be made at least 1 hour in advance."
            )

        # Maximum booking horizon: 30 days
        if start_at > now + timedelta(days=30):
            self.add_error(
                "reservation_date",
                "Reservations can only be made up to 30 days in advance."
            )

        # Start times must be on the hour or half-hour
        if reservation_time.minute not in (0, 30):
            self.add_error(
                "reservation_time",
                "Reservations must start at :00 or :30."
            )

        # Get restaurant schedule for the selected weekday
        schedule = RestaurantSchedule.objects.filter(
            weekday=reservation_date.weekday()
        ).first()

        if not schedule:
            self.add_error(
                "reservation_date",
                "Restaurant schedule is not available."
            )
            return cleaned_data

        if schedule.is_closed:
            self.add_error(
                "reservation_date",
                "The restaurant is closed on this day."
            )
            return cleaned_data

        # Build opening and closing datetimes
        opening_at = timezone.make_aware(
            datetime.combine(
                reservation_date,
                schedule.opens_at
            ),
            timezone.get_current_timezone()
        )

        closing_date = reservation_date

        # Closing time at or before opening means midnight next day
        if schedule.closes_at <= schedule.opens_at:
            closing_date += timedelta(days=1)

        closing_at = timezone.make_aware(
            datetime.combine(
                closing_date,
                schedule.closes_at
            ),
            timezone.get_current_timezone()
        )

        # Reservation must fit completely within opening hours
        if start_at < opening_at or end_at > closing_at:
            self.add_error(
                "reservation_time",
                "The reservation must fit within the restaurant's opening hours."
            )

        self._reservation_start = start_at
        self._reservation_end = end_at

        return cleaned_data

    def save(self, commit=True):
        reservation = super().save(commit=False)

        reservation.start_at = self._reservation_start
        reservation.end_at = self._reservation_end

        if commit:
            reservation.save()
            self.save_m2m()

        return reservation

class ManagerTableAssignmentForm(forms.Form):
    tables = forms.ModelMultipleChoiceField(
        queryset=Table.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        label="Select tables",
        required=True,
    )

    def __init__(self, *args, reservation=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.reservation = reservation

        self.fields["tables"].queryset = (
            Table.objects
            .filter(is_active=True)
            .order_by("number")
        )

        if reservation:
            self.fields["tables"].initial = (
                ReservationTable.objects
                .filter(reservation=reservation)
                .values_list("table_id", flat=True)
            )

    def clean_tables(self):
        selected_tables = self.cleaned_data["tables"]

        total_capacity = sum(
            table.capacity for table in selected_tables
        )

        if self.reservation and total_capacity < self.reservation.guests_count:
            raise forms.ValidationError(
                "Selected tables do not have enough seats "
                "for all guests."
            )

        return selected_tables