import uuid

from django.conf import settings
from django.db import models


class MachineTelemetry(models.Model):
    """Sensor telemetry time-series readings scored by Isolation Forest."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    equipment = models.ForeignKey(
        "sap_integration.Equipment", on_delete=models.CASCADE, related_name="telemetry"
    )
    recorded_at = models.DateTimeField(db_index=True)
    spindle_temp_c = models.FloatField()
    vibration_rms = models.FloatField()
    hydraulic_pressure_bar = models.FloatField()
    motor_current_a = models.FloatField()
    operating_hours = models.FloatField()
    hours_since_maintenance = models.FloatField()
    is_anomaly = models.BooleanField(default=False, db_index=True)
    anomaly_score = models.FloatField(default=0.0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at"]


class MaintenanceAlert(models.Model):
    """Explainable predictive maintenance alert generated from anomaly/failure models."""

    class AlertType(models.TextChoices):
        ANOMALY_DETECTED = "ANOMALY_DETECTED", "Sensor Anomaly Detected"
        FAILURE_RISK_HIGH = "FAILURE_RISK_HIGH", "High Failure Risk"
        DOWNTIME_SPIKE = "DOWNTIME_SPIKE", "Downtime Spike"

    class Severity(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"
        WORK_ORDER_CREATED = "WORK_ORDER_CREATED", "Work Order Created"
        RESOLVED = "RESOLVED", "Resolved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    equipment = models.ForeignKey(
        "sap_integration.Equipment", on_delete=models.CASCADE, related_name="pm_alerts"
    )
    alert_type = models.CharField(max_length=32, choices=AlertType.choices)
    severity = models.CharField(max_length=16, choices=Severity.choices, db_index=True)
    risk_score = models.FloatField(default=0.0)
    anomaly_score = models.FloatField(default=0.0)
    estimated_rul_hours = models.FloatField(default=120.0)
    explanation = models.JSONField(default=dict)
    recommended_actions = models.JSONField(default=list)
    status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.OPEN, db_index=True
    )
    work_order = models.ForeignKey(
        "sap_integration.WorkOrder",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="pm_alerts",
    )
    acknowledged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
