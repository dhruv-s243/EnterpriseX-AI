from rest_framework import viewsets

from apps.accounts.permissions import IsManagerOrAdmin

from .models import (
    AgentExecutionLog,
    ApprovalHistoryLog,
    AutomationExecutionLog,
    SAPTransactionLog,
    UserActivityLog,
)
from .serializers import (
    AgentExecutionLogSerializer,
    ApprovalHistoryLogSerializer,
    AutomationExecutionLogSerializer,
    SAPTransactionLogSerializer,
    UserActivityLogSerializer,
)


class UserActivityLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = UserActivityLog.objects.all()
    serializer_class = UserActivityLogSerializer
    permission_classes = [IsManagerOrAdmin]
    filterset_fields = ["actor_email", "action", "resource_type", "http_method", "status_code"]
    search_fields = ["actor_email", "path", "resource_type", "resource_id"]
    ordering_fields = ["created_at", "status_code"]


class SAPTransactionLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = SAPTransactionLog.objects.all()
    serializer_class = SAPTransactionLogSerializer
    permission_classes = [IsManagerOrAdmin]
    filterset_fields = ["sap_module", "operation", "entity_type", "status", "is_simulated"]
    search_fields = ["actor_email", "endpoint", "entity_id", "approval_reference"]
    ordering_fields = ["created_at"]


class AgentExecutionLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AgentExecutionLog.objects.all()
    serializer_class = AgentExecutionLogSerializer
    permission_classes = [IsManagerOrAdmin]
    filterset_fields = ["agent_name", "status", "conversation_id"]
    search_fields = ["actor_email", "agent_name", "action"]
    ordering_fields = ["created_at", "latency_ms"]


class ApprovalHistoryLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ApprovalHistoryLog.objects.all()
    serializer_class = ApprovalHistoryLogSerializer
    permission_classes = [IsManagerOrAdmin]
    filterset_fields = ["decision", "action_type", "target_system"]
    search_fields = ["approval_id", "requested_by_email", "reviewed_by_email"]
    ordering_fields = ["created_at"]


class AutomationExecutionLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AutomationExecutionLog.objects.all()
    serializer_class = AutomationExecutionLogSerializer
    permission_classes = [IsManagerOrAdmin]
    filterset_fields = ["job_name", "trigger_type", "status"]
    search_fields = ["job_name", "idempotency_key"]
    ordering_fields = ["created_at", "duration_ms"]
