from rest_framework.permissions import BasePermission

from .models import UserRole


class IsAdminRole(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and (user.role == UserRole.ADMIN or user.is_superuser))


class IsStaffOrAdmin(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.role in (UserRole.SUPPORT, UserRole.FUNCTIONAL, UserRole.ADMIN) or user.is_superuser)
        )
