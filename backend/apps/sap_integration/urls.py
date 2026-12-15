from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BreakdownRecordViewSet,
    CustomerViewSet,
    DeliveryViewSet,
    EquipmentViewSet,
    ExpenseRecordViewSet,
    FinancialTransactionViewSet,
    GoodsReceiptViewSet,
    InventoryStockViewSet,
    InvoiceRecordViewSet,
    MaintenanceHistoryViewSet,
    MaintenanceNotificationViewSet,
    MaterialViewSet,
    ProductionOrderViewSet,
    PurchaseOrderViewSet,
    PurchaseRequisitionViewSet,
    SalesOrderViewSet,
    SAPConnectionConfigViewSet,
    SimulatedODataEntitySetView,
    VendorViewSet,
    WorkOrderViewSet,
)

router = DefaultRouter()
router.register(r"connections", SAPConnectionConfigViewSet, basename="sap-connection")

# SAP MM
router.register(r"mm/materials", MaterialViewSet, basename="sap-material")
router.register(r"mm/inventory", InventoryStockViewSet, basename="sap-inventory")
router.register(r"mm/vendors", VendorViewSet, basename="sap-vendor")
router.register(r"mm/purchase-requisitions", PurchaseRequisitionViewSet, basename="sap-pr")
router.register(r"mm/purchase-orders", PurchaseOrderViewSet, basename="sap-po")
router.register(r"mm/goods-receipts", GoodsReceiptViewSet, basename="sap-gr")

# SAP PP
router.register(r"pp/production-orders", ProductionOrderViewSet, basename="sap-production-order")

# SAP PM
router.register(r"pm/equipment", EquipmentViewSet, basename="sap-equipment")
router.register(r"pm/maintenance-history", MaintenanceHistoryViewSet, basename="sap-maint-history")
router.register(r"pm/breakdowns", BreakdownRecordViewSet, basename="sap-breakdown")
router.register(r"pm/notifications", MaintenanceNotificationViewSet, basename="sap-notification")
router.register(r"pm/work-orders", WorkOrderViewSet, basename="sap-work-order")

# SAP FI
router.register(r"fi/invoices", InvoiceRecordViewSet, basename="sap-invoice")
router.register(r"fi/expenses", ExpenseRecordViewSet, basename="sap-expense")
router.register(r"fi/transactions", FinancialTransactionViewSet, basename="sap-fi-tx")

# SAP SD
router.register(r"sd/customers", CustomerViewSet, basename="sap-customer")
router.register(r"sd/sales-orders", SalesOrderViewSet, basename="sap-sales-order")
router.register(r"sd/deliveries", DeliveryViewSet, basename="sap-delivery")

urlpatterns = [
    path("sap/", include(router.urls)),
    path(
        "sap/odata/<str:entity_set>/",
        SimulatedODataEntitySetView.as_view(),
        name="sap-odata-entity-set",
    ),
]
