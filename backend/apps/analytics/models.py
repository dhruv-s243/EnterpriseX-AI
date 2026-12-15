import uuid

from django.conf import settings
from django.db import models


class MLModelVersion(models.Model):
    """Registry of trained ML model versions with real held-out evaluation metrics."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    model_name = models.CharField(max_length=100, db_index=True)
    algorithm = models.CharField(max_length=100)
    version = models.PositiveIntegerField(default=1)
    artifact_path = models.CharField(max_length=255)
    metrics = models.JSONField(default=dict)
    feature_importances = models.JSONField(default=dict)
    train_samples = models.PositiveIntegerField(default=0)
    test_samples = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    trained_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["model_name", "-version"]
        constraints = [
            models.UniqueConstraint(fields=["model_name", "version"], name="uniq_ml_model_ver")
        ]

    def __str__(self) -> str:
        return f"{self.model_name} v{self.version} ({self.algorithm})"


class ForecastRecord(models.Model):
    """Persisted inventory demand and production output forecasts."""

    class ForecastType(models.TextChoices):
        INVENTORY_DEMAND = "INVENTORY_DEMAND", "Inventory Demand Forecast"
        PRODUCTION_OUTPUT = "PRODUCTION_OUTPUT", "Production Output Forecast"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    forecast_type = models.CharField(max_length=32, choices=ForecastType.choices, db_index=True)
    target_key = models.CharField(max_length=64, db_index=True)
    horizon_days = models.PositiveIntegerField(default=7)
    predictions = models.JSONField(default=list)
    model_version = models.ForeignKey(
        MLModelVersion, null=True, blank=True, on_delete=models.SET_NULL, related_name="forecasts"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
