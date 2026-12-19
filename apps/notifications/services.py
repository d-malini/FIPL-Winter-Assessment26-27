"""Notification creation helpers. Never include private technical fixes in notification messages."""
from typing import Iterable

from apps.accounts.models import CustomUser, UserRole
from .models import Notification


def notify_users(
    recipients: Iterable[CustomUser],
    *,
    ticket=None,
    event_type: str,
    title: str,
    message: str,
) -> list[Notification]:
    seen_ids = set()
    created: list[Notification] = []
    for user in recipients:
        if user is None or not getattr(user, "is_active", True):
            continue
        if user.id in seen_ids:
            continue
        seen_ids.add(user.id)
        created.append(
            Notification.objects.create(
                recipient=user,
                ticket=ticket,
                event_type=event_type,
                title=title[:160],
                message=message,
            )
        )
    return created


def notify_support_team(*, ticket, event_type: str, title: str, message: str) -> list[Notification]:
    staff = CustomUser.objects.filter(
        is_active=True,
        role__in=[UserRole.SUPPORT, UserRole.FUNCTIONAL],
    )
    return notify_users(staff, ticket=ticket, event_type=event_type, title=title, message=message)
