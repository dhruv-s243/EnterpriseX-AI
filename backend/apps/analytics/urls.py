from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    DashboardKPIView,
    ForecastRecordViewSet,
    InventoryAnalyticsView,
    InventoryForecastView,
    MLModelVersionViewSet,
    ProductionAnalyticsView,
    ProductionForecastView,
    TrainAnalyticsModelsView,
)

router = DefaultRouter()
router.register(r"models", MLModelVersionViewSet, basename="ml-model-version")
router.register(r"forecasts", ForecastRecordViewSet, basename="forecast-record")

urlpatterns = [
    path("analytics/kpis/", DashboardKPIView.as_view(), name="analytics-kpis"),
    path("analytics/production/", ProductionAnalyticsView.as_view(), name="analytics-production"),
    path("analytics/inventory/", InventoryAnalyticsView.as_view(), name="analytics-inventory"),
    path("analytics/models/train/", TrainAnalyticsModelsView.as_view(), name="analytics-models-train"),
    path("analytics/forecast/inventory/", InventoryForecastView.as_view(), name="analytics-forecast-inventory"),
    path("analytics/forecast/production/", ProductionForecastView.as_view(), name="analytics-forecast-production"),
    path("analytics/", include(router.urls)),
]
