from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsEmployeeOrAbove, IsManagerOrAdmin

from .models import ForecastRecord, MLModelVersion
from .serializers import (
    ForecastRecordSerializer,
    InventoryForecastRequestSerializer,
    MLModelVersionSerializer,
    ProductionForecastRequestSerializer,
)
from .services import (
    compute_dashboard_kpis,
    compute_inventory_analytics,
    compute_production_analytics,
    run_inventory_forecast,
    run_production_forecast,
    train_analytics_models,
)


class DashboardKPIView(APIView):
    """Live enterprise KPIs computed strictly from backend database state."""

    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(responses={200: dict})
    def get(self, request):
        plant_code = request.query_params.get("plant_code")
        return Response(compute_dashboard_kpis(plant_code=plant_code))


class ProductionAnalyticsView(APIView):
    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(responses={200: dict})
    def get(self, request):
        days = int(request.query_params.get("days", 14))
        plant_code = request.query_params.get("plant_code")
        return Response(compute_production_analytics(days=max(1, min(days, 90)), plant_code=plant_code))


class InventoryAnalyticsView(APIView):
    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(responses={200: dict})
    def get(self, request):
        plant_code = request.query_params.get("plant_code")
        return Response(compute_inventory_analytics(plant_code=plant_code))


class MLModelVersionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MLModelVersion.objects.all()
    serializer_class = MLModelVersionSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["model_name", "algorithm", "is_active"]


class ForecastRecordViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ForecastRecord.objects.all()
    serializer_class = ForecastRecordSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["forecast_type", "target_key"]


class TrainAnalyticsModelsView(APIView):
    """Train and evaluate XGBoost Inventory & GradientBoosting Production models."""

    permission_classes = [IsManagerOrAdmin]

    @extend_schema(request=None, responses={200: dict})
    def post(self, request):
        result = train_analytics_models()
        return Response(result, status=status.HTTP_200_OK)


class InventoryForecastView(APIView):
    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(request=InventoryForecastRequestSerializer, responses={200: dict})
    def post(self, request):
        serializer = InventoryForecastRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        res = run_inventory_forecast(
            material_number=data["material_number"],
            horizon_days=data["horizon_days"],
            user=request.user,
        )
        return Response(res, status=status.HTTP_200_OK)


class ProductionForecastView(APIView):
    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(request=ProductionForecastRequestSerializer, responses={200: dict})
    def post(self, request):
        serializer = ProductionForecastRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        res = run_production_forecast(
            work_center=data["work_center"],
            horizon_days=data["horizon_days"],
            user=request.user,
        )
        return Response(res, status=status.HTTP_200_OK)
