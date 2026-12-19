from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "event_type", "title", "ticket", "is_read", "created_at")
    list_filter = ("event_type", "is_read")
