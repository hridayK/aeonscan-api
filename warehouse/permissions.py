from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from warehouse.models import User


class IsAdmin(BasePermission):
    """Allow access to ADMIN users only."""

    def has_permission(self, request:Request, view:APIView)->bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == User.Role.ADMIN
        )


class IsAdminOrTechnician(BasePermission):
    """Allow access to ADMIN and TECHNICIAN users."""

    def has_permission(self, request:Request, view:APIView)->bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in (User.Role.ADMIN, User.Role.TECHNICIAN)
        )


class IsAdminOrAuditor(BasePermission):
    """Allow access to ADMIN and AUDITOR users."""

    def has_permission(self, request:Request, view:APIView)->bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in (User.Role.ADMIN, User.Role.AUDITOR)
        )
