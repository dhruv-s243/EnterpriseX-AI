from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_engine.agents.tools import execute_allowlisted_tool
from ai_engine.embeddings.provider import HashingEmbeddingProvider
from ai_engine.llm.provider import BaseLLMClient, ResilientLLMClient
from ai_engine.rag.reranker import LexicalOverlapReranker
from ai_engine.rag.vector_store import QdrantVectorStore
from apps.accounts.models import Role
from apps.ai_agents.models import AgentExecutionRun, AgentRegistry, Conversation
from apps.audit_logs.models import AgentExecutionLog
from apps.knowledge_base.models import Document
from apps.knowledge_base.services import ingest_document
from apps.sap_integration.models import WorkOrder

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def agents_setup(db, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "deterministic")
    embedder = HashingEmbeddingProvider(dimension=384)
    vector_store = QdrantVectorStore(mode="memory", vector_size=384, collection_name="test_agents_kb")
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

    call_command("seed_sap_data")

    ingest_document(
        file_bytes=(
            b"SOP-PM-101 CNC Spindle Thermal & Vibration Maintenance: "
            b"When EQ-CNC-01 exceeds 82C, replace MAT-SP-901 bearing kit and torque to 140 Nm."
        ),
        filename="cnc_sop.txt",
        title="CNC Spindle Maintenance SOP",
        doc_type=Document.DocType.SOP,
        access_level=Document.AccessLevel.EMPLOYEE,
        equipment_id="EQ-CNC-01",
    )
    ingest_document(
        file_bytes=(
            b"MAN-PM-202 Hydraulic Press Manual: For EQ-PRESS-02 proportional valve pressure loss, "
            b"bleed accumulator and replace MAT-SP-902 valve seal kit."
        ),
        filename="press_manual.txt",
        title="Hydraulic Press Troubleshooting Manual",
        doc_type=Document.DocType.MANUAL,
        access_level=Document.AccessLevel.EMPLOYEE,
        equipment_id="EQ-PRESS-02",
    )

    admin = User.objects.create_superuser(
        email="ai_admin@test.local", password="StrongPassword#123", full_name="AI Admin"
    )
    manager = User.objects.create_user(
        email="ai_mgr@test.local",
        password="StrongPassword#123",
        full_name="AI Manager",
        role=Role.MANAGER,
    )
    employee = User.objects.create_user(
        email="ai_emp@test.local",
        password="StrongPassword#123",
        full_name="AI Employee",
        role=Role.EMPLOYEE,
    )
    return {"admin": admin, "manager": manager, "employee": employee}


@pytest.mark.django_db
def test_agent_registry_and_tool_allowlist_guardrail(api_client, agents_setup):
    api_client.force_authenticate(user=agents_setup["employee"])
    reg_resp = api_client.get(reverse("agent-registry-list"))
    assert reg_resp.status_code == status.HTTP_200_OK
    assert reg_resp.data["count"] == 7

    tools_resp = api_client.get(reverse("agent-tools"))
    assert tools_resp.status_code == status.HTTP_200_OK
    assert tools_resp.data["count"] >= 9

    # Unregistered tool blocked
    with pytest.raises(PermissionError):
        execute_allowlisted_tool("run_arbitrary_shell", user=agents_setup["admin"])


@pytest.mark.django_db
def test_multi_agent_production_loss_orchestration_and_work_order_draft(api_client, agents_setup):
    api_client.force_authenticate(user=agents_setup["employee"])
    resp = api_client.post(
        reverse("copilot-execute"),
        {
            "query": (
                "Analyze yesterday's production loss, identify the responsible machines, "
                "check maintenance history and prepare a maintenance work order."
            )
        },
        format="json",
    )
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["intent"] == "PRODUCTION_LOSS_ANALYSIS"
    assert resp.data["status"] == AgentExecutionRun.Status.AWAITING_APPROVAL
    assert resp.data["approval_required"] is True

    trace_agents = [step["agent_name"] for step in resp.data["execution_trace"]]
    for expected in (
        "IntentRouter",
        "SAPAgent",
        "RAGAgent",
        "MLAgent",
        "AnalyticsAgent",
        "MaintenanceAgent",
        "ValidationAgent",
        "ReportingAgent",
    ):
        assert expected in trace_agents

    assert resp.data["analytics"]["total_loss_qty"] == 295.0
    responsible_ids = [
        m["equipment_id"] for m in resp.data["analytics"]["responsible_machines"]
    ]
    assert "EQ-PRESS-02" in responsible_ids
    assert "EQ-CNC-01" in responsible_ids

    wo_num = resp.data["maintenance_recommendation"]["work_order_draft"]["work_order_number"]
    wo = WorkOrder.objects.get(work_order_number=wo_num)
    assert wo.status == WorkOrder.Status.PENDING_APPROVAL

    # Verify PDF report artifact created on disk
    rel_path = resp.data["report_artifact"]["relative_path"]
    pdf_path = Path(settings.MEDIA_ROOT) / rel_path
    assert pdf_path.exists()
    pdf_path.unlink(missing_ok=True)

    # Verify DB persistence & audit logs
    assert AgentExecutionRun.objects.filter(id=resp.data["execution_id"]).exists()
    assert AgentExecutionLog.objects.filter(conversation_id=resp.data["conversation_id"]).count() >= 8

    # Another user cannot hijack this conversation
    api_client.force_authenticate(user=agents_setup["manager"])
    hijack = api_client.post(
        reverse("copilot-execute"),
        {"query": "Follow up", "conversation_id": resp.data["conversation_id"]},
        format="json",
    )
    assert hijack.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_conditional_routing_knowledge_qa_skips_sap_and_drafting(api_client, agents_setup):
    api_client.force_authenticate(user=agents_setup["employee"])
    resp = api_client.post(
        reverse("copilot-execute"),
        {"query": "What is the SOP for CNC spindle maintenance torque?"},
        format="json",
    )
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["intent"] == "KNOWLEDGE_QA"
    assert resp.data["approval_required"] is False
    assert resp.data["status"] == AgentExecutionRun.Status.COMPLETED
    assert len(resp.data["citations"]) >= 1

    trace_agents = [step["agent_name"] for step in resp.data["execution_trace"]]
    assert "RAGAgent" in trace_agents
    assert "SAPAgent" not in trace_agents
    assert "MaintenanceAgent" not in trace_agents

    # Clean up generated PDF artifact if present
    rel_path = (resp.data.get("report_artifact") or {}).get("relative_path")
    if rel_path:
        (Path(settings.MEDIA_ROOT) / rel_path).unlink(missing_ok=True)


def test_resilient_llm_client_falls_back_on_error():
    class FailingLLM(BaseLLMClient):
        provider_name = "ollama"
        model_name = "llama3.2:3b"

        def generate(self, *, system_prompt: str, user_prompt: str, temperature: float = 0.1):
            raise ConnectionError("Ollama service not running")

    client = ResilientLLMClient(FailingLLM(), allow_fallback=True)
    res = client.generate(system_prompt="sys", user_prompt="Verified production summary.")
    assert res.is_fallback is True
    assert res.provider == "deterministic_local"
    assert "Verified production summary." in res.content
