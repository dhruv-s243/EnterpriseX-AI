import uuid

from django.conf import settings
from django.db import models


class AgentRegistry(models.Model):
    """Registry of specialized LangGraph agents and their allowlisted tools."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=80, unique=True, db_index=True)
    agent_type = models.CharField(max_length=40)
    description = models.TextField()
    allowed_tools = models.JSONField(default=list)
    is_enabled = models.BooleanField(default=True)
    max_retries = models.PositiveSmallIntegerField(default=2)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Agent Registry"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({'enabled' if self.is_enabled else 'disabled'})"


class Conversation(models.Model):
    """Multi-turn Copilot conversation scoped to an enterprise user."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_conversations"
    )
    title = models.CharField(max_length=200, default="New Copilot Session")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.user.email})"


class ConversationMessage(models.Model):
    class SenderRole(models.TextChoices):
        USER = "USER", "User"
        ASSISTANT = "ASSISTANT", "Assistant"
        SYSTEM = "SYSTEM", "System"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(max_length=16, choices=SenderRole.choices)
    content = models.TextField()
    citations = models.JSONField(default=list)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class AgentExecutionRun(models.Model):
    """Persisted trace of a multi-agent LangGraph execution."""

    class Status(models.TextChoices):
        RUNNING = "RUNNING", "Running"
        COMPLETED = "COMPLETED", "Completed"
        AWAITING_APPROVAL = "AWAITING_APPROVAL", "Awaiting Approval"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(
        Conversation, null=True, blank=True, on_delete=models.SET_NULL, related_name="executions"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_executions"
    )
    user_query = models.TextField()
    detected_intent = models.CharField(max_length=64, blank=True, default="", db_index=True)
    status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.RUNNING, db_index=True
    )
    llm_provider = models.CharField(max_length=40, blank=True, default="")
    llm_model = models.CharField(max_length=80, blank=True, default="")
    execution_trace = models.JSONField(default=list)
    analytics_snapshot = models.JSONField(default=dict)
    ml_snapshot = models.JSONField(default=dict)
    approval_required = models.BooleanField(default=False)
    approval_payload = models.JSONField(default=dict)
    work_order_draft_number = models.CharField(max_length=64, blank=True, default="")
    report_file_path = models.CharField(max_length=255, blank=True, default="")
    citations = models.JSONField(default=list)
    errors = models.JSONField(default=list)
    latency_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
