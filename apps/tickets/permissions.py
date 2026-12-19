"""Object-level DRF permissions enforcing role access and developer privacy (R5)."""
from rest_framework.permissions import BasePermission

from apps.accounts.models import UserRole
from solution.security import can_view_technical_solution


def get_assigned_developer_id(ticket) -> str:
    dev = getattr(ticket, "assigned_developer", None)
    if dev is None:
        return ""
    return dev.role_code or dev.username


def is_exact_assigned_developer(user, ticket) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.role != UserRole.DEVELOPER:
        return False
    if ticket.assigned_developer_id is None or ticket.assigned_developer_id != user.id:
        return False
    return can_view_technical_solution(
        role=user.role,
        user_id=user.role_code or user.username,
        assigned_to=get_assigned_developer_id(ticket),
    )


def can_view_ticket(user, ticket) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.role == UserRole.ADMIN or user.is_superuser:
        return True
    if user.role in (UserRole.SUPPORT, UserRole.FUNCTIONAL):
        return True
    if user.role == UserRole.CLIENT:
        return ticket.created_by_id == user.id
    if user.role == UserRole.DEVELOPER:
        return ticket.assigned_developer_id == user.id
    return False


class CanAccessTicket(BasePermission):
    def has_object_permission(self, request, view, obj):
        return can_view_ticket(request.user, obj)


class IsSupportFunctionalOrAdmin(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.role in (UserRole.SUPPORT, UserRole.FUNCTIONAL, UserRole.ADMIN) or user.is_superuser)
        )


class IsAssignedDeveloperOnly(BasePermission):
    """Strictly restricts developer-only actions & private fixes to the exact assigned developer."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == UserRole.DEVELOPER)

    def has_object_permission(self, request, view, obj):
        return is_exact_assigned_developer(request.user, obj)
