from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit_logs.models import ApprovalHistoryLog, SAPTransactionLog
from apps.sap_integration.models import Equipment, SAPConnectionConfig, WorkOrder
from apps.sap_integration.services import S4HANAODataConnector, get_sap_service

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def sap_seeded(db):
    call_command("seed_sap_data")
    admin = User.objects.create_superuser(
        email="sap_admin@test.local", password="StrongPassword#123", full_name="SAP Admin"
    )
    manager = User.objects.create_user(
        email="sap_mgr@test.local",
        password="StrongPassword#123",
        full_name="SAP Manager",
        role=Role.MANAGER,
    )
    employee = User.objects.create_user(
        email="sap_emp@test.local",
        password="StrongPassword#123",
        full_name="SAP Employee",
        role=Role.EMPLOYEE,
    )
    return {"admin": admin, "manager": manager, "employee": employee}


@pytest.mark.django_db
def test_seed_sap_data_is_idempotent_and_populates_modules(sap_seeded):
    call_command("seed_sap_data")
    assert Equipment.objects.count() == 5
    sap = get_sap_service(actor=sap_seeded["employee"])

    yesterday = timezone.localdate() - timedelta(days=1)
    orders = sap.get_production_orders(date_from=yesterday, date_to=yesterday)
    assert orders["is_simulated"] is True
    assert orders["sap_source"] == "MOCK_SAP_S4HANA"
    assert orders["count"] == 2
    assert any(o["production_loss_qty"] > 0 for o in orders["results"])

    breakdowns = sap.get_breakdowns(date_from=yesterday, date_to=yesterday)
    assert breakdowns["count"] == 2

    fi_summary = sap.get_financial_summary(plant_code="1000")
    assert fi_summary["overdue_invoices"] >= 1

    assert SAPTransactionLog.objects.filter(sap_module="PP", operation="READ").exists()


@pytest.mark.django_db
def test_live_odata_connector_stub_raises_not_implemented():
    connector = S4HANAODataConnector(base_url="https://sap.example.com/odata")
    with pytest.raises(NotImplementedError):
        connector.get_inventory()


@pytest.mark.django_db
def test_simulated_odata_endpoint_filtering_and_guardrails(api_client, sap_seeded):
    api_client.force_authenticate(user=sap_seeded["employee"])
    url = reverse("sap-odata-entity-set", kwargs={"entity_set": "ProductionOrderSet"})

    resp = api_client.get(url, {"$filter": "status eq 'DELAYED'", "$top": "5", "$orderby": "order_number desc"})
    assert resp.status_code == status.HTTP_200_OK
    assert "d" in resp.data
    assert resp.data["d"]["__metadata"]["is_simulated"] is True
    assert len(resp.data["d"]["results"]) >= 2

    # Disallowed filter field blocked (SQL/ORM injection prevention)
    bad = api_client.get(url, {"$filter": "material__standard_price gt 0"})
    assert bad.status_code == status.HTTP_400_BAD_REQUEST

    # Low stock endpoint
    low_stock = api_client.get(reverse("sap-inventory-low-stock"))
    assert low_stock.status_code == status.HTTP_200_OK
    low_mats = {row["material_number"] for row in low_stock.data["results"]}
    assert "MAT-SP-901" in low_mats


@pytest.mark.django_db
def test_work_order_draft_and_human_approval_gate(api_client, sap_seeded):
    draft_url = reverse("sap-work-order-create-draft")

    # Employee drafts a work order
    api_client.force_authenticate(user=sap_seeded["employee"])
    draft_resp = api_client.post(
        draft_url,
        {
            "equipment_id": "EQ-PRESS-02",
            "title": "Replace proportional valve seal on Press #2",
            "description": "Yesterday hydraulic pressure loss caused 190 lost units.",
            "priority": "EMERGENCY",
            "recommended_actions": ["Isolate hydraulic pump", "Replace MAT-SP-902 seal kit"],
            "estimated_cost": 1450.0,
            "estimated_hours": 4.0,
            "notification_number": "MN-800001",
        },
        format="json",
    )
    assert draft_resp.status_code == status.HTTP_201_CREATED
    assert draft_resp.data["status"] == WorkOrder.Status.PENDING_APPROVAL
    wo = WorkOrder.objects.get(work_order_number=draft_resp.data["work_order_number"])

    approve_url = reverse("sap-work-order-approve", kwargs={"pk": str(wo.id)})

    # Employee cannot approve/sync SAP write
    assert api_client.post(approve_url, {}, format="json").status_code == status.HTTP_403_FORBIDDEN

    # Manager approves and syncs simulated SAP work order
    api_client.force_authenticate(user=sap_seeded["manager"])
    approve_resp = api_client.post(
        approve_url,
        {"reason": "Approved emergency repair for Shift A recovery"},
        format="json",
    )
    assert approve_resp.status_code == status.HTTP_200_OK
    assert approve_resp.data["status"] == WorkOrder.Status.RELEASED
    assert approve_resp.data["sap_sync_status"] == "SIMULATED_SYNCED"
    assert approve_resp.data["approved_by_email"] == "sap_mgr@test.local"

    assert ApprovalHistoryLog.objects.filter(
        action_type="SAP_PM_WORK_ORDER_RELEASE", decision="APPROVED"
    ).exists()
    assert SAPTransactionLog.objects.filter(
        entity_type="WorkOrder", operation="CREATE", entity_id=wo.work_order_number
    ).exists()


@pytest.mark.django_db
def test_sap_connection_config_admin_only_and_test_action(api_client, sap_seeded):
    conn = SAPConnectionConfig.objects.get(system_id="S4H-SIM")
    conn_url = reverse("sap-connection-list")
    test_url = reverse("sap-connection-test", kwargs={"pk": str(conn.id)})

    api_client.force_authenticate(user=sap_seeded["manager"])
    assert api_client.get(conn_url).status_code == status.HTTP_403_FORBIDDEN

    api_client.force_authenticate(user=sap_seeded["admin"])
    assert api_client.get(conn_url).status_code == status.HTTP_200_OK
    test_resp = api_client.post(test_url)
    assert test_resp.status_code == status.HTTP_200_OK
    assert test_resp.data["is_simulated"] is True
    assert test_resp.data["reachable"] is True
