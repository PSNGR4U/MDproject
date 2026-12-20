from itertools import combinations

from django.db import transaction
from django.db.models import F

from .models import (
    Reservation,
    ReservationAllocationLock,
    ReservationTable,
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