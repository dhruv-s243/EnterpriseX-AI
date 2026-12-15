import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Role
from apps.enterprise.models import BusinessConfig, Company, Department, Plant

User = get_user_model()


class Command(BaseCommand):
    help = "Bootstrap initial enterprise organization and development RBAC accounts."

    def add_arguments(self, parser):
        parser.add_argument(
            "--admin-password",
            default=os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "EnterpriseX#Admin123"),
            help="Password for the seeded admin account.",
        )
        parser.add_argument(
            "--demo-password",
            default=os.getenv("BOOTSTRAP_DEMO_PASSWORD", "EnterpriseX#User123"),
            help="Password for the seeded manager and employee accounts.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        company, _ = Company.objects.get_or_create(
            code="EXAI-CORP",
            defaults={
                "name": "EnterpriseX Manufacturing Corp",
                "industry": "Industrial Manufacturing",
                "country": "United States",
                "currency": "USD",
                "timezone": "UTC",
            },
        )
        plant, _ = Plant.objects.get_or_create(
            code="PLT-01",
            defaults={
                "company": company,
                "name": "Austin Precision Plant",
                "sap_plant_code": "1000",
                "location": "Austin, TX",
                "plant_type": "Discrete Manufacturing",
            },
        )
        prod_dept, _ = Department.objects.get_or_create(
            plant=plant,
            code="PROD",
            defaults={"name": "Production Operations", "cost_center": "CC-1001"},
        )
        maint_dept, _ = Department.objects.get_or_create(
            plant=plant,
            code="MAINT",
            defaults={"name": "Plant Maintenance", "cost_center": "CC-1002"},
        )

        BusinessConfig.objects.get_or_create(
            company=company,
            key="approval_policy",
            defaults={
                "value": {
                    "require_human_approval_for_sap_writes": True,
                    "allowed_roles_for_approval": [Role.ADMIN, Role.MANAGER],
                },
                "description": "Default human-in-the-loop approval policy for SAP write operations.",
            },
        )

        admin_user, created_admin = User.objects.get_or_create(
            email="admin@enterprisex.local",
            defaults={
                "full_name": "System Administrator",
                "role": Role.ADMIN,
                "job_title": "Enterprise AI Administrator",
                "plant": plant,
                "department": prod_dept,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created_admin:
            admin_user.set_password(options["admin_password"])
            admin_user.save()

        manager_user, created_mgr = User.objects.get_or_create(
            email="manager@enterprisex.local",
            defaults={
                "full_name": "Plant Operations Manager",
                "role": Role.MANAGER,
                "job_title": "Operations Manager",
                "plant": plant,
                "department": maint_dept,
            },
        )
        if created_mgr:
            manager_user.set_password(options["demo_password"])
            manager_user.save()

        employee_user, created_emp = User.objects.get_or_create(
            email="engineer@enterprisex.local",
            defaults={
                "full_name": "Reliability Engineer",
                "role": Role.EMPLOYEE,
                "job_title": "Maintenance Engineer",
                "plant": plant,
                "department": maint_dept,
            },
        )
        if created_emp:
            employee_user.set_password(options["demo_password"])
            employee_user.save()

        self.stdout.write(
            self.style.SUCCESS(
                f"Enterprise bootstrap complete: company={company.code}, plant={plant.code}, "
                f"users=[{admin_user.email}, {manager_user.email}, {employee_user.email}]"
            )
        )
