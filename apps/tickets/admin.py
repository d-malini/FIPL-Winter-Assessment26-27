from django.contrib import admin

from .models import (
    KnowledgeSource,
    Ticket,
    TicketAnalysis,
    TicketAssignment,
    TicketComment,
    TicketStatusHistory,
)


@admin.register(KnowledgeSource)
class KnowledgeSourceAdmin(admin.ModelAdmin):
    list_display = ("source_id", "source_type", "module", "title", "resolved_by_role")
    list_filter = ("source_type", "module")
    search_fields = ("source_id", "title", "content_preview")


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("ticket_id", "subject", "status", "priority", "predicted_module", "created_by", "assigned_support", "assigned_developer", "created_at")
    list_filter = ("status", "priority", "predicted_module")
    search_fields = ("ticket_id", "subject", "description")


@admin.register(TicketAnalysis)
class TicketAnalysisAdmin(admin.ModelAdmin):
    # Deliberately omit private developer technical fix fields from default list view
    list_display = ("ticket", "predicted_module", "solvable_by_ai_value", "is_clear", "requires_technical_team", "visibility", "confidence", "is_fallback", "model")
    exclude = ("technical_root_cause_hypothesis", "technical_fix_steps", "technical_affected_components")


admin.site.register(TicketAssignment)
admin.site.register(TicketComment)
admin.site.register(TicketStatusHistory)
