from django.urls import path

from . import views

urlpatterns = [
    path("", views.home_view, name="home"),
    path("login/", views.login_page, name="login"),
    path("dashboard/client/", views.client_dashboard, name="client-dashboard"),
    path("tickets/", views.client_tickets_page, name="client-tickets"),
    path("tickets/new/", views.raise_ticket_page, name="raise-ticket"),
    path("tickets/<str:ticket_id>/", views.client_ticket_detail_page, name="client-ticket-detail"),
    path("dashboard/support/", views.support_dashboard, name="support-dashboard"),
    path("dashboard/functional/", views.functional_dashboard, name="functional-dashboard"),
    path("support/tickets/<str:ticket_id>/", views.support_ticket_detail_page, name="support-ticket-detail"),
    path("dashboard/developer/", views.developer_dashboard, name="developer-dashboard"),
    path("developer/tickets/<str:ticket_id>/", views.developer_ticket_detail_page, name="developer-ticket-detail"),
    path("dashboard/admin/", views.admin_dashboard, name="admin-dashboard"),
    path("notifications/", views.notifications_page, name="notifications"),
]
