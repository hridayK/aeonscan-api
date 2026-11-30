import re
from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from warehouse.models import Location, Pallet, PalletEvent, Shuttle, User
from warehouse.reservations import get as get_reservation


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Add the user's role to the JWT payload."""

    @classmethod
    def get_token(cls, user:User)->RefreshToken:
        token = super().get_token(user)
        token["role"] = user.role
        token["username"] = user.username
        return token


class PalletSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pallet
        fields = ["id", "pallet_number", "barcode", "item_name", "quantity"]


class LocationSerializer(serializers.ModelSerializer):
    pallet = PalletSerializer(read_only=True, allow_null=True)
    is_occupied = serializers.SerializerMethodField()
    reserved_by = serializers.SerializerMethodField()
    reserved_until = serializers.SerializerMethodField()

    class Meta:
        model = Location
        fields = [
            "grid_id",
            "row",
            "col",
            "is_transfer_point",
            "is_occupied",
            "reserved_by",
            "reserved_until",
            "pallet",
        ]

    def get_is_occupied(self, obj:Location)->bool:
        return obj.is_occupied

    def get_reserved_by(self, obj:Location)->str|None:
        reservation = get_reservation(obj.grid_id)
        return reservation.username if reservation else None

    def get_reserved_until(self, obj:Location)->str|None:
        reservation = get_reservation(obj.grid_id)
        if reservation is None:
            return None
        return (
            timezone.now() + timedelta(seconds=reservation.seconds_left)
        ).isoformat()


class LoadPalletSerializer(serializers.Serializer):
    pallet_number = serializers.CharField(max_length=100, required=False, allow_blank=True)
    barcode = serializers.CharField(max_length=100)
    item_name = serializers.CharField(max_length=200)
    quantity = serializers.IntegerField(min_value=1)
    destination_grid_id = serializers.CharField(max_length=2)

    def validate_pallet_number(self, value:str)->str:
        value = value.strip()
        if value and Pallet.objects.filter(pallet_number=value).exists():
            raise serializers.ValidationError("A pallet with this number already exists.")
        return value

    def validate_barcode(self, value:str)->str:
        value = value.strip()
        if Pallet.objects.filter(barcode=value).exists():
            raise serializers.ValidationError("A pallet with this barcode already exists.")
        return value

    def validate_destination_grid_id(self, value:str)->str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-E][1-5]", value):
            raise serializers.ValidationError("Invalid grid id.")
        if value == "A1":
            raise serializers.ValidationError("A1 is the transfer point and cannot be a destination.")
        return value


class UnloadPalletSerializer(serializers.Serializer):
    location_grid_id = serializers.CharField(max_length=2)

    def validate_location_grid_id(self, value:str)->str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-E][1-5]", value):
            raise serializers.ValidationError("Invalid grid id.")
        return value


class ShuttleSerializer(serializers.ModelSerializer):
    """Expose the singleton shuttle's identifier, status, and battery level."""

    class Meta:
        model = Shuttle
        fields = ["id", "status", "battery_percentage"]


class PalletEventSerializer(serializers.ModelSerializer):
    """Expose one audit-trail entry for the dashboard."""

    performed_by = serializers.SerializerMethodField()

    class Meta:
        model = PalletEvent
        fields = [
            "id",
            "action",
            "pallet_number",
            "location_grid_id",
            "performed_by",
            "timestamp",
        ]

    def get_performed_by(self, obj:PalletEvent)->str|None:
        return obj.performed_by.username if obj.performed_by else None


class UserSerializer(serializers.ModelSerializer):
    """Expose a user for the admin management page."""

    class Meta:
        model = User
        fields = ["id", "username", "role", "is_active"]


class UserCreateSerializer(serializers.Serializer):
    """Validate the fields needed to create a new user."""

    username = serializers.CharField(max_length=150)
    password = serializers.CharField(min_length=8, write_only=True)
    role = serializers.ChoiceField(choices=User.Role.choices)

    def validate_username(self, value:str)->str:
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError(
                "A user with this username already exists."
            )
        return value
