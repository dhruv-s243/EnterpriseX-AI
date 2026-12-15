import time
from typing import Any

from django.utils import timezone

from ai_engine.agents import run_enterprise_agent_graph
from apps.audit_logs.services import log_agent_execution

from .models import (
    AgentExecutionRun,
    AgentRegistry,
    Conversation,
    ConversationMessage,
)

DEFAULT_AGENTS = [
    {
        "name": "SAPAgent",
        "agent_type": "ERP_CONNECTOR",
        "description": "Retrieves production orders, inventory, POs, breakdowns, and maintenance history via BaseSAPConnector.",
        "allowed_tools": [
            "sap_get_production_orders",
            "sap_get_breakdowns",
            "sap_get_maintenance_history",
            "sap_get_inventory",
            "sap_get_purchase_orders",
        ],
    },
    {
        "name": "RAGAgent",
        "agent_type": "KNOWLEDGE_RETRIEVAL",
        "description": "Searches RBAC-permitted SOPs, technical manuals, and procurement policies with citations.",
        "allowed_tools": ["rag_search_knowledge"],
    },
    {
        "name": "AnalyticsAgent",
        "agent_type": "KPI_ANALYTICS",
        "description": "Calculates production loss, efficiency, downtime totals, and impacted equipment.",
        "allowed_tools": ["analytics_calculate_production_loss"],
    },
    {
        "name": "MLAgent",
        "agent_type": "ML_INTELLIGENCE",
        "description": "Detects production anomalies, forecasts demand, and scores equipment failure risk.",
        "allowed_tools": ["ml_detect_production_anomalies"],
    },
    {
        "name": "MaintenanceAgent",
        "agent_type": "MAINTENANCE_ADVISOR",
        "description": "Correlates downtime with maintenance history & SOPs and prepares SAP PM work-order drafts.",
        "allowed_tools": ["sap_draft_work_order"],
    },
    {
        "name": "ValidationAgent",
        "agent_type": "GOVERNANCE_GUARDRAIL",
        "description": "Enforces permissions, business rules, and human approval gates before SAP writes.",
        "allowed_tools": [],
    },
    {
        "name": "ReportingAgent",
        "agent_type": "REPORT_GENERATOR",
        "description": "Generates grounded management summaries and PDF report artifacts.",
        "allowed_tools": ["reporting_generate_summary_report"],
    },
]


def ensure_default_agent_registry() -> None:
    for spec in DEFAULT_AGENTS:
        AgentRegistry.objects.get_or_create(
            name=spec["name"],
            defaults={
                "agent_type": spec["agent_type"],
                "description": spec["description"],
                "allowed_tools": spec["allowed_tools"],
            },
        )


def execute_copilot_query(
    *,
    user,
    query: str,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    """Run the LangGraph multi-agent pipeline and persist conversation, run trace, and audit logs."""
    ensure_default_agent_registry()

    if conversation_id:
        conversation = Conversation.objects.get(id=conversation_id, user=user)
    else:
        conversation = Conversation.objects.create(
            user=user,
            title=query.strip()[:120] or "Copilot Session",
        )

    ConversationMessage.objects.create(
        conversation=conversation,
        role=ConversationMessage.SenderRole.USER,
        content=query,
    )

    run_record = AgentExecutionRun.objects.create(
        conversation=conversation,
        user=user,
        user_query=query,
        status=AgentExecutionRun.Status.RUNNING,
    )

    t0 = time.perf_counter()
    final_state = run_enterprise_agent_graph(
        user=user,
        query=query,
        conversation_id=str(conversation.id),
    )
    total_ms = int((time.perf_counter() - t0) * 1000)

    maint = final_state.get("maintenance_recommendation") or {}
    wo_draft = maint.get("work_order_draft") or {}
    report_artifact = final_state.get("report_artifact") or {}
    trace = final_state.get("execution_trace") or []
    errors = final_state.get("errors") or []

    run_status = final_state.get("status", AgentExecutionRun.Status.COMPLETED)
    if errors and not final_state.get("final_answer"):
        run_status = AgentExecutionRun.Status.FAILED

    run_record.detected_intent = final_state.get("intent", "")
    run_record.status = run_status
    run_record.llm_provider = final_state.get("llm_provider", "")
    run_record.llm_model = final_state.get("llm_model", "")
    run_record.execution_trace = trace
    run_record.analytics_snapshot = final_state.get("analytics_results") or {}
    run_record.ml_snapshot = final_state.get("ml_results") or {}
    run_record.approval_required = bool(final_state.get("approval_required", False))
    run_record.approval_payload = final_state.get("approval_request_payload") or {}
    run_record.work_order_draft_number = wo_draft.get("work_order_number", "")
    run_record.report_file_path = report_artifact.get("relative_path", "")
    run_record.citations = final_state.get("citations") or []
    run_record.errors = errors
    run_record.latency_ms = total_ms
    run_record.completed_at = timezone.now()
    run_record.save()

    ConversationMessage.objects.create(
        conversation=conversation,
        role=ConversationMessage.SenderRole.ASSISTANT,
        content=final_state.get("final_answer", ""),
        citations=run_record.citations,
        metadata={
            "execution_id": str(run_record.id),
            "intent": run_record.detected_intent,
            "approval_required": run_record.approval_required,
            "work_order_draft_number": run_record.work_order_draft_number,
        },
    )

    for step in trace:
        log_agent_execution(
            user=user,
            conversation_id=str(conversation.id),
            agent_name=step.get("agent_name", "Agent"),
            action=step.get("action", "execute"),
            input_summary={"query": query[:200]},
            output_summary=step.get("summary") or {},
            status=step.get("status", "SUCCESS"),
            latency_ms=int(step.get("latency_ms", 0)),
            error_message=step.get("error", ""),
        )

    approval_record = None
    if run_record.approval_required and run_record.work_order_draft_number:
        from apps.automation.models import ApprovalRequest
        from apps.automation.services import create_approval_request

        approval_record = create_approval_request(
            action_type=ApprovalRequest.ActionType.SAP_PM_WORK_ORDER_RELEASE,
            title=f"Approve SAP PM Work Order {run_record.work_order_draft_number}",
            description=(
                f"Prepared by AI Copilot for query: '{query[:180]}'. "
                f"Requires Manager/Admin approval before SAP release."
            ),
            target_entity_type="WorkOrder",
            target_entity_id=run_record.work_order_draft_number,
            payload={
                "work_order_number": run_record.work_order_draft_number,
                "equipment_id": wo_draft.get("equipment_id"),
                "analytics": run_record.analytics_snapshot,
            },
            requested_by=user,
            ai_execution_run=run_record,
        )

    return {
        "execution_id": str(run_record.id),
        "conversation_id": str(conversation.id),
        "intent": run_record.detected_intent,
        "status": run_record.status,
        "llm_provider": run_record.llm_provider,
        "llm_model": run_record.llm_model,
        "answer": final_state.get("final_answer", ""),
        "citations": run_record.citations,
        "analytics": run_record.analytics_snapshot,
        "ml_results": run_record.ml_snapshot,
        "maintenance_recommendation": maint,
        "approval_required": run_record.approval_required,
        "approval_payload": run_record.approval_payload,
        "approval_request": (
            {
                "id": str(approval_record.id),
                "approval_reference": approval_record.approval_reference,
                "status": approval_record.status,
            }
            if approval_record
            else None
        ),
        "report_artifact": report_artifact,
        "execution_trace": trace,
        "errors": errors,
        "latency_ms": total_ms,
    }
