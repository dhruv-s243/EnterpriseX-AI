from datetime import date, datetime, time
from decimal import Decimal
import uuid
from typing import Any

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from apps.audit_logs.models import SAPTransactionLog
from apps.audit_logs.services import log_sap_transaction
from apps.sap_integration.models import (
    BreakdownRecord,
    Equipment,
    ExpenseRecord,
    InventoryStock,
    InvoiceRecord,
    MaintenanceHistory,
    MaintenanceNotification,
    Material,
    ProductionOrder,
    PurchaseOrder,
    PurchaseRequisition,
    SalesOrder,
    WorkOrder,
)
from .base import BaseSAPConnector


class MockSAPService(BaseSAPConnector):
    """
    Simulated SAP S/4HANA ERP service backed by PostgreSQL/Django ORM.
    Clearly marks every response as simulated and logs all operations in SAPTransactionLog.
    """

    is_simulated: bool = True

    def __init__(self, actor=None):
        self.actor = actor

    def _log(
        self,
        *,
        sap_module: str,
        operation: str,
        endpoint: str,
        entity_type: str,
        entity_id: str = "",
        approval_reference: str = "",
        status: str = SAPTransactionLog.Status.SUCCESS,
        request_payload: dict | None = None,
        response_summary: dict | None = None,
    ) -> None:
        log_sap_transaction(
            actor=self.actor,
            sap_module=sap_module,
            operation=operation,
            endpoint=endpoint,
            entity_type=entity_type,
            entity_id=entity_id,
            is_simulated=True,
            approval_reference=approval_reference,
            status=status,
            request_payload=request_payload,
            response_summary=response_summary,
        )

    def _envelope(self, items: list[dict[str, Any]], entity_set: str) -> dict[str, Any]:
        return {
            "is_simulated": True,
            "sap_source": "MOCK_SAP_S4HANA",
            "entity_set": entity_set,
            "count": len(items),
            "results": items,
        }

    def get_inventory(
        self,
        *,
        plant_code: str | None = None,
        material_number: str | None = None,
        low_stock_only: bool = False,
    ) -> dict[str, Any]:
        qs = InventoryStock.objects.select_related("material").all()
        if plant_code:
            qs = qs.filter(plant_code=plant_code)
        if material_number:
            qs = qs.filter(material__material_number=material_number)
        if low_stock_only:
            qs = qs.filter(unrestricted_qty__lte=F("material__reorder_point"))

        results = [
            {
                "material_number": s.material.material_number,
                "description": s.material.description,
                "material_type": s.material.material_type,
                "plant_code": s.plant_code,
                "storage_location": s.storage_location,
                "unrestricted_qty": float(s.unrestricted_qty),
                "reserved_qty": float(s.reserved_qty),
                "quality_inspection_qty": float(s.quality_inspection_qty),
                "reorder_point": float(s.material.reorder_point),
                "safety_stock": float(s.material.safety_stock),
                "base_unit": s.material.base_unit,
                "is_low_stock": s.is_low_stock,
            }
            for s in qs
        ]
        self._log(
            sap_module="MM",
            operation="READ",
            endpoint="/sap/mm/inventory",
            entity_type="InventoryStock",
            request_payload={
                "plant_code": plant_code,
                "material_number": material_number,
                "low_stock_only": low_stock_only,
            },
            response_summary={"count": len(results)},
        )
        return self._envelope(results, "InventoryStockSet")

    def get_production_orders(
        self,
        *,
        plant_code: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        qs = ProductionOrder.objects.select_related("material", "equipment").all()
        if plant_code:
            qs = qs.filter(plant_code=plant_code)
        if status:
            qs = qs.filter(status=status)
        if date_from:
            start_dt = timezone.make_aware(datetime.combine(date_from, time.min))
            qs = qs.filter(scheduled_start__gte=start_dt)
        if date_to:
            end_dt = timezone.make_aware(datetime.combine(date_to, time.max))
            qs = qs.filter(scheduled_start__lte=end_dt)

        results = [
            {
                "order_number": po.order_number,
                "material_number": po.material.material_number,
                "material_description": po.material.description,
                "plant_code": po.plant_code,
                "work_center": po.work_center,
                "equipment_id": po.equipment.equipment_id if po.equipment else None,
                "equipment_name": po.equipment.name if po.equipment else None,
                "planned_qty": float(po.planned_qty),
                "actual_qty": float(po.actual_qty),
                "scrap_qty": float(po.scrap_qty),
                "production_loss_qty": po.production_loss_qty,
                "efficiency_pct": po.efficiency_pct,
                "shift": po.shift,
                "status": po.status,
                "loss_reason": po.loss_reason,
                "scheduled_start": po.scheduled_start.isoformat(),
                "scheduled_end": po.scheduled_end.isoformat(),
            }
            for po in qs
        ]
        self._log(
            sap_module="PP",
            operation="READ",
            endpoint="/sap/pp/production-orders",
            entity_type="ProductionOrder",
            request_payload={"plant_code": plant_code, "status": status},
            response_summary={"count": len(results)},
        )
        return self._envelope(results, "ProductionOrderSet")

    def get_equipment(
        self,
        *,
        plant_code: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        qs = Equipment.objects.all()
        if plant_code:
            qs = qs.filter(plant_code=plant_code)
        if status:
            qs = qs.filter(status=status)

        results = [
            {
                "equipment_id": eq.equipment_id,
                "name": eq.name,
                "equipment_type": eq.equipment_type,
                "plant_code": eq.plant_code,
                "work_center": eq.work_center,
                "criticality": eq.criticality,
                "status": eq.status,
                "operating_hours": eq.operating_hours,
                "last_maintenance_date": (
                    eq.last_maintenance_date.isoformat() if eq.last_maintenance_date else None
                ),
            }
            for eq in qs
        ]
        self._log(
            sap_module="PM",
            operation="READ",
            endpoint="/sap/pm/equipment",
            entity_type="Equipment",
            request_payload={"plant_code": plant_code, "status": status},
            response_summary={"count": len(results)},
        )
        return self._envelope(results, "EquipmentSet")

    def get_breakdowns(
        self,
        *,
        equipment_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        qs = BreakdownRecord.objects.select_related("equipment", "production_order").all()
        if equipment_id:
            qs = qs.filter(equipment__equipment_id=equipment_id)
        if date_from:
            start_dt = timezone.make_aware(datetime.combine(date_from, time.min))
            qs = qs.filter(started_at__gte=start_dt)
        if date_to:
            end_dt = timezone.make_aware(datetime.combine(date_to, time.max))
            qs = qs.filter(started_at__lte=end_dt)

        results = [
            {
                "breakdown_id": b.breakdown_id,
                "equipment_id": b.equipment.equipment_id,
                "equipment_name": b.equipment.name,
                "production_order": b.production_order.order_number if b.production_order else None,
                "started_at": b.started_at.isoformat(),
                "ended_at": b.ended_at.isoformat() if b.ended_at else None,
                "downtime_minutes": b.downtime_minutes,
                "failure_mode": b.failure_mode,
                "root_cause": b.root_cause,
                "severity": b.severity,
                "production_loss_units": float(b.production_loss_units),
            }
            for b in qs
        ]
        self._log(
            sap_module="PM",
            operation="READ",
            endpoint="/sap/pm/breakdowns",
            entity_type="BreakdownRecord",
            request_payload={"equipment_id": equipment_id},
            response_summary={"count": len(results)},
        )
        return self._envelope(results, "BreakdownRecordSet")

    def get_maintenance_history(self, *, equipment_id: str | None = None) -> dict[str, Any]:
        qs = MaintenanceHistory.objects.select_related("equipment").all()
        if equipment_id:
            qs = qs.filter(equipment__equipment_id=equipment_id)

        results = [
            {
                "record_number": m.record_number,
                "equipment_id": m.equipment.equipment_id,
                "equipment_name": m.equipment.name,
                "maintenance_type": m.maintenance_type,
                "performed_at": m.performed_at.isoformat(),
                "duration_hours": m.duration_hours,
                "technician_name": m.technician_name,
                "summary": m.summary,
                "parts_replaced": m.parts_replaced,
                "cost": float(m.cost),
            }
            for m in qs
        ]
        self._log(
            sap_module="PM",
            operation="READ",
            endpoint="/sap/pm/maintenance-history",
            entity_type="MaintenanceHistory",
            request_payload={"equipment_id": equipment_id},
            response_summary={"count": len(results)},
        )
        return self._envelope(results, "MaintenanceHistorySet")

    def get_purchase_orders(
        self,
        *,
        plant_code: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        qs = PurchaseOrder.objects.select_related("vendor", "material").all()
        if plant_code:
            qs = qs.filter(plant_code=plant_code)
        if status:
            qs = qs.filter(status=status)

        results = [
            {
                "po_number": po.po_number,
                "vendor_code": po.vendor.vendor_code,
                "vendor_name": po.vendor.name,
                "material_number": po.material.material_number,
                "quantity": float(po.quantity),
                "net_amount": float(po.net_amount),
                "currency": po.currency,
                "order_date": po.order_date.isoformat(),
                "expected_delivery_date": po.expected_delivery_date.isoformat(),
                "status": po.status,
            }
            for po in qs
        ]
        self._log(
            sap_module="MM",
            operation="READ",
            endpoint="/sap/mm/purchase-orders",
            entity_type="PurchaseOrder",
            request_payload={"plant_code": plant_code, "status": status},
            response_summary={"count": len(results)},
        )
        return self._envelope(results, "PurchaseOrderSet")

    def get_purchase_requisitions(
        self,
        *,
        plant_code: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        qs = PurchaseRequisition.objects.select_related("material").all()
        if plant_code:
            qs = qs.filter(plant_code=plant_code)
        if status:
            qs = qs.filter(status=status)

        results = [
            {
                "pr_number": pr.pr_number,
                "material_number": pr.material.material_number,
                "plant_code": pr.plant_code,
                "quantity": float(pr.quantity),
                "unit_price_estimate": float(pr.unit_price_estimate),
                "requested_date": pr.requested_date.isoformat(),
                "required_date": pr.required_date.isoformat(),
                "status": pr.status,
            }
            for pr in qs
        ]
        self._log(
            sap_module="MM",
            operation="READ",
            endpoint="/sap/mm/purchase-requisitions",
            entity_type="PurchaseRequisition",
            request_payload={"plant_code": plant_code, "status": status},
            response_summary={"count": len(results)},
        )
        return self._envelope(results, "PurchaseRequisitionSet")

    def get_financial_summary(self, *, plant_code: str | None = None) -> dict[str, Any]:
        expenses_qs = ExpenseRecord.objects.all()
        if plant_code:
            expenses_qs = expenses_qs.filter(plant_code=plant_code)
        total_expenses = float(expenses_qs.aggregate(total=Sum("amount"))["total"] or 0)
        total_invoices = float(InvoiceRecord.objects.aggregate(total=Sum("amount"))["total"] or 0)
        overdue_count = InvoiceRecord.objects.filter(status=InvoiceRecord.Status.OVERDUE).count()

        summary = {
            "is_simulated": True,
            "sap_source": "MOCK_SAP_S4HANA",
            "total_expenses": total_expenses,
            "total_invoices": total_invoices,
            "overdue_invoices": overdue_count,
        }
        self._log(
            sap_module="FI",
            operation="READ",
            endpoint="/sap/fi/summary",
            entity_type="FinancialSummary",
            request_payload={"plant_code": plant_code},
            response_summary=summary,
        )
        return summary

    def get_sales_orders(self, *, status: str | None = None) -> dict[str, Any]:
        qs = SalesOrder.objects.select_related("customer", "material").all()
        if status:
            qs = qs.filter(status=status)
        results = [
            {
                "so_number": so.so_number,
                "customer_code": so.customer.customer_code,
                "customer_name": so.customer.name,
                "material_number": so.material.material_number,
                "quantity": float(so.quantity),
                "net_value": float(so.net_value),
                "currency": so.currency,
                "requested_delivery_date": so.requested_delivery_date.isoformat(),
                "status": so.status,
            }
            for so in qs
        ]
        self._log(
            sap_module="SD",
            operation="READ",
            endpoint="/sap/sd/sales-orders",
            entity_type="SalesOrder",
            request_payload={"status": status},
            response_summary={"count": len(results)},
        )
        return self._envelope(results, "SalesOrderSet")

    @transaction.atomic
    def draft_work_order(
        self,
        *,
        equipment_id: str,
        title: str,
        description: str,
        priority: str = "HIGH",
        order_type: str = "PM01_CORRECTIVE",
        recommended_actions: list[str] | None = None,
        estimated_cost: float = 0.0,
        estimated_hours: float = 2.0,
        requested_by_email: str = "system@enterprisex.local",
        notification_number: str | None = None,
    ) -> dict[str, Any]:
        equipment = Equipment.objects.get(equipment_id=equipment_id)
        notification = None
        if notification_number:
            notification = MaintenanceNotification.objects.filter(
                notification_number=notification_number
            ).first()

        wo_number = f"WO-{uuid.uuid4().hex[:8].upper()}"
        wo = WorkOrder.objects.create(
            work_order_number=wo_number,
            equipment=equipment,
            notification=notification,
            order_type=order_type,
            priority=priority,
            title=title[:200],
            description=description,
            recommended_actions=recommended_actions or [],
            estimated_cost=Decimal(str(estimated_cost)),
            estimated_hours=estimated_hours,
            status=WorkOrder.Status.PENDING_APPROVAL,
            requested_by_email=requested_by_email,
            sap_sync_status="PENDING_HUMAN_APPROVAL",
            is_simulated=True,
        )
        result = {
            "work_order_number": wo.work_order_number,
            "equipment_id": equipment.equipment_id,
            "status": wo.status,
            "sap_sync_status": wo.sap_sync_status,
            "is_simulated": True,
        }
        self._log(
            sap_module="PM",
            operation="DRAFT",
            endpoint="/sap/pm/work-orders/draft",
            entity_type="WorkOrder",
            entity_id=wo.work_order_number,
            status=SAPTransactionLog.Status.PENDING_APPROVAL,
            request_payload={"equipment_id": equipment_id, "title": title, "priority": priority},
            response_summary=result,
        )
        return result

    @transaction.atomic
    def approve_and_sync_work_order(
        self,
        *,
        work_order_number: str,
        approved_by_email: str,
        approval_reference: str,
    ) -> dict[str, Any]:
        if not approved_by_email or not approval_reference:
            raise ValueError("Human approval reference and approver email are mandatory for SAP writes.")

        wo = WorkOrder.objects.select_for_update().get(work_order_number=work_order_number)
        if wo.status not in {WorkOrder.Status.DRAFT, WorkOrder.Status.PENDING_APPROVAL}:
            raise ValueError(f"Work order {work_order_number} cannot be approved from status {wo.status}.")

        wo.status = WorkOrder.Status.RELEASED
        wo.approved_by_email = approved_by_email
        wo.approval_reference = approval_reference
        wo.sap_sync_status = "SIMULATED_SYNCED"
        wo.save()

        if wo.notification:
            wo.notification.status = MaintenanceNotification.Status.CONVERTED_TO_WO
            wo.notification.save(update_fields=["status"])

        result = {
            "work_order_number": wo.work_order_number,
            "status": wo.status,
            "approved_by_email": wo.approved_by_email,
            "approval_reference": wo.approval_reference,
            "sap_sync_status": wo.sap_sync_status,
            "is_simulated": True,
        }
        self._log(
            sap_module="PM",
            operation="CREATE",
            endpoint="/sap/pm/work-orders/approve-sync",
            entity_type="WorkOrder",
            entity_id=wo.work_order_number,
            approval_reference=approval_reference,
            status=SAPTransactionLog.Status.SUCCESS,
            request_payload={"approved_by_email": approved_by_email},
            response_summary=result,
        )
        return result

    @transaction.atomic
    def create_purchase_requisition_from_approval(
        self,
        *,
        material_number: str,
        plant_code: str,
        quantity: float,
        required_date: date,
        requested_by_email: str,
        approved_by_email: str,
        approval_reference: str,
    ) -> dict[str, Any]:
        if not approved_by_email or not approval_reference:
            raise ValueError("Human approval reference and approver email are mandatory for SAP writes.")

        material = Material.objects.get(material_number=material_number)
        pr_number = f"PR-{uuid.uuid4().hex[:8].upper()}"
        pr = PurchaseRequisition.objects.create(
            pr_number=pr_number,
            material=material,
            plant_code=plant_code,
            quantity=Decimal(str(quantity)),
            unit_price_estimate=material.standard_price,
            requested_date=timezone.localdate(),
            required_date=required_date,
            status=PurchaseRequisition.Status.APPROVED,
            requested_by_email=requested_by_email,
            approved_by_email=approved_by_email,
            is_simulated=True,
        )
        result = {
            "pr_number": pr.pr_number,
            "material_number": material.material_number,
            "quantity": float(pr.quantity),
            "status": pr.status,
            "is_simulated": True,
        }
        self._log(
            sap_module="MM",
            operation="CREATE",
            endpoint="/sap/mm/purchase-requisitions",
            entity_type="PurchaseRequisition",
            entity_id=pr.pr_number,
            approval_reference=approval_reference,
            status=SAPTransactionLog.Status.SUCCESS,
            request_payload={"material_number": material_number, "quantity": quantity},
            response_summary=result,
        )
        return result
