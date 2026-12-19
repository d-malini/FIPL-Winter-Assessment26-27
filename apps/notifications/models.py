from django.conf import settings
from django.db import models


class NotificationEvent(models.TextChoices):
    TICKET_CREATED = "ticket_created", "Ticket Created"
    AI_ANALYSIS_COMPLETED = "ai_analysis_completed", "AI Analysis Completed"
    AI_SOLUTION_SUGGESTED = "ai_solution_suggested", "AI Solution Suggested"
    MORE_INFO_REQUESTED = "more_info_requested", "Additional Information Requested"
    ESCALATED_TO_SUPPORT = "escalated_to_support", "Escalated to Support"
    ASSIGNED_TO_SUPPORT = "assigned_to_support", "Assigned to Support"
    ESCALATED_TO_DEVELOPER = "escalated_to_developer", "Escalated to Developer"
    DEVELOPER_ASSIGNED = "developer_assigned", "Developer Assigned"
    TECH_WORK_COMPLETED = "tech_work_completed", "Technical Work Completed"
    TICKET_RESOLVED = "ticket_resolved", "Ticket Resolved"
    TICKET_REOPENED = "ticket_reopened", "Ticket Reopened"


class Notification(models.Model):
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        db_index=True,
    )
    ticket = models.ForeignKey(
        "tickets.Ticket",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    event_type = models.CharField(max_length=40, choices=NotificationEvent.choices, db_index=True)
    title = models.CharField(max_length=160)
    message = models.TextField()
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"[{self.recipient.username}] {self.title}"
