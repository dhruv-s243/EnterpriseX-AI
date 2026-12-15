from datetime import timedelta
import time
from typing import Any, Callable

from django.utils import timezone

from ai_engine.llm import get_llm_client
from ai_engine.llm.provider import classify_intent_rules

from .state import EnterpriseAgentState
from .tools import execute_allowlisted_tool


def _record_trace(
    state: EnterpriseAgentState,
    *,
    agent_name: str,
    action: str,
    status: str,
    latency_ms: int,
    summary: dict[str, Any] | None = None,
    error: str = "",
) -> list[dict[str, Any]]:
    trace = list(state.get("execution_trace") or [])
    trace.append(
        {
            "agent_name": agent_name,
            "action": action,
            "status": status,
            "latency_ms": latency_ms,
            "summary": summary or {},
            "error": error,
        }
    )
    return trace


def _run_with_retry(
    state: EnterpriseAgentState,
    *,
    agent_name: str,
    fn: Callable[[], Any],
    max_retries: int = 2,
) -> tuple[Any, list[dict[str, Any]], dict[str, int], list[str]]:
    retries = dict(state.get("retry_counts") or {})
    errors = list(state.get("errors") or [])
    last_exc: Exception | None = None

    for attempt in range(max_retries + 1):
        t0 = time.perf_counter()
        try:
            res = fn()
            elapsed = int((time.perf_counter() - t0) * 1000)
            trace = _record_trace(
                state,
                agent_name=agent_name,
                action=f"attempt_{attempt + 1}",
                status="SUCCESS",
                latency_ms=elapsed,
            )
            return res, trace, retries, errors
        except Exception as exc:
            last_exc = exc
            retries[agent_name] = retries.get(agent_name, 0) + 1

    elapsed = 0
    err_msg = f"{agent_name} failed after {max_retries + 1} attempts: {last_exc}"
    errors.append(err_msg)
    trace = _record_trace(
        state,
        agent_name=agent_name,
        action="failed",
        status="FAILED",
        latency_ms=elapsed,
        error=str(last_exc),
    )
    return None, trace, retries, errors


def make_agent_nodes(user):
    """Build LangGraph node callables bound to the authenticated requesting user."""

    def intent_router_node(state: EnterpriseAgentState) -> EnterpriseAgentState:
        t0 = time.perf_counter()
        llm = get_llm_client()
        classification = llm.classify_intent(state["user_query"])
        intent = classification.get("intent") or classify_intent_rules(state["user_query"])

        if intent == "KNOWLEDGE_QA":
            plan = ["RAGAgent", "ValidationAgent", "ReportingAgent"]
        elif intent == "INVENTORY_CHECK":
            plan = ["SAPAgent", "RAGAgent", "AnalyticsAgent", "ValidationAgent", "ReportingAgent"]
        else:
            plan = [
                "SAPAgent",
                "RAGAgent",
                "MLAgent",
                "AnalyticsAgent",
                "MaintenanceAgent",
                "ValidationAgent",
                "ReportingAgent",
            ]

        elapsed = int((time.perf_counter() - t0) * 1000)
        return {
            "intent": intent,
            "route_plan": plan,
            "llm_provider": classification.get("provider", llm.provider_name),
            "llm_model": classification.get("model", llm.model_name),
            "execution_trace": _record_trace(
                state,
                agent_name="IntentRouter",
                action="classify_intent",
                status="SUCCESS",
                latency_ms=elapsed,
                summary={"intent": intent, "route_plan": plan},
            ),
        }

    def sap_agent_node(state: EnterpriseAgentState) -> EnterpriseAgentState:
        def _fetch():
            orders = execute_allowlisted_tool("sap_get_production_orders", user=user, days_back=7)
            breakdowns = execute_allowlisted_tool("sap_get_breakdowns", user=user, days_back=7)
            history = execute_allowlisted_tool("sap_get_maintenance_history", user=user)
            inventory = execute_allowlisted_tool("sap_get_inventory", user=user, low_stock_only=True)
            pos = execute_allowlisted_tool("sap_get_purchase_orders", user=user)
            return {
                "is_simulated": True,
                "production_orders": orders.get("results", []),
                "breakdowns": breakdowns.get("results", []),
                "maintenance_history": history.get("results", []),
                "low_stock_inventory": inventory.get("results", []),
                "purchase_orders": pos.get("results", []),
            }

        data, trace, retries, errors = _run_with_retry(state, agent_name="SAPAgent", fn=_fetch)
        return {
            "sap_data": data or {},
            "execution_trace": trace,
            "retry_counts": retries,
            "errors": errors,
        }

    def rag_agent_node(state: EnterpriseAgentState) -> EnterpriseAgentState:
        def _search():
            return execute_allowlisted_tool(
                "rag_search_knowledge",
                user=user,
                query=state["user_query"],
                top_k=5,
            )

        res, trace, retries, errors = _run_with_retry(state, agent_name="RAGAgent", fn=_search)
        rag_res = res or {"insufficient_evidence": True, "citations": [], "context": ""}
        return {
            "rag_results": rag_res,
            "citations": rag_res.get("citations", []),
            "execution_trace": trace,
            "retry_counts": retries,
            "errors": errors,
        }

    def ml_agent_node(state: EnterpriseAgentState) -> EnterpriseAgentState:
        sap_data = state.get("sap_data") or {}

        def _detect():
            return execute_allowlisted_tool(
                "ml_detect_production_anomalies",
                user=user,
                production_orders=sap_data.get("production_orders", []),
                breakdowns=sap_data.get("breakdowns", []),
            )

        res, trace, retries, errors = _run_with_retry(state, agent_name="MLAgent", fn=_detect)
        return {
            "ml_results": res or {},
            "execution_trace": trace,
            "retry_counts": retries,
            "errors": errors,
        }

    def analytics_agent_node(state: EnterpriseAgentState) -> EnterpriseAgentState:
        sap_data = state.get("sap_data") or {}

        def _compute():
            return execute_allowlisted_tool(
                "analytics_calculate_production_loss",
                user=user,
                production_orders=sap_data.get("production_orders", []),
                breakdowns=sap_data.get("breakdowns", []),
                target_date=timezone.localdate() - timedelta(days=1),
            )

        res, trace, retries, errors = _run_with_retry(
            state, agent_name="AnalyticsAgent", fn=_compute
        )
        return {
            "analytics_results": res or {},
            "execution_trace": trace,
            "retry_counts": retries,
            "errors": errors,
        }

    def maintenance_agent_node(state: EnterpriseAgentState) -> EnterpriseAgentState:
        analytics = state.get("analytics_results") or {}
        sap_data = state.get("sap_data") or {}
        rag = state.get("rag_results") or {}

        machines = analytics.get("responsible_machines") or []
        top_machine = next((m for m in machines if m.get("loss_units", 0) > 0), None)
        if not top_machine and machines:
            top_machine = machines[0]

        if not top_machine or top_machine.get("equipment_id") == "UNASSIGNED":
            trace = _record_trace(
                state,
                agent_name="MaintenanceAgent",
                action="no_faulty_machine_identified",
                status="SUCCESS",
                latency_ms=1,
            )
            return {"maintenance_recommendation": {}, "execution_trace": trace}

        eq_id = top_machine["equipment_id"]
        eq_breakdowns = [
            b for b in sap_data.get("breakdowns", []) if b.get("equipment_id") == eq_id
        ]
        eq_history = [
            h for h in sap_data.get("maintenance_history", []) if h.get("equipment_id") == eq_id
        ]

        failure_mode = (
            eq_breakdowns[0].get("failure_mode") if eq_breakdowns else "Production output degradation"
        )
        root_cause = (
            eq_breakdowns[0].get("root_cause")
            if eq_breakdowns
            else "Investigate mechanical/hydraulic performance loss."
        )

        actions = [
            f"Execute Lockout/Tagout (LOTO) and inspect {eq_id} ({top_machine.get('equipment_name')}).",
            f"Address primary failure mode: {failure_mode} ({root_cause}).",
        ]
        if eq_history:
            actions.append(
                f"Review prior maintenance intervention ({eq_history[0].get('record_number')}): "
                f"{eq_history[0].get('summary')}"
            )
        if not rag.get("insufficient_evidence") and rag.get("citations"):
            actions.append(
                f"Follow SOP/Manual guidance from '{rag['citations'][0].get('title')}'."
            )

        def _draft():
            return execute_allowlisted_tool(
                "sap_draft_work_order",
                user=user,
                equipment_id=eq_id,
                title=f"Corrective Maintenance: {eq_id} - {failure_mode[:120]}",
                description=(
                    f"Automated draft from EnterpriseX AI analysis. Loss: {top_machine.get('loss_units', 0)} units, "
                    f"Downtime: {top_machine.get('downtime_minutes', 0)} mins. Root cause: {root_cause}"
                ),
                priority="EMERGENCY" if top_machine.get("loss_units", 0) >= 150 else "HIGH",
                recommended_actions=actions,
                estimated_cost=1450.0,
                estimated_hours=4.0,
            )

        draft_res, trace, retries, errors = _run_with_retry(
            state, agent_name="MaintenanceAgent", fn=_draft
        )
        rec = {
            "primary_equipment_id": eq_id,
            "failure_mode": failure_mode,
            "root_cause": root_cause,
            "recommended_actions": actions,
            "recent_history_count": len(eq_history),
            "work_order_draft": draft_res or {},
        }
        return {
            "maintenance_recommendation": rec,
            "execution_trace": trace,
            "retry_counts": retries,
            "errors": errors,
        }

    def validation_agent_node(state: EnterpriseAgentState) -> EnterpriseAgentState:
        t0 = time.perf_counter()
        maint = state.get("maintenance_recommendation") or {}
        draft = maint.get("work_order_draft") or {}
        rag = state.get("rag_results") or {}
        errors = list(state.get("errors") or [])

        approval_required = bool(draft.get("work_order_number"))
        policy_checks = {
            "tool_allowlist_enforced": True,
            "human_approval_required_for_sap_write": approval_required,
            "rag_evidence_grounded": not rag.get("insufficient_evidence", True),
            "errors_present": len(errors) > 0,
        }
        approval_payload = (
            {
                "action_type": "SAP_PM_WORK_ORDER_RELEASE",
                "target_system": "MOCK_SAP_S4HANA",
                "work_order_number": draft.get("work_order_number"),
                "equipment_id": draft.get("equipment_id"),
                "requires_role": "MANAGER_OR_ADMIN",
            }
            if approval_required
            else {}
        )

        elapsed = int((time.perf_counter() - t0) * 1000)
        return {
            "approval_required": approval_required,
            "approval_request_payload": approval_payload,
            "validation_result": {
                "valid": len(errors) == 0,
                "policy_checks": policy_checks,
            },
            "status": "AWAITING_APPROVAL" if approval_required else "COMPLETED",
            "execution_trace": _record_trace(
                state,
                agent_name="ValidationAgent",
                action="validate_and_gate",
                status="SUCCESS",
                latency_ms=elapsed,
                summary={"approval_required": approval_required},
            ),
        }

    def reporting_agent_node(state: EnterpriseAgentState) -> EnterpriseAgentState:
        t0 = time.perf_counter()
        analytics = state.get("analytics_results") or {}
        ml_res = state.get("ml_results") or {}
        maint = state.get("maintenance_recommendation") or {}
        rag = state.get("rag_results") or {}
        sap_data = state.get("sap_data") or {}
        citations = state.get("citations") or []

        lines: list[str] = []
        if analytics:
            lines.append(
                f"Production Loss Analysis ({analytics.get('analysis_date')}): "
                f"Planned={analytics.get('total_planned_qty', 0):.0f}, "
                f"Actual={analytics.get('total_actual_qty', 0):.0f}, "
                f"Loss={analytics.get('total_loss_qty', 0):.0f} units "
                f"(Efficiency: {analytics.get('efficiency_pct', 0)}%, "
                f"Downtime: {analytics.get('total_downtime_minutes', 0)} min)."
            )
            for m in analytics.get("responsible_machines", [])[:3]:
                if m.get("loss_units", 0) > 0 or m.get("downtime_minutes", 0) > 0:
                    lines.append(
                        f"- Machine {m['equipment_id']} ({m['equipment_name']}): "
                        f"loss={m['loss_units']:.0f} units, downtime={m['downtime_minutes']} min."
                    )

        if ml_res.get("anomalies"):
            lines.append(
                f"ML Anomaly Detection: {ml_res['anomaly_count']} anomalous production drop(s) "
                f"flagged against baseline efficiency {ml_res.get('baseline_efficiency_pct')}%."
            )

        if sap_data.get("low_stock_inventory") and state.get("intent") == "INVENTORY_CHECK":
            lines.append(
                f"Low-Stock Alerts: {len(sap_data['low_stock_inventory'])} material(s) at or below reorder point."
            )

        if maint.get("work_order_draft"):
            wo = maint["work_order_draft"]
            lines.append(
                f"Maintenance Work Order Draft Prepared: {wo.get('work_order_number')} for "
                f"{wo.get('equipment_id')} (Status: {wo.get('status')}, requires Manager/Admin approval)."
            )

        if citations:
            cite_titles = ", ".join(
                f"[{c['citation_index']}] {c['title']}" for c in citations[:3]
            )
            lines.append(f"Knowledge Base Citations: {cite_titles}.")
        elif rag.get("insufficient_evidence"):
            lines.append("Knowledge Base Note: Insufficient matching SOP/manual documents found.")

        draft_summary = "\n".join(lines) if lines else "No matching enterprise records found."

        llm = get_llm_client()
        llm_resp = llm.generate(
            system_prompt=(
                "You are EnterpriseX AI Reporting Agent. Summarize ONLY the verified facts below. "
                "Do not invent metrics or bypass human approval requirements."
            ),
            user_prompt=draft_summary,
        )

        report_artifact = {}
        try:
            report_artifact = execute_allowlisted_tool(
                "reporting_generate_summary_report",
                user=user,
                title=f"AI Analysis - {state.get('intent', 'COPILOT')}",
                summary_lines=lines or [llm_resp.content],
                metrics=analytics,
            )
        except Exception:
            report_artifact = {}

        elapsed = int((time.perf_counter() - t0) * 1000)
        return {
            "final_answer": llm_resp.content,
            "llm_provider": llm_resp.provider,
            "llm_model": llm_resp.model,
            "report_artifact": report_artifact,
            "execution_trace": _record_trace(
                state,
                agent_name="ReportingAgent",
                action="generate_report_and_summary",
                status="SUCCESS",
                latency_ms=elapsed,
                summary={"pdf_generated": bool(report_artifact.get("relative_path"))},
            ),
        }

    return {
        "intent_router": intent_router_node,
        "sap_agent": sap_agent_node,
        "rag_agent": rag_agent_node,
        "ml_agent": ml_agent_node,
        "analytics_agent": analytics_agent_node,
        "maintenance_agent": maintenance_agent_node,
        "validation_agent": validation_agent_node,
        "reporting_agent": reporting_agent_node,
    }
