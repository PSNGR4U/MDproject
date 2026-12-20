
from datetime import datetime, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse

from .forms import ReservationForm
from .models import Reservation

class ReservationFormTests(TestCase):

    def get_valid_data(self):
        tomorrow = timezone.localdate() + timedelta(days=1)

        return {
            "customer_name": "John Smith",
            "phone": "+48123456789",
            "reservation_date": tomorrow.isoformat(),
            "reservation_time": "18:30",
            "guests_count": 2,
        }

    def test_valid_form(self):
        form = ReservationForm(data=self.get_valid_data())

        self.assertTrue(form.is_valid())

    def test_past_date_is_invalid(self):
        data = self.get_valid_data()
        data["reservation_date"] = (
            timezone.localdate() - timedelta(days=1)
        ).isoformat()

        form = ReservationForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn("reservation_date", form.errors)

    def test_empty_name_is_invalid(self):
        data = self.get_valid_data()
        data["customer_name"] = "   "

        form = ReservationForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn("customer_name", form.errors)

    def test_empty_phone_is_invalid(self):
        data = self.get_valid_data()
        data["phone"] = "   "

        form = ReservationForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn("phone", form.errors)

    def test_zero_guests_is_invalid(self):
        data = self.get_valid_data()
        data["guests_count"] = 0

        form = ReservationForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn("guests_count", form.errors)

    def test_last_available_time_on_weekday(self):
        fixed_now = timezone.make_aware(
            datetime(2026, 12, 20, 15, 0),
            timezone.get_current_timezone()
        )

        data = self.get_valid_data()
        data["reservation_date"] = "2026-12-21"
        data["reservation_time"] = "20:00"

        with patch("reservations.forms.timezone.now", return_value=fixed_now):
            form = ReservationForm(data=data)

            self.assertTrue(form.is_valid(), form.errors)

    def test_weekday_time_after_closing_is_invalid(self):
        fixed_now = timezone.make_aware(
            datetime(2026, 12, 20, 15, 0),
            timezone.get_current_timezone()
        )

        data = self.get_valid_data()
        data["reservation_date"] = "2026-12-21"
        data["reservation_time"] = "20:30"

        with patch("reservations.forms.timezone.now", return_value=fixed_now):
            form = ReservationForm(data=data)

            self.assertFalse(form.is_valid())
            self.assertIn("reservation_time", form.errors)

    def test_weekend_reservation_can_end_at_midnight(self):
        fixed_now = timezone.make_aware(
            datetime(2026, 12, 24, 15, 0),
            timezone.get_current_timezone()
        )

        data = self.get_valid_data()
        data["reservation_date"] = "2026-12-25"
        data["reservation_time"] = "22:00"

        with patch("reservations.forms.timezone.now", return_value=fixed_now):
            form = ReservationForm(data=data)

            self.assertTrue(form.is_valid(), form.errors)

            reservation = form.save(commit=False)

            self.assertEqual(
                timezone.localtime(reservation.end_at).date().isoformat(),
                "2026-12-26"
            )
            self.assertEqual(
                timezone.localtime(reservation.end_at).time().isoformat(),
                "00:00:00"
            )

    def test_weekend_reservation_after_last_start_is_invalid(self):
        fixed_now = timezone.make_aware(
            datetime(2026, 12, 24, 15, 0),
            timezone.get_current_timezone()
        )

        data = self.get_valid_data()
        data["reservation_date"] = "2026-12-25"
        data["reservation_time"] = "22:30"

        with patch("reservations.forms.timezone.now", return_value=fixed_now):
            form = ReservationForm(data=data)

            self.assertFalse(form.is_valid())
            self.assertIn("reservation_time", form.errors)

    def test_reservation_must_start_on_half_hour_boundary(self):
        fixed_now = timezone.make_aware(
            datetime(2026, 12, 20, 13, 0),
            timezone.get_current_timezone()
        )

        data = self.get_valid_data()
        data["reservation_date"] = "2026-12-20"
        data["reservation_time"] = "14:15"

        with patch("reservations.forms.timezone.now", return_value=fixed_now):
            form = ReservationForm(data=data)

            self.assertFalse(form.is_valid())
            self.assertIn("reservation_time", form.errors)

    def test_reservation_exactly_one_hour_ahead_is_valid(self):
        fixed_now = timezone.make_aware(
            datetime(2026, 12, 20, 13, 0),
            timezone.get_current_timezone()
        )

        data = self.get_valid_data()
        data["reservation_date"] = "2026-12-20"
        data["reservation_time"] = "14:00"

        with patch("reservations.forms.timezone.now", return_value=fixed_now):
            form = ReservationForm(data=data)

            self.assertTrue(form.is_valid(), form.errors)

    def test_reservation_less_than_one_hour_ahead_is_invalid(self):
        fixed_now = timezone.make_aware(
            datetime(2026, 12, 20, 13, 1),
            timezone.get_current_timezone()
        )

        data = self.get_valid_data()
        data["reservation_date"] = "2026-12-20"
        data["reservation_time"] = "14:00"

        with patch("reservations.forms.timezone.now", return_value=fixed_now):
            form = ReservationForm(data=data)

            self.assertFalse(form.is_valid())
            self.assertIn("reservation_time", form.errors)

    def test_reservation_exactly_30_days_ahead_is_valid(self):
        fixed_now = timezone.make_aware(
            datetime(2026, 12, 20, 15, 0),
            timezone.get_current_timezone()
        )

        data = self.get_valid_data()
        data["reservation_date"] = "2027-01-19"
        data["reservation_time"] = "15:00"

        with patch("reservations.forms.timezone.now", return_value=fixed_now):
            form = ReservationForm(data=data)

            self.assertTrue(form.is_valid(), form.errors)

    def test_reservation_more_than_30_days_ahead_is_invalid(self):
        fixed_now = timezone.make_aware(
            datetime(2026, 12, 20, 15, 0),
            timezone.get_current_timezone()
        )

        data = self.get_valid_data()
        data["reservation_date"] = "2027-01-20"
        data["reservation_time"] = "15:00"

        with patch("reservations.forms.timezone.now", return_value=fixed_now):
            form = ReservationForm(data=data)

            self.assertFalse(form.is_valid())
            self.assertIn("reservation_date", form.errors)



class ReservationViewTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="customer1",
            password="testpassword123"
        )

        self.client.force_login(self.user)

    def get_valid_data(self):
        tomorrow = timezone.localdate() + timedelta(days=1)

        return {
            "customer_name": "John Smith",
            "phone": "+48123456789",
            "reservation_date": tomorrow.isoformat(),
            "reservation_time": "18:30",
            "guests_count": 2,
        }

    def test_anonymous_user_cannot_open_reservation_form(self):
        self.client.logout()

        response = self.client.get(
            reverse("create_reservation")
        )

        self.assertEqual(response.status_code, 302)

    def test_anonymous_user_cannot_open_my_reservations(self):
        self.client.logout()

        response = self.client.get(
            reverse("my_reservations")
        )

        self.assertEqual(response.status_code, 302)

    def test_authenticated_user_can_create_reservation(self):
        response = self.client.post(
            reverse("create_reservation"),
            self.get_valid_data()
        )

        self.assertEqual(response.status_code, 302)
        self.assertRedirects(
            response,
            reverse("my_reservations")
        )

        reservation = Reservation.objects.get()

        self.assertEqual(reservation.user, self.user)
        self.assertEqual(reservation.customer_name, "John Smith")

        local_start = timezone.localtime(reservation.start_at)

        self.assertEqual(local_start.hour, 18)
        self.assertEqual(local_start.minute, 30)

        self.assertEqual(
            reservation.end_at - reservation.start_at,
            timedelta(hours=2)
        )

    def test_user_sees_only_own_reservations(self):
        other_user = get_user_model().objects.create_user(
            username="customer2",
            password="testpassword123"
        )

        tomorrow = timezone.localdate() + timedelta(days=1)
        day_after = timezone.localdate() + timedelta(days=2)

        own_start = timezone.make_aware(
            timezone.datetime.combine(
                tomorrow,
                timezone.datetime.strptime("18:30", "%H:%M").time()
            )
        )

        Reservation.objects.create(
            user=self.user,
            customer_name="John Smith",
            phone="+48123456789",
            start_at=own_start,
            end_at=own_start + timedelta(hours=2),
            guests_count=2,
        )

        other_start = timezone.make_aware(
            timezone.datetime.combine(
                day_after,
                timezone.datetime.strptime("19:00", "%H:%M").time()
            )
        )

        Reservation.objects.create(
            user=other_user,
            customer_name="Peter Smith",
            phone="+48111111111",
            start_at=other_start,
            end_at=other_start + timedelta(hours=2),
            guests_count=3,
        )

        response = self.client.get(
            reverse("my_reservations")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["reservations"]),
            list(Reservation.objects.filter(user=self.user))
        )
