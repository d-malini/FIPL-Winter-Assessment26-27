"""Seed demo users for all 5 roles, KnowledgeSource table (past tickets + module notes only), and sample portal tickets."""
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import CustomUser, UserRole
from apps.notifications.models import Notification, NotificationEvent
from apps.tickets.models import (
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
    VisibilityType,
)


MODULE_ID_MAP = {
    "finance": "MOD-FINANCE",
    "inventory": "MOD-INVENTORY",
    "sales": "MOD-SALES",
    "procurement": "MOD-PROCUREMENT",
    "hr_payroll": "MOD-HR_PAYROLL",
}


class Command(BaseCommand):
    help = "Seed demo users, knowledge base sources (past_tickets + module notes), and sample tickets."

    @transaction.atomic
    def handle(self, *args, **options):
        users = self._seed_users()
        kb_count = self._seed_knowledge_sources()
        ticket_count = self._seed_sample_tickets(users)
        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {len(users)} users, {kb_count} knowledge sources, {ticket_count} sample tickets."
            )
        )

    def _seed_users(self) -> dict[str, CustomUser]:
        specs = [
            {
                "username": "admin",
                "email": "admin@erp-portal.local",
                "first_name": "Priya",
                "last_name": "Mehta",
                "role": UserRole.ADMIN,
                "department": "Platform Administration",
                "is_staff": True,
                "is_superuser": True,
                "password": "Password123!",
            },
            {
                "username": "client1",
                "email": "client1@acme.local",
                "first_name": "Aarav",
                "last_name": "Shah",
                "role": UserRole.CLIENT,
                "department": "Finance Operations",
                "client_code": "C-014",
                "password": "Password123!",
            },
            {
                "username": "client2",
                "email": "client2@globex.local",
                "first_name": "Neha",
                "last_name": "Kapoor",
                "role": UserRole.CLIENT,
                "department": "Supply Chain",
                "client_code": "C-022",
                "password": "Password123!",
            },
            {
                "username": "support1",
                "email": "support1@erp-portal.local",
                "first_name": "Rohan",
                "last_name": "Verma",
                "role": UserRole.SUPPORT,
                "department": "L1/L2 Support Desk",
                "password": "Password123!",
            },
            {
                "username": "functional1",
                "email": "functional1@erp-portal.local",
                "first_name": "Ananya",
                "last_name": "Iyer",
                "role": UserRole.FUNCTIONAL,
                "department": "ERP Functional Consulting",
                "password": "Password123!",
            },
            {
                "username": "dev_17",
                "email": "dev17@erp-portal.local",
                "first_name": "Vikram",
                "last_name": "Nair",
                "role": UserRole.DEVELOPER,
                "department": "Core Engineering",
                "developer_code": "dev_17",
                "password": "Password123!",
            },
            {
                "username": "dev_24",
                "email": "dev24@erp-portal.local",
                "first_name": "Sneha",
                "last_name": "Kulkarni",
                "role": UserRole.DEVELOPER,
                "department": "Database & Integrations",
                "developer_code": "dev_24",
                "password": "Password123!",
            },
        ]
        users: dict[str, CustomUser] = {}
        for spec in specs:
            password = spec.pop("password")
            username = spec["username"]
            user, created = CustomUser.objects.get_or_create(username=username, defaults=spec)
            if created:
                user.set_password(password)
                user.save()
            users[username] = user
        return users

    def _seed_knowledge_sources(self) -> int:
        count = 0
        # 1. Historical tickets (NEVER practice_tickets.json)
        past_path = Path(settings.PAST_TICKETS_PATH)
        if past_path.exists():
            past_tickets = json.loads(past_path.read_text(encoding="utf-8"))
            for t in past_tickets:
                KnowledgeSource.objects.update_or_create(
                    source_id=t["ticket_id"],
                    defaults={
                        "source_type": KnowledgeSource.SourceType.TICKET,
                        "module": t.get("module") or "other",
                        "title": t.get("subject", "")[:255],
                        "content_preview": (t.get("root_cause") or t.get("description") or "")[:400],
                        "error_codes": t.get("error_codes") or [],
                        "config_keys": t.get("config_keys") or [],
                        "resolved_by_role": t.get("resolved_by_role") or "",
                    },
                )
                count += 1

        # 2. Five ERP module notes
        notes_dir = Path(settings.MODULE_NOTES_DIR)
        if notes_dir.exists():
            for module_key, source_id in MODULE_ID_MAP.items():
                note_path = notes_dir / f"{module_key}.txt"
                if note_path.exists():
                    text = note_path.read_text(encoding="utf-8")
                    KnowledgeSource.objects.update_or_create(
                        source_id=source_id,
                        defaults={
                            "source_type": KnowledgeSource.SourceType.MODULE_NOTE,
                            "module": module_key,
                            "title": f"{module_key.replace('_', ' ').title()} Module Support Notes",
                            "content_preview": text[:400],
                            "error_codes": [],
                            "config_keys": [],
                            "resolved_by_role": "functional",
                        },
                    )
                    count += 1
        return count

    def _seed_sample_tickets(self, users: dict[str, CustomUser]) -> int:
        """Create a few clearly synthetic demo tickets so dashboards have immediate visual content."""
        if Ticket.objects.exists():
            return 0

        client1 = users["client1"]
        client2 = users["client2"]
        support1 = users["support1"]
        functional1 = users["functional1"]
        dev17 = users["dev_17"]
        dev24 = users["dev_24"]

        t1 = Ticket.objects.create(
            ticket_id="T-91001",
            created_by=client1,
            client_code=client1.client_code,
            priority=TicketPriority.P2,
            selected_module=ERPModule.FINANCE,
            predicted_module=ERPModule.FINANCE,
            subject="Month-end journal posting blocked after period close",
            description="Accounting team cannot post adjustment journals for November. Screen shows period closed error when saving.",
            status=TicketStatus.SUGGESTED_TO_CLIENT,
            assigned_support=functional1,
        )
        TicketAnalysis.objects.create(
            ticket=t1,
            solvable_by_ai_value=True,
            solvable_by_ai_confidence=0.88,
            solvable_by_ai_reason="Demo placeholder analysis awaiting live AI re-run.",
            is_clear=True,
            missing_information=[],
            suggested_rewrite=None,
            predicted_module=ERPModule.FINANCE,
            requires_technical_team=False,
            visibility=VisibilityType.DIRECT,
            solution_summary="Request the Finance Controller role to temporarily reopen the closed accounting period before posting adjustment entries.",
            solution_steps=[
                "Verify the target posting date belongs to the closed period.",
                "Contact your Finance Controller to reopen the period in Finance > Period Control.",
                "Post the adjustment journal and re-close the period.",
            ],
            solution_audience="client",
            has_solution=True,
            has_technical_solution=False,
            citations=[{"source_type": "module_note", "id": "MOD-FINANCE", "relevance": 0.72, "quote": None}],
            similar_ticket_ids=[],
            confidence=0.72,
            latency_ms=0,
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
            model="demo-seed",
            is_fallback=True,
            error_message="Seeded demo ticket. Click 'Run AI Analysis' with GEMINI_API_KEY configured for live analysis.",
        )
        TicketStatusHistory.objects.create(ticket=t1, changed_by=client1, from_status="", to_status=TicketStatus.OPEN, note="Ticket created.")
        TicketStatusHistory.objects.create(ticket=t1, changed_by=support1, from_status=TicketStatus.OPEN, to_status=TicketStatus.SUGGESTED_TO_CLIENT, note="Demo suggestion shared with client.")
        TicketAssignment.objects.create(ticket=t1, role_type="functional", assigned_to=functional1, assigned_by=support1, notes="Assigned for functional review.")

        t2 = Ticket.objects.create(
            ticket_id="T-91002",
            created_by=client2,
            client_code=client2.client_code,
            priority=TicketPriority.P1,
            selected_module=ERPModule.INVENTORY,
            predicted_module=ERPModule.INVENTORY,
            subject="Inventory valuation batch job stalls with lock wait timeout",
            description="Nightly stock valuation job fails after 30 minutes with lock wait timeout during high transaction volume.",
            status=TicketStatus.ESCALATED_TO_DEVELOPER,
            assigned_support=support1,
            assigned_developer=dev17,
        )
        TicketAnalysis.objects.create(
            ticket=t2,
            solvable_by_ai_value=True,
            solvable_by_ai_confidence=0.84,
            solvable_by_ai_reason="Demo technical escalation awaiting live AI re-run.",
            is_clear=True,
            missing_information=[],
            suggested_rewrite=None,
            predicted_module=ERPModule.INVENTORY,
            requires_technical_team=True,
            visibility=VisibilityType.TECHNICAL_RESTRICTED,
            solution_summary="This inventory valuation issue has been reviewed by support and escalated to the technical team.",
            solution_steps=["Pause bulk stock postings until engineering confirms the job is cleared."],
            solution_audience="client",
            has_solution=True,
            technical_root_cause_hypothesis="Possible database lock contention on inventory cost-layer table during concurrent stock postings.",
            technical_fix_steps=[
                "Inspect active blocking DB sessions on the cost-layer lock table.",
                "Terminate the stalled valuation batch job safely and clear lock flags.",
                "Reschedule valuation batch outside peak warehouse posting hours.",
            ],
            technical_affected_components=["inventory valuation batch job"],
            has_technical_solution=True,
            citations=[{"source_type": "module_note", "id": "MOD-INVENTORY", "relevance": 0.7, "quote": None}],
            similar_ticket_ids=[],
            confidence=0.70,
            latency_ms=0,
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
            model="demo-seed",
            is_fallback=True,
            error_message="Seeded demo ticket. Click 'Run AI Analysis' with GEMINI_API_KEY configured for live analysis.",
        )
        TicketAssignment.objects.create(ticket=t2, role_type="support", assigned_to=support1, assigned_by=support1, notes="Initial support triage.")
        TicketAssignment.objects.create(ticket=t2, role_type="developer", assigned_to=dev17, assigned_by=support1, notes="Escalated after support review.")
        TicketStatusHistory.objects.create(ticket=t2, changed_by=client2, from_status="", to_status=TicketStatus.OPEN, note="Ticket created.")
        TicketStatusHistory.objects.create(ticket=t2, changed_by=support1, from_status=TicketStatus.OPEN, to_status=TicketStatus.ESCALATED_TO_DEVELOPER, note="Escalated to dev_17.")
        TicketComment.objects.create(ticket=t2, author=support1, comment_type=CommentType.PUBLIC, body="We have escalated this valuation timeout to our engineering team for investigation.")
        TicketComment.objects.create(ticket=t2, author=dev17, comment_type=CommentType.DEVELOPER_PRIVATE, body="Checked lock monitor — reproducing batch contention in staging before patch.")

        t3 = Ticket.objects.create(
            ticket_id="T-91003",
            created_by=client1,
            client_code=client1.client_code,
            priority=TicketPriority.P4,
            selected_module=None,
            predicted_module=ERPModule.OTHER,
            subject="Request onboarding training session for new sales clerks",
            description="We hired 6 new staff members and would like a two-hour live training workshop on creating quotes and sales orders next week.",
            status=TicketStatus.IN_SUPPORT_REVIEW,
            assigned_support=support1,
        )
        TicketStatusHistory.objects.create(ticket=t3, changed_by=client1, from_status="", to_status=TicketStatus.OPEN, note="Ticket created.")
        TicketStatusHistory.objects.create(ticket=t3, changed_by=support1, from_status=TicketStatus.OPEN, to_status=TicketStatus.IN_SUPPORT_REVIEW, note="Non-support training request routed to support.")

        t4 = Ticket.objects.create(
            ticket_id="T-91004",
            created_by=client2,
            client_code=client2.client_code,
            priority=TicketPriority.P2,
            selected_module=ERPModule.SALES,
            predicted_module=ERPModule.SALES,
            subject="E-invoice sync API returning 500 timeout",
            description="Sales invoices approved after 14:00 fail to sync to the external tax portal with HTTP 500.",
            status=TicketStatus.TECH_IN_PROGRESS,
            assigned_support=support1,
            assigned_developer=dev24,
        )
        TicketAnalysis.objects.create(
            ticket=t4,
            solvable_by_ai_value=True,
            solvable_by_ai_confidence=0.80,
            solvable_by_ai_reason="Demo integration issue awaiting live AI re-run.",
            is_clear=True,
            missing_information=[],
            suggested_rewrite=None,
            predicted_module=ERPModule.SALES,
            requires_technical_team=True,
            visibility=VisibilityType.TECHNICAL_RESTRICTED,
            solution_summary="Our engineering team is investigating the external e-invoice connector failure.",
            solution_steps=["Hold manual resubmissions until support posts an update."],
            solution_audience="client",
            has_solution=True,
            technical_root_cause_hypothesis="Integration webhook retry pool exhaustion caused by upstream TLS timeout.",
            technical_fix_steps=["Rotate connector connection pool settings.", "Replay failed queue records after upstream recovery."],
            technical_affected_components=["e-invoice sync service"],
            has_technical_solution=True,
            citations=[{"source_type": "module_note", "id": "MOD-SALES", "relevance": 0.65, "quote": None}],
            similar_ticket_ids=[],
            confidence=0.65,
            latency_ms=0,
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
            model="demo-seed",
            is_fallback=True,
            error_message="Seeded demo ticket. Click 'Run AI Analysis' with GEMINI_API_KEY configured for live analysis.",
        )
        TicketAssignment.objects.create(ticket=t4, role_type="developer", assigned_to=dev24, assigned_by=support1, notes="Assigned to integrations developer.")
        TicketStatusHistory.objects.create(ticket=t4, changed_by=support1, from_status=TicketStatus.OPEN, to_status=TicketStatus.TECH_IN_PROGRESS, note="Assigned to dev_24.")

        Notification.objects.create(
            recipient=client1,
            ticket=t1,
            event_type=NotificationEvent.AI_SOLUTION_SUGGESTED,
            title="Solution suggested for T-91001",
            message="A suggested resolution is ready to review on your Finance ticket.",
        )
        Notification.objects.create(
            recipient=dev17,
            ticket=t2,
            event_type=NotificationEvent.DEVELOPER_ASSIGNED,
            title="Assigned ticket T-91002",
            message="Support escalated inventory valuation timeout ticket T-91002 to you.",
        )
        Notification.objects.create(
            recipient=dev24,
            ticket=t4,
            event_type=NotificationEvent.DEVELOPER_ASSIGNED,
            title="Assigned ticket T-91004",
            message="Support escalated e-invoice sync ticket T-91004 to you.",
        )
        Notification.objects.create(
            recipient=support1,
            ticket=t3,
            event_type=NotificationEvent.ESCALATED_TO_SUPPORT,
            title="Support review needed: T-91003",
            message="Training workshop request is waiting for support team review.",
        )
        return 4
