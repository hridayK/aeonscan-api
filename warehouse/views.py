from django.http import HttpRequest, JsonResponse
from rest_framework_simplejwt.views import TokenObtainPairView

from warehouse.serializers import CustomTokenObtainPairSerializer


def health(request:HttpRequest)->JsonResponse:
    """Return 200 for readiness checks. No authentication is required."""
    return JsonResponse({"status": "ok"})


class LoginView(TokenObtainPairView):
    """Return access and refresh tokens for valid credentials."""

    serializer_class = CustomTokenObtainPairSerializer
