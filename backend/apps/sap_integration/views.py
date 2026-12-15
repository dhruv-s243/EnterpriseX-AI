import uuid

from django.db.models import F
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAdminRole, IsEmployeeOrAbove, IsManagerOrAdmin
from apps.audit_logs.models import SAPTransactionLog
from apps.audit_logs.services import log_approval_event, log_sap_transaction

from .models import (
    BreakdownRecord,
    Customer,
    Delivery,
    Equipment,
    ExpenseRecord,
    FinancialTransaction,
    GoodsReceipt,
    InventoryStock,
    InvoiceRecord,
    MaintenanceHistory,
    MaintenanceNotification,
    Material,
    ProductionOrder,
    PurchaseOrder,
    PurchaseRequisition,
    SalesOrder,
    SAPConnectionConfig,
    Vendor,
    WorkOrder,
)
from .odata import apply_odata_query, format_odata_collection
from .serializers import (
    BreakdownRecordSerializer,
    CustomerSerializer,
    DeliverySerializer,
    EquipmentSerializer,
    ExpenseRecordSerializer,
    FinancialTransactionSerializer,
    GoodsReceiptSerializer,
    InventoryStockSerializer,
    InvoiceRecordSerializer,
    MaintenanceHistorySerializer,
    MaintenanceNotificationSerializer,
    MaterialSerializer,
    ProductionOrderSerializer,
    PurchaseOrderSerializer,
    PurchaseRequisitionSerializer,
    SalesOrderSerializer,
    SAPConnectionConfigSerializer,
    VendorSerializer,
    WorkOrderDraftCreateSerializer,
    WorkOrderSerializer,
)
from .services import get_sap_service


class SAPConnectionConfigViewSet(viewsets.ModelViewSet):
    queryset = SAPConnectionConfig.objects.select_related("plant").all()
    serializer_class = SAPConnectionConfigSerializer
    permission_classes = [IsAdminRole]
    filterset_fields = ["mode", "is_active", "plant"]
    search_fields = ["name", "system_id", "base_url"]

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        config = self.get_object()
        config.last_tested_at = timezone.now()
        config.save(update_fields=["last_tested_at"])
        is_mock = config.mode == SAPConnectionConfig.Mode.MOCK
        return Response(
            {
                "connection": config.name,
                "system_id": config.system_id,
                "mode": config.mode,
                "is_simulated": is_mock,
                "reachable": is_mock,
                "detail": (
                    "Mock SAP S/4HANA OData simulator is active and healthy."
                    if is_mock
                    else "Live SAP S/4HANA OData endpoint is not configured in local laptop mode."
                ),
            }
        )


# --- SAP MM Views ---


class MaterialViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Material.objects.all()
    serializer_class = MaterialSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["material_type", "plant_code"]
    search_fields = ["material_number", "description"]


class InventoryStockViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = InventoryStock.objects.select_related("material").all()
    serializer_class = InventoryStockSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["plant_code", "storage_location"]
    search_fields = ["material__material_number", "material__description"]

    @action(detail=False, methods=["get"], url_path="low-stock")
    def low_stock(self, request):
        qs = self.get_queryset().filter(unrestricted_qty__lte=F("material__reorder_point"))
        serializer = self.get_serializer(qs, many=True)
        return Response(
            {
                "is_simulated": True,
                "sap_source": "MOCK_SAP_S4HANA",
                "count": len(serializer.data),
                "results": serializer.data,
            }
        )


class VendorViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Vendor.objects.all()
    serializer_class = VendorSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["country", "is_approved", "category"]
    search_fields = ["vendor_code", "name"]


class PurchaseRequisitionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PurchaseRequisition.objects.select_related("material").all()
    serializer_class = PurchaseRequisitionSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["status", "plant_code"]
    search_fields = ["pr_number", "material__material_number"]

    @action(detail=True, methods=["post"], permission_classes=[IsManagerOrAdmin])
    def approve(self, request, pk=None):
        pr = self.get_object()
        if pr.status not in {PurchaseRequisition.Status.OPEN, PurchaseRequisition.Status.PENDING_APPROVAL}:
            return Response(
                {"detail": f"Cannot approve PR from status {pr.status}."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        pr.status = PurchaseRequisition.Status.APPROVED
        pr.approved_by_email = request.user.email
        pr.save(update_fields=["status", "approved_by_email"])
        log_sap_transaction(
            actor=request.user,
            sap_module="MM",
            operation="APPROVE",
            endpoint=request.path,
            entity_type="PurchaseRequisition",
            entity_id=pr.pr_number,
            status=SAPTransactionLog.Status.SUCCESS,
            response_summary={"status": pr.status},
        )
        return Response(self.get_serializer(pr).data)


class PurchaseOrderViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PurchaseOrder.objects.select_related("vendor", "material").all()
    serializer_class = PurchaseOrderSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["status", "plant_code", "vendor"]
    search_fields = ["po_number", "vendor__name", "material__material_number"]


class GoodsReceiptViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = GoodsReceipt.objects.select_related("purchase_order", "material").all()
    serializer_class = GoodsReceiptSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["storage_location", "posting_date"]
    search_fields = ["gr_number", "purchase_order__po_number"]


# --- SAP PP Views ---


class ProductionOrderViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ProductionOrder.objects.select_related("material", "equipment").all()
    serializer_class = ProductionOrderSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["status", "plant_code", "work_center", "shift"]
    search_fields = ["order_number", "material__material_number", "loss_reason"]


# --- SAP PM Views ---


class EquipmentViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Equipment.objects.all()
    serializer_class = EquipmentSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["status", "criticality", "plant_code", "work_center"]
    search_fields = ["equipment_id", "name", "equipment_type"]


class MaintenanceHistoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MaintenanceHistory.objects.select_related("equipment").all()
    serializer_class = MaintenanceHistorySerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["maintenance_type", "equipment"]
    search_fields = ["record_number", "equipment__equipment_id", "summary"]


class BreakdownRecordViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = BreakdownRecord.objects.select_related("equipment", "production_order").all()
    serializer_class = BreakdownRecordSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["severity", "equipment"]
    search_fields = ["breakdown_id", "equipment__equipment_id", "failure_mode", "root_cause"]


class MaintenanceNotificationViewSet(viewsets.ModelViewSet):
    queryset = MaintenanceNotification.objects.select_related("equipment").all()
    serializer_class = MaintenanceNotificationSerializer
    permission_classes = [IsEmployeeOrAbove]
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["priority", "status", "equipment"]
    search_fields = ["notification_number", "title", "equipment__equipment_id"]

    def perform_create(self, serializer):
        notif = serializer.save(reported_by_email=self.request.user.email, is_simulated=True)
        log_sap_transaction(
            actor=self.request.user,
            sap_module="PM",
            operation="CREATE",
            endpoint=self.request.path,
            entity_type="MaintenanceNotification",
            entity_id=notif.notification_number,
            status=SAPTransactionLog.Status.SUCCESS,
        )


class WorkOrderViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Simulated SAP PM Work Orders.
    Drafting creates PENDING_APPROVAL; syncing/releasing to SAP requires Manager/Admin approval.
    """

    queryset = WorkOrder.objects.select_related("equipment", "notification").all()
    serializer_class = WorkOrderSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["status", "priority", "order_type", "equipment"]
    search_fields = ["work_order_number", "title", "equipment__equipment_id"]

    @action(detail=False, methods=["post"], url_path="draft")
    def create_draft(self, request):
        serializer = WorkOrderDraftCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not Equipment.objects.filter(equipment_id=data["equipment_id"]).exists():
            return Response(
                {"equipment_id": f"Equipment '{data['equipment_id']}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        sap = get_sap_service(actor=request.user)
        result = sap.draft_work_order(
            equipment_id=data["equipment_id"],
            title=data["title"],
            description=data["description"],
            priority=data["priority"],
            order_type=data["order_type"],
            recommended_actions=data.get("recommended_actions", []),
            estimated_cost=data["estimated_cost"],
            estimated_hours=data["estimated_hours"],
            requested_by_email=request.user.email,
            notification_number=data.get("notification_number"),
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], permission_classes=[IsManagerOrAdmin])
    def approve(self, request, pk=None):
        wo = self.get_object()
        approval_ref = request.data.get("approval_reference") or f"APR-{uuid.uuid4().hex[:8].upper()}"
        sap = get_sap_service(actor=request.user)
        try:
            result = sap.approve_and_sync_work_order(
                work_order_number=wo.work_order_number,
                approved_by_email=request.user.email,
                approval_reference=approval_ref,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        log_approval_event(
            approval_id=approval_ref,
            requested_by_email=wo.requested_by_email or "system@enterprisex.local",
            reviewed_by_email=request.user.email,
            action_type="SAP_PM_WORK_ORDER_RELEASE",
            target_system="MOCK_SAP_S4HANA",
            decision="APPROVED",
            reason=request.data.get("reason", "Approved via SAP PM Work Order endpoint."),
            payload_snapshot=result,
        )
        return Response(result, status=status.HTTP_200_OK)


# --- SAP FI Views ---


class InvoiceRecordViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = InvoiceRecord.objects.select_related("vendor", "purchase_order").all()
    serializer_class = InvoiceRecordSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["status", "currency"]
    search_fields = ["invoice_number", "vendor__name"]


class ExpenseRecordViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ExpenseRecord.objects.all()
    serializer_class = ExpenseRecordSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["plant_code", "cost_center", "category"]
    search_fields = ["expense_id", "description"]


class FinancialTransactionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = FinancialTransaction.objects.all()
    serializer_class = FinancialTransactionSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["fiscal_year", "tx_type", "account_code"]
    search_fields = ["doc_number", "reference_doc", "description"]


# --- SAP SD Views ---


class CustomerViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["country", "is_active"]
    search_fields = ["customer_code", "name"]


class SalesOrderViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = SalesOrder.objects.select_related("customer", "material").all()
    serializer_class = SalesOrderSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["status", "plant_code", "customer"]
    search_fields = ["so_number", "customer__name", "material__material_number"]


class DeliveryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Delivery.objects.select_related("sales_order").all()
    serializer_class = DeliverySerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["status", "carrier"]
    search_fields = ["delivery_number", "sales_order__so_number"]


# --- Simulated SAP OData v2 Endpoint ---


ODATA_ENTITY_SETS = {
    "MaterialSet": {
        "queryset": Material.objects.all(),
        "serializer": MaterialSerializer,
        "module": "MM",
        "filters": {"material_number": "material_number", "material_type": "material_type", "plant_code": "plant_code"},
        "order": {"material_number", "standard_price", "plant_code"},
    },
    "InventoryStockSet": {
        "queryset": InventoryStock.objects.select_related("material").all(),
        "serializer": InventoryStockSerializer,
        "module": "MM",
        "filters": {"plant_code": "plant_code", "storage_location": "storage_location"},
        "order": {"plant_code", "unrestricted_qty", "updated_at"},
    },
    "ProductionOrderSet": {
        "queryset": ProductionOrder.objects.select_related("material", "equipment").all(),
        "serializer": ProductionOrderSerializer,
        "module": "PP",
        "filters": {"order_number": "order_number", "plant_code": "plant_code", "status": "status", "work_center": "work_center"},
        "order": {"order_number", "scheduled_start", "planned_qty", "actual_qty"},
    },
    "EquipmentSet": {
        "queryset": Equipment.objects.all(),
        "serializer": EquipmentSerializer,
        "module": "PM",
        "filters": {"equipment_id": "equipment_id", "plant_code": "plant_code", "status": "status", "criticality": "criticality"},
        "order": {"equipment_id", "operating_hours", "status"},
    },
    "BreakdownRecordSet": {
        "queryset": BreakdownRecord.objects.select_related("equipment", "production_order").all(),
        "serializer": BreakdownRecordSerializer,
        "module": "PM",
        "filters": {"severity": "severity", "equipment_id": "equipment__equipment_id"},
        "order": {"started_at", "downtime_minutes"},
    },
    "WorkOrderSet": {
        "queryset": WorkOrder.objects.select_related("equipment", "notification").all(),
        "serializer": WorkOrderSerializer,
        "module": "PM",
        "filters": {"status": "status", "priority": "priority", "work_order_number": "work_order_number"},
        "order": {"created_at", "priority", "status"},
    },
    "SalesOrderSet": {
        "queryset": SalesOrder.objects.select_related("customer", "material").all(),
        "serializer": SalesOrderSerializer,
        "module": "SD",
        "filters": {"status": "status", "plant_code": "plant_code", "so_number": "so_number"},
        "order": {"order_date", "net_value", "so_number"},
    },
}


class SimulatedODataEntitySetView(APIView):
    """
    Simulated SAP S/4HANA OData v2 collection endpoint.
    Supports $filter, $orderby, $skip, and $top using allowlisted fields.
    """

    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(
        parameters=[
            OpenApiParameter(name="$filter", type=str, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name="$orderby", type=str, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name="$top", type=int, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name="$skip", type=int, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: dict, 404: dict},
    )
    def get(self, request, entity_set: str):
        spec = ODATA_ENTITY_SETS.get(entity_set)
        if not spec:
            return Response(
                {
                    "error": {
                        "code": "ODATA_ENTITY_SET_NOT_FOUND",
                        "message": f"Unknown OData entity set '{entity_set}'.",
                        "available_entity_sets": sorted(ODATA_ENTITY_SETS.keys()),
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        qs, total_count = apply_odata_query(
            request,
            spec["queryset"],
            allowed_filters=spec["filters"],
            allowed_order_fields=spec["order"],
        )
        data = spec["serializer"](qs, many=True).data

        log_sap_transaction(
            actor=request.user,
            sap_module=spec["module"],
            operation="ODATA_READ",
            endpoint=request.path,
            entity_type=entity_set,
            is_simulated=True,
            request_payload=dict(request.query_params),
            response_summary={"returned": len(data), "total": total_count},
        )
        return Response(
            format_odata_collection(
                list(data),
                total_count=total_count,
                is_simulated=True,
                entity_set=entity_set,
            )
        )
