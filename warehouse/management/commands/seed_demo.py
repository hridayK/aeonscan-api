import os
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from warehouse.models import (
    Location,
    OccupancyHistory,
    Pallet,
    PalletEvent,
    Shuttle,
    User,
)
from warehouse.services import generate_pallet_number

COLS:list[str] = ["A", "B", "C", "D", "E"]

# Sample pallets: (barcode, item_name, quantity, location). Pallet numbers are generated.
SAMPLE_PALLETS:list[tuple[str, str, int, str]] = [
    ("BAR-1001", "Widget", 50, "B2"),
    ("BAR-1002", "Gadget", 30, "C3"),
    ("BAR-1003", "Bolt", 200, "D1"),
    ("BAR-1004", "Gear", 15, "E4"),
]

# Sample occupied counts for the 6 days before today (oldest to newest).
SAMPLE_HISTORY:list[int] = [8, 12, 10, 15, 11, 13]

# Demo accounts: (role, username env var, password env var, hosted default).
DEMO_ACCOUNTS:list[tuple[User.Role, str, str, str]] = [
    (User.Role.ADMIN, "EVAL_ADMIN_USERNAME", "EVAL_ADMIN_PASSWORD", "demo_admin"),
    (User.Role.AUDITOR, "EVAL_AUDITOR_USERNAME", "EVAL_AUDITOR_PASSWORD", "demo_auditor"),
    (
        User.Role.TECHNICIAN,
        "EVAL_TECHNICIAN_USERNAME",
        "EVAL_TECHNICIAN_PASSWORD",
        "demo_technician",
    ),
]


class Command(BaseCommand):
    help:str = "Seed demo data: locations, shuttle, history, pallets, and demo accounts."

    def handle(self, *args:object, **options:object)->None:
        with transaction.atomic():
            self.seed_locations()
            self.seed_shuttle()
            self.seed_demo_users()
            self.seed_sample_pallets()
            self.seed_history()
        self.stdout.write(self.style.SUCCESS("Seed complete."))

    def seed_locations(self)->None:
        created:int = 0
        for row in range(1, 6):
            for col in COLS:
                grid_id:str = f"{col}{row}"
                _, was_created = Location.objects.get_or_create(
                    grid_id=grid_id,
                    defaults={
                        "is_transfer_point": grid_id == "A1",
                        "row": row,
                        "col": col,
                    },
                )
                created += was_created
        self.stdout.write(
            f"Locations: {created} created ({Location.objects.count()} total)"
        )

    def seed_shuttle(self)->None:
        _, created = Shuttle.objects.get_or_create(
            id=1,
            defaults={"status": Shuttle.Status.IDLE, "battery_percentage": 100.0},
        )
        self.stdout.write(f"Shuttle: {'created' if created else 'exists'}")

    def seed_demo_users(self)->None:
        for role, user_var, pass_var, default_username in DEMO_ACCOUNTS:
            username:str = os.environ.get(user_var, default_username)
            password:str|None = os.environ.get(pass_var)
            if not password:
                self.stdout.write(
                    self.style.WARNING(f"Skip {username}: {pass_var} not set")
                )
                continue
            user, created = User.objects.get_or_create(
                username=username, defaults={"role": role}
            )
            user.role = role
            if role == User.Role.ADMIN:
                user.is_staff = True
                user.is_superuser = True
            user.set_password(password)
            user.is_active = True
            user.save()
            self.stdout.write(
                f"User {username}: {'created' if created else 'updated'} ({role})"
            )

    def seed_sample_pallets(self)->None:
        created:int = 0
        for barcode, item_name, quantity, grid_id in SAMPLE_PALLETS:
            if Pallet.objects.filter(barcode=barcode).exists():
                continue
            location:Location|None = Location.objects.filter(grid_id=grid_id).first()
            if location is None or hasattr(location, "pallet"):
                continue
            pallet_number:str = generate_pallet_number()
            Pallet.objects.create(
                pallet_number=pallet_number,
                barcode=barcode,
                item_name=item_name,
                quantity=quantity,
                location=location,
            )
            PalletEvent.objects.create(
                action=PalletEvent.Action.LOADED,
                pallet_number=pallet_number,
                location_grid_id=grid_id,
            )
            created += 1
        self.stdout.write(
            f"Sample pallets: {created} created ({Pallet.objects.count()} total)"
        )

    def seed_history(self)->None:
        today:date = timezone.localdate()
        # The 6 days before today use sample data.
        for i, count in enumerate(SAMPLE_HISTORY):
            day:date = today - timedelta(days=len(SAMPLE_HISTORY) - i)
            OccupancyHistory.objects.update_or_create(
                date=day,
                defaults={"occupied_count": count, "free_count": 24 - count},
            )
        # Today reflects the live pallet count.
        occupied:int = Pallet.objects.count()
        OccupancyHistory.objects.update_or_create(
            date=today,
            defaults={"occupied_count": occupied, "free_count": 24 - occupied},
        )
        self.stdout.write(f"History: 7 days seeded (today occupied = {occupied})")
