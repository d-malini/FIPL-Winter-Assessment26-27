"""DRF serializers with strict role-based omission of private developer solutions (R5)."""
from rest_framework import serializers

from apps.accounts.models import UserRole
from apps.accounts.serializers import UserSummarySerializer
from solution.security import filter_prediction_for_viewer

from .models import (
    CommentType,
    ERPModule,
    KnowledgeSource,
    Ticket,
    TicketAnalysis,
    TicketAssignment,
    TicketComment,
    TicketPriority,
    TicketStatus,
    TicketStatusHistory,
)
from .permissions import get_assigned_developer_id, is_exact_assigned_developer


class TicketAnalysisSerializer(serializers.Serializer):
    """Projects TicketAnalysis strictly through solution.security.filter_prediction_for_viewer."""

    def to_representation(self, instance: TicketAnalysis) -> dict:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        ticket = instance.ticket
        role = user.role if (user and user.is_authenticated) else "client"
        user_code = (user.role_code or user.username) if (user and user.is_authenticated) else ""
        assigned_code = get_assigned_developer_id(ticket)

        prediction = instance.to_prediction_dict()
        # Use role="admin" strictly so filter_prediction_for_viewer strips technical_solution
        projected = filter_prediction_for_viewer(
            prediction,
            role=role,
            user_id=user_code,
            assigned_to=assigned_code,
        )
        projected["is_fallback"] = instance.is_fallback
        projected["error_message"] = instance.error_message
        projected["support_decision"] = instance.support_decision
        projected["tech_work_completed"] = instance.tech_work_completed
        projected["analyzed_at"] = instance.analyzed_at.isoformat() if instance.analyzed_at else None

        # Telemetry visible to staff/dev/admin; omitted or minimal for clients
        if role in (UserRole.SUPPORT, UserRole.FUNCTIONAL, UserRole.DEVELOPER, UserRole.ADMIN):
            projected["telemetry"] = prediction["telemetry"]

        # Extra safety check: only the exact assigned developer may see private fields
        if is_exact_assigned_developer(user, ticket):
            projected["tech_completed_note"] = instance.tech_completed_note
        else:
            projected.pop("technical_solution", None)
            projected.pop("tech_completed_note", None)
        return projected


class TicketStatusHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = TicketStatusHistory
        fields = ["id", "from_status", "to_status", "note", "changed_by_name", "created_at"]

    def get_changed_by_name(self, obj: TicketStatusHistory) -> str:
        return obj.changed_by.display_name if obj.changed_by else "System"


class TicketAssignmentSerializer(serializers.ModelSerializer):
    assigned_to = UserSummarySerializer(read_only=True)
    assigned_by_name = serializers.SerializerMethodField()

    class Meta:
        model = TicketAssignment
        fields = ["id", "role_type", "assigned_to", "assigned_by_name", "notes", "is_active", "created_at"]

    def get_assigned_by_name(self, obj: TicketAssignment) -> str:
        return obj.assigned_by.display_name if obj.assigned_by else "System"


class TicketCommentSerializer(serializers.ModelSerializer):
    author = UserSummarySerializer(read_only=True)

    class Meta:
        model = TicketComment
        fields = ["id", "author", "comment_type", "body", "created_at"]
        read_only_fields = ["id", "author", "created_at"]


class TicketCommentCreateSerializer(serializers.Serializer):
    body = serializers.CharField(min_length=1, max_length=4000)
    comment_type = serializers.ChoiceField(
        choices=CommentType.choices,
        default=CommentType.PUBLIC,
        required=False,
    )


class TicketListSerializer(serializers.ModelSerializer):
    created_by = UserSummarySerializer(read_only=True)
    assigned_support = UserSummarySerializer(read_only=True)
    assigned_developer = UserSummarySerializer(read_only=True)
    confidence = serializers.SerializerMethodField()
    visibility = serializers.SerializerMethodField()
    requires_technical_team = serializers.SerializerMethodField()
    is_clear = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            "id",
            "ticket_id",
            "subject",
            "priority",
            "selected_module",
            "predicted_module",
            "status",
            "created_by",
            "client_code",
            "assigned_support",
            "assigned_developer",
            "confidence",
            "visibility",
            "requires_technical_team",
            "is_clear",
            "created_at",
            "updated_at",
        ]

    def get_confidence(self, obj: Ticket):
        analysis = getattr(obj, "analysis", None)
        return analysis.confidence if analysis else None

    def get_visibility(self, obj: Ticket):
        analysis = getattr(obj, "analysis", None)
        return analysis.visibility if analysis else None

    def get_requires_technical_team(self, obj: Ticket):
        analysis = getattr(obj, "analysis", None)
        return analysis.requires_technical_team if analysis else False

    def get_is_clear(self, obj: Ticket):
        analysis = getattr(obj, "analysis", None)
        return analysis.is_clear if analysis else True


class TicketDetailSerializer(TicketListSerializer):
    analysis = serializers.SerializerMethodField()
    status_history = TicketStatusHistorySerializer(many=True, read_only=True)
    assignments = TicketAssignmentSerializer(many=True, read_only=True)
    comments = serializers.SerializerMethodField()
    can_view_technical_solution = serializers.SerializerMethodField()

    class Meta(TicketListSerializer.Meta):
        fields = TicketListSerializer.Meta.fields + [
            "description",
            "attachments_text",
            "support_resolution_note",
            "resolved_at",
            "closed_at",
            "analysis",
            "status_history",
            "assignments",
            "comments",
            "can_view_technical_solution",
        ]

    def get_analysis(self, obj: Ticket):
        analysis = getattr(obj, "analysis", None)
        if not analysis:
            return None
        return TicketAnalysisSerializer(analysis, context=self.context).data

    def get_can_view_technical_solution(self, obj: Ticket) -> bool:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return is_exact_assigned_developer(user, obj)

    def get_comments(self, obj: Ticket):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        qs = obj.comments.select_related("author").all()
        if not user or not user.is_authenticated:
            return []
        if user.role == UserRole.CLIENT:
            qs = qs.filter(comment_type__in=[CommentType.PUBLIC, CommentType.CLARIFICATION_REQUEST])
        elif is_exact_assigned_developer(user, obj):
            # Exact assigned developer sees all comments on this ticket
            pass
        else:
            # Support, functional, admin, and unassigned developers NEVER see developer_private comments
            qs = qs.exclude(comment_type=CommentType.DEVELOPER_PRIVATE)
        return TicketCommentSerializer(qs, many=True).data


class TicketCreateSerializer(serializers.Serializer):
    subject = serializers.CharField(max_length=255, min_length=3)
    description = serializers.CharField(min_length=3, max_length=10000)
    priority = serializers.ChoiceField(choices=TicketPriority.choices, default=TicketPriority.P3)
    selected_module = serializers.ChoiceField(
        choices=ERPModule.choices,
        allow_null=True,
        allow_blank=True,
        required=False,
    )
    attachments_text = serializers.CharField(allow_null=True, allow_blank=True, required=False, max_length=10000)
    run_ai_analysis = serializers.BooleanField(default=True, required=False)


class TicketAssignSerializer(serializers.Serializer):
    user_id = serializers.IntegerField()
    role_type = serializers.ChoiceField(choices=["support", "functional", "developer"])
    notes = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)


class TicketStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=TicketStatus.choices)
    note = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)


class TicketEscalateSerializer(serializers.Serializer):
    target = serializers.ChoiceField(choices=["support", "developer"])
    developer_id = serializers.IntegerField(required=False, allow_null=True)
    support_id = serializers.IntegerField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)


class SupportActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(
        choices=["accept_ai", "edit_solution", "reject_ai", "request_info", "resolve", "escalate_developer"]
    )
    note = serializers.CharField(required=False, allow_blank=True, default="", max_length=3000)
    solution_summary = serializers.CharField(required=False, allow_blank=True, default="", max_length=3000)
    solution_steps = serializers.ListField(
        child=serializers.CharField(max_length=1000),
        required=False,
        default=list,
    )
    developer_id = serializers.IntegerField(required=False, allow_null=True)


class DeveloperActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["start", "update_fix", "complete"])
    root_cause_hypothesis = serializers.CharField(required=False, allow_blank=True, default="", max_length=3000)
    fix_steps = serializers.ListField(
        child=serializers.CharField(max_length=1000),
        required=False,
        default=list,
    )
    affected_components = serializers.ListField(
        child=serializers.CharField(max_length=255),
        required=False,
        default=list,
    )
    completion_note = serializers.CharField(required=False, allow_blank=True, default="", max_length=2000)


class KnowledgeSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeSource
        fields = [
            "source_id",
            "source_type",
            "module",
            "title",
            "content_preview",
            "error_codes",
            "config_keys",
            "resolved_by_role",
        ]
