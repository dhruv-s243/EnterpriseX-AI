from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsEmployeeOrAbove, IsManagerOrAdmin
from apps.sap_integration.models import Equipment

from .models import MachineTelemetry, MaintenanceAlert
from .serializers import (
    MachineTelemetrySerializer,
    MaintenanceAlertSerializer,
    PredictReadingSerializer,
    TelemetryInputSerializer,
)
from .services import (
    evaluate_all_equipment_health,
    ingest_and_score_telemetry,
    predict_equipment_telemetry,
    train_maintenance_models,
)


class MachineHealthOverviewView(APIView):
    """Returns ML-scored health scores, anomaly status, and failure risk per machine."""

    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(responses={200: dict})
    def get(self, request):
        machines = evaluate_all_equipment_health()
        return Response({"count": len(machines), "machines": machines})


class MachineTelemetryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MachineTelemetry.objects.select_related("equipment").all()
    serializer_class = MachineTelemetrySerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["equipment", "is_anomaly"]

    @extend_schema(request=TelemetryInputSerializer, responses={201: dict})
    def create(self, request):
        serializer = TelemetryInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        eq_id = data.pop("equipment_id")
        equipment = Equipment.objects.filter(equipment_id=eq_id).first()
        if not equipment:
            return Response(
                {"equipment_id": f"Equipment '{eq_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        result = ingest_and_score_telemetry(equipment=equipment, reading=data)
        return Response(result, status=status.HTTP_201_CREATED)


class MaintenanceAlertViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MaintenanceAlert.objects.select_related("equipment", "work_order").all()
    serializer_class = MaintenanceAlertSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["status", "severity", "alert_type", "equipment"]

    @action(detail=True, methods=["post"], permission_classes=[IsManagerOrAdmin])
    def acknowledge(self, request, pk=None):
        alert = self.get_object()
        alert.status = MaintenanceAlert.Status.ACKNOWLEDGED
        alert.acknowledged_by = request.user
        alert.save(update_fields=["status", "acknowledged_by", "updated_at"])
        return Response(self.get_serializer(alert).data)

    @action(detail=True, methods=["post"], permission_classes=[IsManagerOrAdmin])
    def resolve(self, request, pk=None):
        alert = self.get_object()
        alert.status = MaintenanceAlert.Status.RESOLVED
        alert.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(alert).data)


class TrainMaintenanceModelsView(APIView):
    """Train and evaluate Isolation Forest + PyTorch Predictive Maintenance models."""

    permission_classes = [IsManagerOrAdmin]

    @extend_schema(request=None, responses={200: dict})
    def post(self, request):
        result = train_maintenance_models()
        return Response(result, status=status.HTTP_200_OK)


class PredictFailureRiskView(APIView):
    """Run explainable Isolation Forest anomaly + PyTorch failure risk prediction."""

    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(request=PredictReadingSerializer, responses={200: dict})
    def post(self, request):
        serializer = PredictReadingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        res = predict_equipment_telemetry(reading=dict(serializer.validated_data))
        return Response(res, status=status.HTTP_200_OK)
