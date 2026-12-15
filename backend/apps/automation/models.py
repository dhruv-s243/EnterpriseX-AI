import uuid

from django.conf import settings
from django.db import models


class AutomationWorkflow(models.Model):
    """Configurable scheduled/event-driven enterprise automation workflow."""

    class JobType(models.TextChoices):
        DAILY_PRODUCTION_REPORT = "DAILY_PRODUCTION_REPORT", "Daily Production Report"
        LOW_STOCK_ALERT = "LOW_STOCK_ALERT", "Low-Stock Alert"
        VENDOR_DELAY_ALERT = "VENDOR_DELAY_ALERT", "Vendor Delay Alert"
        MAINTENANCE_ALERT_CHECK = "MAINTENANCE_ALERT_CHECK", "Maintenance Notification Sweep"
        SCHEDULED_ML_PREDICTION = "SCHEDULED_ML_PREDICTION", "Scheduled ML Predictions"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120, unique=True)
    job_type = models.CharField(max_length=40, choices=JobType.choices, unique=True)
    description = models.TextField(blank=True, default="")
    cron_schedule = models.CharField(max_length=64, default="0 7 * * *")
    config = models.JSONField(default=dict)
    is_enabled = models.BooleanField(default=True)
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_status = models.CharField(max_length=24, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.job_type})"


class WorkflowExecution(models.Model):
    """Idempotent execution log for every automation workflow run."""

    class Status(models.TextChoices):
        STARTED = "STARTED", "Started"
        SUCCESS = "SUCCESS", "Success"
        FAILED = "FAILED", "Failed"
        SKIPPED_DUPLICATE = "SKIPPED_DUPLICATE", "Skipped (Duplicate Idempotency Key)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.ForeignKey(
        AutomationWorkflow, on_delete=models.CASCADE, related_name="executions"
    )
    idempotency_key = models.CharField(max_length=128, unique=True, db_index=True)
    trigger_type = models.CharField(max_length=24, default="MANUAL")
    status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.STARTED, db_index=True
    )
    result_summary = models.JSONField(default=dict)
    report_file_path = models.CharField(max_length=255, blank=True, default="")
    error_message = models.TextField(blank=True, default="")
    duration_ms = models.PositiveIntegerField(default=0)
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class ApprovalRequest(models.Model):
    """Human-in-the-loop approval gate required before SAP write transactions."""

    class ActionType(models.TextChoices):
        SAP_PM_WORK_ORDER_RELEASE = "SAP_PM_WORK_ORDER_RELEASE", "SAP PM Work Order Release"
        SAP_MM_PR_APPROVAL = "SAP_MM_PR_APPROVAL", "SAP MM Purchase Requisition"
        AUTOMATED_ACTION = "AUTOMATED_ACTION", "Automated Workflow Action"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending Approval"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    approval_reference = models.CharField(max_length=64, unique=True, db_index=True)
    action_type = models.CharField(max_length=40, choices=ActionType.choices)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    target_system = models.CharField(max_length=64, default="MOCK_SAP_S4HANA")
    target_entity_type = models.CharField(max_length=64, blank=True, default="")
    target_entity_id = models.CharField(max_length=64, blank=True, default="")
    payload = models.JSONField(default=dict)
    ai_execution_run = models.ForeignKey(
        "ai_agents.AgentExecutionRun",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approval_requests",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="submitted_approvals",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_approvals",
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    decision_reason = models.TextField(blank=True, default="")
    idempotency_key = models.CharField(max_length=128, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class Notification(models.Model):
    """Enterprise operational & approval notifications."""

    class Category(models.TextChoices):
        APPROVAL_REQUIRED = "APPROVAL_REQUIRED", "Approval Required"
        LOW_STOCK = "LOW_STOCK", "Low Stock Alert"
        VENDOR_DELAY = "VENDOR_DELAY", "Vendor Delay Alert"
        MAINTENANCE = "MAINTENANCE", "Maintenance Alert"
        REPORT_READY = "REPORT_READY", "Report Generated"

    class Severity(models.TextChoices):
        INFO = "INFO", "Info"
        WARNING = "WARNING", "Warning"
        CRITICAL = "CRITICAL", "Critical"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    target_role = models.CharField(max_length=20, blank=True, default="")
    category = models.CharField(max_length=32, choices=Category.choices, db_index=True)
    title = models.CharField(max_length=200)
    message = models.TextField()
    severity = models.CharField(max_length=16, choices=Severity.choices, default=Severity.INFO)
    is_read = models.BooleanField(default=False, db_index=True)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class GeneratedReport(models.Model):
    """Generated PDF and Excel executive/operational reports."""

    class FileFormat(models.TextChoices):
        PDF = "PDF", "PDF"
        XLSX = "XLSX", "Excel (XLSX)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=200)
    report_type = models.CharField(max_length=40, db_index=True)
    file_format = models.CharField(max_length=10, choices=FileFormat.choices)
    file_path = models.CharField(max_length=255)
    summary = models.JSONField(default=dict)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    ai_execution_run = models.ForeignKey(
        "ai_agents.AgentExecutionRun",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="generated_reports",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
