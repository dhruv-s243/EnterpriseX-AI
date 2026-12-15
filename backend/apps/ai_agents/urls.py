from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AgentExecutionRunViewSet,
    AgentRegistryViewSet,
    AgentToolAllowlistView,
    ConversationViewSet,
    CopilotExecuteView,
)

router = DefaultRouter()
router.register(r"registry", AgentRegistryViewSet, basename="agent-registry")
router.register(r"conversations", ConversationViewSet, basename="agent-conversation")
router.register(r"executions", AgentExecutionRunViewSet, basename="agent-execution")

urlpatterns = [
    path("agents/tools/", AgentToolAllowlistView.as_view(), name="agent-tools"),
    path("agents/copilot/execute/", CopilotExecuteView.as_view(), name="copilot-execute"),
    path("agents/", include(router.urls)),
]
