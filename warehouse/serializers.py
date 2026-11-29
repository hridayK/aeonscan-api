from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from warehouse.models import Location, Pallet, User


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Add the user's role to the JWT payload."""

    @classmethod
    def get_token(cls, user:User)->RefreshToken:
        token = super().get_token(user)
        token["role"] = user.role
        return token


class PalletSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pallet
        fields = ["id", "pallet_number", "barcode", "item_name", "quantity"]


class LocationSerializer(serializers.ModelSerializer):
    pallet = PalletSerializer(read_only=True, allow_null=True)
    is_occupied = serializers.SerializerMethodField()

    class Meta:
        model = Location
        fields = [
            "grid_id",
            "row",
            "col",
            "is_transfer_point",
            "is_occupied",
            "pallet",
        ]

    def get_is_occupied(self, obj:Location)->bool:
        return obj.is_occupied
