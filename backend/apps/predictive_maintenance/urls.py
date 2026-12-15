from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    MachineHealthOverviewView,
    MachineTelemetryViewSet,
    MaintenanceAlertViewSet,
    PredictFailureRiskView,
    TrainMaintenanceModelsView,
)

router = DefaultRouter()
router.register(r"telemetry", MachineTelemetryViewSet, basename="pm-telemetry")
router.register(r"alerts", MaintenanceAlertViewSet, basename="pm-alert")

urlpatterns = [
    path("maintenance/health/", MachineHealthOverviewView.as_view(), name="pm-health"),
    path("maintenance/models/train/", TrainMaintenanceModelsView.as_view(), name="pm-models-train"),
    path("maintenance/predict/", PredictFailureRiskView.as_view(), name="pm-predict"),
    path("maintenance/", include(router.urls)),
]
