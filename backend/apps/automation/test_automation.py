from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit_logs.models import AutomationExecutionLog
from apps.automation.models import (
    ApprovalRequest,
    AutomationWorkflow,
    GeneratedReport,
    Notification,
    WorkflowExecution,
)
from apps.automation.tasks import (
    daily_production_report_task,
    vendor_delay_alert_task,
)

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def auto_users(db):
    call_command("seed_sap_data")
    manager = User.objects.create_user(
        email="auto_mgr@test.local",
        password="StrongPassword#123",
        full_name="Auto Manager",
        role=Role.MANAGER,
    )
    employee = User.objects.create_user(
        email="auto_emp@test.local",
        password="StrongPassword#123",
        full_name="Auto Employee",
        role=Role.EMPLOYEE,
    )
    return {"manager": manager, "employee": employee}


@pytest.mark.django_db
def test_automation_workflows_trigger_idempotency_and_reports(api_client, auto_users):
    wf_list_url = reverse("automation-workflow-list")

    # Employee can list workflows, cannot trigger
    api_client.force_authenticate(user=auto_users["employee"])
    list_resp = api_client.get(wf_list_url)
    assert list_resp.status_code == status.HTTP_200_OK
    assert list_resp.data["count"] == 5

    daily_wf = AutomationWorkflow.objects.get(
        job_type=AutomationWorkflow.JobType.DAILY_PRODUCTION_REPORT
    )
    trigger_url = reverse("automation-workflow-trigger", kwargs={"pk": str(daily_wf.id)})
    assert api_client.post(trigger_url, {}, format="json").status_code == status.HTTP_403_FORBIDDEN

    # Manager triggers with explicit idempotency key
    api_client.force_authenticate(user=auto_users["manager"])
    r1 = api_client.post(
        trigger_url, {"idempotency_key": "daily-2026-12-15"}, format="json"
    )
    assert r1.status_code == status.HTTP_200_OK
    assert r1.data["status"] == WorkflowExecution.Status.SUCCESS
    assert r1.data["duplicate_prevented"] is False

    # Re-triggering with same idempotency_key prevents duplicate run
    r2 = api_client.post(
        trigger_url, {"idempotency_key": "daily-2026-12-15"}, format="json"
    )
    assert r2.status_code == status.HTTP_200_OK
    assert r2.data["status"] == WorkflowExecution.Status.SKIPPED_DUPLICATE
    assert r2.data["duplicate_prevented"] is True

    # Verify PDF & XLSX reports generated and downloadable
    pdf_rep = GeneratedReport.objects.filter(file_format=GeneratedReport.FileFormat.PDF).first()
    xlsx_rep = GeneratedReport.objects.filter(file_format=GeneratedReport.FileFormat.XLSX).first()
    assert pdf_rep is not None and xlsx_rep is not None

    dl = api_client.get(reverse("automation-report-download", kwargs={"pk": str(pdf_rep.id)}))
    assert dl.status_code == status.HTTP_200_OK
    dl.close()

    # Clean up generated report artifacts
    for rep in (pdf_rep, xlsx_rep):
        (Path(settings.MEDIA_ROOT) / rep.file_path).unlink(missing_ok=True)

    # Low-stock & Vendor delay workflows
    low_wf = AutomationWorkflow.objects.get(job_type=AutomationWorkflow.JobType.LOW_STOCK_ALERT)
    low_res = api_client.post(
        reverse("automation-workflow-trigger", kwargs={"pk": str(low_wf.id)}),
        {"idempotency_key": "low-stock-test-1"},
        format="json",
    )
    assert low_res.status_code == status.HTTP_200_OK
    assert low_res.data["result_summary"]["low_stock_count"] >= 2
    assert ApprovalRequest.objects.filter(
        action_type=ApprovalRequest.ActionType.SAP_MM_PR_APPROVAL
    ).exists()

    # Celery eager task execution
    v_task = vendor_delay_alert_task.delay(idempotency_key="celery-vendor-1").get()
    assert v_task["status"] == WorkflowExecution.Status.SUCCESS
    assert v_task["result_summary"]["delayed_po_count"] >= 1
    assert Notification.objects.filter(category=Notification.Category.VENDOR_DELAY).exists()
    assert AutomationExecutionLog.objects.filter(status="SUCCESS").count() >= 3
