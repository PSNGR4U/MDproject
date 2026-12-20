
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.db import transaction
from django.contrib import messages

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
    reservations = Reservation.objects.filter(
        user=request.user
    )

    return render(
        request,
        "reservations/my_reservations.html",
        {"reservations": reservations}
    )
