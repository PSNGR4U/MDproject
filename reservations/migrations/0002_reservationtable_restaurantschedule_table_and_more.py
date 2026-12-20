
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import django.core.validators
from django.db import migrations, models
import django.db.models.deletion


def migrate_reservations_and_seed_data(apps, schema_editor):
    db_alias = schema_editor.connection.alias

    Reservation = apps.get_model("reservations", "Reservation")
    Table = apps.get_model("reservations", "Table")
    RestaurantSchedule = apps.get_model(
        "reservations",
        "RestaurantSchedule"
    )

    # Convert old reservation date/time into Warsaw-aware datetimes.
    warsaw_tz = ZoneInfo("Europe/Warsaw")

    for reservation in Reservation.objects.using(db_alias).all():
        if reservation.start_at is None:
            start_at = datetime.combine(
                reservation.reservation_date,
                reservation.reservation_time,
                tzinfo=warsaw_tz
            )

            reservation.start_at = start_at
            reservation.end_at = start_at + timedelta(hours=2)

            reservation.save(
                using=db_alias,
                update_fields=["start_at", "end_at"]
            )

    # Create the initial 10 restaurant tables.
    initial_tables = [
        (1, 2),
        (2, 2),
        (3, 4),
        (4, 4),
        (5, 4),
        (6, 6),
        (7, 6),
        (8, 8),
        (9, 8),
        (10, 10),
    ]

    for number, capacity in initial_tables:
        Table.objects.using(db_alias).get_or_create(
            number=number,
            defaults={
                "capacity": capacity,
                "is_active": True,
            }
        )

    # Monday-Thursday: 15:00-22:00.
    # Friday-Sunday: 14:00-00:00 (midnight next day).
    for weekday in range(7):
        if weekday <= 3:
            opens_at = time(15, 0)
            closes_at = time(22, 0)
        else:
            opens_at = time(14, 0)
            closes_at = time(0, 0)

        RestaurantSchedule.objects.using(db_alias).get_or_create(
            weekday=weekday,
            defaults={
                "opens_at": opens_at,
                "closes_at": closes_at,
                "is_closed": False,
            }
        )


class Migration(migrations.Migration):

    dependencies = [
        ("reservations", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="ReservationTable",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="RestaurantSchedule",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "weekday",
                    models.PositiveSmallIntegerField(
                        choices=[
                            (0, "Monday"),
                            (1, "Tuesday"),
                            (2, "Wednesday"),
                            (3, "Thursday"),
                            (4, "Friday"),
                            (5, "Saturday"),
                            (6, "Sunday"),
                        ],
                        unique=True,
                    ),
                ),
                ("opens_at", models.TimeField()),
                ("closes_at", models.TimeField()),
                ("is_closed", models.BooleanField(default=False)),
            ],
            options={
                "ordering": ["weekday"],
            },
        ),
        migrations.CreateModel(
            name="Table",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("number", models.PositiveIntegerField(unique=True)),
                (
                    "capacity",
                    models.PositiveIntegerField(
                        validators=[
                            django.core.validators.MinValueValidator(1)
                        ]
                    ),
                ),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={
                "ordering": ["number"],
            },
        ),
        migrations.AddField(
            model_name="reservation",
            name="end_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="reservation",
            name="start_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="table",
            constraint=models.CheckConstraint(
                check=models.Q(("number__gte", 1)),
                name="table_number_min_1",
            ),
        ),
        migrations.AddConstraint(
            model_name="table",
            constraint=models.CheckConstraint(
                check=models.Q(("capacity__gte", 1)),
                name="table_capacity_min_1",
            ),
        ),
        migrations.AddField(
            model_name="reservationtable",
            name="reservation",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="reservation_tables",
                to="reservations.reservation",
            ),
        ),
        migrations.AddField(
            model_name="reservationtable",
            name="table",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="table_reservations",
                to="reservations.table",
            ),
        ),
        migrations.AddConstraint(
            model_name="reservationtable",
            constraint=models.UniqueConstraint(
                fields=("reservation", "table"),
                name="unique_reservation_table",
            ),
        ),
        migrations.RunPython(
            migrate_reservations_and_seed_data,
            migrations.RunPython.noop,
        ),
    ]
