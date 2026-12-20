
from datetime import datetime, timedelta

from django import forms
from django.utils import timezone

from .models import Reservation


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

    def save(self, commit=True):
        reservation = super().save(commit=False)

        reservation_date = self.cleaned_data["reservation_date"]
        reservation_time = self.cleaned_data["reservation_time"]

        start = datetime.combine(
            reservation_date,
            reservation_time
        )

        reservation.start_at = timezone.make_aware(
            start,
            timezone.get_current_timezone()
        )

        reservation.end_at = (
            reservation.start_at + timedelta(hours=2)
        )

        if commit:
            reservation.save()
            self.save_m2m()

        return reservation