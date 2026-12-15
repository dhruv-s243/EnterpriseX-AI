from rest_framework import serializers

from .models import (
    ApprovalRequest,
    AutomationWorkflow,
    GeneratedReport,
    Notification,
    WorkflowExecution,
)


class AutomationWorkflowSerializer(serializers.ModelSerializer):
    class Meta:
        model = AutomationWorkflow
        fields = "__all__"


class WorkflowTriggerSerializer(serializers.Serializer):
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True)


class WorkflowExecutionSerializer(serializers.ModelSerializer):
    workflow_name = serializers.CharField(source="workflow.name", read_only=True)

    class Meta:
        model = WorkflowExecution
        fields = "__all__"


class ApprovalRequestSerializer(serializers.ModelSerializer):
    requested_by_email = serializers.CharField(
        source="requested_by.email", read_only=True, default=None
    )
    reviewed_by_email = serializers.CharField(
        source="reviewed_by.email", read_only=True, default=None
    )

    class Meta:
        model = ApprovalRequest
        fields = "__all__"


class ApprovalDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["APPROVED", "REJECTED"])
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = "__all__"


class GeneratedReportSerializer(serializers.ModelSerializer):
    created_by_email = serializers.CharField(
        source="created_by.email", read_only=True, default=None
    )

    class Meta:
        model = GeneratedReport
        fields = "__all__"
