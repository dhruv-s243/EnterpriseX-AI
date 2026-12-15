import uuid

from django.conf import settings
from django.db import models


class UserActivityLog(models.Model):
    """Immutable audit record of user and API actions."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="activity_logs",
    )
    actor_email = models.CharField(max_length=254, blank=True, default="anonymous", db_index=True)
    action = models.CharField(max_length=80, db_index=True)
    resource_type = models.CharField(max_length=100, blank=True, default="", db_index=True)
    resource_id = models.CharField(max_length=120, blank=True, default="")
    http_method = models.CharField(max_length=10, blank=True, default="")
    path = models.CharField(max_length=255, blank=True, default="")
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"[{self.created_at}] {self.actor_email} {self.action} {self.path}"


class SAPTransactionLog(models.Model):
    """Audit trail of all simulated and live SAP ERP reads, drafts, and write transactions."""

    class Status(models.TextChoices):
        SUCCESS = "SUCCESS", "Success"
        PENDING_APPROVAL = "PENDING_APPROVAL", "Pending Approval"
        DENIED = "DENIED", "Denied"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sap_transaction_logs",
    )
    actor_email = models.CharField(max_length=254, blank=True, default="system", db_index=True)
    sap_module = models.CharField(max_length=16, db_index=True)
    operation = models.CharField(max_length=24, db_index=True)
    endpoint = models.CharField(max_length=255)
    entity_type = models.CharField(max_length=100, db_index=True)
    entity_id = models.CharField(max_length=120, blank=True, default="")
    is_simulated = models.BooleanField(default=True)
    approval_reference = models.CharField(max_length=120, blank=True, default="")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.SUCCESS, db_index=True)
    request_payload = models.JSONField(default=dict)
    response_summary = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"SAP-{self.sap_module} {self.operation} {self.entity_type} ({self.status})"


class AgentExecutionLog(models.Model):
    """Audit trail for LangGraph / AI agent invocations and tool executions."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agent_audit_logs",
    )
    actor_email = models.CharField(max_length=254, blank=True, default="system")
    conversation_id = models.CharField(max_length=120, blank=True, default="", db_index=True)
    agent_name = models.CharField(max_length=80, db_index=True)
    action = models.CharField(max_length=120)
    input_summary = models.JSONField(default=dict)
    output_summary = models.JSONField(default=dict)
    status = models.CharField(max_length=24, default="SUCCESS", db_index=True)
    latency_ms = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class ApprovalHistoryLog(models.Model):
    """Audit trail of human-in-the-loop approval requests and decisions."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    approval_id = models.CharField(max_length=120, db_index=True)
    requested_by_email = models.CharField(max_length=254, db_index=True)
    reviewed_by_email = models.CharField(max_length=254, blank=True, default="")
    action_type = models.CharField(max_length=100, db_index=True)
    target_system = models.CharField(max_length=64, default="SAP_MOCK")
    decision = models.CharField(max_length=24, db_index=True)
    reason = models.TextField(blank=True, default="")
    payload_snapshot = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class AutomationExecutionLog(models.Model):
    """Audit trail of scheduled jobs and workflow automations."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job_name = models.CharField(max_length=120, db_index=True)
    trigger_type = models.CharField(max_length=24, default="SCHEDULED")
    idempotency_key = models.CharField(max_length=128, blank=True, default="", db_index=True)
    status = models.CharField(max_length=24, default="SUCCESS", db_index=True)
    details = models.JSONField(default=dict)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
