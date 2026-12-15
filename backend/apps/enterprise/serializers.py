from rest_framework import serializers

from .models import BusinessConfig, Company, Department, Plant


class CompanySerializer(serializers.ModelSerializer):
    plant_count = serializers.IntegerField(source="plants.count", read_only=True)

    class Meta:
        model = Company
        fields = [
            "id",
            "name",
            "code",
            "industry",
            "country",
            "currency",
            "timezone",
            "is_active",
            "plant_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "plant_count", "created_at", "updated_at"]


class PlantSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True)

    class Meta:
        model = Plant
        fields = [
            "id",
            "company",
            "company_name",
            "name",
            "code",
            "sap_plant_code",
            "location",
            "plant_type",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "company_name", "created_at", "updated_at"]


class DepartmentSerializer(serializers.ModelSerializer):
    plant_name = serializers.CharField(source="plant.name", read_only=True)

    class Meta:
        model = Department
        fields = [
            "id",
            "plant",
            "plant_name",
            "name",
            "code",
            "cost_center",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "plant_name", "created_at", "updated_at"]


class BusinessConfigSerializer(serializers.ModelSerializer):
    company_code = serializers.CharField(source="company.code", read_only=True)
    updated_by_email = serializers.CharField(
        source="updated_by.email", read_only=True, default=None
    )

    class Meta:
        model = BusinessConfig
        fields = [
            "id",
            "company",
            "company_code",
            "key",
            "value",
            "description",
            "updated_by",
            "updated_by_email",
            "updated_at",
        ]
        read_only_fields = ["id", "company_code", "updated_by", "updated_by_email", "updated_at"]
