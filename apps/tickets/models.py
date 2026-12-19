import random
from django.conf import settings
from django.db import models


class ERPModule(models.TextChoices):
    FINANCE = "finance", "Finance"
    INVENTORY = "inventory", "Inventory"
    SALES = "sales", "Sales"
    PROCUREMENT = "procurement", "Procurement"
    HR_PAYROLL = "hr_payroll", "HR & Payroll"
    OTHER = "other", "Other"


class TicketPriority(models.TextChoices):
    P1 = "P1", "P1 - Critical"
    P2 = "P2", "P2 - High"
    P3 = "P3", "P3 - Medium"
    P4 = "P4", "P4 - Low"


class TicketStatus(models.TextChoices):
    OPEN = "open", "Open"
    AI_ANALYZED = "ai_analyzed", "AI Analyzed"
    SUGGESTED_TO_CLIENT = "suggested_to_client", "AI Suggestion Provided"
    AWAITING_CLIENT_INFO = "awaiting_client_info", "Awaiting Client Info"
    IN_SUPPORT_REVIEW = "in_support_review", "In Support Review"
    ASSIGNED_TO_SUPPORT = "assigned_to_support", "Assigned to Support"
    ESCALATED_TO_DEVELOPER = "escalated_to_developer", "Escalated to Developer"
    TECH_IN_PROGRESS = "tech_in_progress", "Technical Investigation"
    TECH_COMPLETED = "tech_completed", "Technical Work Completed"
    AWAITING_CLIENT_CONFIRMATION = "awaiting_client_confirmation", "Awaiting Confirmation"
    RESOLVED = "resolved", "Resolved"
    CLOSED = "closed", "Closed"
    REOPENED = "reopened", "Reopened"


class VisibilityType(models.TextChoices):
    DIRECT = "direct", "Direct"
    TECHNICAL_RESTRICTED = "technical_restricted", "Technical Restricted"
    MANUAL = "manual", "Manual"


class CommentType(models.TextChoices):
    PUBLIC = "public", "Public"
    CLARIFICATION_REQUEST = "clarification_request", "Clarification Request"
    INTERNAL_SUPPORT = "internal_support", "Internal Support Note"
    DEVELOPER_PRIVATE = "developer_private", "Developer Private Note"


def generate_ticket_id() -> str:
    """Generate a unique ticket ID matching ^T-[0-9]{4,6}$ outside past_tickets T-10xxx range."""
    for _ in range(50):
        candidate = f"T-{random.randint(20000, 99999)}"
        if not Ticket.objects.filter(ticket_id=candidate).exists():
            return candidate
    return f"T-{random.randint(100000, 999999)}"


class KnowledgeSource(models.Model):
    class SourceType(models.TextChoices):
        TICKET = "ticket", "Historical Ticket"
        MODULE_NOTE = "module_note", "Module Note"

    source_id = models.CharField(max_length=64, unique=True, db_index=True)
    source_type = models.CharField(max_length=20, choices=SourceType.choices, db_index=True)
    module = models.CharField(max_length=32, blank=True, default="", db_index=True)
    title = models.CharField(max_length=255)
    content_preview = models.TextField(blank=True, default="")
    error_codes = models.JSONField(default=list, blank=True)
    config_keys = models.JSONField(default=list, blank=True)
    resolved_by_role = models.CharField(max_length=32, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["source_type", "source_id"]

    def __str__(self) -> str:
        return f"{self.source_id} ({self.source_type})"


class Ticket(models.Model):
    ticket_id = models.CharField(max_length=20, unique=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_tickets",
    )
    client_code = models.CharField(max_length=32, blank=True, default="")
    priority = models.CharField(
        max_length=5,
        choices=TicketPriority.choices,
        default=TicketPriority.P3,
        db_index=True,
    )
    selected_module = models.CharField(
        max_length=32,
        choices=ERPModule.choices,
        null=True,
        blank=True,
    )
    predicted_module = models.CharField(
        max_length=32,
        choices=ERPModule.choices,
        null=True,
        blank=True,
        db_index=True,
    )
    subject = models.CharField(max_length=255)
    description = models.TextField()
    attachments_text = models.TextField(null=True, blank=True)
    status = models.CharField(
        max_length=40,
        choices=TicketStatus.choices,
        default=TicketStatus.OPEN,
        db_index=True,
    )
    assigned_support = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="support_tickets",
    )
    assigned_developer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="developer_tickets",
    )
    support_resolution_note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "priority"]),
            models.Index(fields=["created_by", "status"]),
            models.Index(fields=["assigned_developer", "status"]),
            models.Index(fields=["assigned_support", "status"]),
        ]

    def save(self, *args, **kwargs):
        if not self.ticket_id:
            self.ticket_id = generate_ticket_id()
        if not self.client_code and self.created_by_id:
            self.client_code = getattr(self.created_by, "client_code", "") or f"C-{self.created_by_id:03d}"
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.ticket_id}: {self.subject}"

    def to_ai_input(self) -> dict:
        """Build the exact dictionary matching data/schema/ticket_input.schema.json."""
        return {
            "ticket_id": self.ticket_id,
            "created_at": (self.created_at.isoformat() if self.created_at else ""),
            "client_id": self.client_code or f"C-{self.created_by_id:03d}",
            "priority": self.priority,
            "module": self.selected_module or None,
            "subject": self.subject,
            "description": self.description,
            "attachments_text": self.attachments_text or None,
        }


class TicketAnalysis(models.Model):
    ticket = models.OneToOneField(
        Ticket,
        on_delete=models.CASCADE,
        related_name="analysis",
    )
    solvable_by_ai_value = models.BooleanField(default=False)
    solvable_by_ai_confidence = models.FloatField(default=0.0)
    solvable_by_ai_reason = models.CharField(max_length=400, default="")
    is_clear = models.BooleanField(default=True)
    missing_information = models.JSONField(default=list, blank=True)
    suggested_rewrite = models.TextField(null=True, blank=True)
    predicted_module = models.CharField(max_length=32, choices=ERPModule.choices, default=ERPModule.OTHER)
    requires_technical_team = models.BooleanField(default=False)
    visibility = models.CharField(max_length=32, choices=VisibilityType.choices, default=VisibilityType.MANUAL)

    # Safe non-technical solution (never contains private developer fix)
    solution_summary = models.TextField(blank=True, default="")
    solution_steps = models.JSONField(default=list, blank=True)
    solution_audience = models.CharField(max_length=20, blank=True, default="client")
    has_solution = models.BooleanField(default=False)

    # RESTRICTED developer-only solution (never serialized except to exact assigned developer)
    technical_root_cause_hypothesis = models.TextField(blank=True, default="")
    technical_fix_steps = models.JSONField(default=list, blank=True)
    technical_affected_components = models.JSONField(default=list, blank=True)
    has_technical_solution = models.BooleanField(default=False)
    tech_work_completed = models.BooleanField(default=False)
    tech_completed_note = models.TextField(blank=True, default="")

    citations = models.JSONField(default=list, blank=True)
    similar_ticket_ids = models.JSONField(default=list, blank=True)
    confidence = models.FloatField(default=0.0)

    # Telemetry
    latency_ms = models.FloatField(default=0.0)
    input_tokens = models.IntegerField(default=0)
    output_tokens = models.IntegerField(default=0)
    cost_usd = models.FloatField(default=0.0)
    model = models.CharField(max_length=100, default="none")

    is_fallback = models.BooleanField(default=False)
    error_message = models.TextField(blank=True, default="")
    support_decision = models.CharField(max_length=20, blank=True, default="")  # accepted, edited, rejected
    analyzed_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Analysis for {self.ticket.ticket_id} ({self.visibility})"

    def to_prediction_dict(self) -> dict:
        """Reconstruct a full schema-compliant prediction dict (server-side only)."""
        solution = None
        if self.visibility != VisibilityType.MANUAL and self.has_solution:
            solution = {
                "summary": self.solution_summary,
                "steps": self.solution_steps or [],
                "audience": self.solution_audience or "client",
            }
        technical_solution = None
        if self.requires_technical_team and self.has_technical_solution:
            technical_solution = {
                "root_cause_hypothesis": self.technical_root_cause_hypothesis,
                "fix_steps": self.technical_fix_steps or [],
                "affected_components": self.technical_affected_components or [],
            }
        return {
            "ticket_id": self.ticket.ticket_id,
            "solvable_by_ai": {
                "value": self.solvable_by_ai_value,
                "confidence": self.solvable_by_ai_confidence,
                "reason": self.solvable_by_ai_reason,
            },
            "clarity": {
                "is_clear": self.is_clear,
                "missing_information": self.missing_information or [],
                "suggested_rewrite": self.suggested_rewrite,
            },
            "classification": {
                "module": self.predicted_module,
            },
            "requires_technical_team": self.requires_technical_team,
            "visibility": self.visibility,
            "solution": solution,
            "technical_solution": technical_solution,
            "citations": self.citations or [],
            "similar_ticket_ids": self.similar_ticket_ids or [],
            "confidence": self.confidence,
            "telemetry": {
                "latency_ms": self.latency_ms,
                "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens,
                "cost_usd": self.cost_usd,
                "model": self.model,
            },
        }


class TicketAssignment(models.Model):
    class AssignmentRole(models.TextChoices):
        SUPPORT = "support", "Support"
        FUNCTIONAL = "functional", "Functional"
        DEVELOPER = "developer", "Developer"

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="assignments")
    role_type = models.CharField(max_length=20, choices=AssignmentRole.choices)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ticket_assignments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assignments_made",
    )
    notes = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.ticket.ticket_id} -> {self.assigned_to.username} ({self.role_type})"


class TicketComment(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    comment_type = models.CharField(
        max_length=32,
        choices=CommentType.choices,
        default=CommentType.PUBLIC,
        db_index=True,
    )
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Comment on {self.ticket.ticket_id} by {self.author.username} ({self.comment_type})"


class TicketStatusHistory(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="status_history")
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    from_status = models.CharField(max_length=40, blank=True, default="")
    to_status = models.CharField(max_length=40)
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.ticket.ticket_id}: {self.from_status} -> {self.to_status}"
