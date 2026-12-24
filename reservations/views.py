from django.db import models
from django.db import transaction
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.views.decorators.http import require_POST
from datetime import datetime, time, timedelta

from django.utils import timezone
from django.utils.dateparse import parse_date
from django.db.models import Count, Sum, Case, When, Value, IntegerField

from accounts.decorators import role_required
from .forms import (
    ReservationForm,
    ManagerTableAssignmentForm,
    RestaurantScheduleFormSet,
    ScheduleExceptionForm,
    TableForm,
)
from .models import (
    Reservation,
    ReservationNotification,
    ReservationTable,
    Table,
    RestaurantSchedule,
    ScheduleException,
)

from .services import (
    NoAvailableTablesError,
    assign_tables_to_reservation,
    TableAssignmentError,
    manually_assign_tables_to_reservation,
    find_schedule_exception_conflicts,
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

    exception = ScheduleException.objects.filter(
        date=selected_date
    ).first()

    schedule = RestaurantSchedule.objects.filter(
        weekday=selected_date.weekday()
    ).first()

    if exception:
        is_closed = exception.is_closed
        opening_time = exception.opens_at
        closing_time = exception.closes_at
    elif schedule:
        is_closed = schedule.is_closed
        opening_time = schedule.opens_at
        closing_time = schedule.closes_at
    else:
        is_closed = True
        opening_time = None
        closing_time = None

    context = {
        "selected_date": selected_date,
        "previous_date": selected_date - timedelta(days=1),
        "next_date": selected_date + timedelta(days=1),
        "schedule": schedule,
        "is_closed": is_closed,
        "table_rows": [],
        "time_ticks": [],
        "cancelled_reservations": [],
    }

    if is_closed or not opening_time or not closing_time:
        return render(
            request,
            "reservations/manager_timeline.html",
            context,
        )

    current_tz = timezone.get_current_timezone()

    timeline_start = timezone.make_aware(
        datetime.combine(selected_date, opening_time),
        current_tz,
    )

    closing_date = (
        selected_date + timedelta(days=1)
        if closing_time <= opening_time
        else selected_date
    )

    timeline_end = timezone.make_aware(
        datetime.combine(closing_date, closing_time),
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



@role_required("manager")
def manager_schedule(request):
    queryset = RestaurantSchedule.objects.order_by("weekday")
    exceptions = ScheduleException.objects.order_by("date")
    conflicts = []

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "save_weekly":
            formset = RestaurantScheduleFormSet(
                request.POST,
                queryset=queryset,
                prefix="weekly",
            )

            if formset.is_valid():
                with transaction.atomic():
                    formset.save()

                messages.success(
                    request,
                    "Weekly schedule has been updated successfully."
                )
                return redirect("manager_schedule")

            exception_form = ScheduleExceptionForm()

        elif action == "add_exception":
            exception_form = ScheduleExceptionForm(
                request.POST,
                prefix="exception",
            )

            formset = RestaurantScheduleFormSet(
                queryset=queryset,
                prefix="weekly",
            )

            if exception_form.is_valid():
                exception = exception_form.save(commit=False)

                if ScheduleException.objects.filter(
                    date=exception.date
                ).exists():
                    exception_form.add_error(
                        "date",
                        "An exception already exists for this date."
                    )
                else:
                    conflicts = find_schedule_exception_conflicts(
                        exception
                    )

                    if conflicts:
                        exception_form.add_error(
                            None,
                            "This schedule exception conflicts with "
                            "existing reservations. Please cancel or "
                            "resolve the conflicting reservations first."
                        )
                    else:
                        exception.save()

                        messages.success(
                            request,
                            "Schedule exception has been added."
                        )
                        return redirect("manager_schedule")

        else:
            formset = RestaurantScheduleFormSet(
                queryset=queryset,
                prefix="weekly",
            )
            exception_form = ScheduleExceptionForm()

    else:
        formset = RestaurantScheduleFormSet(
            queryset=queryset,
            prefix="weekly",
        )
        exception_form = ScheduleExceptionForm()

    return render(
        request,
        "reservations/manager_schedule.html",
        {
            "formset": formset,
            "exception_form": exception_form,
            "exceptions": exceptions,
            "conflicts": conflicts,
        }
    )

@role_required("manager")
def manager_edit_schedule_exception(request, pk):
    exception = get_object_or_404(ScheduleException, pk=pk)
    conflicts = []

    if request.method == "POST":
        form = ScheduleExceptionForm(
            request.POST,
            instance=exception,
        )

        if form.is_valid():
            updated_exception = form.save(commit=False)

            conflicts = find_schedule_exception_conflicts(
                updated_exception
            )

            if conflicts:
                form.add_error(
                    None,
                    "This schedule exception conflicts with "
                    "existing reservations. Please cancel or "
                    "resolve the conflicting reservations first."
                )
            else:
                updated_exception.save()

                messages.success(
                    request,
                    "Schedule exception has been updated successfully."
                )
                return redirect("manager_schedule")

    else:
        form = ScheduleExceptionForm(instance=exception)

    return render(
        request,
        "reservations/manager_edit_exception.html",
        {
            "form": form,
            "exception": exception,
            "conflicts": conflicts,
        }
    )


@role_required("manager")
def manager_delete_schedule_exception(request, pk):
    if request.method == "POST":
        exception = get_object_or_404(ScheduleException, pk=pk)
        exception.delete()

        messages.success(
            request,
            "Schedule exception has been deleted."
        )

    return redirect("manager_schedule")

@role_required("manager")
def manager_tables(request):
    tables = Table.objects.all().order_by("number")

    return render(
        request,
        "reservations/manager_tables.html",
        {
            "tables": tables,
        },
    )


@role_required("manager")
def manager_table_create(request):
    if request.method == "POST":
        form = TableForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, "Table created successfully.")
            return redirect("manager_tables")
    else:
        form = TableForm()

    return render(
        request,
        "reservations/manager_table_form.html",
        {
            "form": form,
            "page_title": "Add table",
            "submit_label": "Create table",
        },
    )


@role_required("manager")
def manager_table_edit(request, pk):
    table = get_object_or_404(Table, pk=pk)

    if request.method == "POST":
        form = TableForm(request.POST, instance=table)

        if form.is_valid():
            new_capacity = form.cleaned_data["capacity"]

            active_reservations = Reservation.objects.filter(
                reservation_tables__table=table,
                status__in=[
                    Reservation.Status.PENDING,
                    Reservation.Status.CONFIRMED,
                ],
                end_at__gt=timezone.now(),
            ).distinct()

            conflicts = []

            for reservation in active_reservations:
                assigned_tables = Table.objects.filter(
                    table_reservations__reservation=reservation
                )

                total_capacity = sum(
                    new_capacity if assigned_table.pk == table.pk
                    else assigned_table.capacity
                    for assigned_table in assigned_tables
                )

                if total_capacity < reservation.guests_count:
                    conflicts.append(reservation)

            if conflicts:
                messages.error(
                    request,
                    "Capacity cannot be reduced because it would be "
                    "insufficient for existing reservations.",
                )
            else:
                form.save()
                messages.success(request, "Table updated successfully.")
                return redirect("manager_tables")
    else:
        form = TableForm(instance=table)

    return render(
        request,
        "reservations/manager_table_form.html",
        {
            "form": form,
            "table": table,
            "page_title": f"Edit table {table.number}",
            "submit_label": "Save changes",
        },
    )


@role_required("manager")
@require_POST
def manager_table_toggle_status(request, pk):
    table = get_object_or_404(Table, pk=pk)

    if table.is_active:
        active_reservations = Reservation.objects.filter(
            reservation_tables__table=table,
            status__in=[
                Reservation.Status.PENDING,
                Reservation.Status.CONFIRMED,
            ],
            end_at__gt=timezone.now(),
        ).distinct()

        if active_reservations.exists():
            messages.error(
                request,
                "This table cannot be deactivated because it is assigned "
                "to an active reservation.",
            )
            return redirect("manager_tables")

    table.is_active = not table.is_active
    table.save(update_fields=["is_active"])

    status = "activated" if table.is_active else "deactivated"

    messages.success(
        request,
        f"Table {table.number} {status} successfully.",
    )

    return redirect("manager_tables")