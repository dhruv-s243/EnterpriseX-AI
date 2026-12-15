from rest_framework import viewsets

from apps.accounts.permissions import ReadOnlyOrAdmin, ReadOnlyOrManagerAdmin

from .models import BusinessConfig, Company, Department, Plant
from .serializers import (
    BusinessConfigSerializer,
    CompanySerializer,
    DepartmentSerializer,
    PlantSerializer,
)


class CompanyViewSet(viewsets.ModelViewSet):
    queryset = Company.objects.all()
    serializer_class = CompanySerializer
    permission_classes = [ReadOnlyOrAdmin]
    filterset_fields = ["is_active", "country", "currency"]
    search_fields = ["name", "code", "industry"]
    ordering_fields = ["name", "code", "created_at"]


class PlantViewSet(viewsets.ModelViewSet):
    queryset = Plant.objects.select_related("company").all()
    serializer_class = PlantSerializer
    permission_classes = [ReadOnlyOrAdmin]
    filterset_fields = ["company", "is_active", "plant_type"]
    search_fields = ["name", "code", "sap_plant_code", "location"]
    ordering_fields = ["code", "name", "created_at"]


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.select_related("plant", "plant__company").all()
    serializer_class = DepartmentSerializer
    permission_classes = [ReadOnlyOrAdmin]
    filterset_fields = ["plant", "is_active"]
    search_fields = ["name", "code", "cost_center"]
    ordering_fields = ["code", "name", "created_at"]


class BusinessConfigViewSet(viewsets.ModelViewSet):
    queryset = BusinessConfig.objects.select_related("company", "updated_by").all()
    serializer_class = BusinessConfigSerializer
    permission_classes = [ReadOnlyOrManagerAdmin]
    filterset_fields = ["company", "key"]
    search_fields = ["key", "description"]
    ordering_fields = ["key", "updated_at"]

    def perform_create(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)
