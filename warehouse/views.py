from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q, QuerySet
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from warehouse.models import (
    Location,
    OccupancyHistory,
    Pallet,
    PalletEvent,
    Shuttle,
    User,
)
from warehouse.permissions import IsAdmin, IsAdminOrAuditor, IsAdminOrTechnician
from warehouse.reservations import (
    ReservationConflict,
    clear as clear_reservation,
    grid_lock,
    held_by_other,
    release as release_reservation,
    reserve as reserve_location,
)
from warehouse.serializers import (
    CustomTokenObtainPairSerializer,
    LoadPalletSerializer,
    LocationSerializer,
    PalletEventSerializer,
    PalletSerializer,
    ShuttleSerializer,
    UnloadPalletSerializer,
    UserCreateSerializer,
    UserSerializer,
)
from warehouse.services import generate_pallet_number, update_today_history


REFRESH_COOKIE_NAME:str = "refresh_token"
AUTH_COOKIE_PATH:str = "/api/auth/"


def _set_refresh_cookie(response:Response, token:str)->None:
    """Attach the refresh token as an HttpOnly cookie to the response."""
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        token,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        path=AUTH_COOKIE_PATH,
    )


def health(request:HttpRequest)->JsonResponse:
    """Return 200 for readiness checks. No authentication is required."""
    return JsonResponse({"status": "ok"})


class LoginView(TokenObtainPairView):
    """Authenticate and issue an access token + an HttpOnly refresh cookie."""

    serializer_class = CustomTokenObtainPairSerializer

    def post(self, request:Request, *args:object, **kwargs:object)->Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access:str = str(serializer.validated_data["access"])
        refresh:str = str(serializer.validated_data["refresh"])
        response = Response({"access": access})
        _set_refresh_cookie(response, refresh)
        return response


class CookieTokenRefreshView(APIView):
    """Exchange the HttpOnly refresh cookie for a new access token."""

    authentication_classes = []
    permission_classes = []

    def post(self, request:Request)->Response:
        refresh_token:str|None = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if not refresh_token:
            return Response(
                {"detail": "Refresh token missing."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = TokenRefreshSerializer(data={"refresh": refresh_token})
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError:
            return Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        data = serializer.validated_data
        response = Response({"access": data["access"]})
        if "refresh" in data:
            _set_refresh_cookie(response, data["refresh"])
        return response


class LogoutView(APIView):
    """Blacklist the refresh token and clear its cookie."""

    authentication_classes = []
    permission_classes = []

    def post(self, request:Request)->Response:
        refresh_token:str|None = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if refresh_token:
            try:
                RefreshToken(refresh_token).blacklist()
            except (TokenError, AttributeError):
                pass
        response = Response({"detail": "Logged out."})
        response.delete_cookie(REFRESH_COOKIE_NAME, path=AUTH_COOKIE_PATH)
        return response


class UserAccessView(APIView):
    """Return the current user's live identity, role and active state."""

    permission_classes = [IsAuthenticated]

    def get(self, request:Request)->Response:
        user = request.user
        return Response({
            "user_id": user.pk,
            "username": user.username,
            "role": user.role,
            "is_active": user.is_active,
        })


class LocationListView(generics.ListAPIView):
    """Return all 25 locations with nested pallet details."""

    serializer_class = LocationSerializer

    def get_queryset(self)->QuerySet[Location]:
        return Location.objects.select_related("pallet").order_by("row", "col")


def _storage_location(grid_id: str) -> Location | None:
    """Look up a real storage cell (A1 is never a storage cell)."""
    return Location.objects.filter(
        grid_id=grid_id.strip().upper(), is_transfer_point=False
    ).first()


def _conflict_response(reservation:object)->Response:
    """Build the 409 body shared by reserve/load/unload."""
    return Response(
        {
            "detail": f"Location is reserved by {reservation.username}.",
            "reserved_by": reservation.username,
            "expires_in": reservation.seconds_left,
        },
        status=status.HTTP_409_CONFLICT,
    )


class ReserveLocationView(APIView):
    """Hold a storage cell for up to a minute so nobody else can claim it."""

    permission_classes = [IsAdminOrTechnician]

    def post(self, request:Request, grid_id:str)->Response:
        grid_id = grid_id.strip().upper()
        if _storage_location(grid_id) is None:
            return Response(
                {"detail": "Invalid location."}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            reservation = reserve_location(grid_id, request.user)
        except ReservationConflict as exc:
            return _conflict_response(exc.reservation)
        return Response(
            {"detail": "Location reserved.", "expires_in": reservation.seconds_left},
            status=status.HTTP_200_OK,
        )


class ReleaseLocationView(APIView):
    """Release a reservation held by the caller (idempotent)."""

    permission_classes = [IsAdminOrTechnician]

    def post(self, request:Request, grid_id:str)->Response:
        release_reservation(grid_id.strip().upper(), request.user.id)
        return Response({"detail": "Reservation released."}, status=status.HTTP_200_OK)


class LoadPalletView(APIView):
    """Load a pallet into a free storage location."""

    permission_classes = [IsAdminOrTechnician]

    def post(self, request:Request)->Response:
        serializer = LoadPalletSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        destination:str = data["destination_grid_id"]

        with grid_lock(destination):
            conflict = held_by_other(destination, request.user.id)
            if conflict:
                return _conflict_response(conflict)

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
                    pallet_number:str = (
                        provided if provided else generate_pallet_number()
                    )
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
            except OperationalError:
                # SQLite uses coarse write locks; a concurrent writer can win.
                return Response(
                    {"detail": "Warehouse is busy, please retry."},
                    status=status.HTTP_409_CONFLICT,
                )

            clear_reservation(destination)  # successful load consumes the lease
        return Response(PalletSerializer(pallet).data, status=status.HTTP_201_CREATED)


class UnloadPalletView(APIView):
    """Unload a pallet and free its storage location."""

    permission_classes = [IsAdminOrTechnician]

    def post(self, request:Request)->Response:
        serializer = UnloadPalletSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        grid_id:str = serializer.validated_data["location_grid_id"]

        with grid_lock(grid_id):
            conflict = held_by_other(grid_id, request.user.id)
            if conflict:
                return _conflict_response(conflict)

            try:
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
            except OperationalError:
                return Response(
                    {"detail": "Warehouse is busy, please retry."},
                    status=status.HTTP_409_CONFLICT,
                )

            clear_reservation(grid_id)  # successful unload consumes the lease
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
        capacity:int = Location.objects.filter(is_transfer_point=False).count()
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
        user:str = (self.request.query_params.get("user") or "").strip()
        date_from:str = (self.request.query_params.get("date_from") or "").strip()
        date_to:str = (self.request.query_params.get("date_to") or "").strip()

        if action:
            queryset = queryset.filter(action=action)
        if locations:
            queryset = queryset.filter(location_grid_id__in=locations)
        if search:
            queryset = queryset.filter(
                Q(pallet_number__icontains=search)
                | Q(performed_by__username__icontains=search)
            )
        if user:
            queryset = queryset.filter(performed_by__username__icontains=user)
        if date_from:
            try:
                queryset = queryset.filter(
                    timestamp__date__gte=date.fromisoformat(date_from)
                )
            except ValueError:
                pass
        if date_to:
            try:
                queryset = queryset.filter(
                    timestamp__date__lte=date.fromisoformat(date_to)
                )
            except ValueError:
                pass

        return queryset


class UserListView(APIView):
    """List and create users (admin only)."""

    permission_classes = [IsAdmin]

    def get(self, request:Request)->Response:
        users = User.objects.order_by("username")
        return Response(UserSerializer(users, many=True).data)

    def post(self, request:Request)->Response:
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = User.objects.create_user(
            username=data["username"],
            password=data["password"],
            role=data["role"],
        )
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(APIView):
    """Update a user's role or password (admin only)."""

    permission_classes = [IsAdmin]

    def patch(self, request:Request, pk:int)->Response:
        user:User|None = User.objects.filter(pk=pk).first()
        if user is None:
            return Response(
                {"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND
            )
        role:str = (request.data.get("role") or "").strip()
        password:str = (request.data.get("password") or "").strip()
        if role:
            if role not in User.Role.values:
                return Response(
                    {"detail": "Invalid role."}, status=status.HTTP_400_BAD_REQUEST
                )
            user.role = role
        if password:
            try:
                validate_password(password, user)
            except DjangoValidationError as exc:
                return Response(
                    {"detail": "; ".join(exc.messages)},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            user.set_password(password)
        user.save()
        return Response(UserSerializer(user).data)


class UserDeactivateView(APIView):
    """Deactivate or reactivate a user (admin only)."""

    permission_classes = [IsAdmin]

    def post(self, request:Request, pk:int)->Response:
        user:User|None = User.objects.filter(pk=pk).first()
        if user is None:
            return Response(
                {"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND
            )
        if user.id == request.user.id:
            return Response(
                {"detail": "You cannot deactivate your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.is_active = not user.is_active
        user.save()
        return Response(UserSerializer(user).data)
