"""Thin Django template views (presentation layer only). All business logic lives in /api/v1/."""
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render

from apps.accounts.models import UserRole
from apps.accounts.serializers import role_dashboard_url


def home_view(request):
    if not request.user.is_authenticated:
        return redirect("/login/")
    return redirect(role_dashboard_url(request.user.role))


def login_page(request):
    if request.user.is_authenticated:
        return redirect(role_dashboard_url(request.user.role))
    return render(request, "portal/login.html")


@login_required
def client_dashboard(request):
    if request.user.role != UserRole.CLIENT and request.user.role != UserRole.ADMIN:
        return redirect(role_dashboard_url(request.user.role))
    return render(request, "portal/client_dashboard.html", {"active_nav": "client_dashboard"})


@login_required
def raise_ticket_page(request):
    return render(request, "portal/raise_ticket.html", {"active_nav": "raise_ticket"})


@login_required
def client_tickets_page(request):
    return render(request, "portal/client_tickets.html", {"active_nav": "client_tickets"})


@login_required
def client_ticket_detail_page(request, ticket_id: str):
    return render(
        request,
        "portal/ticket_detail_client.html",
        {"active_nav": "client_tickets", "ticket_id": ticket_id},
    )


@login_required
def support_dashboard(request):
    if request.user.role not in (UserRole.SUPPORT, UserRole.FUNCTIONAL, UserRole.ADMIN) and not request.user.is_superuser:
        return HttpResponseForbidden("Support access required.")
    return render(request, "portal/support_dashboard.html", {"active_nav": "support_dashboard"})


@login_required
def functional_dashboard(request):
    if request.user.role not in (UserRole.FUNCTIONAL, UserRole.SUPPORT, UserRole.ADMIN) and not request.user.is_superuser:
        return HttpResponseForbidden("Functional staff access required.")
    return render(request, "portal/functional_dashboard.html", {"active_nav": "functional_dashboard"})


@login_required
def support_ticket_detail_page(request, ticket_id: str):
    if request.user.role not in (UserRole.SUPPORT, UserRole.FUNCTIONAL, UserRole.ADMIN) and not request.user.is_superuser:
        return HttpResponseForbidden("Support access required.")
    return render(
        request,
        "portal/ticket_detail_support.html",
        {"active_nav": "support_dashboard", "ticket_id": ticket_id},
    )


@login_required
def developer_dashboard(request):
    if request.user.role != UserRole.DEVELOPER:
        return HttpResponseForbidden("Developer access required.")
    return render(request, "portal/developer_dashboard.html", {"active_nav": "developer_dashboard"})


@login_required
def developer_ticket_detail_page(request, ticket_id: str):
    if request.user.role != UserRole.DEVELOPER:
        return HttpResponseForbidden("Developer access required.")
    return render(
        request,
        "portal/ticket_detail_developer.html",
        {"active_nav": "developer_dashboard", "ticket_id": ticket_id},
    )


@login_required
def admin_dashboard(request):
    if request.user.role != UserRole.ADMIN and not request.user.is_superuser:
        return HttpResponseForbidden("Admin access required.")
    return render(request, "portal/admin_dashboard.html", {"active_nav": "admin_dashboard"})


@login_required
def notifications_page(request):
    return render(request, "portal/notifications.html", {"active_nav": "notifications"})
