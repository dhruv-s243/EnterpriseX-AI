import uuid

from django.db import models


class SAPConnectionConfig(models.Model):
    """Configuration for SAP S/4HANA OData connections (Mock vs. Live OData)."""

    class Mode(models.TextChoices):
        MOCK = "MOCK", "Simulated Mock SAP"
        ODATA_LIVE = "ODATA_LIVE", "SAP S/4HANA OData (Live)"

    class AuthType(models.TextChoices):
        NONE = "NONE", "None (Mock)"
        BASIC = "BASIC", "Basic Auth"
        OAUTH2 = "OAUTH2", "OAuth2 Client Credentials"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plant = models.ForeignKey(
        "enterprise.Plant",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sap_connections",
    )
    name = models.CharField(max_length=120)
    system_id = models.CharField(max_length=32, default="S4H-SIM")
    client = models.CharField(max_length=10, default="100")
    base_url = models.CharField(
        max_length=255,
        default="http://localhost:8000/api/v1/sap/odata",
    )
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.MOCK)
    auth_type = models.CharField(max_length=20, choices=AuthType.choices, default=AuthType.NONE)
    username = models.CharField(max_length=120, blank=True, default="")
    timeout_seconds = models.PositiveIntegerField(default=30)
    is_active = models.BooleanField(default=True)
    last_tested_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_active", "name"]

    def __str__(self) -> str:
        return f"{self.system_id} ({self.mode})"


# ============================================================================
# SAP MM (Materials Management)
# ============================================================================


class Material(models.Model):
    class MaterialType(models.TextChoices):
        RAW = "RAW", "Raw Material"
        SEMI = "SEMI", "Semi-Finished Good"
        FERT = "FERT", "Finished Product"
        ERSA = "ERSA", "Spare Part"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    material_number = models.CharField(max_length=40, unique=True, db_index=True)
    description = models.CharField(max_length=200)
    material_type = models.CharField(
        max_length=10, choices=MaterialType.choices, default=MaterialType.RAW
    )
    base_unit = models.CharField(max_length=16, default="EA")
    standard_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = models.CharField(max_length=10, default="USD")
    safety_stock = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reorder_point = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    plant_code = models.CharField(max_length=16, default="1000", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["material_number"]

    def __str__(self) -> str:
        return f"{self.material_number} - {self.description}"


class InventoryStock(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="stocks")
    plant_code = models.CharField(max_length=16, default="1000", db_index=True)
    storage_location = models.CharField(max_length=32, default="WH01")
    unrestricted_qty = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reserved_qty = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    quality_inspection_qty = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["material__material_number", "storage_location"]
        constraints = [
            models.UniqueConstraint(
                fields=["material", "plant_code", "storage_location"],
                name="uniq_sap_stock_loc",
            )
        ]

    @property
    def is_low_stock(self) -> bool:
        return self.unrestricted_qty <= self.material.reorder_point


class Vendor(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vendor_code = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=100, blank=True, default="Industrial Supply")
    country = models.CharField(max_length=80, default="US")
    lead_time_days = models.PositiveIntegerField(default=7)
    on_time_delivery_rate = models.FloatField(default=95.0)
    quality_rating = models.FloatField(default=4.5)
    is_approved = models.BooleanField(default=True)

    class Meta:
        ordering = ["vendor_code"]

    def __str__(self) -> str:
        return f"{self.vendor_code} - {self.name}"


class PurchaseRequisition(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        PENDING_APPROVAL = "PENDING_APPROVAL", "Pending Approval"
        APPROVED = "APPROVED", "Approved"
        CONVERTED = "CONVERTED", "Converted to PO"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    pr_number = models.CharField(max_length=32, unique=True, db_index=True)
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="purchase_requisitions")
    plant_code = models.CharField(max_length=16, default="1000")
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price_estimate = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    requested_date = models.DateField()
    required_date = models.DateField()
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.OPEN, db_index=True)
    requested_by_email = models.CharField(max_length=254, blank=True, default="")
    approved_by_email = models.CharField(max_length=254, blank=True, default="")
    is_simulated = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-requested_date", "pr_number"]


class PurchaseOrder(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        PARTIAL = "PARTIAL", "Partially Received"
        DELIVERED = "DELIVERED", "Delivered"
        DELAYED = "DELAYED", "Delayed"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    po_number = models.CharField(max_length=32, unique=True, db_index=True)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT, related_name="purchase_orders")
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="purchase_orders")
    purchase_requisition = models.ForeignKey(
        PurchaseRequisition, null=True, blank=True, on_delete=models.SET_NULL, related_name="purchase_orders"
    )
    plant_code = models.CharField(max_length=16, default="1000")
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    net_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10, default="USD")
    order_date = models.DateField()
    expected_delivery_date = models.DateField()
    actual_delivery_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)
    is_simulated = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-order_date", "po_number"]


class GoodsReceipt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    gr_number = models.CharField(max_length=32, unique=True, db_index=True)
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="goods_receipts")
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="goods_receipts")
    received_qty = models.DecimalField(max_digits=12, decimal_places=2)
    posting_date = models.DateField()
    storage_location = models.CharField(max_length=32, default="WH01")
    posted_by_email = models.CharField(max_length=254, blank=True, default="sap-sim@enterprisex.local")
    is_simulated = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-posting_date", "gr_number"]


# ============================================================================
# SAP PM (Plant Maintenance)
# ============================================================================


class Equipment(models.Model):
    class Criticality(models.TextChoices):
        HIGH = "HIGH", "High"
        MEDIUM = "MEDIUM", "Medium"
        LOW = "LOW", "Low"

    class Status(models.TextChoices):
        OPERATIONAL = "OPERATIONAL", "Operational"
        DEGRADED = "DEGRADED", "Degraded"
        DOWN = "DOWN", "Down"
        MAINTENANCE = "MAINTENANCE", "Under Maintenance"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    equipment_id = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=200)
    equipment_type = models.CharField(max_length=100)
    plant_code = models.CharField(max_length=16, default="1000", db_index=True)
    work_center = models.CharField(max_length=32, db_index=True)
    manufacturer = models.CharField(max_length=120, blank=True, default="")
    model_number = models.CharField(max_length=80, blank=True, default="")
    serial_number = models.CharField(max_length=80, blank=True, default="")
    criticality = models.CharField(max_length=16, choices=Criticality.choices, default=Criticality.MEDIUM)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPERATIONAL, db_index=True)
    operating_hours = models.FloatField(default=0.0)
    last_maintenance_date = models.DateField(null=True, blank=True)
    next_scheduled_maintenance = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name_plural = "Equipment"
        ordering = ["equipment_id"]

    def __str__(self) -> str:
        return f"{self.equipment_id} - {self.name}"


class MaintenanceHistory(models.Model):
    class MaintenanceType(models.TextChoices):
        PREVENTIVE = "PREVENTIVE", "Preventive"
        CORRECTIVE = "CORRECTIVE", "Corrective"
        EMERGENCY = "EMERGENCY", "Emergency"
        INSPECTION = "INSPECTION", "Inspection"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    record_number = models.CharField(max_length=32, unique=True, db_index=True)
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name="maintenance_history")
    maintenance_type = models.CharField(max_length=20, choices=MaintenanceType.choices)
    performed_at = models.DateTimeField()
    duration_hours = models.FloatField(default=1.0)
    technician_name = models.CharField(max_length=120)
    summary = models.TextField()
    parts_replaced = models.CharField(max_length=255, blank=True, default="")
    cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        verbose_name_plural = "Maintenance History"
        ordering = ["-performed_at"]


# ============================================================================
# SAP PP (Production Planning)
# ============================================================================


class ProductionOrder(models.Model):
    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        RELEASED = "RELEASED", "Released"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        DELAYED = "DELAYED", "Delayed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_number = models.CharField(max_length=32, unique=True, db_index=True)
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="production_orders")
    plant_code = models.CharField(max_length=16, default="1000", db_index=True)
    work_center = models.CharField(max_length=32, db_index=True)
    equipment = models.ForeignKey(
        Equipment, null=True, blank=True, on_delete=models.SET_NULL, related_name="production_orders"
    )
    planned_qty = models.DecimalField(max_digits=12, decimal_places=2)
    actual_qty = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    scrap_qty = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    scheduled_start = models.DateTimeField()
    scheduled_end = models.DateTimeField()
    actual_start = models.DateTimeField(null=True, blank=True)
    actual_end = models.DateTimeField(null=True, blank=True)
    shift = models.CharField(max_length=16, default="SHIFT_A")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED, db_index=True)
    loss_reason = models.CharField(max_length=255, blank=True, default="")
    is_simulated = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-scheduled_start", "order_number"]

    @property
    def production_loss_qty(self) -> float:
        return max(0.0, float(self.planned_qty) - float(self.actual_qty))

    @property
    def efficiency_pct(self) -> float:
        planned = float(self.planned_qty)
        if planned <= 0:
            return 0.0
        return round((float(self.actual_qty) / planned) * 100.0, 2)


class BreakdownRecord(models.Model):
    class Severity(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    breakdown_id = models.CharField(max_length=32, unique=True, db_index=True)
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name="breakdowns")
    production_order = models.ForeignKey(
        ProductionOrder, null=True, blank=True, on_delete=models.SET_NULL, related_name="breakdowns"
    )
    started_at = models.DateTimeField(db_index=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    downtime_minutes = models.PositiveIntegerField(default=0)
    failure_mode = models.CharField(max_length=150)
    root_cause = models.TextField(blank=True, default="")
    severity = models.CharField(max_length=16, choices=Severity.choices, default=Severity.MEDIUM)
    production_loss_units = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        ordering = ["-started_at"]


class MaintenanceNotification(models.Model):
    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        EMERGENCY = "EMERGENCY", "Emergency"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROCESS = "IN_PROCESS", "In Process"
        CONVERTED_TO_WO = "CONVERTED_TO_WO", "Converted to Work Order"
        CLOSED = "CLOSED", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    notification_number = models.CharField(max_length=32, unique=True, db_index=True)
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name="notifications")
    priority = models.CharField(max_length=16, choices=Priority.choices, default=Priority.MEDIUM)
    title = models.CharField(max_length=200)
    description = models.TextField()
    reported_by_email = models.CharField(max_length=254, default="system@enterprisex.local")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.OPEN)
    reported_at = models.DateTimeField(auto_now_add=True)
    is_simulated = models.BooleanField(default=True)

    class Meta:
        ordering = ["-reported_at"]


class WorkOrder(models.Model):
    class OrderType(models.TextChoices):
        CORRECTIVE = "PM01_CORRECTIVE", "Corrective Maintenance"
        PREVENTIVE = "PM02_PREVENTIVE", "Preventive Maintenance"
        EMERGENCY = "PM03_EMERGENCY", "Emergency Repair"

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        EMERGENCY = "EMERGENCY", "Emergency"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING_APPROVAL = "PENDING_APPROVAL", "Pending Approval"
        APPROVED = "APPROVED", "Approved"
        RELEASED = "RELEASED", "Released"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    work_order_number = models.CharField(max_length=32, unique=True, db_index=True)
    equipment = models.ForeignKey(Equipment, on_delete=models.PROTECT, related_name="work_orders")
    notification = models.ForeignKey(
        MaintenanceNotification, null=True, blank=True, on_delete=models.SET_NULL, related_name="work_orders"
    )
    order_type = models.CharField(max_length=24, choices=OrderType.choices, default=OrderType.CORRECTIVE)
    priority = models.CharField(max_length=16, choices=Priority.choices, default=Priority.HIGH)
    title = models.CharField(max_length=200)
    description = models.TextField()
    recommended_actions = models.JSONField(default=list)
    estimated_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    estimated_hours = models.FloatField(default=2.0)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.DRAFT, db_index=True)
    requested_by_email = models.CharField(max_length=254, blank=True, default="")
    approved_by_email = models.CharField(max_length=254, blank=True, default="")
    approval_reference = models.CharField(max_length=120, blank=True, default="")
    sap_sync_status = models.CharField(max_length=32, default="NOT_SYNCED")
    is_simulated = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


# ============================================================================
# SAP FI (Financial Accounting)
# ============================================================================


class InvoiceRecord(models.Model):
    class Status(models.TextChoices):
        POSTED = "POSTED", "Posted"
        PAID = "PAID", "Paid"
        OVERDUE = "OVERDUE", "Overdue"
        BLOCKED = "BLOCKED", "Blocked"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice_number = models.CharField(max_length=32, unique=True, db_index=True)
    vendor = models.ForeignKey(Vendor, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    purchase_order = models.ForeignKey(
        PurchaseOrder, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices"
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10, default="USD")
    invoice_date = models.DateField()
    due_date = models.DateField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.POSTED, db_index=True)

    class Meta:
        ordering = ["-invoice_date"]


class ExpenseRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    expense_id = models.CharField(max_length=32, unique=True, db_index=True)
    plant_code = models.CharField(max_length=16, default="1000")
    cost_center = models.CharField(max_length=32, db_index=True)
    category = models.CharField(max_length=64, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10, default="USD")
    posting_date = models.DateField()
    description = models.CharField(max_length=255)

    class Meta:
        ordering = ["-posting_date"]


class FinancialTransaction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doc_number = models.CharField(max_length=32, unique=True, db_index=True)
    fiscal_year = models.PositiveIntegerField(default=2026)
    posting_date = models.DateField()
    account_code = models.CharField(max_length=32)
    tx_type = models.CharField(max_length=10, default="DEBIT")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10, default="USD")
    reference_doc = models.CharField(max_length=64, blank=True, default="")
    description = models.CharField(max_length=255)

    class Meta:
        ordering = ["-posting_date"]


# ============================================================================
# SAP SD (Sales and Distribution)
# ============================================================================


class Customer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer_code = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=200)
    industry = models.CharField(max_length=100, blank=True, default="")
    country = models.CharField(max_length=80, default="US")
    credit_limit = models.DecimalField(max_digits=14, decimal_places=2, default=100000)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["customer_code"]


class SalesOrder(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PRODUCTION = "IN_PRODUCTION", "In Production"
        SHIPPED = "SHIPPED", "Shipped"
        DELIVERED = "DELIVERED", "Delivered"
        DELAYED = "DELAYED", "Delayed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    so_number = models.CharField(max_length=32, unique=True, db_index=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="sales_orders")
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="sales_orders")
    plant_code = models.CharField(max_length=16, default="1000")
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    net_value = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=10, default="USD")
    order_date = models.DateField()
    requested_delivery_date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)

    class Meta:
        ordering = ["-order_date", "so_number"]


class Delivery(models.Model):
    class Status(models.TextChoices):
        PACKING = "PACKING", "Packing"
        IN_TRANSIT = "IN_TRANSIT", "In Transit"
        DELIVERED = "DELIVERED", "Delivered"
        DELAYED = "DELAYED", "Delayed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    delivery_number = models.CharField(max_length=32, unique=True, db_index=True)
    sales_order = models.ForeignKey(SalesOrder, on_delete=models.PROTECT, related_name="deliveries")
    shipped_qty = models.DecimalField(max_digits=12, decimal_places=2)
    planned_ship_date = models.DateField()
    actual_ship_date = models.DateField(null=True, blank=True)
    carrier = models.CharField(max_length=100, default="Enterprise Freight")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PACKING)

    class Meta:
        verbose_name_plural = "Deliveries"
        ordering = ["-planned_ship_date"]
