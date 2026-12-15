from rest_framework import serializers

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


class SAPConnectionConfigSerializer(serializers.ModelSerializer):
    plant_name = serializers.CharField(source="plant.name", read_only=True, default=None)

    class Meta:
        model = SAPConnectionConfig
        fields = [
            "id",
            "plant",
            "plant_name",
            "name",
            "system_id",
            "client",
            "base_url",
            "mode",
            "auth_type",
            "username",
            "timeout_seconds",
            "is_active",
            "last_tested_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "plant_name", "last_tested_at", "created_at", "updated_at"]


class MaterialSerializer(serializers.ModelSerializer):
    class Meta:
        model = Material
        fields = "__all__"


class InventoryStockSerializer(serializers.ModelSerializer):
    material_number = serializers.CharField(source="material.material_number", read_only=True)
    material_description = serializers.CharField(source="material.description", read_only=True)
    reorder_point = serializers.DecimalField(
        source="material.reorder_point", max_digits=12, decimal_places=2, read_only=True
    )
    safety_stock = serializers.DecimalField(
        source="material.safety_stock", max_digits=12, decimal_places=2, read_only=True
    )
    base_unit = serializers.CharField(source="material.base_unit", read_only=True)
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = InventoryStock
        fields = [
            "id",
            "material",
            "material_number",
            "material_description",
            "plant_code",
            "storage_location",
            "unrestricted_qty",
            "reserved_qty",
            "quality_inspection_qty",
            "reorder_point",
            "safety_stock",
            "base_unit",
            "is_low_stock",
            "updated_at",
        ]


class VendorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vendor
        fields = "__all__"


class PurchaseRequisitionSerializer(serializers.ModelSerializer):
    material_number = serializers.CharField(source="material.material_number", read_only=True)

    class Meta:
        model = PurchaseRequisition
        fields = "__all__"
        read_only_fields = ["id", "status", "approved_by_email", "is_simulated", "created_at"]


class PurchaseOrderSerializer(serializers.ModelSerializer):
    vendor_code = serializers.CharField(source="vendor.vendor_code", read_only=True)
    vendor_name = serializers.CharField(source="vendor.name", read_only=True)
    material_number = serializers.CharField(source="material.material_number", read_only=True)

    class Meta:
        model = PurchaseOrder
        fields = "__all__"


class GoodsReceiptSerializer(serializers.ModelSerializer):
    po_number = serializers.CharField(source="purchase_order.po_number", read_only=True)
    material_number = serializers.CharField(source="material.material_number", read_only=True)

    class Meta:
        model = GoodsReceipt
        fields = "__all__"


class EquipmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Equipment
        fields = "__all__"


class MaintenanceHistorySerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source="equipment.equipment_id", read_only=True)
    equipment_name = serializers.CharField(source="equipment.name", read_only=True)

    class Meta:
        model = MaintenanceHistory
        fields = "__all__"


class ProductionOrderSerializer(serializers.ModelSerializer):
    material_number = serializers.CharField(source="material.material_number", read_only=True)
    material_description = serializers.CharField(source="material.description", read_only=True)
    equipment_code = serializers.CharField(
        source="equipment.equipment_id", read_only=True, default=None
    )
    equipment_name = serializers.CharField(source="equipment.name", read_only=True, default=None)
    production_loss_qty = serializers.FloatField(read_only=True)
    efficiency_pct = serializers.FloatField(read_only=True)

    class Meta:
        model = ProductionOrder
        fields = "__all__"


class BreakdownRecordSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source="equipment.equipment_id", read_only=True)
    equipment_name = serializers.CharField(source="equipment.name", read_only=True)
    order_number = serializers.CharField(
        source="production_order.order_number", read_only=True, default=None
    )

    class Meta:
        model = BreakdownRecord
        fields = "__all__"


class MaintenanceNotificationSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source="equipment.equipment_id", read_only=True)

    class Meta:
        model = MaintenanceNotification
        fields = "__all__"
        read_only_fields = ["id", "reported_by_email", "reported_at", "is_simulated"]


class WorkOrderSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source="equipment.equipment_id", read_only=True)
    equipment_name = serializers.CharField(source="equipment.name", read_only=True)

    class Meta:
        model = WorkOrder
        fields = "__all__"
        read_only_fields = [
            "id",
            "status",
            "requested_by_email",
            "approved_by_email",
            "approval_reference",
            "sap_sync_status",
            "is_simulated",
            "created_at",
            "updated_at",
        ]


class WorkOrderDraftCreateSerializer(serializers.Serializer):
    equipment_id = serializers.CharField(max_length=32)
    title = serializers.CharField(max_length=200)
    description = serializers.CharField()
    priority = serializers.ChoiceField(choices=WorkOrder.Priority.choices, default=WorkOrder.Priority.HIGH)
    order_type = serializers.ChoiceField(
        choices=WorkOrder.OrderType.choices, default=WorkOrder.OrderType.CORRECTIVE
    )
    recommended_actions = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    estimated_cost = serializers.FloatField(min_value=0, default=0.0)
    estimated_hours = serializers.FloatField(min_value=0.1, default=2.0)
    notification_number = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class InvoiceRecordSerializer(serializers.ModelSerializer):
    vendor_name = serializers.CharField(source="vendor.name", read_only=True, default=None)

    class Meta:
        model = InvoiceRecord
        fields = "__all__"


class ExpenseRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseRecord
        fields = "__all__"


class FinancialTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinancialTransaction
        fields = "__all__"


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = "__all__"


class SalesOrderSerializer(serializers.ModelSerializer):
    customer_code = serializers.CharField(source="customer.customer_code", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    material_number = serializers.CharField(source="material.material_number", read_only=True)

    class Meta:
        model = SalesOrder
        fields = "__all__"


class DeliverySerializer(serializers.ModelSerializer):
    so_number = serializers.CharField(source="sales_order.so_number", read_only=True)

    class Meta:
        model = Delivery
        fields = "__all__"
