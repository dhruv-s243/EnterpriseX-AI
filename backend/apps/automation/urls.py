from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ApprovalRequestViewSet,
    AutomationWorkflowViewSet,
    GeneratedReportViewSet,
    NotificationViewSet,
    WorkflowExecutionViewSet,
)

router = DefaultRouter()
router.register(r"workflows", AutomationWorkflowViewSet, basename="automation-workflow")
router.register(r"executions", WorkflowExecutionViewSet, basename="automation-execution")
router.register(r"approvals", ApprovalRequestViewSet, basename="automation-approval")
router.register(r"notifications", NotificationViewSet, basename="automation-notification")
router.register(r"reports", GeneratedReportViewSet, basename="automation-report")

urlpatterns = [
    path("automation/", include(router.urls)),
]
