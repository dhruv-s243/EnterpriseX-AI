from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AgentExecutionLogViewSet,
    ApprovalHistoryLogViewSet,
    AutomationExecutionLogViewSet,
    SAPTransactionLogViewSet,
    UserActivityLogViewSet,
)

router = DefaultRouter()
router.register(r"activities", UserActivityLogViewSet, basename="audit-activity")
router.register(r"sap-transactions", SAPTransactionLogViewSet, basename="audit-sap")
router.register(r"agent-executions", AgentExecutionLogViewSet, basename="audit-agent")
router.register(r"approvals", ApprovalHistoryLogViewSet, basename="audit-approval")
router.register(r"automations", AutomationExecutionLogViewSet, basename="audit-automation")

urlpatterns = [
    path("audit/", include(router.urls)),
]
