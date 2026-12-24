
from datetime import datetime, timedelta, time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse

from .forms import ReservationForm
from .models import (
    Reservation,
    ReservationTable,
    Table,
    RestaurantSchedule,
    ScheduleException,
    ReservationNotification,
)
from reservations.services import (
    NoAvailableTablesError,
    find_available_tables,
    assign_tables_to_reservation,
)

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

    def test_closed_exception_rejects_reservation(self):
        data = self.get_valid_data()

        reservation_date = timezone.localdate() + timedelta(days=1)
        data["reservation_date"] = reservation_date.isoformat()

        ScheduleException.objects.create(
            date=reservation_date,
            is_closed=True,
            reason="Private event",
        )

        form = ReservationForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn("reservation_date", form.errors)

    def test_exception_hours_override_weekly_schedule(self):
        data = self.get_valid_data()

        reservation_date = timezone.localdate() + timedelta(days=1)

        data["reservation_date"] = reservation_date.isoformat()
        data["reservation_time"] = "15:00"

        ScheduleException.objects.create(
            date=reservation_date,
            is_closed=False,
            opens_at=time(15, 0),
            closes_at=time(18, 0),
        )

        form = ReservationForm(data=data)

        self.assertTrue(form.is_valid(), form.errors)

        data["reservation_time"] = "16:30"

        form = ReservationForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn("reservation_time", form.errors)

    def test_exception_can_open_normally_closed_weekday(self):
        data = self.get_valid_data()

        reservation_date = timezone.localdate() + timedelta(days=1)

        data["reservation_date"] = reservation_date.isoformat()
        data["reservation_time"] = "12:00"

        RestaurantSchedule.objects.update_or_create(
            weekday=reservation_date.weekday(),
            defaults={
                "is_closed": True,
                "opens_at": time(0, 0),
                "closes_at": time(0, 0),
            },
        )

        ScheduleException.objects.create(
            date=reservation_date,
            is_closed=False,
            opens_at=time(12, 0),
            closes_at=time(18, 0),
        )

        form = ReservationForm(data=data)

        self.assertTrue(form.is_valid(), form.errors)

    def test_weekly_schedule_is_used_without_exception(self):
        data = self.get_valid_data()

        reservation_date = timezone.localdate() + timedelta(days=1)

        data["reservation_date"] = reservation_date.isoformat()
        data["reservation_time"] = "18:30"

        RestaurantSchedule.objects.update_or_create(
            weekday=reservation_date.weekday(),
            defaults={
                "is_closed": False,
                "opens_at": time(15, 0),
                "closes_at": time(22, 0),
            },
        )

        form = ReservationForm(data=data)

        self.assertTrue(form.is_valid(), form.errors)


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

        self.assertGreater(
            reservation.reservation_tables.count(),
            0
        )

    def test_reservation_is_not_created_when_no_tables_are_available(self):
        tomorrow = timezone.localdate() + timedelta(days=1)

        start_at = timezone.make_aware(
            datetime.combine(
                tomorrow,
                datetime.strptime("18:30", "%H:%M").time()
            )
        )

        end_at = start_at + timedelta(hours=2)

        existing_reservation = Reservation.objects.create(
            user=self.user,
            customer_name="Existing Customer",
            phone="+48123456789",
            start_at=start_at,
            end_at=end_at,
            guests_count=2,
            status=Reservation.Status.CONFIRMED
        )
        active_tables = Table.objects.filter(is_active=True)

        ReservationTable.objects.bulk_create([
            ReservationTable(
                reservation=existing_reservation,
                table=table
            )
            for table in active_tables
        ])

        response = self.client.post(
            reverse("create_reservation"),
            self.get_valid_data()
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(Reservation.objects.count(), 1)

        self.assertTrue(
            response.context["form"].non_field_errors())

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

class CustomerReservationManagementTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="reservation_customer",
            password="testpassword123"
        )

        self.other_user = User.objects.create_user(
            username="other_customer",
            password="testpassword123"
        )

        Table.objects.update(is_active=False)

        self.table = Table.objects.create(
            number=101,
            capacity=4,
            is_active=True
        )

        self.start_at = timezone.now() + timedelta(days=2)
        self.end_at = self.start_at + timedelta(hours=2)

        self.reservation = Reservation.objects.create(
            user=self.user,
            customer_name="John Smith",
            phone="+48123456789",
            start_at=self.start_at,
            end_at=self.end_at,
            guests_count=4,
            status=Reservation.Status.PENDING
        )

        ReservationTable.objects.create(
            reservation=self.reservation,
            table=self.table
        )

        self.client.force_login(self.user)

    def test_user_can_view_own_reservation_details(self):
        response = self.client.get(
            reverse(
                "reservation_detail",
                kwargs={"pk": self.reservation.pk}
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["reservation"],
            self.reservation
        )
        self.assertTrue(response.context["can_cancel"])

    def test_user_cannot_view_another_users_reservation(self):
        self.reservation.user = self.other_user
        self.reservation.save(update_fields=["user"])

        response = self.client.get(
            reverse(
                "reservation_detail",
                kwargs={"pk": self.reservation.pk}
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_user_can_cancel_own_future_reservation(self):
        response = self.client.post(
            reverse(
                "cancel_reservation",
                kwargs={"pk": self.reservation.pk}
            )
        )

        self.assertRedirects(
            response,
            reverse("my_reservations")
        )

        self.reservation.refresh_from_db()

        self.assertEqual(
            self.reservation.status,
            Reservation.Status.CANCELLED
        )

    def test_cancelled_reservation_releases_its_table(self):
        self.client.post(
            reverse(
                "cancel_reservation",
                kwargs={"pk": self.reservation.pk}
            )
        )

        available_tables = find_available_tables(
            self.start_at,
            self.end_at,
            4
        )

        self.assertEqual(available_tables, [self.table])

    def test_user_cannot_cancel_reservation_that_has_started(self):
        self.reservation.start_at = timezone.now() - timedelta(minutes=30)
        self.reservation.end_at = self.reservation.start_at + timedelta(hours=2)
        self.reservation.save(update_fields=["start_at", "end_at"])

        response = self.client.post(
            reverse(
                "cancel_reservation",
                kwargs={"pk": self.reservation.pk}
            )
        )

        self.reservation.refresh_from_db()

        self.assertRedirects(
            response,
            reverse(
                "reservation_detail",
                kwargs={"pk": self.reservation.pk}
            )
        )

        self.assertEqual(
            self.reservation.status,
            Reservation.Status.PENDING
        )

    def test_user_cannot_cancel_already_cancelled_reservation(self):
        self.reservation.status = Reservation.Status.CANCELLED
        self.reservation.save(update_fields=["status"])

        response = self.client.post(
            reverse(
                "cancel_reservation",
                kwargs={"pk": self.reservation.pk}
            )
        )

        self.reservation.refresh_from_db()

        self.assertEqual(
            self.reservation.status,
            Reservation.Status.CANCELLED
        )

        self.assertRedirects(
            response,
            reverse(
                "reservation_detail",
                kwargs={"pk": self.reservation.pk}
            )
        )

    def test_cancellation_requires_post_request(self):
        response = self.client.get(
            reverse(
                "cancel_reservation",
                kwargs={"pk": self.reservation.pk}
            )
        )

        self.assertEqual(response.status_code, 405)


class TableAssignmentTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="table_test_user",
            password="testpassword123"
        )

        # Disable initial tables so they do not affect these tests.
        Table.objects.update(is_active=False)

        self.start_at = timezone.now() + timedelta(days=2)
        self.end_at = self.start_at + timedelta(hours=2)

    def create_table(self, number, capacity, is_active=True):
        return Table.objects.create(
            number=number,
            capacity=capacity,
            is_active=is_active
        )

    def create_reservation(self, guests_count, status):
        return Reservation.objects.create(
            user=self.user,
            customer_name="Test Customer",
            phone="123456789",
            start_at=self.start_at,
            end_at=self.end_at,
            guests_count=guests_count,
            status=status
        )

    def test_selects_single_table_with_exact_capacity(self):
        table = self.create_table(101, 4)

        selected = find_available_tables(
            self.start_at,
            self.end_at,
            4
        )

        self.assertEqual(selected, [table])

    def test_prefers_one_table_over_multiple_tables(self):
        single_table = self.create_table(101, 8)
        self.create_table(102, 4)
        self.create_table(103, 4)

        selected = find_available_tables(
            self.start_at,
            self.end_at,
            7
        )

        self.assertEqual(selected, [single_table])

    def test_prefers_fewer_unused_seats(self):
        self.create_table(101, 8)
        better_table = self.create_table(102, 6)
        self.create_table(103, 4)

        selected = find_available_tables(
            self.start_at,
            self.end_at,
            6
        )

        self.assertEqual(selected, [better_table])

    def test_ignores_inactive_tables(self):
        self.create_table(101, 8, is_active=False)

        with self.assertRaises(NoAvailableTablesError):
            find_available_tables(
                self.start_at,
                self.end_at,
                2
            )

    def test_cancelled_reservation_does_not_occupy_table(self):
        table = self.create_table(101, 4)
        reservation = self.create_reservation(
            4,
            Reservation.Status.CANCELLED
        )

        ReservationTable.objects.create(
            reservation=reservation,
            table=table
        )

        selected = find_available_tables(
            self.start_at,
            self.end_at,
            4
        )

        self.assertEqual(selected, [table])

    def test_pending_reservation_occupies_table(self):
        table = self.create_table(101, 4)
        reservation = self.create_reservation(
            4,
            Reservation.Status.PENDING
        )

        ReservationTable.objects.create(
            reservation=reservation,
            table=table
        )

        with self.assertRaises(NoAvailableTablesError):
            find_available_tables(
                self.start_at,
                self.end_at,
                4
            )

    def test_confirmed_reservation_occupies_table(self):
        table = self.create_table(101, 4)
        reservation = self.create_reservation(
            4,
            Reservation.Status.CONFIRMED
        )

        ReservationTable.objects.create(
            reservation=reservation,
            table=table
        )

        with self.assertRaises(NoAvailableTablesError):
            find_available_tables(
                self.start_at,
                self.end_at,
                4
            )

    def test_adjacent_reservations_do_not_overlap(self):
        table = self.create_table(101, 4)
        reservation = self.create_reservation(
            4,
            Reservation.Status.CONFIRMED
        )

        reservation.start_at = self.start_at - timedelta(hours=2)
        reservation.end_at = self.start_at
        reservation.save()

        ReservationTable.objects.create(
            reservation=reservation,
            table=table
        )

        selected = find_available_tables(
            self.start_at,
            self.end_at,
            4
        )

        self.assertEqual(selected, [table])

    def test_assign_tables_saves_reservation_table_links(self):
        table = self.create_table(101, 4)
        reservation = self.create_reservation(
            4,
            Reservation.Status.PENDING
        )

        selected = assign_tables_to_reservation(reservation)

        self.assertEqual(selected, [table])
        self.assertEqual(
            reservation.reservation_tables.count(),
            1
        )


class ManagerTimelineTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.manager = User.objects.create_user(
            username="timeline_manager",
            password="testpassword123",
            role="manager",
        )

        self.customer = User.objects.create_user(
            username="timeline_customer",
            password="testpassword123",
        )

        self.selected_date = timezone.localdate() + timedelta(days=1)

        self.schedule, created = RestaurantSchedule.objects.update_or_create(
            weekday=self.selected_date.weekday(),
            defaults={
                "opens_at": time(15, 0),
                "closes_at": time(22, 0),
                "is_closed": False,
            },
        )

        self.table1 = Table.objects.create(
            number=101,
            capacity=4,
            is_active=True,
        )

        self.table2 = Table.objects.create(
            number=110,
            capacity=8,
            is_active=True,
        )

        self.start_at = timezone.make_aware(
            datetime.combine(self.selected_date, time(18, 0))
        )

        self.end_at = self.start_at + timedelta(hours=2)

    def create_reservation(self, status, guests_count=2):
        reservation = Reservation.objects.create(
            user=self.customer,
            customer_name="Test Customer",
            phone="+48123456789",
            start_at=self.start_at,
            end_at=self.end_at,
            guests_count=guests_count,
            status=status,
        )

        return reservation

    def test_manager_can_open_timeline(self):
        self.client.force_login(self.manager)

        response = self.client.get(
            reverse("manager_timeline"),
            {"date": self.selected_date.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["selected_date"],
            self.selected_date,
        )

    def test_customer_cannot_open_timeline(self):
        self.client.force_login(self.customer)

        response = self.client.get(
            reverse("manager_timeline"),
            {"date": self.selected_date.isoformat()},
        )

        self.assertNotEqual(response.status_code, 200)

    def test_pending_reservation_appears_on_assigned_table(self):
        reservation = self.create_reservation(
            Reservation.Status.PENDING
        )

        ReservationTable.objects.create(
            reservation=reservation,
            table=self.table1,
        )

        self.client.force_login(self.manager)

        response = self.client.get(
            reverse("manager_timeline"),
            {"date": self.selected_date.isoformat()},
        )

        self.assertEqual(response.status_code, 200)

        table_row = next(
            row for row in response.context["table_rows"]
            if row["table"].id == self.table1.id
        )

        self.assertEqual(len(table_row["blocks"]), 1)
        self.assertEqual(
            table_row["blocks"][0]["reservation"],
            reservation,
        )

    def test_multi_table_reservation_appears_on_both_tables(self):
        reservation = self.create_reservation(
            Reservation.Status.PENDING,
            guests_count=11,
        )

        ReservationTable.objects.create(
            reservation=reservation,
            table=self.table1,
        )

        ReservationTable.objects.create(
            reservation=reservation,
            table=self.table2,
        )

        self.client.force_login(self.manager)

        response = self.client.get(
            reverse("manager_timeline"),
            {"date": self.selected_date.isoformat()},
        )

        self.assertEqual(response.status_code, 200)

        for table in [self.table1, self.table2]:
            table_row = next(
                row for row in response.context["table_rows"]
                if row["table"].id == table.id
            )

            self.assertEqual(len(table_row["blocks"]), 1)
            self.assertEqual(
                table_row["blocks"][0]["reservation"],
                reservation,
            )

    def test_cancelled_reservation_is_displayed_separately(self):
        reservation = self.create_reservation(
            Reservation.Status.CANCELLED
        )

        ReservationTable.objects.create(
            reservation=reservation,
            table=self.table1,
        )

        self.client.force_login(self.manager)

        response = self.client.get(
            reverse("manager_timeline"),
            {"date": self.selected_date.isoformat()},
        )

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            reservation,
            response.context["cancelled_reservations"],
        )

        table_row = next(
            row for row in response.context["table_rows"]
            if row["table"].id == self.table1.id
        )

        self.assertEqual(table_row["blocks"], [])

    def test_closed_day_displays_closed_message(self):
        self.schedule.is_closed = True
        self.schedule.save()

        self.client.force_login(self.manager)

        response = self.client.get(
            reverse("manager_timeline"),
            {"date": self.selected_date.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["is_closed"])

    def test_timeline_uses_exception_hours(self):
        ScheduleException.objects.create(
            date=self.selected_date,
            is_closed=False,
            opens_at=time(16, 0),
            closes_at=time(20, 0),
        )

        self.client.force_login(self.manager)

        response = self.client.get(
            reverse("manager_timeline"),
            {"date": self.selected_date.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["is_closed"])

        self.assertEqual(
            timezone.localtime(
                response.context["timeline_start"]
            ).time(),
            time(16, 0),
        )

        self.assertEqual(
            timezone.localtime(
                response.context["timeline_end"]
            ).time(),
            time(20, 0),
        )

    def test_closed_exception_closes_timeline(self):
        ScheduleException.objects.create(
            date=self.selected_date,
            is_closed=True,
            reason="Private event",
        )

        self.client.force_login(self.manager)

        response = self.client.get(
            reverse("manager_timeline"),
            {"date": self.selected_date.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["is_closed"])
        self.assertEqual(response.context["time_ticks"], [])

class ManagerPastReservationProtectionTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.manager = User.objects.create_user(
            username="past_reservation_manager",
            password="testpassword123",
            role="manager",
        )

        self.customer = User.objects.create_user(
            username="past_reservation_customer",
            password="testpassword123",
        )

        Table.objects.update(is_active=False)

        self.table1 = Table.objects.create(
            number=101,
            capacity=4,
            is_active=True,
        )

        self.table2 = Table.objects.create(
            number=102,
            capacity=4,
            is_active=True,
        )

        self.start_at = timezone.now() - timedelta(hours=3)
        self.end_at = timezone.now() - timedelta(hours=1)

        self.reservation = Reservation.objects.create(
            user=self.customer,
            customer_name="Past Customer",
            phone="+48123456789",
            start_at=self.start_at,
            end_at=self.end_at,
            guests_count=2,
            status=Reservation.Status.PENDING,
        )

        ReservationTable.objects.create(
            reservation=self.reservation,
            table=self.table1,
        )

        self.client.force_login(self.manager)

    def test_manager_cannot_confirm_past_reservation(self):
        response = self.client.post(
            reverse(
                "manager_confirm_reservation",
                kwargs={"pk": self.reservation.pk},
            )
        )

        self.assertRedirects(
            response,
            reverse("manager_reservations"),
        )

        self.reservation.refresh_from_db()

        self.assertEqual(
            self.reservation.status,
            Reservation.Status.PENDING,
        )

    def test_manager_cannot_cancel_past_reservation(self):
        response = self.client.post(
            reverse(
                "manager_cancel_reservation",
                kwargs={"pk": self.reservation.pk},
            )
        )

        self.assertRedirects(
            response,
            reverse("manager_reservations"),
        )

        self.reservation.refresh_from_db()

        self.assertEqual(
            self.reservation.status,
            Reservation.Status.PENDING,
        )

    def test_manager_cannot_change_tables_for_past_reservation(self):
        response = self.client.post(
            reverse(
                "manager_assign_tables",
                kwargs={"pk": self.reservation.pk},
            ),
            {
                "tables": [self.table2.pk],
            },
        )

        self.assertRedirects(
            response,
            reverse("manager_reservations"),
        )

        assigned_tables = list(
            self.reservation.reservation_tables.values_list(
                "table_id",
                flat=True,
            )
        )

        self.assertEqual(
            assigned_tables,
            [self.table1.pk],
        )

class ManagerScheduleExceptionConflictTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.manager = User.objects.create_user(
            username="schedule_conflict_manager",
            password="testpassword123",
            role="manager",
        )

        self.customer = User.objects.create_user(
            username="schedule_conflict_customer",
            password="testpassword123",
        )

        self.selected_date = timezone.localdate() + timedelta(days=5)

        self.start_at = timezone.make_aware(
            datetime.combine(
                self.selected_date,
                time(18, 0),
            )
        )

        self.end_at = self.start_at + timedelta(hours=2)

        self.client.force_login(self.manager)

    def create_reservation(
        self,
        status=Reservation.Status.PENDING,
        start_at=None,
        end_at=None,
    ):
        return Reservation.objects.create(
            user=self.customer,
            customer_name="Test Customer",
            phone="+48123456789",
            start_at=start_at or self.start_at,
            end_at=end_at or self.end_at,
            guests_count=3,
            status=status,
        )

    def post_new_exception(
        self,
        is_closed=False,
        opens_at="15:00",
        closes_at="22:00",
    ):
        data = {
            "action": "add_exception",
            "exception-date": self.selected_date.isoformat(),
            "exception-reason": "Test exception",
        }

        if is_closed:
            data["exception-is_closed"] = "on"
        else:
            data["exception-opens_at"] = opens_at
            data["exception-closes_at"] = closes_at

        return self.client.post(
            reverse("manager_schedule"),
            data,
        )

    def test_closed_day_is_blocked_by_active_reservation(self):
        reservation = self.create_reservation()

        response = self.post_new_exception(is_closed=True)

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            ScheduleException.objects.filter(
                date=self.selected_date
            ).exists()
        )

        self.assertEqual(
            response.context["conflicts"],
            [reservation],
        )

    def test_shortened_hours_are_blocked_by_conflicting_reservation(self):
        reservation = self.create_reservation()

        response = self.post_new_exception(
            opens_at="19:00",
            closes_at="22:00",
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            ScheduleException.objects.filter(
                date=self.selected_date
            ).exists()
        )

        self.assertEqual(
            response.context["conflicts"],
            [reservation],
        )

    def test_exception_is_saved_when_reservation_fits(self):
        self.create_reservation()

        response = self.post_new_exception(
            opens_at="15:00",
            closes_at="22:00",
        )

        self.assertRedirects(
            response,
            reverse("manager_schedule"),
        )

        exception = ScheduleException.objects.get(
            date=self.selected_date
        )

        self.assertEqual(exception.opens_at, time(15, 0))
        self.assertEqual(exception.closes_at, time(22, 0))

    def test_cancelled_reservation_does_not_block_exception(self):
        self.create_reservation(
            status=Reservation.Status.CANCELLED
        )

        response = self.post_new_exception(is_closed=True)

        self.assertRedirects(
            response,
            reverse("manager_schedule"),
        )

        exception = ScheduleException.objects.get(
            date=self.selected_date
        )

        self.assertTrue(exception.is_closed)

    def test_edit_exception_is_blocked_by_conflicting_reservation(self):
        exception = ScheduleException.objects.create(
            date=self.selected_date,
            is_closed=False,
            opens_at=time(15, 0),
            closes_at=time(22, 0),
        )

        reservation = self.create_reservation()

        response = self.client.post(
            reverse(
                "manager_edit_schedule_exception",
                kwargs={"pk": exception.pk},
            ),
            {
                "date": self.selected_date.isoformat(),
                "opens_at": "19:00",
                "closes_at": "22:00",
                "reason": "Updated exception",
            },
        )

        self.assertEqual(response.status_code, 200)

        exception.refresh_from_db()

        self.assertEqual(exception.opens_at, time(15, 0))
        self.assertEqual(exception.closes_at, time(22, 0))

        self.assertEqual(
            response.context["conflicts"],
            [reservation],
        )

    def test_manager_can_save_exception_after_cancelling_reservation(self):
        reservation = self.create_reservation()

        cancel_response = self.client.post(
            reverse(
                "manager_cancel_reservation",
                kwargs={"pk": reservation.pk},
            )
        )

        self.assertRedirects(
            cancel_response,
            reverse("manager_reservations"),
        )

        reservation.refresh_from_db()

        self.assertEqual(
            reservation.status,
            Reservation.Status.CANCELLED,
        )

        self.assertTrue(
            ReservationNotification.objects.filter(
                reservation=reservation,
                event=ReservationNotification.Event.CANCELLED,
            ).exists()
        )

        response = self.post_new_exception(is_closed=True)

        self.assertRedirects(
            response,
            reverse("manager_schedule"),
        )

        self.assertTrue(
            ScheduleException.objects.filter(
                date=self.selected_date,
                is_closed=True,
            ).exists()
        )

    def test_previous_day_reservation_conflicts_with_closed_day(self):
        previous_day = self.selected_date - timedelta(days=1)

        reservation = self.create_reservation(
            start_at=timezone.make_aware(
                datetime.combine(previous_day, time(23, 0))
            ),
            end_at=timezone.make_aware(
                datetime.combine(self.selected_date, time(1, 0))
            ),
        )

        response = self.post_new_exception(is_closed=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["conflicts"], [reservation])
        self.assertFalse(
            ScheduleException.objects.filter(date=self.selected_date).exists()
        )


    def test_overnight_reservation_fits_overnight_schedule(self):
        next_day = self.selected_date + timedelta(days=1)

        reservation = self.create_reservation(
            start_at=timezone.make_aware(
                datetime.combine(self.selected_date, time(23, 0))
            ),
            end_at=timezone.make_aware(
                datetime.combine(next_day, time(1, 0))
            ),
        )

        response = self.post_new_exception(
            opens_at="18:00",
            closes_at="02:00",
        )

        self.assertRedirects(response, reverse("manager_schedule"))
        exception = ScheduleException.objects.get(date=self.selected_date)

        self.assertEqual(exception.opens_at, time(18, 0))
        self.assertEqual(exception.closes_at, time(2, 0))
        self.assertTrue(
            Reservation.objects.filter(pk=reservation.pk).exists()
        )


    def test_overnight_reservation_after_closing_time_conflicts(self):
        next_day = self.selected_date + timedelta(days=1)

        reservation = self.create_reservation(
            start_at=timezone.make_aware(
                datetime.combine(self.selected_date, time(23, 0))
            ),
            end_at=timezone.make_aware(
                datetime.combine(next_day, time(3, 0))
            ),
        )

        response = self.post_new_exception(
            opens_at="18:00",
            closes_at="02:00",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["conflicts"], [reservation])
        self.assertFalse(
            ScheduleException.objects.filter(date=self.selected_date).exists()
        )

class ManagerTableManagementTests(TestCase):

    def setUp(self):
        self.manager = get_user_model().objects.create_user(
            username="table_manager",
            password="testpass123",
            role="manager",
        )

        self.customer = get_user_model().objects.create_user(
            username="table_customer",
            password="testpass123",
        )

        self.client.force_login(self.manager)

        self.table = Table.objects.create(
            number=101,
            capacity=4,
            is_active=True,
        )

    def create_reservation(self, guests_count=4):
        start_at = timezone.now() + timedelta(days=2)

        reservation = Reservation.objects.create(
            user=self.customer,
            customer_name="Test Customer",
            phone="+48123456789",
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
            guests_count=guests_count,
            status=Reservation.Status.CONFIRMED,
        )

        ReservationTable.objects.create(
            reservation=reservation,
            table=self.table,
        )

        return reservation

    def test_manager_can_view_tables(self):
        response = self.client.get(reverse("manager_tables"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "101")

    def test_regular_user_cannot_view_tables(self):
        self.client.force_login(self.customer)

        response = self.client.get(reverse("manager_tables"))

        self.assertEqual(response.status_code, 403)

    def test_manager_can_create_table(self):
        response = self.client.post(
            reverse("manager_table_create"),
            {
                "number": 102,
                "capacity": 6,
            },
        )

        self.assertRedirects(response, reverse("manager_tables"))

        self.assertTrue(
            Table.objects.filter(number=102, capacity=6).exists()
        )

    def test_duplicate_table_number_is_rejected(self):
        response = self.client.post(
            reverse("manager_table_create"),
            {
                "number": 101,
                "capacity": 6,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Table.objects.filter(number=101, capacity=6).exists()
        )

    def test_manager_can_edit_table_capacity(self):
        response = self.client.post(
            reverse("manager_table_edit", args=[self.table.pk]),
            {
                "number": 101,
                "capacity": 6,
            },
        )

        self.assertRedirects(response, reverse("manager_tables"))

        self.table.refresh_from_db()
        self.assertEqual(self.table.capacity, 6)

    def test_capacity_cannot_be_reduced_below_reservation_guests(self):
        self.create_reservation(guests_count=4)

        response = self.client.post(
            reverse("manager_table_edit", args=[self.table.pk]),
            {
                "number": 101,
                "capacity": 2,
            },
        )

        self.assertEqual(response.status_code, 200)

        self.table.refresh_from_db()
        self.assertEqual(self.table.capacity, 4)

    def test_table_with_active_reservation_cannot_be_deactivated(self):
        self.create_reservation()

        response = self.client.post(
            reverse(
                "manager_table_toggle_status",
                args=[self.table.pk],
            )
        )

        self.assertRedirects(response, reverse("manager_tables"))

        self.table.refresh_from_db()
        self.assertTrue(self.table.is_active)

    def test_inactive_table_can_be_activated(self):
        self.table.is_active = False
        self.table.save(update_fields=["is_active"])

        response = self.client.post(
            reverse(
                "manager_table_toggle_status",
                args=[self.table.pk],
            )
        )

        self.assertRedirects(response, reverse("manager_tables"))

        self.table.refresh_from_db()
        self.assertTrue(self.table.is_active)


class ManagerPageAccessTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.manager = User.objects.create_user(
            username="access_manager",
            password="testpass123",
            role="manager",
        )

        self.customer = User.objects.create_user(
            username="access_customer",
            password="testpass123",
            role="client",
        )

        self.cook = User.objects.create_user(
            username="access_cook",
            password="testpass123",
            role="cook",
        )

        self.exception = ScheduleException.objects.create(
            date=timezone.localdate() + timedelta(days=10),
            is_closed=True,
            reason="Test exception",
        )

    def test_manager_can_access_manager_pages(self):
        self.client.force_login(self.manager)

        manager_pages = [
            "manager_dashboard",
            "manager_reservations",
            "manager_schedule",
        ]

        for page in manager_pages:
            with self.subTest(page=page):
                response = self.client.get(reverse(page))
                self.assertEqual(response.status_code, 200)

    def test_customer_cannot_access_manager_pages(self):
        self.client.force_login(self.customer)

        manager_pages = [
            "manager_dashboard",
            "manager_reservations",
            "manager_schedule",
        ]

        for page in manager_pages:
            with self.subTest(page=page):
                response = self.client.get(reverse(page))
                self.assertEqual(response.status_code, 403)

    def test_cook_cannot_access_manager_pages(self):
        self.client.force_login(self.cook)

        manager_pages = [
            "manager_dashboard",
            "manager_reservations",
            "manager_schedule",
        ]

        for page in manager_pages:
            with self.subTest(page=page):
                response = self.client.get(reverse(page))
                self.assertEqual(response.status_code, 403)

    def test_non_managers_cannot_edit_schedule_exception(self):
        for user in [self.customer, self.cook]:
            with self.subTest(user=user.username):
                self.client.force_login(user)

                response = self.client.get(
                    reverse(
                        "manager_edit_schedule_exception",
                        args=[self.exception.pk],
                    )
                )

                self.assertEqual(response.status_code, 403)

    def test_non_managers_cannot_delete_schedule_exception(self):
        for user in [self.customer, self.cook]:
            with self.subTest(user=user.username):
                self.client.force_login(user)

                response = self.client.post(
                    reverse(
                        "manager_delete_schedule_exception",
                        args=[self.exception.pk],
                    )
                )

                self.assertEqual(response.status_code, 403)
                self.assertTrue(
                    ScheduleException.objects.filter(
                        pk=self.exception.pk
                    ).exists()
                )

    def test_manager_can_edit_schedule_exception(self):
        self.client.force_login(self.manager)

        response = self.client.get(
            reverse(
                "manager_edit_schedule_exception",
                args=[self.exception.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_manager_can_delete_schedule_exception(self):
        self.client.force_login(self.manager)

        response = self.client.post(
            reverse(
                "manager_delete_schedule_exception",
                args=[self.exception.pk],
            )
        )

        self.assertRedirects(
            response,
            reverse("manager_schedule"),
        )

        self.assertFalse(
            ScheduleException.objects.filter(
                pk=self.exception.pk
            ).exists()
        )
