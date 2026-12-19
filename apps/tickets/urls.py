from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import DashboardStatsView, KnowledgeSourceListView, TicketViewSet

router = DefaultRouter()
router.register("tickets", TicketViewSet, basename="ticket")

urlpatterns = [
    path("dashboard/stats/", DashboardStatsView.as_view(), name="dashboard-stats"),
    path("knowledge-sources/", KnowledgeSourceListView.as_view(), name="knowledge-sources"),
    path("", include(router.urls)),
]
