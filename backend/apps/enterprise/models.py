import uuid

from django.conf import settings
from django.db import models


class Company(models.Model):
    """Top-level enterprise legal/operating entity."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=32, unique=True, db_index=True)
    industry = models.CharField(max_length=120, blank=True, default="")
    country = models.CharField(max_length=80, blank=True, default="")
    currency = models.CharField(max_length=10, default="USD")
    timezone = models.CharField(max_length=64, default="UTC")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Companies"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Plant(models.Model):
    """Manufacturing plant, facility, or warehouse belonging to a company."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="plants")
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=32, unique=True, db_index=True)
    sap_plant_code = models.CharField(max_length=16, blank=True, default="")
    location = models.CharField(max_length=200, blank=True, default="")
    plant_type = models.CharField(max_length=80, blank=True, default="Manufacturing")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Department(models.Model):
    """Functional department within a plant (e.g., Production, Maintenance, Procurement)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plant = models.ForeignKey(Plant, on_delete=models.CASCADE, related_name="departments")
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=32)
    cost_center = models.CharField(max_length=32, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["plant__code", "code"]
        constraints = [
            models.UniqueConstraint(fields=["plant", "code"], name="uniq_department_plant_code")
        ]

    def __str__(self) -> str:
        return f"{self.plant.code}/{self.code} - {self.name}"


class BusinessConfig(models.Model):
    """Key-value enterprise configuration settings scoped to a company."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="configs")
    key = models.CharField(max_length=100)
    value = models.JSONField(default=dict)
    description = models.TextField(blank=True, default="")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_business_configs",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["company__code", "key"]
        constraints = [
            models.UniqueConstraint(fields=["company", "key"], name="uniq_company_config_key")
        ]

    def __str__(self) -> str:
        return f"{self.company.code}:{self.key}"
