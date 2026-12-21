
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.utils import timezone

from .forms import ReservationForm
from .models import Reservation

from .services import (
    NoAvailableTablesError,
    assign_tables_to_reservation,
)


@login_required
def create_reservation(request):
    if request.method == "POST":
        form = ReservationForm(request.POST)

        if form.is_valid():
            reservation = form.save(commit=False)
            reservation.user = request.user

            try:
                assign_tables_to_reservation(reservation)

            except NoAvailableTablesError:
                form.add_error(
                    None,
                    "Unfortunately, no tables are available "
                    "for the selected time and number of guests."
                )

            else:
                messages.success(
                    request,
                    "Your reservation has been submitted successfully."
                )

                return redirect("my_reservations")

    else:
        form = ReservationForm()

    return render(
        request,
        "reservations/create_reservation.html",
        {"form": form}
    )


@login_required
def my_reservations(request):
    reservations = (
        Reservation.objects
        .filter(user=request.user)
        .prefetch_related("reservation_tables__table")
    )

    return render(
        request,
        "reservations/my_reservations.html",
        {"reservations": reservations}
    )


@login_required
def reservation_detail(request, pk):
    reservation = get_object_or_404(
        Reservation.objects.prefetch_related(
            "reservation_tables__table"
        ),
        pk=pk,
        user=request.user
    )

    can_cancel = (
        reservation.status in [
            Reservation.Status.PENDING,
            Reservation.Status.CONFIRMED,
        ]
        and reservation.start_at > timezone.now()
    )

    return render(
        request,
        "reservations/reservation_detail.html",
        {
            "reservation": reservation,
            "can_cancel": can_cancel,
        }
    )


@login_required
@require_POST
def cancel_reservation(request, pk):
    reservation = get_object_or_404(
        Reservation,
        pk=pk,
        user=request.user
    )

    if reservation.status not in [
        Reservation.Status.PENDING,
        Reservation.Status.CONFIRMED,
    ]:
        messages.error(
            request,
            "This reservation cannot be cancelled."
        )
        return redirect(
            "reservation_detail",
            pk=reservation.pk
        )

    if reservation.start_at <= timezone.now():
        messages.error(
            request,
            "A reservation that has already started cannot be cancelled."
        )
        return redirect(
            "reservation_detail",
            pk=reservation.pk
        )

    reservation.status = Reservation.Status.CANCELLED
    reservation.save(update_fields=["status"])

    messages.success(
        request,
        "Your reservation has been cancelled successfully."
    )

    return redirect("my_reservations")
