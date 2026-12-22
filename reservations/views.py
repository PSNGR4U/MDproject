from django.db import models
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.views.decorators.http import require_POST
from datetime import datetime, time, timedelta

from django.utils import timezone
from django.utils.dateparse import parse_date
from django.db.models import Count, Sum, Case, When, Value, IntegerField

from accounts.decorators import role_required
from .forms import ReservationForm, ManagerTableAssignmentForm
from .models import (
    Reservation,
    ReservationNotification,
    Table,
    RestaurantSchedule,
)

from .services import (
    NoAvailableTablesError,
    assign_tables_to_reservation,
    TableAssignmentError,
    manually_assign_tables_to_reservation,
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


@role_required("manager")
def manager_reservations(request):
    now = timezone.now()

    reservations = (
        Reservation.objects
        .select_related("user")
        .prefetch_related("reservation_tables__table")
        .annotate(
            date_group=Case(
                When(start_at__gte=now, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by(
            "date_group",
            "start_at"
        )
    )

    return render(
        request,
        "reservations/manager_reservations.html",
        {
            "reservations": reservations,
            "now": now,
        }
    )

@role_required("manager")
@require_POST
def manager_confirm_reservation(request, pk):
    reservation = get_object_or_404(Reservation, pk=pk)

    if reservation.end_at <= timezone.now():
        messages.error(
            request,
            "Past reservations cannot be confirmed."
        )
        return redirect("manager_reservations")

    if reservation.status != Reservation.Status.PENDING:
        messages.error(
            request,
            "Only pending reservations can be confirmed."
        )
        return redirect("manager_reservations")

    reservation.status = Reservation.Status.CONFIRMED
    reservation.save(update_fields=["status"])
    ReservationNotification.objects.create(
        reservation=reservation,
        event=ReservationNotification.Event.CONFIRMED
    )

    messages.success(
        request,
        "Reservation confirmed successfully."
    )

    return redirect("manager_reservations")


@role_required("manager")
@require_POST
def manager_cancel_reservation(request, pk):
    reservation = get_object_or_404(Reservation, pk=pk)

    if reservation.end_at <= timezone.now():
        messages.error(
            request,
            "Past reservations cannot be cancelled."
        )
        return redirect("manager_reservations")

    if reservation.status not in [
        Reservation.Status.PENDING,
        Reservation.Status.CONFIRMED,
    ]:
        messages.error(
            request,
            "This reservation cannot be cancelled."
        )
        return redirect("manager_reservations")

    reservation.status = Reservation.Status.CANCELLED
    reservation.save(update_fields=["status"])
    ReservationNotification.objects.create(
        reservation=reservation,
        event=ReservationNotification.Event.CANCELLED
    )

    messages.success(
        request,
        "Reservation cancelled successfully."
    )

    return redirect("manager_reservations")

@role_required("manager")
def manager_assign_tables(request, pk):
    reservation = get_object_or_404(
        Reservation.objects.prefetch_related(
            "reservation_tables__table"
        ),
        pk=pk
    )

    if reservation.end_at <= timezone.now():
        messages.error(
            request,
            "Tables cannot be changed for a past reservation."
        )
        return redirect("manager_reservations")

    if reservation.status not in [
        Reservation.Status.PENDING,
        Reservation.Status.CONFIRMED,
    ]:
        messages.error(
            request,
            "Tables cannot be changed for this reservation."
        )
        return redirect("manager_reservations")

    form = ManagerTableAssignmentForm(
        request.POST or None,
        reservation=reservation
    )

    if request.method == "POST" and form.is_valid():
        try:
            manually_assign_tables_to_reservation(
                reservation,
                form.cleaned_data["tables"]
            )

        except TableAssignmentError as error:
            form.add_error("tables", str(error))

        else:
            messages.success(
                request,
                "Tables assigned successfully."
            )
            return redirect("manager_reservations")

    return render(
        request,
        "reservations/manager_assign_tables.html",
        {
            "reservation": reservation,
            "form": form,
        }
    )

@role_required("manager")
def manager_dashboard(request):
    now = timezone.now()

    reservation_stats = Reservation.objects.aggregate(
        total=Count("id"),
        pending=Count(
            "id",
            filter=models.Q(status=Reservation.Status.PENDING)
        ),
        confirmed=Count(
            "id",
            filter=models.Q(status=Reservation.Status.CONFIRMED)
        ),
        cancelled=Count(
            "id",
            filter=models.Q(status=Reservation.Status.CANCELLED)
        ),
    )

    active_tables = Table.objects.filter(is_active=True)

    tables_count = active_tables.count()
    total_seats = active_tables.aggregate(
        total=Sum("capacity")
    )["total"] or 0

    upcoming_reservations = (
        Reservation.objects
        .filter(
            start_at__gte=now,
            status__in=[
                Reservation.Status.PENDING,
                Reservation.Status.CONFIRMED,
            ]
        )
        .prefetch_related("reservation_tables__table")
        .order_by("start_at")[:10]
    )

    context = {
        "reservation_stats": reservation_stats,
        "tables_count": tables_count,
        "total_seats": total_seats,
        "upcoming_reservations": upcoming_reservations,
    }

    return render(
        request,
        "reservations/manager_dashboard.html",
        context
    )


@role_required("manager")
def manager_timeline(request):
    selected_date = parse_date(request.GET.get("date", "")) or timezone.localdate()

    schedule = RestaurantSchedule.objects.filter(
        weekday=selected_date.weekday()
    ).first()

    context = {
        "selected_date": selected_date,
        "previous_date": selected_date - timedelta(days=1),
        "next_date": selected_date + timedelta(days=1),
        "schedule": schedule,
        "is_closed": not schedule or schedule.is_closed,
        "table_rows": [],
        "time_ticks": [],
        "cancelled_reservations": [],
    }

    if not schedule or schedule.is_closed:
        return render(
            request,
            "reservations/manager_timeline.html",
            context,
        )

    current_tz = timezone.get_current_timezone()

    timeline_start = timezone.make_aware(
        datetime.combine(selected_date, schedule.opens_at),
        current_tz,
    )

    closing_date = (
        selected_date + timedelta(days=1)
        if schedule.closes_at <= schedule.opens_at
        else selected_date
    )

    timeline_end = timezone.make_aware(
        datetime.combine(closing_date, schedule.closes_at),
        current_tz,
    )

    timeline_duration = (timeline_end - timeline_start).total_seconds()

    reservations = Reservation.objects.filter(
        start_at__lt=timeline_end,
        end_at__gt=timeline_start,
    ).prefetch_related("reservation_tables__table").order_by("start_at")

    active_reservations = [
        reservation
        for reservation in reservations
        if reservation.status in [
            Reservation.Status.PENDING,
            Reservation.Status.CONFIRMED,
        ]
    ]

    cancelled_reservations = [
        reservation
        for reservation in reservations
        if reservation.status == Reservation.Status.CANCELLED
    ]

    table_rows = []

    active_tables = Table.objects.filter(
        is_active=True
    ).order_by("number")

    for table in active_tables:
        blocks = []

        for reservation in active_reservations:
            assigned_table_ids = [
                assignment.table_id
                for assignment in reservation.reservation_tables.all()
            ]

            if table.id not in assigned_table_ids:
                continue

            visible_start = max(reservation.start_at, timeline_start)
            visible_end = min(reservation.end_at, timeline_end)

            offset = (visible_start - timeline_start).total_seconds()
            duration = (visible_end - visible_start).total_seconds()

            left = offset / timeline_duration * 100
            width = duration / timeline_duration * 100

            blocks.append({
                "reservation": reservation,
                "left": left,
                "width": width,
            })

        table_rows.append({
            "table": table,
            "blocks": blocks,
        })

    time_ticks = []
    tick = timeline_start

    while tick <= timeline_end:
        offset = (tick - timeline_start).total_seconds()

        time_ticks.append({
            "label": timezone.localtime(tick).strftime("%H:%M"),
            "position": offset / timeline_duration * 100,
        })

        tick += timedelta(minutes=30)

    context.update({
        "timeline_start": timeline_start,
        "timeline_end": timeline_end,
        "table_rows": table_rows,
        "time_ticks": time_ticks,
        "cancelled_reservations": cancelled_reservations,
    })

    return render(
        request,
        "reservations/manager_timeline.html",
        context,
    )
