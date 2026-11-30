from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from warehouse.models import Location, OccupancyHistory, Pallet, PalletEvent, Shuttle
from warehouse.permissions import IsAdminOrAuditor, IsAdminOrTechnician
from warehouse.serializers import (
    CustomTokenObtainPairSerializer,
    LoadPalletSerializer,
    LocationSerializer,
    PalletEventSerializer,
    PalletSerializer,
    ShuttleSerializer,
    UnloadPalletSerializer,
)
from warehouse.services import generate_pallet_number, update_today_history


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


class LoadPalletView(APIView):
    """Load a pallet into a free storage location."""

    permission_classes = [IsAdminOrTechnician]

    def post(self, request:Request)->Response:
        serializer = LoadPalletSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        destination:str = data["destination_grid_id"]

        try:
            with transaction.atomic():
                location = (
                    Location.objects.select_for_update()
                    .filter(grid_id=destination, is_transfer_point=False)
                    .first()
                )
                if location is None:
                    return Response(
                        {"detail": "Invalid destination."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if hasattr(location, "pallet"):
                    return Response(
                        {"detail": "Location is already occupied."},
                        status=status.HTTP_409_CONFLICT,
                    )
                provided:str = (data.get("pallet_number") or "").strip()
                pallet_number:str = provided if provided else generate_pallet_number()
                pallet = Pallet.objects.create(
                    pallet_number=pallet_number,
                    barcode=data["barcode"],
                    item_name=data["item_name"],
                    quantity=data["quantity"],
                    location=location,
                    loaded_by=request.user,
                )
                PalletEvent.objects.create(
                    action=PalletEvent.Action.LOADED,
                    pallet_number=pallet.pallet_number,
                    location_grid_id=location.grid_id,
                    performed_by=request.user,
                )
                update_today_history()
        except IntegrityError:
            return Response(
                {"detail": "Location was taken by another user."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(PalletSerializer(pallet).data, status=status.HTTP_201_CREATED)


class UnloadPalletView(APIView):
    """Unload a pallet and free its storage location."""

    permission_classes = [IsAdminOrTechnician]

    def post(self, request:Request)->Response:
        serializer = UnloadPalletSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        grid_id:str = serializer.validated_data["location_grid_id"]

        with transaction.atomic():
            location = (
                Location.objects.select_for_update()
                .filter(grid_id=grid_id, is_transfer_point=False)
                .first()
            )
            if location is None:
                return Response(
                    {"detail": "Invalid location."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            pallet = Pallet.objects.filter(location=location).first()
            if pallet is None:
                return Response(
                    {"detail": "Location is already empty."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            pallet_number:str = pallet.pallet_number
            pallet.delete()
            PalletEvent.objects.create(
                action=PalletEvent.Action.UNLOADED,
                pallet_number=pallet_number,
                location_grid_id=grid_id,
                performed_by=request.user,
            )
            update_today_history()

        return Response({"detail": "Pallet unloaded."}, status=status.HTTP_200_OK)


class ShuttleStatusView(APIView):
    """Return the single shuttle's identifier, status, and battery level."""

    permission_classes = [IsAuthenticated]

    def get(self, request:Request)->Response:
        shuttle:Shuttle|None = Shuttle.objects.first()
        if shuttle is None:
            return Response(
                {"detail": "No shuttle is configured."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ShuttleSerializer(shuttle).data)


class StatsView(APIView):
    """Return current occupancy and the 7-day history for the dashboard."""

    permission_classes = [IsAdminOrAuditor]

    def get(self, request:Request)->Response:
        occupied:int = Pallet.objects.count()
        capacity:int = 24
        today:date = timezone.localdate()

        # Keep today's snapshot consistent with the live pallet count.
        update_today_history()

        rows:dict[date, OccupancyHistory] = {
            row.date: row
            for row in OccupancyHistory.objects.filter(date__gte=today - timedelta(days=6))
        }
        history:list[dict[str, str|int]] = []
        for offset in range(6, -1, -1):
            day:date = today - timedelta(days=offset)
            row:OccupancyHistory|None = rows.get(day)
            count:int = row.occupied_count if row is not None else 0
            history.append(
                {
                    "date": day.isoformat(),
                    "occupied_count": count,
                    "free_count": capacity - count,
                }
            )

        return Response(
            {
                "current_occupied": occupied,
                "current_free": capacity - occupied,
                "capacity": capacity,
                "history": history,
            }
        )


class PalletEventListView(generics.ListAPIView):
    """Return the load/unload audit trail, newest first, with optional filters."""

    permission_classes = [IsAdminOrAuditor]
    serializer_class = PalletEventSerializer

    def get_queryset(self)->QuerySet[PalletEvent]:
        queryset = (
            PalletEvent.objects.select_related("performed_by").order_by("-timestamp")
        )
        action:str = (self.request.query_params.get("action") or "").strip().upper()
        locations:list[str] = [
            value.strip().upper()
            for value in self.request.query_params.getlist("location")
            if value.strip()
        ]
        search:str = (self.request.query_params.get("search") or "").strip()

        if action:
            queryset = queryset.filter(action=action)
        if locations:
            queryset = queryset.filter(location_grid_id__in=locations)
        if search:
            queryset = queryset.filter(
                Q(pallet_number__icontains=search)
                | Q(performed_by__username__icontains=search)
            )

        return queryset
