"""Versioned DRF views for /api/v1/ tickets, AI analysis, workflow, and dashboard stats."""
from django.db.models import Avg, Count, Q
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import CustomUser, UserRole
from .models import KnowledgeSource, Ticket, TicketAnalysis, TicketStatus
from .permissions import (
    CanAccessTicket,
    IsAssignedDeveloperOnly,
    IsSupportFunctionalOrAdmin,
    can_view_ticket,
    get_assigned_developer_id,
    is_exact_assigned_developer,
)
from .serializers import (
    DeveloperActionSerializer,
    KnowledgeSourceSerializer,
    SupportActionSerializer,
    TicketAnalysisSerializer,
    TicketAssignSerializer,
    TicketCommentCreateSerializer,
    TicketCommentSerializer,
    TicketCreateSerializer,
    TicketDetailSerializer,
    TicketEscalateSerializer,
    TicketListSerializer,
    TicketStatusHistorySerializer,
    TicketStatusUpdateSerializer,
)
from .services import (
    _record_status,
    add_comment,
    assign_user,
    client_update_resolution,
    create_ticket,
    perform_developer_action,
    perform_support_action,
    run_ai_analysis,
)


def _tickets_for_user(user: CustomUser):
    qs = Ticket.objects.select_related(
        "created_by", "assigned_support", "assigned_developer", "analysis"
    ).prefetch_related("status_history__changed_by", "assignments__assigned_to", "comments__author")
    if user.role == UserRole.ADMIN or user.is_superuser:
        return qs
    if user.role in (UserRole.SUPPORT, UserRole.FUNCTIONAL):
        return qs
    if user.role == UserRole.DEVELOPER:
        # Developers see ONLY tickets assigned to them
        return qs.filter(assigned_developer=user)
    # Clients see ONLY their own tickets
    return qs.filter(created_by=user)


class TicketViewSet(viewsets.ModelViewSet):
    lookup_field = "ticket_id"
    permission_classes = [permissions.IsAuthenticated, CanAccessTicket]
    filterset_fields = ["status", "priority", "predicted_module", "selected_module"]
    search_fields = ["ticket_id", "subject", "description", "client_code"]
    ordering_fields = ["created_at", "updated_at", "priority", "status"]

    def get_queryset(self):
        qs = _tickets_for_user(self.request.user)
        mine = self.request.query_params.get("mine")
        if mine in ("1", "true", "True"):
            if self.request.user.role in (UserRole.SUPPORT, UserRole.FUNCTIONAL):
                qs = qs.filter(assigned_support=self.request.user)
            elif self.request.user.role == UserRole.DEVELOPER:
                qs = qs.filter(assigned_developer=self.request.user)
            else:
                qs = qs.filter(created_by=self.request.user)
        return qs

    def get_serializer_class(self):
        if self.action == "list":
            return TicketListSerializer
        if self.action == "create":
            return TicketCreateSerializer
        return TicketDetailSerializer

    @extend_schema(request=TicketCreateSerializer, responses={201: TicketDetailSerializer})
    def create(self, request, *args, **kwargs):
        serializer = TicketCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ticket = create_ticket(request.user, serializer.validated_data)
        out = TicketDetailSerializer(ticket, context={"request": request}).data
        return Response(out, status=status.HTTP_201_CREATED)

    def retrieve(self, request, *args, **kwargs):
        ticket = self.get_object()
        if not can_view_ticket(request.user, ticket):
            raise PermissionDenied("You do not have permission to view this ticket.")
        return Response(TicketDetailSerializer(ticket, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="analyze")
    def analyze(self, request, ticket_id=None):
        ticket = self.get_object()
        if request.user.role == UserRole.CLIENT and ticket.created_by_id != request.user.id:
            raise PermissionDenied("Not authorized to analyze this ticket.")
        analysis = run_ai_analysis(ticket, actor=request.user, auto_route=False)
        return Response(TicketAnalysisSerializer(analysis, context={"request": request}).data)

    @action(detail=True, methods=["get"], url_path="solution")
    def solution(self, request, ticket_id=None):
        """Role-filtered AI solution endpoint (strictly omits technical_solution unless assigned dev)."""
        ticket = self.get_object()
        analysis = getattr(ticket, "analysis", None)
        if not analysis:
            return Response({"detail": "AI analysis has not been run for this ticket yet."}, status=status.HTTP_404_NOT_FOUND)
        return Response(TicketAnalysisSerializer(analysis, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="assign", permission_classes=[IsSupportFunctionalOrAdmin])
    def assign(self, request, ticket_id=None):
        ticket = self.get_object()
        ser = TicketAssignSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        target = CustomUser.objects.filter(pk=ser.validated_data["user_id"], is_active=True).first()
        if not target:
            return Response({"detail": "Target user not found."}, status=status.HTTP_404_NOT_FOUND)
        assign_user(ticket, target, ser.validated_data["role_type"], request.user, ser.validated_data.get("notes", ""))
        return Response(TicketDetailSerializer(ticket, context={"request": request}).data)

    @action(detail=True, methods=["post", "patch"], url_path="status")
    def update_status(self, request, ticket_id=None):
        ticket = self.get_object()
        ser = TicketStatusUpdateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        target_status = ser.validated_data["status"]
        note = ser.validated_data.get("note", "")

        if request.user.role == UserRole.CLIENT:
            client_update_resolution(ticket, request.user, target_status, note)
        elif request.user.role in (UserRole.SUPPORT, UserRole.FUNCTIONAL, UserRole.ADMIN) or request.user.is_superuser:
            _record_status(ticket, target_status, request.user, note)
        elif is_exact_assigned_developer(request.user, ticket):
            if target_status not in (TicketStatus.TECH_IN_PROGRESS, TicketStatus.TECH_COMPLETED):
                raise PermissionDenied("Developers may only transition tickets to tech_in_progress or tech_completed.")
            _record_status(ticket, target_status, request.user, note)
        else:
            raise PermissionDenied("You cannot update the status of this ticket.")
        return Response(TicketDetailSerializer(ticket, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="escalate")
    def escalate(self, request, ticket_id=None):
        ticket = self.get_object()
        ser = TicketEscalateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        target = ser.validated_data["target"]
        note = ser.validated_data.get("note", "")

        if target == "support":
            support_id = ser.validated_data.get("support_id")
            if support_id:
                user = CustomUser.objects.filter(pk=support_id, role__in=[UserRole.SUPPORT, UserRole.FUNCTIONAL], is_active=True).first()
                if not user:
                    return Response({"detail": "Support user not found."}, status=status.HTTP_404_NOT_FOUND)
                assign_user(ticket, user, user.role, request.user, note)
            else:
                _record_status(ticket, TicketStatus.IN_SUPPORT_REVIEW, request.user, note or "Escalated to support queue.")
        else:
            if request.user.role not in (UserRole.SUPPORT, UserRole.FUNCTIONAL, UserRole.ADMIN) and not request.user.is_superuser:
                raise PermissionDenied("Only support, functional, or admin staff may escalate tickets to a developer.")
            dev_id = ser.validated_data.get("developer_id")
            if not dev_id:
                return Response({"detail": "developer_id is required when escalating to a developer."}, status=status.HTTP_400_BAD_REQUEST)
            dev = CustomUser.objects.filter(pk=dev_id, role=UserRole.DEVELOPER, is_active=True).first()
            if not dev:
                return Response({"detail": "Developer not found."}, status=status.HTTP_404_NOT_FOUND)
            assign_user(ticket, dev, "developer", request.user, note or "Escalated to developer.")
        return Response(TicketDetailSerializer(ticket, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="support-action", permission_classes=[IsSupportFunctionalOrAdmin])
    def support_action(self, request, ticket_id=None):
        ticket = self.get_object()
        ser = SupportActionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        perform_support_action(ticket, request.user, ser.validated_data)
        return Response(TicketDetailSerializer(ticket, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="developer-action", permission_classes=[IsAssignedDeveloperOnly])
    def developer_action(self, request, ticket_id=None):
        ticket = self.get_object()
        ser = DeveloperActionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        perform_developer_action(ticket, request.user, ser.validated_data)
        return Response(TicketDetailSerializer(ticket, context={"request": request}).data)

    @action(detail=True, methods=["get", "post"], url_path="comments")
    def comments(self, request, ticket_id=None):
        ticket = self.get_object()
        if request.method == "GET":
            data = TicketDetailSerializer(ticket, context={"request": request}).data["comments"]
            return Response(data)
        ser = TicketCommentCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        comment = add_comment(
            ticket,
            request.user,
            ser.validated_data["body"],
            ser.validated_data.get("comment_type", "public"),
        )
        return Response(TicketCommentSerializer(comment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="history")
    def history(self, request, ticket_id=None):
        ticket = self.get_object()
        return Response(TicketStatusHistorySerializer(ticket.status_history.select_related("changed_by"), many=True).data)


class DashboardStatsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        qs = _tickets_for_user(user)
        status_counts = dict(qs.values_list("status").annotate(c=Count("id")))
        module_counts = dict(qs.exclude(predicted_module__isnull=True).values_list("predicted_module").annotate(c=Count("id")))
        priority_counts = dict(qs.values_list("priority").annotate(c=Count("id")))

        open_statuses = [
            TicketStatus.OPEN,
            TicketStatus.AI_ANALYZED,
            TicketStatus.SUGGESTED_TO_CLIENT,
            TicketStatus.AWAITING_CLIENT_INFO,
            TicketStatus.IN_SUPPORT_REVIEW,
            TicketStatus.ASSIGNED_TO_SUPPORT,
            TicketStatus.ESCALATED_TO_DEVELOPER,
            TicketStatus.TECH_IN_PROGRESS,
            TicketStatus.TECH_COMPLETED,
            TicketStatus.AWAITING_CLIENT_CONFIRMATION,
            TicketStatus.REOPENED,
        ]
        stats = {
            "role": user.role,
            "total_tickets": qs.count(),
            "open_tickets": qs.filter(status__in=open_statuses).count(),
            "resolved_tickets": qs.filter(status__in=[TicketStatus.RESOLVED, TicketStatus.CLOSED]).count(),
            "needs_info": qs.filter(status=TicketStatus.AWAITING_CLIENT_INFO).count(),
            "support_review": qs.filter(status__in=[TicketStatus.IN_SUPPORT_REVIEW, TicketStatus.ASSIGNED_TO_SUPPORT, TicketStatus.REOPENED]).count(),
            "escalated_dev": qs.filter(status__in=[TicketStatus.ESCALATED_TO_DEVELOPER, TicketStatus.TECH_IN_PROGRESS]).count(),
            "tech_completed": qs.filter(status=TicketStatus.TECH_COMPLETED).count(),
            "ai_suggested": qs.filter(status=TicketStatus.SUGGESTED_TO_CLIENT).count(),
            "by_status": status_counts,
            "by_module": module_counts,
            "by_priority": priority_counts,
        }

        if user.role in (UserRole.SUPPORT, UserRole.FUNCTIONAL, UserRole.ADMIN) or user.is_superuser:
            analyses = TicketAnalysis.objects.filter(ticket__in=qs)
            agg = analyses.aggregate(
                avg_conf=Avg("confidence"),
                avg_latency=Avg("latency_ms"),
                avg_cost=Avg("cost_usd"),
            )
            stats["ai_metrics"] = {
                "analyzed_count": analyses.count(),
                "avg_confidence": round(float(agg["avg_conf"] or 0.0), 3),
                "avg_latency_ms": round(float(agg["avg_latency"] or 0.0), 1),
                "avg_cost_usd": round(float(agg["avg_cost"] or 0.0), 6),
                "fallback_count": analyses.filter(is_fallback=True).count(),
                "kb_sources_count": KnowledgeSource.objects.count(),
            }
        if user.role == UserRole.ADMIN or user.is_superuser:
            stats["users_by_role"] = dict(CustomUser.objects.values_list("role").annotate(c=Count("id")))
            stats["total_users"] = CustomUser.objects.count()
        return Response(stats)


class KnowledgeSourceListView(APIView):
    permission_classes = [IsSupportFunctionalOrAdmin]

    def get(self, request):
        qs = KnowledgeSource.objects.all()
        stype = request.query_params.get("source_type")
        if stype:
            qs = qs.filter(source_type=stype)
        mod = request.query_params.get("module")
        if mod:
            qs = qs.filter(module=mod)
        return Response(KnowledgeSourceSerializer(qs[:200], many=True).data)
