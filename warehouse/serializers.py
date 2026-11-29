from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from warehouse.models import User


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Add the user's role to the JWT payload."""

    @classmethod
    def get_token(cls, user:User)->RefreshToken:
        token = super().get_token(user)
        token["role"] = user.role
        return token
