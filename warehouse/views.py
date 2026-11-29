from django.db.models import QuerySet
from django.http import HttpRequest, JsonResponse
from rest_framework import generics
from rest_framework_simplejwt.views import TokenObtainPairView

from warehouse.models import Location
from warehouse.serializers import CustomTokenObtainPairSerializer, LocationSerializer


def health(request:HttpRequest)->JsonResponse:
    """Return 200 for readiness checks. No authentication is required."""
    return JsonResponse({"status": "ok"})


class LoginView(TokenObtainPairView):
    """Return access and refresh tokens for valid credentials."""

    serializer_class = CustomTokenObtainPairSerializer


class LocationListView(generics.ListAPIView):
    """Return all 25 locations with nested pallet details."""

    serializer_class = LocationSerializer

    def get_queryset(self)->QuerySet[Location]:
        return Location.objects.select_related("pallet").order_by("row", "col")
