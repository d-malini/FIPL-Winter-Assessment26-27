from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    ticket_id = serializers.CharField(source="ticket.ticket_id", read_only=True, default=None)

    class Meta:
        model = Notification
        fields = [
            "id",
            "ticket_id",
            "event_type",
            "title",
            "message",
            "is_read",
            "created_at",
        ]
        read_only_fields = fields
