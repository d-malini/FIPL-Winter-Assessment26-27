from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "department", "client_code", "developer_code", "is_active")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = UserAdmin.fieldsets + (
        ("ERP Portal Role", {"fields": ("role", "department", "client_code", "developer_code", "phone")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("ERP Portal Role", {"fields": ("email", "role", "department", "client_code", "developer_code")}),
    )
