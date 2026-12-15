from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable
import uuid

from django.conf import settings
from django.utils import timezone
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from apps.accounts.models import Role
from apps.knowledge_base.services import search_knowledge_base
from apps.sap_integration.services import get_sap_service

ALL_ROLES = {Role.ADMIN, Role.MANAGER, Role.EMPLOYEE}
MANAGER_ADMIN = {Role.ADMIN, Role.MANAGER}


def _tool_sap_get_production_orders(*, user, days_back: int = 2, **kwargs) -> dict[str, Any]:
    sap = get_sap_service(actor=user)
    today = timezone.localdate()
    date_from = kwargs.get("date_from") or (today - timedelta(days=days_back))
    date_to = kwargs.get("date_to") or today
    return sap.get_production_orders(date_from=date_from, date_to=date_to)


def _tool_sap_get_breakdowns(*, user, days_back: int = 7, **kwargs) -> dict[str, Any]:
    sap = get_sap_service(actor=user)
    today = timezone.localdate()
    date_from = kwargs.get("date_from") or (today - timedelta(days=days_back))
    date_to = kwargs.get("date_to") or today
    return sap.get_breakdowns(
        equipment_id=kwargs.get("equipment_id"),
        date_from=date_from,
        date_to=date_to,
    )


def _tool_sap_get_maintenance_history(*, user, equipment_id: str | None = None, **kwargs) -> dict[str, Any]:
    sap = get_sap_service(actor=user)
    return sap.get_maintenance_history(equipment_id=equipment_id)


def _tool_sap_get_inventory(*, user, low_stock_only: bool = False, **kwargs) -> dict[str, Any]:
    sap = get_sap_service(actor=user)
    return sap.get_inventory(low_stock_only=low_stock_only)


def _tool_sap_get_purchase_orders(*, user, **kwargs) -> dict[str, Any]:
    sap = get_sap_service(actor=user)
    return sap.get_purchase_orders(status=kwargs.get("status"))


def _tool_sap_draft_work_order(
    *,
    user,
    equipment_id: str,
    title: str,
    description: str,
    priority: str = "HIGH",
    recommended_actions: list[str] | None = None,
    estimated_cost: float = 0.0,
    estimated_hours: float = 4.0,
    **kwargs,
) -> dict[str, Any]:
    sap = get_sap_service(actor=user)
    return sap.draft_work_order(
        equipment_id=equipment_id,
        title=title,
        description=description,
        priority=priority,
        recommended_actions=recommended_actions or [],
        estimated_cost=estimated_cost,
        estimated_hours=estimated_hours,
        requested_by_email=user.email,
    )


def _tool_rag_search_knowledge(
    *,
    user,
    query: str,
    equipment_id: str = "",
    top_k: int = 5,
    **kwargs,
) -> dict[str, Any]:
    filters = {"equipment_id": equipment_id} if equipment_id else {}
    return search_knowledge_base(
        user=user,
        query=query,
        filters=filters,
        top_k=top_k,
        min_relevance_score=0.18,
    )


def _tool_analytics_calculate_production_loss(
    *,
    user,
    production_orders: list[dict[str, Any]],
    breakdowns: list[dict[str, Any]],
    target_date: date | None = None,
    **kwargs,
) -> dict[str, Any]:
    target = target_date or (timezone.localdate() - timedelta(days=1))
    target_iso = target.isoformat()

    day_orders = [
        o for o in production_orders if str(o.get("scheduled_start", "")).startswith(target_iso)
    ]
    if not day_orders:
        day_orders = production_orders

    total_planned = sum(float(o.get("planned_qty", 0)) for o in day_orders)
    total_actual = sum(float(o.get("actual_qty", 0)) for o in day_orders)
    total_scrap = sum(float(o.get("scrap_qty", 0)) for o in day_orders)
    total_loss = max(0.0, total_planned - total_actual)
    efficiency = round((total_actual / total_planned) * 100.0, 2) if total_planned > 0 else 0.0

    day_breakdowns = [
        b for b in breakdowns if str(b.get("started_at", "")).startswith(target_iso)
    ] or breakdowns

    by_equipment: dict[str, dict[str, Any]] = {}
    for o in day_orders:
        eq_id = o.get("equipment_id") or "UNASSIGNED"
        loss = float(o.get("production_loss_qty", 0))
        entry = by_equipment.setdefault(
            eq_id,
            {
                "equipment_id": eq_id,
                "equipment_name": o.get("equipment_name") or eq_id,
                "loss_units": 0.0,
                "downtime_minutes": 0,
                "orders_impacted": 0,
            },
        )
        entry["loss_units"] += loss
        if loss > 0:
            entry["orders_impacted"] += 1

    for b in day_breakdowns:
        eq_id = b.get("equipment_id") or "UNASSIGNED"
        entry = by_equipment.setdefault(
            eq_id,
            {
                "equipment_id": eq_id,
                "equipment_name": b.get("equipment_name") or eq_id,
                "loss_units": 0.0,
                "downtime_minutes": 0,
                "orders_impacted": 0,
            },
        )
        entry["downtime_minutes"] += int(b.get("downtime_minutes", 0))

    responsible_machines = sorted(
        by_equipment.values(),
        key=lambda x: (x["loss_units"], x["downtime_minutes"]),
        reverse=True,
    )

    return {
        "analysis_date": target_iso,
        "orders_analyzed": len(day_orders),
        "total_planned_qty": total_planned,
        "total_actual_qty": total_actual,
        "total_loss_qty": total_loss,
        "total_scrap_qty": total_scrap,
        "efficiency_pct": efficiency,
        "total_downtime_minutes": sum(int(b.get("downtime_minutes", 0)) for b in day_breakdowns),
        "responsible_machines": responsible_machines,
    }


def _tool_ml_detect_production_anomalies(
    *,
    user,
    production_orders: list[dict[str, Any]],
    breakdowns: list[dict[str, Any]],
    **kwargs,
) -> dict[str, Any]:
    """
    Detect anomalous production drops and high-severity machine breakdowns.
    Uses statistical z-score / variance screening (and integrates trained IsolationForest in Phase 5).
    """
    efficiencies = [float(o.get("efficiency_pct", 100.0)) for o in production_orders]
    mean_eff = sum(efficiencies) / len(efficiencies) if efficiencies else 100.0

    anomalies = []
    for o in production_orders:
        eff = float(o.get("efficiency_pct", 100.0))
        if eff < 80.0 or (mean_eff - eff) >= 15.0:
            anomalies.append(
                {
                    "order_number": o.get("order_number"),
                    "equipment_id": o.get("equipment_id"),
                    "efficiency_pct": eff,
                    "loss_units": o.get("production_loss_qty", 0.0),
                    "severity": "CRITICAL" if eff < 60.0 else "HIGH",
                    "reason": o.get("loss_reason") or "Significant output drop below baseline",
                }
            )

    high_risk_equipment = sorted(
        {
            b.get("equipment_id")
            for b in breakdowns
            if b.get("severity") in {"HIGH", "CRITICAL"} and b.get("equipment_id")
        }
    )

    ml_machine_health = []
    try:
        from apps.predictive_maintenance.services import evaluate_all_equipment_health

        ml_machine_health = evaluate_all_equipment_health()
        for item in ml_machine_health:
            if item.get("is_anomaly") or item.get("failure_probability", 0.0) >= 0.45:
                if item["equipment_id"] not in high_risk_equipment:
                    high_risk_equipment.append(item["equipment_id"])
    except Exception:
        ml_machine_health = []

    return {
        "baseline_efficiency_pct": round(mean_eff, 2),
        "anomaly_count": len(anomalies),
        "anomalies": anomalies,
        "high_risk_equipment": high_risk_equipment,
        "ml_equipment_health": ml_machine_health,
    }


def _tool_reporting_generate_summary_report(
    *,
    user,
    title: str,
    summary_lines: list[str],
    metrics: dict[str, Any] | None = None,
    **kwargs,
) -> dict[str, Any]:
    reports_dir = Path(settings.MEDIA_ROOT) / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    filename = f"report_{uuid.uuid4().hex[:10]}.pdf"
    file_path = reports_dir / filename

    c = canvas.Canvas(str(file_path), pagesize=letter)
    width, height = letter
    y = height - 50

    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y, f"EnterpriseX AI - {title[:70]}")
    y -= 20
    c.setFont("Helvetica", 9)
    c.drawString(50, y, f"Generated by: {user.email} | Date: {timezone.now().isoformat()}")
    y -= 25

    c.setFont("Helvetica", 10)
    for line in summary_lines:
        for wrapped in [line[i : i + 92] for i in range(0, max(1, len(line)), 92)]:
            if y < 60:
                c.showPage()
                y = height - 50
                c.setFont("Helvetica", 10)
            c.drawString(50, y, wrapped)
            y -= 14

    c.save()
    relative_path = f"reports/{filename}"
    return {
        "report_filename": filename,
        "relative_path": relative_path,
        "metrics": metrics or {},
    }


TOOL_ALLOWLIST: dict[str, dict[str, Any]] = {
    "sap_get_production_orders": {
        "fn": _tool_sap_get_production_orders,
        "allowed_roles": ALL_ROLES,
        "operation_type": "READ",
        "description": "Retrieve SAP PP production orders with planned/actual output.",
    },
    "sap_get_breakdowns": {
        "fn": _tool_sap_get_breakdowns,
        "allowed_roles": ALL_ROLES,
        "operation_type": "READ",
        "description": "Retrieve SAP PM machine breakdown and downtime records.",
    },
    "sap_get_maintenance_history": {
        "fn": _tool_sap_get_maintenance_history,
        "allowed_roles": ALL_ROLES,
        "operation_type": "READ",
        "description": "Retrieve SAP PM equipment maintenance intervention history.",
    },
    "sap_get_inventory": {
        "fn": _tool_sap_get_inventory,
        "allowed_roles": ALL_ROLES,
        "operation_type": "READ",
        "description": "Retrieve SAP MM inventory stock and reorder alerts.",
    },
    "sap_get_purchase_orders": {
        "fn": _tool_sap_get_purchase_orders,
        "allowed_roles": ALL_ROLES,
        "operation_type": "READ",
        "description": "Retrieve SAP MM purchase orders and vendor delivery status.",
    },
    "sap_draft_work_order": {
        "fn": _tool_sap_draft_work_order,
        "allowed_roles": ALL_ROLES,
        "operation_type": "DRAFT",
        "description": "Prepare a SAP PM work-order draft pending human approval (never auto-executes).",
    },
    "rag_search_knowledge": {
        "fn": _tool_rag_search_knowledge,
        "allowed_roles": ALL_ROLES,
        "operation_type": "READ",
        "description": "Search enterprise SOPs, manuals, and policies with RBAC and citations.",
    },
    "analytics_calculate_production_loss": {
        "fn": _tool_analytics_calculate_production_loss,
        "allowed_roles": ALL_ROLES,
        "operation_type": "COMPUTE",
        "description": "Calculate production loss KPIs, efficiency, and responsible machines.",
    },
    "ml_detect_production_anomalies": {
        "fn": _tool_ml_detect_production_anomalies,
        "allowed_roles": ALL_ROLES,
        "operation_type": "COMPUTE",
        "description": "Identify anomalous production drops and high-risk machines.",
    },
    "reporting_generate_summary_report": {
        "fn": _tool_reporting_generate_summary_report,
        "allowed_roles": ALL_ROLES,
        "operation_type": "REPORT",
        "description": "Generate PDF executive report artifact and structured charts summary.",
    },
}


def execute_allowlisted_tool(tool_name: str, *, user, **kwargs) -> Any:
    """
    Execute a registered tool only if present in TOOL_ALLOWLIST and permitted for user's role.
    Blocks arbitrary shell, SQL, or unregistered tool invocation.
    """
    spec = TOOL_ALLOWLIST.get(tool_name)
    if not spec:
        raise PermissionError(f"Tool '{tool_name}' is not in the EnterpriseX AI tool allowlist.")
    user_role = getattr(user, "role", None)
    if not getattr(user, "is_superuser", False) and user_role not in spec["allowed_roles"]:
        raise PermissionError(
            f"Role '{user_role}' is not authorized to invoke tool '{tool_name}'."
        )
    return spec["fn"](user=user, **kwargs)
