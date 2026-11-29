from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    Location,
    OccupancyHistory,
    Pallet,
    PalletEvent,
    Shuttle,
    User,
)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "role", "is_active", "is_staff")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = UserAdmin.fieldsets + (("Role", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Role", {"fields": ("role",)}),)


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("grid_id", "row", "col", "is_transfer_point", "is_occupied")
    list_filter = ("is_transfer_point",)
    ordering = ("grid_id",)


@admin.register(Pallet)
class PalletAdmin(admin.ModelAdmin):
    list_display = (
        "pallet_number",
        "barcode",
        "item_name",
        "quantity",
        "location",
        "loaded_by",
        "created_at",
    )
    search_fields = ("pallet_number", "barcode", "item_name")


@admin.register(Shuttle)
class ShuttleAdmin(admin.ModelAdmin):
    list_display = ("id", "status", "battery_percentage", "updated_at")


@admin.register(PalletEvent)
class PalletEventAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "action", "pallet_number", "location_grid_id", "performed_by")
    list_filter = ("action",)
    ordering = ("-timestamp",)


@admin.register(OccupancyHistory)
class OccupancyHistoryAdmin(admin.ModelAdmin):
    list_display = ("date", "occupied_count", "free_count")
    ordering = ("-date",)
