from django.db import migrations, models


def create_allocation_lock(apps, schema_editor):
    ReservationAllocationLock = apps.get_model(
        "reservations",
        "ReservationAllocationLock"
    )

    ReservationAllocationLock.objects.get_or_create(pk=1)


def delete_allocation_lock(apps, schema_editor):
    ReservationAllocationLock = apps.get_model(
        "reservations",
        "ReservationAllocationLock"
    )

    ReservationAllocationLock.objects.filter(pk=1).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("reservations", "0004_reservation_reservation_end_after_start"),
    ]

    operations = [
        migrations.CreateModel(
            name="ReservationAllocationLock",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID"
                    )
                ),
                (
                    "lock_version",
                    models.PositiveIntegerField(default=0)
                ),
            ],
            options={
                "verbose_name": "Reservation allocation lock",
                "verbose_name_plural": "Reservation allocation locks",
            },
        ),
        migrations.RunPython(
            create_allocation_lock,
            delete_allocation_lock
        ),
    ]