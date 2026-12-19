from django.contrib.auth.models import AbstractUser
from django.db import models


class UserRole(models.TextChoices):
    ADMIN = "admin", "Admin"
    CLIENT = "client", "Client"
    SUPPORT = "support", "Support Staff"
    FUNCTIONAL = "functional", "Functional Staff"
    DEVELOPER = "developer", "Developer"


class CustomUser(AbstractUser):
    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.CLIENT,
        db_index=True,
    )
    email = models.EmailField(unique=True)
    department = models.CharField(max_length=80, blank=True, default="")
    client_code = models.CharField(max_length=32, blank=True, default="")
    developer_code = models.CharField(max_length=32, blank=True, default="")
    phone = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["username"]

    def __str__(self) -> str:
        return f"{self.get_full_name() or self.username} ({self.role})"

    @property
    def is_admin_role(self) -> bool:
        return self.role == UserRole.ADMIN or self.is_superuser

    @property
    def is_client_role(self) -> bool:
        return self.role == UserRole.CLIENT

    @property
    def is_support_role(self) -> bool:
        return self.role == UserRole.SUPPORT

    @property
    def is_functional_role(self) -> bool:
        return self.role == UserRole.FUNCTIONAL

    @property
    def is_developer_role(self) -> bool:
        return self.role == UserRole.DEVELOPER

    @property
    def is_support_team(self) -> bool:
        return self.role in (UserRole.SUPPORT, UserRole.FUNCTIONAL)

    @property
    def display_name(self) -> str:
        full = self.get_full_name().strip()
        return full if full else self.username

    @property
    def role_code(self) -> str:
        """Stable identifier used in assignment/CLI role views."""
        if self.role == UserRole.DEVELOPER and self.developer_code:
            return self.developer_code
        if self.role == UserRole.CLIENT and self.client_code:
            return self.client_code
        return self.username
