import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import Role
from apps.enterprise.models import Company, Department, Plant

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def org_hierarchy(db):
    company = Company.objects.create(name="Test Corp", code="TST", industry="Manufacturing")
    plant_a = Plant.objects.create(company=company, name="Plant A", code="PLT-A", sap_plant_code="1000")
    plant_b = Plant.objects.create(company=company, name="Plant B", code="PLT-B", sap_plant_code="2000")
    dept_a = Department.objects.create(plant=plant_a, name="Maintenance", code="MAINT")
    dept_b = Department.objects.create(plant=plant_b, name="Production", code="PROD")
    return {
        "company": company,
        "plant_a": plant_a,
        "plant_b": plant_b,
        "dept_a": dept_a,
        "dept_b": dept_b,
    }


@pytest.fixture
def users(db, org_hierarchy):
    admin = User.objects.create_superuser(
        email="admin@test.local",
        password="StrongPassword#123",
        full_name="Admin User",
        plant=org_hierarchy["plant_a"],
        department=org_hierarchy["dept_a"],
    )
    manager = User.objects.create_user(
        email="manager@test.local",
        password="StrongPassword#123",
        full_name="Manager User",
        role=Role.MANAGER,
        plant=org_hierarchy["plant_a"],
        department=org_hierarchy["dept_a"],
    )
    employee = User.objects.create_user(
        email="employee@test.local",
        password="StrongPassword#123",
        full_name="Employee User",
        role=Role.EMPLOYEE,
        plant=org_hierarchy["plant_a"],
        department=org_hierarchy["dept_a"],
    )
    return {"admin": admin, "manager": manager, "employee": employee}


@pytest.mark.django_db
def test_health_and_openapi_docs(api_client):
    health = api_client.get(reverse("health-check"))
    assert health.status_code == status.HTTP_200_OK
    assert health.data["status"] == "ok"
    assert health.data["database"] == "connected"

    schema = api_client.get(reverse("schema"))
    assert schema.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_public_registration_enforces_employee_role(api_client):
    payload = {
        "email": "NewUser@Test.Local",
        "full_name": "New Engineer",
        "job_title": "Process Engineer",
        "password": "StrongPassword#123",
        "password_confirm": "StrongPassword#123",
        # Attempt privilege escalation via public registration
        "role": Role.ADMIN,
        "is_staff": True,
    }
    response = api_client.post(reverse("auth-register"), payload, format="json")
    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["user"]["email"] == "newuser@test.local"
    assert response.data["user"]["role"] == Role.EMPLOYEE
    assert "access" in response.data
    assert "refresh" in response.data

    created = User.objects.get(email="newuser@test.local")
    assert created.role == Role.EMPLOYEE
    assert created.is_staff is False
    assert created.is_superuser is False

    # Duplicate email rejected
    dup = api_client.post(reverse("auth-register"), payload, format="json")
    assert dup.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_jwt_login_refresh_and_logout_blacklist(api_client, users):
    login_resp = api_client.post(
        reverse("auth-login"),
        {"email": "MANAGER@test.local", "password": "StrongPassword#123"},
        format="json",
    )
    assert login_resp.status_code == status.HTTP_200_OK
    access_str = login_resp.data["access"]
    refresh_str = login_resp.data["refresh"]
    assert login_resp.data["user"]["role"] == Role.MANAGER

    decoded = AccessToken(access_str)
    assert decoded["role"] == Role.MANAGER
    assert decoded["email"] == "manager@test.local"

    # Refresh rotates token
    refresh_resp = api_client.post(
        reverse("auth-refresh"),
        {"refresh": refresh_str},
        format="json",
    )
    assert refresh_resp.status_code == status.HTTP_200_OK
    new_refresh = refresh_resp.data["refresh"]
    new_access = refresh_resp.data["access"]

    # Logout blacklists new refresh token
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {new_access}")
    logout_resp = api_client.post(
        reverse("auth-logout"),
        {"refresh": new_refresh},
        format="json",
    )
    assert logout_resp.status_code == status.HTTP_200_OK

    # Reusing blacklisted refresh token fails
    reuse_resp = api_client.post(
        reverse("auth-refresh"),
        {"refresh": new_refresh},
        format="json",
    )
    assert reuse_resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_profile_update_prevents_role_escalation_and_changes_password(api_client, users):
    api_client.force_authenticate(user=users["employee"])

    me_resp = api_client.get(reverse("auth-me"))
    assert me_resp.status_code == status.HTTP_200_OK
    assert me_resp.data["role"] == Role.EMPLOYEE

    patch_resp = api_client.patch(
        reverse("auth-me"),
        {"full_name": "Updated Employee", "job_title": "Senior Tech", "role": Role.ADMIN},
        format="json",
    )
    assert patch_resp.status_code == status.HTTP_200_OK
    assert patch_resp.data["full_name"] == "Updated Employee"
    assert patch_resp.data["role"] == Role.EMPLOYEE

    roles_resp = api_client.get(reverse("auth-roles"))
    assert roles_resp.status_code == status.HTTP_200_OK
    assert roles_resp.data["current_role"] == Role.EMPLOYEE
    assert "agents:execute" in roles_resp.data["capabilities"]

    # Wrong old password fails
    bad_pw = api_client.post(
        reverse("auth-change-password"),
        {
            "old_password": "WrongPassword#123",
            "new_password": "EvenStronger#456",
            "new_password_confirm": "EvenStronger#456",
        },
        format="json",
    )
    assert bad_pw.status_code == status.HTTP_400_BAD_REQUEST

    good_pw = api_client.post(
        reverse("auth-change-password"),
        {
            "old_password": "StrongPassword#123",
            "new_password": "EvenStronger#456",
            "new_password_confirm": "EvenStronger#456",
        },
        format="json",
    )
    assert good_pw.status_code == status.HTTP_200_OK
    users["employee"].refresh_from_db()
    assert users["employee"].check_password("EvenStronger#456")


@pytest.mark.django_db
def test_rbac_user_management_endpoints(api_client, users, org_hierarchy):
    list_url = reverse("user-management-list")

    # Unauthenticated denied
    assert api_client.get(list_url).status_code == status.HTTP_401_UNAUTHORIZED

    # Employee denied
    api_client.force_authenticate(user=users["employee"])
    assert api_client.get(list_url).status_code == status.HTTP_403_FORBIDDEN

    # Manager denied
    api_client.force_authenticate(user=users["manager"])
    assert api_client.get(list_url).status_code == status.HTTP_403_FORBIDDEN

    # Admin allowed
    api_client.force_authenticate(user=users["admin"])
    list_resp = api_client.get(list_url)
    assert list_resp.status_code == status.HTTP_200_OK
    assert list_resp.data["count"] == 3

    # Mismatched plant & department rejected
    bad_create = api_client.post(
        list_url,
        {
            "email": "mismatch@test.local",
            "full_name": "Mismatch User",
            "role": Role.MANAGER,
            "plant": str(org_hierarchy["plant_a"].id),
            "department": str(org_hierarchy["dept_b"].id),
            "password": "StrongPassword#123",
        },
        format="json",
    )
    assert bad_create.status_code == status.HTTP_400_BAD_REQUEST

    # Valid admin user creation
    create_resp = api_client.post(
        list_url,
        {
            "email": "supervisor@test.local",
            "full_name": "Plant Supervisor",
            "role": Role.MANAGER,
            "department": str(org_hierarchy["dept_b"].id),
            "password": "StrongPassword#123",
        },
        format="json",
    )
    assert create_resp.status_code == status.HTTP_201_CREATED
    assert create_resp.data["role"] == Role.MANAGER
    assert str(create_resp.data["plant"]) == str(org_hierarchy["plant_b"].id)

    # Admin can deactivate employee, cannot deactivate self
    emp_id = str(users["employee"].id)
    deact_resp = api_client.post(reverse("user-management-deactivate", kwargs={"pk": emp_id}))
    assert deact_resp.status_code == status.HTTP_200_OK
    assert deact_resp.data["is_active"] is False

    self_deact = api_client.post(
        reverse("user-management-deactivate", kwargs={"pk": str(users["admin"].id)})
    )
    assert self_deact.status_code == status.HTTP_400_BAD_REQUEST

    # Deactivated employee cannot login
    api_client.force_authenticate(user=None)
    inactive_login = api_client.post(
        reverse("auth-login"),
        {"email": "employee@test.local", "password": "StrongPassword#123"},
        format="json",
    )
    assert inactive_login.status_code == status.HTTP_401_UNAUTHORIZED
