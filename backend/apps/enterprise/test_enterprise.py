import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.enterprise.models import BusinessConfig, Company, Department, Plant

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def enterprise_setup(db):
    company = Company.objects.create(name="Alpha Mfg", code="ALPHA")
    plant = Plant.objects.create(company=company, name="Main Plant", code="PLT-1", sap_plant_code="1000")
    dept = Department.objects.create(plant=plant, name="Production", code="PROD")

    admin = User.objects.create_superuser(
        email="admin@alpha.local", password="StrongPassword#123", full_name="Admin"
    )
    manager = User.objects.create_user(
        email="mgr@alpha.local",
        password="StrongPassword#123",
        full_name="Manager",
        role=Role.MANAGER,
    )
    employee = User.objects.create_user(
        email="emp@alpha.local",
        password="StrongPassword#123",
        full_name="Employee",
        role=Role.EMPLOYEE,
    )
    return {
        "company": company,
        "plant": plant,
        "dept": dept,
        "admin": admin,
        "manager": manager,
        "employee": employee,
    }


@pytest.mark.django_db
def test_enterprise_rbac_permissions(api_client, enterprise_setup):
    company_url = reverse("company-list")
    config_url = reverse("business-config-list")

    # Employee can read companies, cannot create
    api_client.force_authenticate(user=enterprise_setup["employee"])
    assert api_client.get(company_url).status_code == status.HTTP_200_OK
    assert (
        api_client.post(company_url, {"name": "Beta", "code": "BETA"}, format="json").status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Manager cannot create companies, CAN create BusinessConfig
    api_client.force_authenticate(user=enterprise_setup["manager"])
    assert (
        api_client.post(company_url, {"name": "Beta", "code": "BETA"}, format="json").status_code
        == status.HTTP_403_FORBIDDEN
    )
    cfg_resp = api_client.post(
        config_url,
        {
            "company": str(enterprise_setup["company"].id),
            "key": "downtime_threshold_minutes",
            "value": {"critical": 60},
            "description": "Alert threshold",
        },
        format="json",
    )
    assert cfg_resp.status_code == status.HTTP_201_CREATED
    assert cfg_resp.data["updated_by_email"] == "mgr@alpha.local"

    # Employee cannot modify BusinessConfig
    api_client.force_authenticate(user=enterprise_setup["employee"])
    assert (
        api_client.post(
            config_url,
            {
                "company": str(enterprise_setup["company"].id),
                "key": "other_key",
                "value": {},
            },
            format="json",
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Admin can create companies and plants
    api_client.force_authenticate(user=enterprise_setup["admin"])
    comp_resp = api_client.post(
        company_url,
        {"name": "Beta Industries", "code": "BETA", "currency": "EUR"},
        format="json",
    )
    assert comp_resp.status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
def test_bootstrap_enterprise_command_is_idempotent():
    call_command("bootstrap_enterprise")
    call_command("bootstrap_enterprise")

    assert Company.objects.filter(code="EXAI-CORP").count() == 1
    assert Plant.objects.filter(code="PLT-01").count() == 1
    assert Department.objects.filter(plant__code="PLT-01").count() == 2
    assert BusinessConfig.objects.filter(key="approval_policy").count() == 1
    assert User.objects.filter(email="admin@enterprisex.local", role=Role.ADMIN).exists()
    assert User.objects.filter(email="manager@enterprisex.local", role=Role.MANAGER).exists()
    assert User.objects.filter(email="engineer@enterprisex.local", role=Role.EMPLOYEE).exists()
