from datetime import datetime, timedelta
from itertools import combinations

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import (
    Reservation,
    ReservationAllocationLock,
    ReservationTable,
    ScheduleException,
    Table,
)


class NoAvailableTablesError(Exception):
    pass


def find_available_tables(start_at, end_at, guests_count):

    occupied_table_ids = ReservationTable.objects.filter(
        reservation__status__in=[
            Reservation.Status.PENDING,
            Reservation.Status.CONFIRMED,
        ],
        reservation__start_at__lt=end_at,
        reservation__end_at__gt=start_at,
    ).values_list("table_id", flat=True)

    available_tables = list(
        Table.objects.filter(
            is_active=True
        ).exclude(
            id__in=occupied_table_ids
        ).order_by("number")
    )

    for table_count in range(1, len(available_tables) + 1):
        possible_combinations = []

        for combination in combinations(
            available_tables,
            table_count
        ):
            total_capacity = sum(
                table.capacity for table in combination
            )

            if total_capacity >= guests_count:
                unused_seats = total_capacity - guests_count

                possible_combinations.append(
                    (unused_seats, combination)
                )

        if possible_combinations:
            best_combination = min(
                possible_combinations,
                key=lambda item: (
                    item[0],
                    tuple(table.number for table in item[1])
                )
            )

            return list(best_combination[1])

    raise NoAvailableTablesError(
        "No suitable tables are available for this reservation."
    )


@transaction.atomic
def assign_tables_to_reservation(reservation):

    locked_rows = ReservationAllocationLock.objects.filter(
        pk=1
    ).update(
        lock_version=F("lock_version") + 1
    )

    if locked_rows != 1:
        raise RuntimeError(
            "Reservation allocation lock could not be acquired."
        )

    reservation.save()

    selected_tables = find_available_tables(
        start_at=reservation.start_at,
        end_at=reservation.end_at,
        guests_count=reservation.guests_count,
    )

    ReservationTable.objects.bulk_create(
        [
            ReservationTable(
                reservation=reservation,
                table=table
            )
            for table in selected_tables
        ]
    )

    return selected_tables

class TableAssignmentError(Exception):
    pass


@transaction.atomic
def manually_assign_tables_to_reservation(reservation, selected_tables):
    locked_rows = ReservationAllocationLock.objects.filter(
        pk=1
    ).update(
        lock_version=F("lock_version") + 1
    )

    if locked_rows != 1:
        raise RuntimeError(
            "Reservation allocation lock could not be acquired."
        )

    reservation_tables = list(selected_tables)

    if not reservation_tables:
        raise TableAssignmentError(
            "At least one table must be selected."
        )

    if any(not table.is_active for table in reservation_tables):
        raise TableAssignmentError(
            "Only active tables can be assigned."
        )

    total_capacity = sum(
        table.capacity for table in reservation_tables
    )

    if total_capacity < reservation.guests_count:
        raise TableAssignmentError(
            "Selected tables do not have enough seats."
        )

    selected_table_ids = [
        table.id for table in reservation_tables
    ]

    conflicting_assignments = ReservationTable.objects.filter(
        table_id__in=selected_table_ids,
        reservation__status__in=[
            Reservation.Status.PENDING,
            Reservation.Status.CONFIRMED,
        ],
        reservation__start_at__lt=reservation.end_at,
        reservation__end_at__gt=reservation.start_at,
    ).exclude(
        reservation=reservation
    )

    if conflicting_assignments.exists():
        raise TableAssignmentError(
            "One or more selected tables are already reserved "
            "at this time."
        )

    ReservationTable.objects.filter(
        reservation=reservation
    ).delete()

    ReservationTable.objects.bulk_create([
        ReservationTable(
            reservation=reservation,
            table=table
        )
        for table in reservation_tables
    ])

    return reservation_tables

def find_schedule_exception_conflicts(exception):
    current_tz = timezone.get_current_timezone()

    day_start = timezone.make_aware(
        datetime.combine(exception.date, datetime.min.time()),
        current_tz,
    )

    next_day_start = timezone.make_aware(
        datetime.combine(
            exception.date + timedelta(days=1),
            datetime.min.time(),
        ),
        current_tz,
    )

    reservations = Reservation.objects.filter(
        start_at__lt=next_day_start,
        end_at__gt=day_start,
        status__in=[
            Reservation.Status.PENDING,
            Reservation.Status.CONFIRMED,
        ],
    ).order_by("start_at")

    # Every reservation overlapping a closed day conflicts.
    if exception.is_closed:
        return list(reservations)

    opening_time = exception.opens_at
    closing_time = exception.closes_at

    # Incomplete opening hours: treat all reservations as conflicts.
    if not opening_time or not closing_time:
        return list(reservations)

    opening_at = timezone.make_aware(
        datetime.combine(exception.date, opening_time),
        current_tz,
    )

    closing_date = exception.date

    # Closing at or before opening means midnight next day.
    if closing_time <= opening_time:
        closing_date += timedelta(days=1)

    closing_at = timezone.make_aware(
        datetime.combine(closing_date, closing_time),
        current_tz,
    )

    conflicts = []

    for reservation in reservations:
        reservation_start = timezone.localtime(
            reservation.start_at,
            current_tz,
        )
        reservation_end = timezone.localtime(
            reservation.end_at,
            current_tz,
        )

        if (
            reservation_start < opening_at
            or reservation_end > closing_at
        ):
            conflicts.append(reservation)

    return conflicts