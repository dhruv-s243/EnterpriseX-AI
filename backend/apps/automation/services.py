from datetime import timedelta
from pathlib import Path
import time
from typing import Any
import uuid

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
import openpyxl
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from apps.accounts.models import Role
from apps.ai_agents.models import AgentExecutionRun
from apps.analytics.services import (
    compute_dashboard_kpis,
    compute_production_analytics,
    run_inventory_forecast,
    run_production_forecast,
)
from apps.audit_logs.services import log_approval_event, log_automation_execution
from apps.predictive_maintenance.services import evaluate_all_equipment_health
from apps.sap_integration.models import PurchaseOrder, WorkOrder
from apps.sap_integration.services import get_sap_service

from .models import (
    ApprovalRequest,
    AutomationWorkflow,
    GeneratedReport,
    Notification,
    WorkflowExecution,
)

DEFAULT_WORKFLOWS = [
    {
        "name": "Daily Production Report",
        "job_type": AutomationWorkflow.JobType.DAILY_PRODUCTION_REPORT,
        "description": "Generates daily PDF & Excel production efficiency and loss reports.",
        "cron_schedule": "0 7 * * *",
    },
    {
        "name": "Low-Stock Replenishment Alert",
        "job_type": AutomationWorkflow.JobType.LOW_STOCK_ALERT,
        "description": "Checks SAP MM inventory against reorder points and drafts PR approval requests.",
        "cron_schedule": "0 */4 * * *",
    },
    {
        "name": "Vendor Delay Monitor",
        "job_type": AutomationWorkflow.JobType.VENDOR_DELAY_ALERT,
        "description": "Detects delayed purchase orders past expected delivery dates.",
        "cron_schedule": "30 8 * * *",
    },
    {
        "name": "Predictive Maintenance Notification Sweep",
        "job_type": AutomationWorkflow.JobType.MAINTENANCE_ALERT_CHECK,
        "description": "Scores latest telemetry with Isolation Forest & PyTorch and notifies managers.",
        "cron_schedule": "30 */2 * * *",
    },
    {
        "name": "Scheduled ML Forecasts",
        "job_type": AutomationWorkflow.JobType.SCHEDULED_ML_PREDICTION,
        "description": "Runs XGBoost demand forecasts and production output forecasts.",
        "cron_schedule": "0 6 * * *",
    },
]


def ensure_default_workflows() -> None:
    for wf in DEFAULT_WORKFLOWS:
        AutomationWorkflow.objects.get_or_create(
            job_type=wf["job_type"],
            defaults={
                "name": wf["name"],
                "description": wf["description"],
                "cron_schedule": wf["cron_schedule"],
            },
        )


def emit_notification(
    *,
    category: str,
    title: str,
    message: str,
    severity: str = Notification.Severity.INFO,
    recipient=None,
    target_role: str = Role.MANAGER,
    metadata: dict[str, Any] | None = None,
) -> Notification:
    return Notification.objects.create(
        recipient=recipient,
        target_role=target_role,
        category=category,
        title=title[:200],
        message=message,
        severity=severity,
        metadata=metadata or {},
    )


def generate_pdf_and_xlsx_reports(
    *,
    title: str,
    report_type: str,
    summary_lines: list[str],
    table_headers: list[str],
    table_rows: list[list[Any]],
    summary_data: dict[str, Any],
    created_by=None,
    ai_execution_run: AgentExecutionRun | None = None,
) -> dict[str, GeneratedReport]:
    reports_dir = Path(settings.MEDIA_ROOT) / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{report_type.lower()}_{uuid.uuid4().hex[:8]}"

    # 1. PDF report
    pdf_rel = f"reports/{stem}.pdf"
    pdf_path = Path(settings.MEDIA_ROOT) / pdf_rel
    c = canvas.Canvas(str(pdf_path), pagesize=letter)
    _, height = letter
    y = height - 50
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y, f"EnterpriseX AI - {title[:68]}")
    y -= 20
    c.setFont("Helvetica", 9)
    c.drawString(50, y, f"Generated: {timezone.now().isoformat()}")
    y -= 25
    c.setFont("Helvetica", 10)
    for line in summary_lines:
        for chunk in [line[i : i + 92] for i in range(0, max(1, len(line)), 92)]:
            if y < 60:
                c.showPage()
                y = height - 50
                c.setFont("Helvetica", 10)
            c.drawString(50, y, chunk)
            y -= 14
    c.save()

    pdf_obj = GeneratedReport.objects.create(
        title=title,
        report_type=report_type,
        file_format=GeneratedReport.FileFormat.PDF,
        file_path=pdf_rel,
        summary=summary_data,
        created_by=created_by,
        ai_execution_run=ai_execution_run,
    )

    # 2. Excel report
    xlsx_rel = f"reports/{stem}.xlsx"
    xlsx_path = Path(settings.MEDIA_ROOT) / xlsx_rel
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append(["EnterpriseX AI Report", title])
    ws.append(["Generated At", timezone.now().isoformat()])
    ws.append([])
    for line in summary_lines:
        ws.append([line])
    if table_headers:
        ws2 = wb.create_sheet("Details")
        ws2.append(table_headers)
        for row in table_rows:
            ws2.append(row)
    wb.save(xlsx_path)

    xlsx_obj = GeneratedReport.objects.create(
        title=f"{title} (Excel)",
        report_type=report_type,
        file_format=GeneratedReport.FileFormat.XLSX,
        file_path=xlsx_rel,
        summary=summary_data,
        created_by=created_by,
        ai_execution_run=ai_execution_run,
    )
    return {"pdf": pdf_obj, "xlsx": xlsx_obj}


def create_approval_request(
    *,
    action_type: str,
    title: str,
    description: str,
    target_entity_type: str,
    target_entity_id: str,
    payload: dict[str, Any],
    requested_by=None,
    ai_execution_run: AgentExecutionRun | None = None,
    idempotency_key: str | None = None,
) -> ApprovalRequest:
    """Create an idempotent human-in-the-loop approval request and notify managers."""
    idem_key = idempotency_key or f"{action_type}:{target_entity_type}:{target_entity_id}"
    existing = ApprovalRequest.objects.filter(idempotency_key=idem_key).first()
    if existing:
        return existing

    approval_ref = f"APR-{uuid.uuid4().hex[:8].upper()}"
    approval = ApprovalRequest.objects.create(
        approval_reference=approval_ref,
        action_type=action_type,
        title=title[:200],
        description=description,
        target_system="MOCK_SAP_S4HANA",
        target_entity_type=target_entity_type,
        target_entity_id=target_entity_id,
        payload=payload,
        ai_execution_run=ai_execution_run,
        requested_by=requested_by,
        status=ApprovalRequest.Status.PENDING,
        idempotency_key=idem_key,
    )
    req_email = requested_by.email if requested_by else "system@enterprisex.local"
    log_approval_event(
        approval_id=approval.approval_reference,
        requested_by_email=req_email,
        action_type=action_type,
        target_system="MOCK_SAP_S4HANA",
        decision="PENDING",
        reason=description,
        payload_snapshot=payload,
    )
    emit_notification(
        category=Notification.Category.APPROVAL_REQUIRED,
        title=f"Approval Required: {title[:150]}",
        message=(
            f"{req_email} requested approval ({approval.approval_reference}) for "
            f"{target_entity_type} {target_entity_id}."
        ),
        severity=Notification.Severity.WARNING,
        target_role=Role.MANAGER,
        metadata={
            "approval_id": str(approval.id),
            "approval_reference": approval.approval_reference,
            "target_entity_id": target_entity_id,
        },
    )
    return approval


@transaction.atomic
def decide_approval_request(
    *,
    approval: ApprovalRequest,
    reviewer,
    decision: str,
    reason: str = "",
) -> dict[str, Any]:
    """Approve or reject a pending request, executing approved SAP writes and generating final report."""
    if not reviewer.has_role(Role.ADMIN, Role.MANAGER):
        raise PermissionError("Only Manager or Admin users can approve or reject requests.")

    locked = ApprovalRequest.objects.select_for_update().get(id=approval.id)
    if locked.status != ApprovalRequest.Status.PENDING:
        raise ValueError(
            f"Approval request {locked.approval_reference} already decided ({locked.status})."
        )

    normalized = decision.strip().upper()
    if normalized not in {ApprovalRequest.Status.APPROVED, ApprovalRequest.Status.REJECTED}:
        raise ValueError("Decision must be 'APPROVED' or 'REJECTED'.")

    sap_result: dict[str, Any] = {}
    generated_reports: dict[str, GeneratedReport] = {}

    if normalized == ApprovalRequest.Status.APPROVED:
        sap = get_sap_service(actor=reviewer)
        if locked.action_type == ApprovalRequest.ActionType.SAP_PM_WORK_ORDER_RELEASE:
            sap_result = sap.approve_and_sync_work_order(
                work_order_number=locked.target_entity_id,
                approved_by_email=reviewer.email,
                approval_reference=locked.approval_reference,
            )
        elif locked.action_type == ApprovalRequest.ActionType.SAP_MM_PR_APPROVAL:
            p = locked.payload
            sap_result = sap.create_purchase_requisition_from_approval(
                material_number=p["material_number"],
                plant_code=p.get("plant_code", "1000"),
                quantity=float(p.get("quantity", 10)),
                required_date=(timezone.localdate() + timedelta(days=5)),
                requested_by_email=(
                    locked.requested_by.email if locked.requested_by else "automation@enterprisex.local"
                ),
                approved_by_email=reviewer.email,
                approval_reference=locked.approval_reference,
            )

        locked.status = ApprovalRequest.Status.APPROVED

        # Generate final executive PDF + Excel report on approval (Step 15 of E2E workflow)
        run = locked.ai_execution_run
        analytics_snap = (run.analytics_snapshot if run else {}) or {}
        summary_lines = [
            f"Approval Reference: {locked.approval_reference} | Approved By: {reviewer.email}",
            f"Action Executed: {locked.action_type} ({locked.target_entity_type}: {locked.target_entity_id})",
            f"SAP Sync Result: {sap_result}",
        ]
        if analytics_snap:
            summary_lines.append(
                f"Production Loss Summary ({analytics_snap.get('analysis_date')}): "
                f"Planned={analytics_snap.get('total_planned_qty')}, "
                f"Actual={analytics_snap.get('total_actual_qty')}, "
                f"Loss={analytics_snap.get('total_loss_qty')} units, "
                f"Efficiency={analytics_snap.get('efficiency_pct')}%."
            )
        machines = analytics_snap.get("responsible_machines") or []
        table_rows = [
            [
                m.get("equipment_id"),
                m.get("equipment_name"),
                m.get("loss_units"),
                m.get("downtime_minutes"),
            ]
            for m in machines
        ]
        generated_reports = generate_pdf_and_xlsx_reports(
            title=f"Approved Execution Report - {locked.target_entity_id}",
            report_type="PRODUCTION_LOSS",
            summary_lines=summary_lines,
            table_headers=["Equipment ID", "Equipment Name", "Loss Units", "Downtime (min)"],
            table_rows=table_rows,
            summary_data={"approval_reference": locked.approval_reference, "sap_result": sap_result},
            created_by=reviewer,
            ai_execution_run=run,
        )
        if run:
            run.status = AgentExecutionRun.Status.COMPLETED
            run.report_file_path = generated_reports["pdf"].file_path
            run.save(update_fields=["status", "report_file_path"])
    else:
        locked.status = ApprovalRequest.Status.REJECTED
        if locked.action_type == ApprovalRequest.ActionType.SAP_PM_WORK_ORDER_RELEASE:
            WorkOrder.objects.filter(work_order_number=locked.target_entity_id).update(
                status=WorkOrder.Status.REJECTED
            )
        if locked.ai_execution_run:
            locked.ai_execution_run.status = AgentExecutionRun.Status.COMPLETED
            locked.ai_execution_run.save(update_fields=["status"])

    locked.reviewed_by = reviewer
    locked.decision_reason = reason
    locked.reviewed_at = timezone.now()
    locked.save()

    log_approval_event(
        approval_id=locked.approval_reference,
        requested_by_email=(
            locked.requested_by.email if locked.requested_by else "system@enterprisex.local"
        ),
        reviewed_by_email=reviewer.email,
        action_type=locked.action_type,
        target_system=locked.target_system,
        decision=locked.status,
        reason=reason,
        payload_snapshot=sap_result or locked.payload,
    )
    emit_notification(
        category=Notification.Category.REPORT_READY if generated_reports else Notification.Category.APPROVAL_REQUIRED,
        title=f"Request {locked.status}: {locked.approval_reference}",
        message=f"{reviewer.email} marked {locked.target_entity_id} as {locked.status}.",
        severity=Notification.Severity.INFO,
        recipient=locked.requested_by,
        target_role="",
        metadata={"approval_reference": locked.approval_reference, "sap_result": sap_result},
    )

    return {
        "approval_id": str(locked.id),
        "approval_reference": locked.approval_reference,
        "status": locked.status,
        "reviewed_by": reviewer.email,
        "sap_result": sap_result,
        "reports": {
            fmt: {"id": str(rep.id), "file_path": rep.file_path}
            for fmt, rep in generated_reports.items()
        },
    }


def execute_workflow(
    *,
    workflow: AutomationWorkflow,
    trigger_type: str = "MANUAL",
    idempotency_key: str | None = None,
    triggered_by=None,
) -> dict[str, Any]:
    """Execute an automation workflow idempotently and record audit + execution logs."""
    ensure_default_workflows()
    idem_key = idempotency_key or f"{workflow.job_type}:{uuid.uuid4().hex[:12]}"

    existing = WorkflowExecution.objects.filter(idempotency_key=idem_key).first()
    if existing and existing.status == WorkflowExecution.Status.SUCCESS:
        log_automation_execution(
            job_name=workflow.name,
            trigger_type=trigger_type,
            idempotency_key=idem_key,
            status="SKIPPED",
            details={"reason": "Duplicate idempotency_key prevented"},
            duration_ms=0,
        )
        return {
            "execution_id": str(existing.id),
            "workflow": workflow.name,
            "status": WorkflowExecution.Status.SKIPPED_DUPLICATE,
            "duplicate_prevented": True,
            "idempotency_key": idem_key,
            "result_summary": existing.result_summary,
        }

    try:
        execution = WorkflowExecution.objects.create(
            workflow=workflow,
            idempotency_key=idem_key,
            trigger_type=trigger_type,
            status=WorkflowExecution.Status.STARTED,
            triggered_by=triggered_by if (triggered_by and getattr(triggered_by, "is_authenticated", False)) else None,
        )
    except IntegrityError:
        existing = WorkflowExecution.objects.get(idempotency_key=idem_key)
        return {
            "execution_id": str(existing.id),
            "workflow": workflow.name,
            "status": WorkflowExecution.Status.SKIPPED_DUPLICATE,
            "duplicate_prevented": True,
            "idempotency_key": idem_key,
            "result_summary": existing.result_summary,
        }

    t0 = time.perf_counter()
    try:
        summary: dict[str, Any] = {}
        report_path = ""

        if workflow.job_type == AutomationWorkflow.JobType.DAILY_PRODUCTION_REPORT:
            kpis = compute_dashboard_kpis()
            prod = compute_production_analytics(days=7)
            lines = [
                f"Total Planned: {kpis['total_production']['planned_qty']} | "
                f"Actual: {kpis['total_production']['actual_qty']} | "
                f"Loss: {kpis['total_production']['loss_qty']}",
                f"Overall Production Efficiency: {kpis['production_efficiency_pct']}%",
                f"Total Downtime: {kpis['machine_downtime']['total_minutes']} minutes",
            ]
            rows = [
                [d["date"], d["planned_qty"], d["actual_qty"], d["loss_qty"], d["efficiency_pct"]]
                for d in prod["daily_trend"]
            ]
            reps = generate_pdf_and_xlsx_reports(
                title="Daily Enterprise Production Report",
                report_type="DAILY_PRODUCTION",
                summary_lines=lines,
                table_headers=["Date", "Planned", "Actual", "Loss", "Efficiency %"],
                table_rows=rows,
                summary_data=kpis,
                created_by=triggered_by,
            )
            report_path = reps["pdf"].file_path
            summary = {
                "kpis": kpis,
                "pdf_report_id": str(reps["pdf"].id),
                "xlsx_report_id": str(reps["xlsx"].id),
            }
            emit_notification(
                category=Notification.Category.REPORT_READY,
                title="Daily Production Report Generated",
                message=f"Efficiency: {kpis['production_efficiency_pct']}%. PDF & Excel ready.",
                severity=Notification.Severity.INFO,
                target_role=Role.MANAGER,
                metadata=summary,
            )

        elif workflow.job_type == AutomationWorkflow.JobType.LOW_STOCK_ALERT:
            sap = get_sap_service(actor=triggered_by)
            inv = sap.get_inventory(low_stock_only=True)
            low_items = inv.get("results", [])
            approval_refs = []
            for item in low_items:
                mat = item["material_number"]
                apr = create_approval_request(
                    action_type=ApprovalRequest.ActionType.SAP_MM_PR_APPROVAL,
                    title=f"Replenish Low-Stock Material {mat}",
                    description=(
                        f"Stock ({item['unrestricted_qty']}) is at/below reorder point "
                        f"({item['reorder_point']})."
                    ),
                    target_entity_type="PurchaseRequisition",
                    target_entity_id=mat,
                    payload={
                        "material_number": mat,
                        "plant_code": item["plant_code"],
                        "quantity": max(10.0, float(item["reorder_point"]) * 2),
                    },
                    requested_by=triggered_by,
                    idempotency_key=f"LOW_STOCK:{idem_key}:{mat}",
                )
                approval_refs.append(apr.approval_reference)
            emit_notification(
                category=Notification.Category.LOW_STOCK,
                title=f"Low-Stock Alert: {len(low_items)} SKU(s) Below Reorder Point",
                message=", ".join(i["material_number"] for i in low_items) or "All SKUs healthy.",
                severity=Notification.Severity.WARNING if low_items else Notification.Severity.INFO,
                target_role=Role.MANAGER,
            )
            summary = {"low_stock_count": len(low_items), "approval_references": approval_refs}

        elif workflow.job_type == AutomationWorkflow.JobType.VENDOR_DELAY_ALERT:
            today = timezone.localdate()
            delayed = PurchaseOrder.objects.select_related("vendor", "material").filter(
                status=PurchaseOrder.Status.DELAYED
            ) | PurchaseOrder.objects.select_related("vendor", "material").filter(
                status__in=[PurchaseOrder.Status.OPEN, PurchaseOrder.Status.PARTIAL],
                expected_delivery_date__lt=today,
            )
            delayed_list = [
                {
                    "po_number": po.po_number,
                    "vendor": po.vendor.name,
                    "material": po.material.material_number,
                    "expected_delivery_date": po.expected_delivery_date.isoformat(),
                }
                for po in delayed.distinct()
            ]
            if delayed_list:
                emit_notification(
                    category=Notification.Category.VENDOR_DELAY,
                    title=f"Vendor Delay Alert: {len(delayed_list)} Purchase Order(s) Delayed",
                    message=", ".join(d["po_number"] for d in delayed_list),
                    severity=Notification.Severity.WARNING,
                    target_role=Role.MANAGER,
                    metadata={"delayed_orders": delayed_list},
                )
            summary = {"delayed_po_count": len(delayed_list), "delayed_orders": delayed_list}

        elif workflow.job_type == AutomationWorkflow.JobType.MAINTENANCE_ALERT_CHECK:
            machines = evaluate_all_equipment_health()
            flagged = [
                m for m in machines if m["is_anomaly"] or m["failure_probability"] >= 0.45
            ]
            if flagged:
                emit_notification(
                    category=Notification.Category.MAINTENANCE,
                    title=f"Predictive Maintenance Alert: {len(flagged)} Machine(s) At Risk",
                    message=", ".join(
                        f"{m['equipment_id']} (risk={m['failure_probability']:.2f})"
                        for m in flagged
                    ),
                    severity=Notification.Severity.CRITICAL,
                    target_role=Role.MANAGER,
                )
            summary = {"machines_evaluated": len(machines), "flagged_count": len(flagged)}

        elif workflow.job_type == AutomationWorkflow.JobType.SCHEDULED_ML_PREDICTION:
            inv_f = run_inventory_forecast(material_number="MAT-SP-901", horizon_days=7, user=triggered_by)
            prod_f = run_production_forecast(work_center="WC-MACH-01", horizon_days=7, user=triggered_by)
            summary = {
                "inventory_7d_demand_MAT-SP-901": inv_f["total_predicted_demand"],
                "production_forecast_points": len(prod_f["forecasts"]),
            }

        duration_ms = int((time.perf_counter() - t0) * 1000)
        execution.status = WorkflowExecution.Status.SUCCESS
        execution.result_summary = summary
        execution.report_file_path = report_path
        execution.duration_ms = duration_ms
        execution.save()

        workflow.last_run_at = timezone.now()
        workflow.last_status = WorkflowExecution.Status.SUCCESS
        workflow.save(update_fields=["last_run_at", "last_status", "updated_at"])

        log_automation_execution(
            job_name=workflow.name,
            trigger_type=trigger_type,
            idempotency_key=idem_key,
            status="SUCCESS",
            details=summary,
            duration_ms=duration_ms,
        )
        return {
            "execution_id": str(execution.id),
            "workflow": workflow.name,
            "status": execution.status,
            "duplicate_prevented": False,
            "idempotency_key": idem_key,
            "report_file_path": report_path,
            "result_summary": summary,
            "duration_ms": duration_ms,
        }
    except Exception as exc:
        duration_ms = int((time.perf_counter() - t0) * 1000)
        execution.status = WorkflowExecution.Status.FAILED
        execution.error_message = str(exc)
        execution.duration_ms = duration_ms
        execution.save()

        workflow.last_run_at = timezone.now()
        workflow.last_status = WorkflowExecution.Status.FAILED
        workflow.save(update_fields=["last_run_at", "last_status", "updated_at"])

        log_automation_execution(
            job_name=workflow.name,
            trigger_type=trigger_type,
            idempotency_key=idem_key,
            status="FAILED",
            details={"error": str(exc)},
            duration_ms=duration_ms,
        )
        raise
