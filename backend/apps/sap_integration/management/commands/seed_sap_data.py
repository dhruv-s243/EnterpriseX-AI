from datetime import datetime, time, timedelta
from decimal import Decimal
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.enterprise.models import Plant
from apps.sap_integration.models import (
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
)


class Command(BaseCommand):
    help = "Seed realistic simulated SAP S/4HANA ERP data across MM, PP, PM, FI, and SD."

    @transaction.atomic
    def handle(self, *args, **options):
        catalog_path = Path(settings.PROJECT_ROOT) / "datasets" / "sap_synthetic_catalog.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))

        plant = Plant.objects.filter(sap_plant_code="1000").first()
        SAPConnectionConfig.objects.get_or_create(
            system_id="S4H-SIM",
            defaults={
                "plant": plant,
                "name": "Local Simulated SAP S/4HANA",
                "client": "100",
                "base_url": "http://localhost:8000/api/v1/sap/odata",
                "mode": SAPConnectionConfig.Mode.MOCK,
                "auth_type": SAPConnectionConfig.AuthType.NONE,
                "is_active": True,
            },
        )

        materials: dict[str, Material] = {}
        for item in catalog["materials"]:
            mat, _ = Material.objects.update_or_create(
                material_number=item["material_number"],
                defaults={
                    "description": item["description"],
                    "material_type": item["material_type"],
                    "base_unit": item["base_unit"],
                    "standard_price": Decimal(str(item["standard_price"])),
                    "safety_stock": Decimal(str(item["safety_stock"])),
                    "reorder_point": Decimal(str(item["reorder_point"])),
                    "plant_code": "1000",
                },
            )
            materials[mat.material_number] = mat
            InventoryStock.objects.update_or_create(
                material=mat,
                plant_code="1000",
                storage_location="WH01",
                defaults={
                    "unrestricted_qty": Decimal(str(item["initial_stock"])),
                    "reserved_qty": Decimal("10"),
                    "quality_inspection_qty": Decimal("2"),
                },
            )

        vendors: dict[str, Vendor] = {}
        for v in catalog["vendors"]:
            vendor, _ = Vendor.objects.update_or_create(
                vendor_code=v["vendor_code"],
                defaults={
                    "name": v["name"],
                    "category": v["category"],
                    "country": v["country"],
                    "lead_time_days": v["lead_time_days"],
                    "on_time_delivery_rate": v["on_time_delivery_rate"],
                    "quality_rating": v["quality_rating"],
                },
            )
            vendors[vendor.vendor_code] = vendor

        today = timezone.localdate()
        yesterday = today - timedelta(days=1)

        # Purchase Requisitions & Orders
        pr1, _ = PurchaseRequisition.objects.get_or_create(
            pr_number="PR-450001",
            defaults={
                "material": materials["MAT-SP-901"],
                "plant_code": "1000",
                "quantity": Decimal("8"),
                "unit_price_estimate": Decimal("1250.00"),
                "requested_date": today - timedelta(days=2),
                "required_date": today + timedelta(days=3),
                "status": PurchaseRequisition.Status.PENDING_APPROVAL,
                "requested_by_email": "engineer@enterprisex.local",
            },
        )
        PurchaseRequisition.objects.get_or_create(
            pr_number="PR-450002",
            defaults={
                "material": materials["MAT-RAW-202"],
                "plant_code": "1000",
                "quantity": Decimal("1500"),
                "unit_price_estimate": Decimal("6.80"),
                "requested_date": today - timedelta(days=5),
                "required_date": today + timedelta(days=5),
                "status": PurchaseRequisition.Status.CONVERTED,
                "requested_by_email": "manager@enterprisex.local",
                "approved_by_email": "manager@enterprisex.local",
            },
        )

        po1, _ = PurchaseOrder.objects.get_or_create(
            po_number="PO-550001",
            defaults={
                "vendor": vendors["VND-1002"],
                "material": materials["MAT-RAW-202"],
                "plant_code": "1000",
                "quantity": Decimal("1500"),
                "net_amount": Decimal("10200.00"),
                "order_date": today - timedelta(days=12),
                "expected_delivery_date": yesterday,
                "status": PurchaseOrder.Status.DELAYED,
            },
        )
        po2, _ = PurchaseOrder.objects.get_or_create(
            po_number="PO-550002",
            defaults={
                "vendor": vendors["VND-1001"],
                "material": materials["MAT-SP-902"],
                "plant_code": "1000",
                "quantity": Decimal("10"),
                "net_amount": Decimal("4800.00"),
                "order_date": today - timedelta(days=8),
                "expected_delivery_date": today - timedelta(days=2),
                "actual_delivery_date": today - timedelta(days=2),
                "status": PurchaseOrder.Status.DELIVERED,
            },
        )
        GoodsReceipt.objects.get_or_create(
            gr_number="GR-600001",
            defaults={
                "purchase_order": po2,
                "material": materials["MAT-SP-902"],
                "received_qty": Decimal("10"),
                "posting_date": today - timedelta(days=2),
                "storage_location": "WH01",
            },
        )

        # Equipment
        equip_map: dict[str, Equipment] = {}
        for eq_data in catalog["equipment"]:
            eq, _ = Equipment.objects.update_or_create(
                equipment_id=eq_data["equipment_id"],
                defaults={
                    "name": eq_data["name"],
                    "equipment_type": eq_data["equipment_type"],
                    "plant_code": "1000",
                    "work_center": eq_data["work_center"],
                    "manufacturer": eq_data["manufacturer"],
                    "model_number": eq_data["model_number"],
                    "serial_number": eq_data["serial_number"],
                    "criticality": eq_data["criticality"],
                    "status": eq_data["status"],
                    "operating_hours": eq_data["operating_hours"],
                    "last_maintenance_date": today - timedelta(days=45),
                    "next_scheduled_maintenance": today + timedelta(days=15),
                },
            )
            equip_map[eq.equipment_id] = eq

        # Maintenance History (last 90 days)
        history_entries = [
            (
                "MH-700001",
                "EQ-CNC-01",
                MaintenanceHistory.MaintenanceType.CORRECTIVE,
                today - timedelta(days=18),
                4.5,
                "J. Miller",
                "Replaced spindle cooling fan relay and flushed coolant lines after high spindle temp alarm.",
                "Coolant Relay Kit",
                1450.00,
            ),
            (
                "MH-700002",
                "EQ-CNC-01",
                MaintenanceHistory.MaintenanceType.PREVENTIVE,
                today - timedelta(days=45),
                3.0,
                "R. Patel",
                "Quarterly spindle vibration inspection and lubrication check; early bearing wear noted.",
                "Spindle Grease Cartridge",
                620.00,
            ),
            (
                "MH-700003",
                "EQ-PRESS-02",
                MaintenanceHistory.MaintenanceType.CORRECTIVE,
                today - timedelta(days=24),
                6.0,
                "A. Gomez",
                "Hydraulic main manifold pressure drop; replaced pressure relief valve O-ring.",
                "MAT-SP-902",
                2150.00,
            ),
            (
                "MH-700004",
                "EQ-PRESS-02",
                MaintenanceHistory.MaintenanceType.EMERGENCY,
                today - timedelta(days=62),
                7.5,
                "J. Miller",
                "Proportional valve sticking caused ram stall during Shift B.",
                "Proportional Valve Assembly",
                3900.00,
            ),
            (
                "MH-700005",
                "EQ-ROBOT-05",
                MaintenanceHistory.MaintenanceType.PREVENTIVE,
                today - timedelta(days=14),
                2.0,
                "R. Patel",
                "Routine wire-feeder calibration and torch tip replacement.",
                "Welding Tip Pack",
                310.00,
            ),
        ]
        for rec_no, eq_id, mtype, dt_day, dur, tech, summary, parts, cost in history_entries:
            MaintenanceHistory.objects.get_or_create(
                record_number=rec_no,
                defaults={
                    "equipment": equip_map[eq_id],
                    "maintenance_type": mtype,
                    "performed_at": timezone.make_aware(datetime.combine(dt_day, time(9, 0))),
                    "duration_hours": dur,
                    "technician_name": tech,
                    "summary": summary,
                    "parts_replaced": parts,
                    "cost": Decimal(str(cost)),
                },
            )

        # 14 Days of Production Orders (with significant loss yesterday on EQ-CNC-01 and EQ-PRESS-02)
        for offset in range(13, 0, -1):
            day = today - timedelta(days=offset)
            start_dt = timezone.make_aware(datetime.combine(day, time(6, 0)))
            end_dt = timezone.make_aware(datetime.combine(day, time(14, 0)))

            is_yesterday = offset == 1
            cnc_actual = 145 if is_yesterday else (240 + (offset % 3) * 3)
            cnc_scrap = 12 if is_yesterday else 3
            cnc_status = (
                ProductionOrder.Status.DELAYED if is_yesterday else ProductionOrder.Status.COMPLETED
            )
            cnc_reason = (
                "Spindle thermal overload and high vibration shutdown on EQ-CNC-01"
                if is_yesterday
                else ""
            )

            pp_cnc, _ = ProductionOrder.objects.update_or_create(
                order_number=f"PP-CNC-{day.strftime('%Y%m%d')}",
                defaults={
                    "material": materials["MAT-FG-101"],
                    "plant_code": "1000",
                    "work_center": "WC-MACH-01",
                    "equipment": equip_map["EQ-CNC-01"],
                    "planned_qty": Decimal("250"),
                    "actual_qty": Decimal(str(cnc_actual)),
                    "scrap_qty": Decimal(str(cnc_scrap)),
                    "scheduled_start": start_dt,
                    "scheduled_end": end_dt,
                    "actual_start": start_dt,
                    "actual_end": end_dt,
                    "shift": "SHIFT_A",
                    "status": cnc_status,
                    "loss_reason": cnc_reason,
                },
            )

            press_actual = 210 if is_yesterday else (385 + (offset % 4) * 4)
            press_scrap = 18 if is_yesterday else 4
            press_status = (
                ProductionOrder.Status.DELAYED if is_yesterday else ProductionOrder.Status.COMPLETED
            )
            press_reason = (
                "Hydraulic proportional valve pressure fault on EQ-PRESS-02"
                if is_yesterday
                else ""
            )

            pp_press, _ = ProductionOrder.objects.update_or_create(
                order_number=f"PP-PRS-{day.strftime('%Y%m%d')}",
                defaults={
                    "material": materials["MAT-FG-102"],
                    "plant_code": "1000",
                    "work_center": "WC-PRESS-01",
                    "equipment": equip_map["EQ-PRESS-02"],
                    "planned_qty": Decimal("400"),
                    "actual_qty": Decimal(str(press_actual)),
                    "scrap_qty": Decimal(str(press_scrap)),
                    "scheduled_start": start_dt,
                    "scheduled_end": end_dt,
                    "actual_start": start_dt,
                    "actual_end": end_dt,
                    "shift": "SHIFT_A",
                    "status": press_status,
                    "loss_reason": press_reason,
                },
            )

            if is_yesterday:
                BreakdownRecord.objects.update_or_create(
                    breakdown_id=f"BD-CNC-{yesterday.strftime('%Y%m%d')}",
                    defaults={
                        "equipment": equip_map["EQ-CNC-01"],
                        "production_order": pp_cnc,
                        "started_at": timezone.make_aware(datetime.combine(yesterday, time(9, 15))),
                        "ended_at": timezone.make_aware(datetime.combine(yesterday, time(11, 30))),
                        "downtime_minutes": 135,
                        "failure_mode": "Spindle Bearing Overheating & Vibration Spike",
                        "root_cause": "Degraded ceramic spindle bearing causing excess friction above 82C.",
                        "severity": BreakdownRecord.Severity.HIGH,
                        "production_loss_units": Decimal("105"),
                    },
                )
                BreakdownRecord.objects.update_or_create(
                    breakdown_id=f"BD-PRS-{yesterday.strftime('%Y%m%d')}",
                    defaults={
                        "equipment": equip_map["EQ-PRESS-02"],
                        "production_order": pp_press,
                        "started_at": timezone.make_aware(datetime.combine(yesterday, time(10, 0))),
                        "ended_at": timezone.make_aware(datetime.combine(yesterday, time(13, 0))),
                        "downtime_minutes": 180,
                        "failure_mode": "Hydraulic Pressure Loss / Proportional Valve Stall",
                        "root_cause": "Worn hydraulic proportional valve seal causing internal bypass.",
                        "severity": BreakdownRecord.Severity.CRITICAL,
                        "production_loss_units": Decimal("190"),
                    },
                )

        # Maintenance Notifications
        MaintenanceNotification.objects.get_or_create(
            notification_number="MN-800001",
            defaults={
                "equipment": equip_map["EQ-PRESS-02"],
                "priority": MaintenanceNotification.Priority.EMERGENCY,
                "title": "Hydraulic pressure collapse during stamping cycle",
                "description": "System pressure dropped below 140 bar; proportional valve seal leak suspected.",
                "reported_by_email": "operator@enterprisex.local",
                "status": MaintenanceNotification.Status.OPEN,
            },
        )
        MaintenanceNotification.objects.get_or_create(
            notification_number="MN-800002",
            defaults={
                "equipment": equip_map["EQ-CNC-01"],
                "priority": MaintenanceNotification.Priority.HIGH,
                "title": "Spindle temperature & RMS vibration threshold exceeded",
                "description": "Spindle bearing temperature reached 84C with 6.8 mm/s RMS vibration.",
                "reported_by_email": "operator@enterprisex.local",
                "status": MaintenanceNotification.Status.OPEN,
            },
        )

        # SAP FI
        InvoiceRecord.objects.get_or_create(
            invoice_number="INV-900001",
            defaults={
                "vendor": vendors["VND-1001"],
                "purchase_order": po2,
                "amount": Decimal("4800.00"),
                "invoice_date": today - timedelta(days=2),
                "due_date": today + timedelta(days=28),
                "status": InvoiceRecord.Status.POSTED,
            },
        )
        InvoiceRecord.objects.get_or_create(
            invoice_number="INV-900002",
            defaults={
                "vendor": vendors["VND-1002"],
                "purchase_order": po1,
                "amount": Decimal("10200.00"),
                "invoice_date": today - timedelta(days=35),
                "due_date": today - timedelta(days=5),
                "status": InvoiceRecord.Status.OVERDUE,
            },
        )
        ExpenseRecord.objects.get_or_create(
            expense_id="EXP-300001",
            defaults={
                "plant_code": "1000",
                "cost_center": "CC-1002",
                "category": "MAINTENANCE",
                "amount": Decimal("8430.00"),
                "posting_date": today - timedelta(days=3),
                "description": "Monthly emergency & corrective spare parts consumption.",
            },
        )
        FinancialTransaction.objects.get_or_create(
            doc_number="FI-2026-0001",
            defaults={
                "fiscal_year": today.year,
                "posting_date": today - timedelta(days=2),
                "account_code": "510000",
                "tx_type": "DEBIT",
                "amount": Decimal("4800.00"),
                "reference_doc": "PO-550002",
                "description": "GR/IR clearing for hydraulic valve seals",
            },
        )

        # SAP SD
        cust_map = {}
        for c in catalog["customers"]:
            cust, _ = Customer.objects.update_or_create(
                customer_code=c["customer_code"],
                defaults={
                    "name": c["name"],
                    "industry": c["industry"],
                    "country": c["country"],
                    "credit_limit": Decimal(str(c["credit_limit"])),
                },
            )
            cust_map[cust.customer_code] = cust

        so1, _ = SalesOrder.objects.get_or_create(
            so_number="SO-700001",
            defaults={
                "customer": cust_map["CUS-5001"],
                "material": materials["MAT-FG-101"],
                "plant_code": "1000",
                "quantity": Decimal("300"),
                "net_value": Decimal("126000.00"),
                "order_date": today - timedelta(days=4),
                "requested_delivery_date": today + timedelta(days=2),
                "status": SalesOrder.Status.IN_PRODUCTION,
            },
        )
        Delivery.objects.get_or_create(
            delivery_number="DEL-800001",
            defaults={
                "sales_order": so1,
                "shipped_qty": Decimal("120"),
                "planned_ship_date": today + timedelta(days=1),
                "carrier": "Enterprise Freight",
                "status": Delivery.Status.PACKING,
            },
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Simulated SAP S/4HANA dataset seeded across MM, PP, PM, FI, and SD."
            )
        )
