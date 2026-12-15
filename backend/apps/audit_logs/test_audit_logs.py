import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit_logs.models import SAPTransactionLog, UserActivityLog
from apps.audit_logs.services import (
    log_agent_execution,
    log_approval_event,
    log_automation_execution,
)

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def rbac_users(db):
    admin = User.objects.create_superuser(
        email="audit_admin@test.local", password="StrongPassword#123", full_name="Audit Admin"
    )
    manager = User.objects.create_user(
        email="audit_mgr@test.local",
        password="StrongPassword#123",
        full_name="Audit Manager",
        role=Role.MANAGER,
    )
    employee = User.objects.create_user(
        email="audit_emp@test.local",
        password="StrongPassword#123",
        full_name="Audit Employee",
        role=Role.EMPLOYEE,
    )
    return {"admin": admin, "manager": manager, "employee": employee}


@pytest.mark.django_db
def test_middleware_logs_mutations_and_redacts_secrets(api_client, rbac_users):
    resp = api_client.post(
        reverse("auth-login"),
        {"email": "audit_mgr@test.local", "password": "StrongPassword#123"},
        format="json",
    )
    assert resp.status_code == status.HTTP_200_OK

    log = UserActivityLog.objects.filter(path=reverse("auth-login")).first()
    assert log is not None
    assert log.actor_email == "audit_mgr@test.local"
    assert log.status_code == 200
    assert log.metadata["payload"]["password"] == "***REDACTED***"


@pytest.mark.django_db
def test_audit_endpoints_rbac_and_immutability(api_client, rbac_users):
    log_agent_execution(
        user=rbac_users["manager"],
        conversation_id="conv-1",
        agent_name="SAPAgent",
        action="get_production_orders",
        latency_ms=42,
    )
    log_approval_event(
        approval_id="APR-001",
        requested_by_email="audit_emp@test.local",
        reviewed_by_email="audit_mgr@test.local",
        action_type="SAP_PM_WORK_ORDER_RELEASE",
        decision="APPROVED",
    )
    log_automation_execution(
        job_name="daily_production_report",
        idempotency_key="2026-12-15-daily",
        status="SUCCESS",
        duration_ms=110,
    )

    activity_url = reverse("audit-activity-list")
    agent_url = reverse("audit-agent-list")

    # Employee denied
    api_client.force_authenticate(user=rbac_users["employee"])
    assert api_client.get(activity_url).status_code == status.HTTP_403_FORBIDDEN
    assert api_client.get(agent_url).status_code == status.HTTP_403_FORBIDDEN

    # Manager allowed (read-only)
    api_client.force_authenticate(user=rbac_users["manager"])
    assert api_client.get(agent_url).status_code == status.HTTP_200_OK
    assert api_client.get(reverse("audit-approval-list")).status_code == status.HTTP_200_OK
    assert api_client.get(reverse("audit-automation-list")).status_code == status.HTTP_200_OK

    # Immutable: POST rejected
    assert (
        api_client.post(agent_url, {"agent_name": "Fake"}, format="json").status_code
        == status.HTTP_405_METHOD_NOT_ALLOWED
    )
