from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_engine.embeddings.provider import HashingEmbeddingProvider
from ai_engine.rag.reranker import LexicalOverlapReranker
from ai_engine.rag.vector_store import QdrantVectorStore
from apps.accounts.models import Role
from apps.ai_agents.models import AgentExecutionRun
from apps.audit_logs.models import (
    AgentExecutionLog,
    ApprovalHistoryLog,
    SAPTransactionLog,
    UserActivityLog,
)
from apps.automation.models import ApprovalRequest, GeneratedReport, Notification
from apps.knowledge_base.models import Document
from apps.knowledge_base.services import ingest_document
from apps.sap_integration.models import WorkOrder

User = get_user_model()


@pytest.mark.django_db
def test_complete_16_step_production_loss_to_approved_sap_work_order(monkeypatch):
    """
    End-to-End verification of Section 11 business workflow:
    1. JWT Auth -> 2-9. LangGraph (SAP + RAG + ML + Analytics + Maintenance draft) ->
    10-11. Validation + Manager Approval Request -> 12-16. Approval -> Mock SAP Write +
    Audit Logs + Final PDF/XLSX Report + Live KPIs.
    """
    monkeypatch.setenv("LLM_PROVIDER", "deterministic")
    embedder = HashingEmbeddingProvider(dimension=384)
    vector_store = QdrantVectorStore(mode="memory", vector_size=384, collection_name="test_e2e_kb")
    reranker = LexicalOverlapReranker()

    monkeypatch.setattr(
        "apps.knowledge_base.services.get_embedding_provider", lambda *a, **kw: embedder
    )
    monkeypatch.setattr(
        "apps.knowledge_base.services.QdrantVectorStore", lambda *a, **kw: vector_store
    )
    monkeypatch.setattr(
        "apps.knowledge_base.services.get_reranker", lambda *a, **kw: reranker
    )

    call_command("bootstrap_enterprise")
    call_command("seed_sap_data")

    ingest_document(
        file_bytes=(
            b"MAN-PM-202 Hydraulic Press Manual: When EQ-PRESS-02 experiences hydraulic "
            b"pressure drop below 140 bar, isolate pump and replace MAT-SP-902 proportional valve seal."
        ),
        filename="press_manual.txt",
        title="Hydraulic Press Troubleshooting Manual",
        doc_type=Document.DocType.MANUAL,
        access_level=Document.AccessLevel.EMPLOYEE,
        equipment_id="EQ-PRESS-02",
    )

    client = APIClient()

    # Step 1: Authenticate Engineer via JWT
    emp_login = client.post(
        reverse("auth-login"),
        {"email": "engineer@enterprisex.local", "password": "EnterpriseX#User123"},
        format="json",
    )
    assert emp_login.status_code == status.HTTP_200_OK
    emp_token = emp_login.data["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {emp_token}")

    # Steps 2-11: Execute Copilot workflow
    copilot_resp = client.post(
        reverse("copilot-execute"),
        {
            "query": (
                "Analyze yesterday's production loss, identify the responsible machines, "
                "check maintenance history and prepare a maintenance work order."
            )
        },
        format="json",
    )
    assert copilot_resp.status_code == status.HTTP_200_OK
    assert copilot_resp.data["intent"] == "PRODUCTION_LOSS_ANALYSIS"
    assert copilot_resp.data["approval_required"] is True
    assert copilot_resp.data["analytics"]["total_loss_qty"] == 295.0

    wo_number = copilot_resp.data["maintenance_recommendation"]["work_order_draft"]["work_order_number"]
    apr_info = copilot_resp.data["approval_request"]
    assert apr_info is not None
    approval_id = apr_info["id"]

    # Clean initial draft report artifact
    init_rep = (copilot_resp.data.get("report_artifact") or {}).get("relative_path")
    if init_rep:
        (Path(settings.MEDIA_ROOT) / init_rep).unlink(missing_ok=True)

    # Employee cannot approve their own / any SAP write request
    decide_url = reverse("automation-approval-decide", kwargs={"pk": approval_id})
    assert (
        client.post(decide_url, {"decision": "APPROVED"}, format="json").status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Step 11-12: Manager logs in, sees notification, and approves request
    mgr_login = client.post(
        reverse("auth-login"),
        {"email": "manager@enterprisex.local", "password": "EnterpriseX#User123"},
        format="json",
    )
    assert mgr_login.status_code == status.HTTP_200_OK
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {mgr_login.data['access']}")

    notifs = client.get(reverse("automation-notification-list"))
    assert notifs.status_code == status.HTTP_200_OK
    assert notifs.data["count"] >= 1

    approve_resp = client.post(
        decide_url,
        {"decision": "APPROVED", "reason": "Confirmed breakdown impact; proceed with repair."},
        format="json",
    )
    assert approve_resp.status_code == status.HTTP_200_OK
    assert approve_resp.data["status"] == ApprovalRequest.Status.APPROVED
    assert approve_resp.data["sap_result"]["status"] == WorkOrder.Status.RELEASED
    assert approve_resp.data["sap_result"]["sap_sync_status"] == "SIMULATED_SYNCED"

    # Duplicate decision rejected (idempotency)
    dup_decide = client.post(decide_url, {"decision": "APPROVED"}, format="json")
    assert dup_decide.status_code == status.HTTP_400_BAD_REQUEST

    # Step 13-15: Verify DB state, Audit Logs, and Final PDF + XLSX Reports
    wo = WorkOrder.objects.get(work_order_number=wo_number)
    assert wo.status == WorkOrder.Status.RELEASED
    assert wo.approved_by_email == "manager@enterprisex.local"

    run = AgentExecutionRun.objects.get(id=copilot_resp.data["execution_id"])
    assert run.status == AgentExecutionRun.Status.COMPLETED

    assert SAPTransactionLog.objects.filter(entity_id=wo_number, operation="CREATE").exists()
    assert ApprovalHistoryLog.objects.filter(
        approval_id=apr_info["approval_reference"], decision="APPROVED"
    ).exists()
    assert AgentExecutionLog.objects.filter(conversation_id=copilot_resp.data["conversation_id"]).count() >= 8
    assert UserActivityLog.objects.filter(path=decide_url).exists()

    pdf_info = approve_resp.data["reports"]["pdf"]
    xlsx_info = approve_resp.data["reports"]["xlsx"]
    assert (Path(settings.MEDIA_ROOT) / pdf_info["file_path"]).exists()
    assert (Path(settings.MEDIA_ROOT) / xlsx_info["file_path"]).exists()

    # Step 16: Live KPI API reflects execution
    kpis = client.get(reverse("analytics-kpis"))
    assert kpis.status_code == status.HTTP_200_OK
    assert kpis.data["ai_agent_executions"] >= 1

    for rep in (pdf_info, xlsx_info):
        (Path(settings.MEDIA_ROOT) / rep["file_path"]).unlink(missing_ok=True)
