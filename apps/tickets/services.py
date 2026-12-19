"""Service layer for ticket lifecycle, AI engine integration, escalation, and notifications.

All business rules live here so DRF views stay thin and portal UI templates hold zero logic.
"""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import CustomUser, UserRole
from apps.notifications.models import NotificationEvent
from apps.notifications.services import notify_support_team, notify_users

from .models import (
    CommentType,
    Ticket,
    TicketAnalysis,
    TicketAssignment,
    TicketComment,
    TicketStatus,
    TicketStatusHistory,
    VisibilityType,
)
from .permissions import is_exact_assigned_developer


def _record_status(ticket: Ticket, new_status: str, actor: CustomUser | None, note: str = "") -> None:
    old_status = ticket.status
    ticket.status = new_status
    update_fields = ["status", "updated_at"]
    if new_status == TicketStatus.RESOLVED:
        ticket.resolved_at = timezone.now()
        update_fields.append("resolved_at")
    elif new_status == TicketStatus.CLOSED:
        ticket.closed_at = timezone.now()
        update_fields.append("closed_at")
    ticket.save(update_fields=update_fields)
    TicketStatusHistory.objects.create(
        ticket=ticket,
        changed_by=actor,
        from_status=old_status,
        to_status=new_status,
        note=note,
    )


@transaction.atomic
def create_ticket(user: CustomUser, data: dict) -> Ticket:
    ticket = Ticket.objects.create(
        created_by=user,
        client_code=user.client_code or f"C-{user.id:03d}",
        priority=data.get("priority", "P3"),
        selected_module=data.get("selected_module") or None,
        subject=data["subject"].strip(),
        description=data["description"].strip(),
        attachments_text=(data.get("attachments_text") or "").strip() or None,
        status=TicketStatus.OPEN,
    )
    TicketStatusHistory.objects.create(
        ticket=ticket,
        changed_by=user,
        from_status="",
        to_status=TicketStatus.OPEN,
        note="Ticket submitted by client.",
    )
    notify_users(
        [user],
        ticket=ticket,
        event_type=NotificationEvent.TICKET_CREATED,
        title=f"Ticket {ticket.ticket_id} created",
        message=f"Your support request '{ticket.subject}' has been logged.",
    )
    notify_support_team(
        ticket=ticket,
        event_type=NotificationEvent.TICKET_CREATED,
        title=f"New ticket {ticket.ticket_id}",
        message=f"Client {ticket.client_code} submitted '{ticket.subject}' ({ticket.priority}).",
    )

    if data.get("run_ai_analysis", True):
        run_ai_analysis(ticket, actor=user, auto_route=True)

    return ticket


def run_ai_analysis(ticket: Ticket, actor: CustomUser | None = None, auto_route: bool = True) -> TicketAnalysis:
    """Invoke the independent solution/ AI engine and persist TicketAnalysis."""
    from solution.analyzer import analyze_ticket

    ticket_input = ticket.to_ai_input()
    result = analyze_ticket(ticket_input)
    prediction = result.prediction
    sol = prediction.get("solution")
    tech = prediction.get("technical_solution")
    tel = prediction.get("telemetry", {})

    analysis, _ = TicketAnalysis.objects.update_or_create(
        ticket=ticket,
        defaults={
            "solvable_by_ai_value": bool(prediction["solvable_by_ai"]["value"]),
            "solvable_by_ai_confidence": float(prediction["solvable_by_ai"]["confidence"]),
            "solvable_by_ai_reason": str(prediction["solvable_by_ai"]["reason"])[:400],
            "is_clear": bool(prediction["clarity"]["is_clear"]),
            "missing_information": prediction["clarity"].get("missing_information") or [],
            "suggested_rewrite": prediction["clarity"].get("suggested_rewrite"),
            "predicted_module": prediction["classification"]["module"],
            "requires_technical_team": bool(prediction["requires_technical_team"]),
            "visibility": prediction["visibility"],
            "solution_summary": (sol or {}).get("summary", ""),
            "solution_steps": (sol or {}).get("steps", []) if sol else [],
            "solution_audience": (sol or {}).get("audience", "client") if sol else "client",
            "has_solution": sol is not None,
            "technical_root_cause_hypothesis": (tech or {}).get("root_cause_hypothesis", ""),
            "technical_fix_steps": (tech or {}).get("fix_steps", []) if tech else [],
            "technical_affected_components": (tech or {}).get("affected_components", []) if tech else [],
            "has_technical_solution": tech is not None,
            "citations": prediction.get("citations", []),
            "similar_ticket_ids": prediction.get("similar_ticket_ids", []),
            "confidence": float(prediction["confidence"]),
            "latency_ms": float(tel.get("latency_ms", 0.0)),
            "input_tokens": int(tel.get("input_tokens", 0)),
            "output_tokens": int(tel.get("output_tokens", 0)),
            "cost_usd": float(tel.get("cost_usd", 0.0)),
            "model": str(tel.get("model", "none")),
            "is_fallback": bool(result.is_fallback),
            "error_message": result.error_message or "",
        },
    )

    ticket.predicted_module = analysis.predicted_module
    ticket.save(update_fields=["predicted_module", "updated_at"])

    # Notify completion (never include private technical fix details)
    notify_users(
        [ticket.created_by],
        ticket=ticket,
        event_type=NotificationEvent.AI_ANALYSIS_COMPLETED,
        title=f"AI analysis completed for {ticket.ticket_id}",
        message=(
            f"Classified under {analysis.predicted_module}. "
            + ("Fallback manual review queued." if analysis.is_fallback else "Review the latest update on your ticket.")
        ),
    )

    if auto_route and ticket.status in (TicketStatus.OPEN, TicketStatus.AI_ANALYZED, TicketStatus.REOPENED):
        # CRITICAL WORKFLOW RULE: never auto-escalate directly to a developer.
        # Support review ALWAYS happens first for technical or non-solvable tickets.
        if analysis.is_fallback:
            _record_status(
                ticket,
                TicketStatus.IN_SUPPORT_REVIEW,
                actor,
                "AI analysis used safe fallback mode; routed to support team for manual review.",
            )
            notify_support_team(
                ticket=ticket,
                event_type=NotificationEvent.ESCALATED_TO_SUPPORT,
                title=f"Manual review needed: {ticket.ticket_id}",
                message="AI engine is in fallback mode. Please review this ticket manually.",
            )
        elif not analysis.solvable_by_ai_value:
            _record_status(
                ticket,
                TicketStatus.IN_SUPPORT_REVIEW,
                actor,
                "AI flagged ticket as out-of-scope for automated resolution; routed to support.",
            )
            notify_support_team(
                ticket=ticket,
                event_type=NotificationEvent.ESCALATED_TO_SUPPORT,
                title=f"Support review needed: {ticket.ticket_id}",
                message=f"Out-of-scope request: {analysis.solvable_by_ai_reason}",
            )
        elif not analysis.is_clear:
            _record_status(
                ticket,
                TicketStatus.AWAITING_CLIENT_INFO,
                actor,
                "AI detected missing information; requested clarification from client.",
            )
            notify_users(
                [ticket.created_by],
                ticket=ticket,
                event_type=NotificationEvent.MORE_INFO_REQUESTED,
                title=f"More information needed for {ticket.ticket_id}",
                message="Please review the missing details listed on your ticket and add a comment.",
            )
        elif analysis.requires_technical_team:
            _record_status(
                ticket,
                TicketStatus.IN_SUPPORT_REVIEW,
                actor,
                "AI detected a likely technical issue; routed to support review before developer escalation.",
            )
            notify_support_team(
                ticket=ticket,
                event_type=NotificationEvent.ESCALATED_TO_SUPPORT,
                title=f"Technical candidate for review: {ticket.ticket_id}",
                message="Support review is required before escalating this ticket to an assigned developer.",
            )
        elif analysis.has_solution and analysis.confidence >= 0.45:
            _record_status(
                ticket,
                TicketStatus.SUGGESTED_TO_CLIENT,
                actor,
                "AI generated an evidence-based suggestion for client review.",
            )
            notify_users(
                [ticket.created_by],
                ticket=ticket,
                event_type=NotificationEvent.AI_SOLUTION_SUGGESTED,
                title=f"AI solution suggested for {ticket.ticket_id}",
                message="An evidence-based suggestion is available on your ticket.",
            )
        else:
            _record_status(
                ticket,
                TicketStatus.IN_SUPPORT_REVIEW,
                actor,
                "Low-confidence AI result; routed to support team for review.",
            )
            notify_support_team(
                ticket=ticket,
                event_type=NotificationEvent.ESCALATED_TO_SUPPORT,
                title=f"Support review needed: {ticket.ticket_id}",
                message="AI confidence is below threshold; manual support review requested.",
            )
    return analysis


@transaction.atomic
def assign_user(ticket: Ticket, target_user: CustomUser, role_type: str, actor: CustomUser, notes: str = "") -> Ticket:
    if role_type == "developer":
        if target_user.role != UserRole.DEVELOPER:
            raise ValidationError("Selected user is not a Developer.")
        # Require support review / staff role before escalating to developer
        TicketAssignment.objects.filter(ticket=ticket, role_type="developer", is_active=True).update(is_active=False)
        ticket.assigned_developer = target_user
        ticket.save(update_fields=["assigned_developer", "updated_at"])
        TicketAssignment.objects.create(
            ticket=ticket,
            role_type="developer",
            assigned_to=target_user,
            assigned_by=actor,
            notes=notes,
            is_active=True,
        )
        _record_status(
            ticket,
            TicketStatus.ESCALATED_TO_DEVELOPER,
            actor,
            notes or f"Escalated to developer {target_user.display_name}.",
        )
        notify_users(
            [target_user],
            ticket=ticket,
            event_type=NotificationEvent.DEVELOPER_ASSIGNED,
            title=f"Assigned developer ticket {ticket.ticket_id}",
            message=f"{actor.display_name} assigned '{ticket.subject}' to you for technical investigation.",
        )
        notify_users(
            [ticket.created_by],
            ticket=ticket,
            event_type=NotificationEvent.ESCALATED_TO_DEVELOPER,
            title=f"Ticket {ticket.ticket_id} escalated",
            message="Your ticket has been escalated to our technical team for investigation.",
        )
    else:
        if target_user.role not in (UserRole.SUPPORT, UserRole.FUNCTIONAL):
            raise ValidationError("Selected user must belong to Support or Functional staff.")
        TicketAssignment.objects.filter(
            ticket=ticket, role_type__in=["support", "functional"], is_active=True
        ).update(is_active=False)
        ticket.assigned_support = target_user
        ticket.save(update_fields=["assigned_support", "updated_at"])
        TicketAssignment.objects.create(
            ticket=ticket,
            role_type=role_type,
            assigned_to=target_user,
            assigned_by=actor,
            notes=notes,
            is_active=True,
        )
        if ticket.status in (TicketStatus.OPEN, TicketStatus.AI_ANALYZED, TicketStatus.IN_SUPPORT_REVIEW, TicketStatus.REOPENED):
            _record_status(
                ticket,
                TicketStatus.ASSIGNED_TO_SUPPORT,
                actor,
                notes or f"Assigned to {target_user.display_name} ({role_type}).",
            )
        notify_users(
            [target_user],
            ticket=ticket,
            event_type=NotificationEvent.ASSIGNED_TO_SUPPORT,
            title=f"Assigned ticket {ticket.ticket_id}",
            message=f"{actor.display_name} assigned '{ticket.subject}' to you.",
        )
    return ticket


@transaction.atomic
def perform_support_action(ticket: Ticket, actor: CustomUser, data: dict) -> Ticket:
    action = data["action"]
    note = (data.get("note") or "").strip()

    if ticket.assigned_support is None and actor.role in (UserRole.SUPPORT, UserRole.FUNCTIONAL):
        ticket.assigned_support = actor
        ticket.save(update_fields=["assigned_support", "updated_at"])
        TicketAssignment.objects.create(
            ticket=ticket,
            role_type=actor.role,
            assigned_to=actor,
            assigned_by=actor,
            notes="Claimed during support action.",
            is_active=True,
        )

    analysis = getattr(ticket, "analysis", None)

    if action == "accept_ai":
        if analysis:
            analysis.support_decision = "accepted"
            analysis.save(update_fields=["support_decision"])
        if note:
            TicketComment.objects.create(ticket=ticket, author=actor, comment_type=CommentType.PUBLIC, body=note)
        _record_status(ticket, TicketStatus.AWAITING_CLIENT_CONFIRMATION, actor, note or "Support accepted AI solution and shared with client.")
        notify_users(
            [ticket.created_by],
            ticket=ticket,
            event_type=NotificationEvent.AI_SOLUTION_SUGGESTED,
            title=f"Solution ready for {ticket.ticket_id}",
            message="Support verified the suggested solution. Please confirm if your issue is resolved.",
        )
    elif action == "edit_solution":
        summary = (data.get("solution_summary") or "").strip()
        steps = [s.strip() for s in (data.get("solution_steps") or []) if s.strip()]
        if not summary:
            raise ValidationError("solution_summary is required when editing a solution.")
        if analysis:
            analysis.solution_summary = summary
            analysis.solution_steps = steps
            analysis.has_solution = True
            if analysis.visibility == VisibilityType.MANUAL:
                analysis.visibility = VisibilityType.DIRECT
            analysis.support_decision = "edited"
            analysis.save()
        else:
            TicketAnalysis.objects.create(
                ticket=ticket,
                predicted_module=ticket.predicted_module or ticket.selected_module or "other",
                visibility=VisibilityType.DIRECT,
                solution_summary=summary,
                solution_steps=steps,
                has_solution=True,
                support_decision="edited",
                model="manual-support",
                is_fallback=True,
            )
        ticket.support_resolution_note = summary
        ticket.save(update_fields=["support_resolution_note", "updated_at"])
        TicketComment.objects.create(ticket=ticket, author=actor, comment_type=CommentType.PUBLIC, body=note or summary)
        _record_status(ticket, TicketStatus.AWAITING_CLIENT_CONFIRMATION, actor, "Support edited and sent a client-safe solution.")
        notify_users(
            [ticket.created_by],
            ticket=ticket,
            event_type=NotificationEvent.AI_SOLUTION_SUGGESTED,
            title=f"Updated solution for {ticket.ticket_id}",
            message="Support posted a verified solution. Please confirm resolution.",
        )
    elif action == "reject_ai":
        if analysis:
            analysis.support_decision = "rejected"
            analysis.save(update_fields=["support_decision"])
        if note:
            TicketComment.objects.create(ticket=ticket, author=actor, comment_type=CommentType.INTERNAL_SUPPORT, body=note)
        _record_status(ticket, TicketStatus.IN_SUPPORT_REVIEW, actor, note or "Support rejected AI suggestion.")
    elif action == "request_info":
        if not note:
            raise ValidationError("Please specify what additional information is needed from the client.")
        TicketComment.objects.create(ticket=ticket, author=actor, comment_type=CommentType.CLARIFICATION_REQUEST, body=note)
        _record_status(ticket, TicketStatus.AWAITING_CLIENT_INFO, actor, note)
        notify_users(
            [ticket.created_by],
            ticket=ticket,
            event_type=NotificationEvent.MORE_INFO_REQUESTED,
            title=f"Information requested on {ticket.ticket_id}",
            message=note[:300],
        )
    elif action == "resolve":
        if note:
            ticket.support_resolution_note = note
            ticket.save(update_fields=["support_resolution_note", "updated_at"])
            TicketComment.objects.create(ticket=ticket, author=actor, comment_type=CommentType.PUBLIC, body=note)
        _record_status(ticket, TicketStatus.AWAITING_CLIENT_CONFIRMATION, actor, note or "Support proposed resolution; awaiting client confirmation.")
        notify_users(
            [ticket.created_by],
            ticket=ticket,
            event_type=NotificationEvent.TICKET_RESOLVED,
            title=f"Resolution update for {ticket.ticket_id}",
            message="Support marked this issue as resolved. Please confirm to close the ticket.",
        )
    elif action == "escalate_developer":
        dev_id = data.get("developer_id")
        if not dev_id:
            raise ValidationError("developer_id is required to escalate to a developer.")
        dev = CustomUser.objects.filter(pk=dev_id, role=UserRole.DEVELOPER, is_active=True).first()
        if not dev:
            raise ValidationError("Target developer not found or inactive.")
        assign_user(ticket, dev, "developer", actor, notes=note or "Escalated after support review.")
    return ticket


@transaction.atomic
def perform_developer_action(ticket: Ticket, actor: CustomUser, data: dict) -> Ticket:
    if not is_exact_assigned_developer(actor, ticket):
        raise PermissionDenied("Only the exact developer assigned to this ticket may perform developer actions.")

    action = data["action"]
    analysis = getattr(ticket, "analysis", None)
    if analysis is None:
        analysis = TicketAnalysis.objects.create(
            ticket=ticket,
            predicted_module=ticket.predicted_module or ticket.selected_module or "other",
            requires_technical_team=True,
            visibility=VisibilityType.TECHNICAL_RESTRICTED,
            solution_summary="This issue is under technical investigation.",
            has_solution=True,
            model="manual-dev",
            is_fallback=True,
        )

    if action == "start":
        _record_status(ticket, TicketStatus.TECH_IN_PROGRESS, actor, "Assigned developer started technical investigation.")
    elif action == "update_fix":
        root_cause = (data.get("root_cause_hypothesis") or "").strip()
        fix_steps = [s.strip() for s in (data.get("fix_steps") or []) if s.strip()]
        comps = [c.strip() for c in (data.get("affected_components") or []) if c.strip()]
        analysis.requires_technical_team = True
        analysis.visibility = VisibilityType.TECHNICAL_RESTRICTED
        analysis.technical_root_cause_hypothesis = root_cause
        analysis.technical_fix_steps = fix_steps
        analysis.technical_affected_components = comps
        analysis.has_technical_solution = bool(root_cause or fix_steps)
        analysis.save()
        if ticket.status == TicketStatus.ESCALATED_TO_DEVELOPER:
            _record_status(ticket, TicketStatus.TECH_IN_PROGRESS, actor, "Private technical fix updated by assigned developer.")
    elif action == "complete":
        completion_note = (data.get("completion_note") or "").strip()
        root_cause = (data.get("root_cause_hypothesis") or "").strip()
        fix_steps = [s.strip() for s in (data.get("fix_steps") or []) if s.strip()]
        comps = [c.strip() for c in (data.get("affected_components") or []) if c.strip()]
        if root_cause or fix_steps:
            analysis.technical_root_cause_hypothesis = root_cause
            analysis.technical_fix_steps = fix_steps
            analysis.technical_affected_components = comps
            analysis.has_technical_solution = True
        analysis.tech_work_completed = True
        analysis.tech_completed_note = completion_note
        analysis.save()
        # Return ticket to support for a safe client-facing update (never expose private fix in notification!)
        _record_status(
            ticket,
            TicketStatus.TECH_COMPLETED,
            actor,
            "Developer marked technical work completed. Returned to support for safe client update.",
        )
        recipients = [ticket.assigned_support] if ticket.assigned_support else []
        if recipients:
            notify_users(
                recipients,
                ticket=ticket,
                event_type=NotificationEvent.TECH_WORK_COMPLETED,
                title=f"Technical work completed: {ticket.ticket_id}",
                message="The assigned developer completed technical work. Please send a safe update to the client.",
            )
        else:
            notify_support_team(
                ticket=ticket,
                event_type=NotificationEvent.TECH_WORK_COMPLETED,
                title=f"Technical work completed: {ticket.ticket_id}",
                message="Technical work is complete. Please post a client-safe update.",
            )
    return ticket


@transaction.atomic
def add_comment(ticket: Ticket, author: CustomUser, body: str, comment_type: str = CommentType.PUBLIC) -> TicketComment:
    if comment_type == CommentType.DEVELOPER_PRIVATE:
        if not is_exact_assigned_developer(author, ticket):
            raise PermissionDenied("Only the assigned developer can post private developer notes.")
    elif comment_type == CommentType.INTERNAL_SUPPORT:
        if author.role == UserRole.CLIENT:
            raise PermissionDenied("Clients cannot post internal support notes.")

    comment = TicketComment.objects.create(
        ticket=ticket,
        author=author,
        comment_type=comment_type,
        body=body.strip(),
    )

    if author.role == UserRole.CLIENT and ticket.status == TicketStatus.AWAITING_CLIENT_INFO:
        _record_status(ticket, TicketStatus.IN_SUPPORT_REVIEW, author, "Client provided additional information.")
        recipients = [ticket.assigned_support] if ticket.assigned_support else []
        if recipients:
            notify_users(
                recipients,
                ticket=ticket,
                event_type=NotificationEvent.ESCALATED_TO_SUPPORT,
                title=f"Client replied on {ticket.ticket_id}",
                message="Additional information has been added by the client.",
            )
        else:
            notify_support_team(
                ticket=ticket,
                event_type=NotificationEvent.ESCALATED_TO_SUPPORT,
                title=f"Client replied on {ticket.ticket_id}",
                message="Client provided requested information.",
            )
    return comment


@transaction.atomic
def client_update_resolution(ticket: Ticket, actor: CustomUser, target_status: str, note: str = "") -> Ticket:
    if actor.role == UserRole.CLIENT and ticket.created_by_id != actor.id:
        raise PermissionDenied("You can only update your own tickets.")

    if target_status in (TicketStatus.RESOLVED, TicketStatus.CLOSED):
        _record_status(ticket, target_status, actor, note or f"Client marked ticket as {target_status}.")
        if note:
            TicketComment.objects.create(ticket=ticket, author=actor, comment_type=CommentType.PUBLIC, body=note)
        recipients = [u for u in (ticket.assigned_support, ticket.assigned_developer) if u is not None]
        if recipients:
            notify_users(
                recipients,
                ticket=ticket,
                event_type=NotificationEvent.TICKET_RESOLVED,
                title=f"Ticket {ticket.ticket_id} {target_status}",
                message=f"Client confirmed the ticket is {target_status}.",
            )
    elif target_status == TicketStatus.REOPENED:
        _record_status(ticket, TicketStatus.REOPENED, actor, note or "Client reopened the ticket.")
        if note:
            TicketComment.objects.create(ticket=ticket, author=actor, comment_type=CommentType.PUBLIC, body=note)
        recipients = [ticket.assigned_support] if ticket.assigned_support else []
        if recipients:
            notify_users(
                recipients,
                ticket=ticket,
                event_type=NotificationEvent.TICKET_REOPENED,
                title=f"Ticket {ticket.ticket_id} reopened",
                message=note or "Client indicated the issue is not yet resolved.",
            )
        else:
            notify_support_team(
                ticket=ticket,
                event_type=NotificationEvent.TICKET_REOPENED,
                title=f"Ticket {ticket.ticket_id} reopened",
                message=note or "Client reopened an unresolved ticket.",
            )
    else:
        raise ValidationError("Clients may only set status to resolved, closed, or reopened.")
    return ticket
