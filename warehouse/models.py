from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models


class User(AbstractUser):
    """Custom user model with a role for RBAC (ADMIN / AUDITOR / TECHNICIAN)."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        AUDITOR = "AUDITOR", "Auditor"
        TECHNICIAN = "TECHNICIAN", "Technician"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.TECHNICIAN,
    )

    def __str__(self)->str:
        return f"{self.username} ({self.role})"


class Location(models.Model):
    """Pre-populated 5x5 warehouse grid (A1 to E5).

    ``row`` and ``col`` are stored (denormalized) for easy ordering/filtering;
    ``grid_id`` remains the natural key (``col`` + ``row``).
    """

    grid_id = models.CharField(
        max_length=2,
        primary_key=True,
        validators=[RegexValidator(r"^[A-E][1-5]$", "Invalid grid id")],
    )
    is_transfer_point = models.BooleanField(default=False)  # True only for A1
    row = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )  # 1..5
    col = models.CharField(
        max_length=1,
        validators=[RegexValidator(r"^[A-E]$", "Invalid column")],
    )  # 'A'..'E'

    class Meta:
        ordering = ["row", "col"]

    @property
    def is_occupied(self)->bool:
        """True if a pallet is currently stored here."""
        return hasattr(self, "pallet")

    def __str__(self)->str:
        return self.grid_id


class Pallet(models.Model):
    """Inventory record. OneToOne to Location prevents double-booking."""

    pallet_number = models.CharField(max_length=100, unique=True)
    barcode = models.CharField(max_length=100, unique=True)
    item_name = models.CharField(max_length=200)
    quantity = models.PositiveIntegerField()
    location = models.OneToOneField(
        Location,
        on_delete=models.CASCADE,
        related_name="pallet",
    )
    loaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="loaded_pallets",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self)->str:
        return f"Pallet {self.pallet_number} @ {self.location.grid_id}"


class Shuttle(models.Model):
    """Singleton shuttle status record."""

    class Status(models.TextChoices):
        IDLE = "IDLE", "Idle"
        MOVING_TO_STORAGE = "MOVING_TO_STORAGE", "Moving to storage"
        MOVING_TO_A1 = "MOVING_TO_A1", "Moving to A1"

    id = models.IntegerField(primary_key=True)  # singleton: always 1
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.IDLE,
    )
    battery_percentage = models.FloatField(
        default=100.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self)->str:
        return f"Shuttle {self.id} - {self.status} ({self.battery_percentage}%)"


class PalletEvent(models.Model):
    """Append-only audit log of load/unload operations."""

    class Action(models.TextChoices):
        LOADED = "LOADED", "Loaded"
        UNLOADED = "UNLOADED", "Unloaded"

    action = models.CharField(max_length=10, choices=Action.choices)
    pallet_number = models.CharField(max_length=100)
    location_grid_id = models.CharField(max_length=2)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pallet_events",
    )
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self)->str:
        return f"{self.action} {self.pallet_number} @ {self.location_grid_id}"


class OccupancyHistory(models.Model):
    """Daily occupancy snapshot feeding the auditor 7-day chart."""

    date = models.DateField(primary_key=True)
    occupied_count = models.IntegerField()
    free_count = models.IntegerField()

    class Meta:
        verbose_name_plural = "Occupancy history"
        ordering = ["-date"]

    def __str__(self)->str:
        return f"{self.date}: {self.occupied_count} occupied / {self.free_count} free"
