import uuid

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models


class Role(models.TextChoices):
    """Enterprise role hierarchy for RBAC enforcement."""

    ADMIN = "ADMIN", "Admin"
    MANAGER = "MANAGER", "Manager"
    EMPLOYEE = "EMPLOYEE", "Employee"


ROLE_CAPABILITIES: dict[str, list[str]] = {
    Role.ADMIN: [
        "users:manage",
        "enterprise:write",
        "enterprise:read",
        "sap:read",
        "sap:write_approve",
        "knowledge:manage",
        "agents:execute",
        "automation:manage",
        "audit:read",
    ],
    Role.MANAGER: [
        "enterprise:read",
        "enterprise:config_write",
        "sap:read",
        "sap:write_approve",
        "knowledge:manage",
        "agents:execute",
        "automation:manage",
        "audit:read",
    ],
    Role.EMPLOYEE: [
        "enterprise:read",
        "sap:read",
        "knowledge:read",
        "agents:execute",
    ],
}


class UserManager(BaseUserManager):
    """Custom manager using email as the unique login identifier."""

    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        normalized_email = self.normalize_email(email).strip().lower()
        user = self.model(email=normalized_email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.full_clean()
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("role", Role.EMPLOYEE)
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("is_active", True)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields["role"] = Role.ADMIN
        extra_fields["is_staff"] = True
        extra_fields["is_superuser"] = True
        extra_fields["is_active"] = True
        if not password:
            raise ValueError("Superusers must have a password.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """EnterpriseX AI user model with role-based access and plant/department scope."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, db_index=True)
    full_name = models.CharField(max_length=150)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.EMPLOYEE,
        db_index=True,
    )
    job_title = models.CharField(max_length=100, blank=True, default="")
    plant = models.ForeignKey(
        "enterprise.Plant",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="users",
    )
    department = models.ForeignKey(
        "enterprise.Department",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="users",
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"

    def clean(self) -> None:
        super().clean()
        if self.department and self.plant and self.department.plant_id != self.plant_id:
            raise ValidationError(
                {"department": "Department must belong to the assigned plant."}
            )
        if self.department and not self.plant:
            self.plant = self.department.plant

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN or self.is_superuser

    @property
    def is_manager(self) -> bool:
        return self.role == Role.MANAGER

    @property
    def is_employee(self) -> bool:
        return self.role == Role.EMPLOYEE

    def has_role(self, *roles: str) -> bool:
        if self.is_superuser and Role.ADMIN in roles:
            return True
        return self.role in roles

    def get_capabilities(self) -> list[str]:
        if self.is_superuser:
            return ROLE_CAPABILITIES[Role.ADMIN]
        return ROLE_CAPABILITIES.get(self.role, [])
