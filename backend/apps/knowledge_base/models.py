import uuid

from django.conf import settings
from django.db import models

from apps.accounts.models import Role


class Document(models.Model):
    """Enterprise knowledge document with versioning, deduplication, and RBAC access control."""

    class DocType(models.TextChoices):
        SOP = "SOP", "Standard Operating Procedure"
        MANUAL = "MANUAL", "Technical / Maintenance Manual"
        PROCUREMENT_POLICY = "PROCUREMENT_POLICY", "Procurement Policy"
        MAINTENANCE_REPORT = "MAINTENANCE_REPORT", "Historical Maintenance Report"
        SPECIFICATION = "SPECIFICATION", "Equipment Specification"
        GENERAL = "GENERAL", "General Knowledge"

    class AccessLevel(models.TextChoices):
        EMPLOYEE = "EMPLOYEE", "All Employees"
        MANAGER = "MANAGER", "Managers & Admins"
        ADMIN = "ADMIN", "Admins Only"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        INDEXED = "INDEXED", "Indexed"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version_group_id = models.UUIDField(default=uuid.uuid4, db_index=True)
    version_number = models.PositiveIntegerField(default=1)
    is_latest = models.BooleanField(default=True, db_index=True)

    title = models.CharField(max_length=200, db_index=True)
    original_filename = models.CharField(max_length=255)
    file = models.FileField(upload_to="knowledge_docs/%Y/%m/")
    file_type = models.CharField(max_length=16, db_index=True)
    file_size_bytes = models.PositiveBigIntegerField(default=0)
    content_hash = models.CharField(max_length=64, db_index=True)

    doc_type = models.CharField(max_length=32, choices=DocType.choices, default=DocType.GENERAL, db_index=True)
    access_level = models.CharField(
        max_length=20, choices=AccessLevel.choices, default=AccessLevel.EMPLOYEE, db_index=True
    )
    plant_code = models.CharField(max_length=16, blank=True, default="", db_index=True)
    department_code = models.CharField(max_length=32, blank=True, default="")
    equipment_id = models.CharField(max_length=32, blank=True, default="", db_index=True)

    chunk_size = models.PositiveIntegerField(default=700)
    chunk_overlap = models.PositiveIntegerField(default=120)
    chunk_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    injection_flagged = models.BooleanField(default=False)
    metadata = models.JSONField(default=dict)
    error_message = models.TextField(blank=True, default="")

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_documents",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.title} v{self.version_number} ({self.doc_type})"


class DocumentChunk(models.Model):
    """Indexed text chunk linked to its Qdrant vector point ID."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    chunk_index = models.PositiveIntegerField()
    page_number = models.PositiveIntegerField(null=True, blank=True)
    section = models.CharField(max_length=200, blank=True, default="")
    text = models.TextField()
    token_estimate = models.PositiveIntegerField(default=0)
    injection_flags = models.JSONField(default=list)
    qdrant_point_id = models.UUIDField(unique=True, default=uuid.uuid4)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["document", "chunk_index"]
        constraints = [
            models.UniqueConstraint(fields=["document", "chunk_index"], name="uniq_doc_chunk_idx")
        ]


def allowed_access_levels_for_user(user) -> list[str]:
    """Return allowed document access levels for the user's enterprise role."""
    if not user or not getattr(user, "is_authenticated", False):
        return []
    if getattr(user, "is_superuser", False) or getattr(user, "role", None) == Role.ADMIN:
        return [
            Document.AccessLevel.EMPLOYEE,
            Document.AccessLevel.MANAGER,
            Document.AccessLevel.ADMIN,
        ]
    if getattr(user, "role", None) == Role.MANAGER:
        return [Document.AccessLevel.EMPLOYEE, Document.AccessLevel.MANAGER]
    return [Document.AccessLevel.EMPLOYEE]
