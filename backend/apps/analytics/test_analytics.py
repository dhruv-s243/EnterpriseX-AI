import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_engine.ml_models import (
    InventoryForecastPipeline,
    ModelArtifactStore,
    ProductionForecastPipeline,
)
from apps.accounts.models import Role
from apps.analytics.models import ForecastRecord, MLModelVersion

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def analytics_users(db):
    call_command("seed_sap_data")
    manager = User.objects.create_user(
        email="an_mgr@test.local",
        password="StrongPassword#123",
        full_name="Analytics Manager",
        role=Role.MANAGER,
    )
    employee = User.objects.create_user(
        email="an_emp@test.local",
        password="StrongPassword#123",
        full_name="Analytics Employee",
        role=Role.EMPLOYEE,
    )
    return {"manager": manager, "employee": employee}


def test_xgboost_and_production_pipelines_real_metrics_and_versioning(tmp_path):
    store = ModelArtifactStore(base_dir=tmp_path)

    inv = InventoryForecastPipeline(store=store)
    meta1 = inv.train()
    meta2 = inv.train()
    assert meta1["version"] == 1
    assert meta2["version"] == 2
    assert meta2["train_samples"] > 0 and meta2["test_samples"] > 0
    assert meta2["metrics"]["r2"] > 0.7
    assert len(meta2["feature_importances"]) == len(inv.FEATURES)

    forecast = inv.forecast("MAT-SP-901", horizon_days=5)
    assert len(forecast["forecasts"]) == 5
    assert forecast["model_version"] == 2

    prod = ProductionForecastPipeline(store=store)
    p_meta = prod.train()
    assert p_meta["metrics"]["r2"] > 0.7
    p_forecast = prod.forecast("WC-MACH-01", horizon_days=7)
    assert len(p_forecast["forecasts"]) == 7
    assert p_forecast["forecasts"][0]["lower_95"] <= p_forecast["forecasts"][0]["upper_95"]


@pytest.mark.django_db
def test_analytics_kpis_and_forecast_endpoints(api_client, analytics_users, tmp_path, monkeypatch):
    store = ModelArtifactStore(base_dir=tmp_path)
    monkeypatch.setattr(
        "apps.analytics.services.train_analytics_models",
        lambda: __import__("apps.analytics.services", fromlist=["register_model_version"])
        and {
            "inventory_forecaster": _train_and_reg(InventoryForecastPipeline(store=store)),
            "production_forecaster": _train_and_reg(ProductionForecastPipeline(store=store)),
        },
    )

    # Employee can read live KPIs from DB, cannot trigger model training
    api_client.force_authenticate(user=analytics_users["employee"])
    kpi_resp = api_client.get(reverse("analytics-kpis"))
    assert kpi_resp.status_code == status.HTTP_200_OK
    assert kpi_resp.data["total_production"]["planned_qty"] > 0
    assert kpi_resp.data["inventory_status"]["low_stock_count"] >= 2
    assert kpi_resp.data["machine_downtime"]["total_minutes"] == 315
    assert kpi_resp.data["automation_success_rate"] is None

    assert (
        api_client.post(reverse("analytics-models-train")).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Manager trains models
    api_client.force_authenticate(user=analytics_users["manager"])
    train_resp = api_client.post(reverse("analytics-models-train"))
    assert train_resp.status_code == status.HTTP_200_OK
    assert MLModelVersion.objects.count() == 2

    # Production & Inventory analytics endpoints
    prod_an = api_client.get(reverse("analytics-production"))
    assert prod_an.status_code == status.HTTP_200_OK
    assert len(prod_an.data["daily_trend"]) > 0

    inv_an = api_client.get(reverse("analytics-inventory"))
    assert inv_an.status_code == status.HTTP_200_OK
    assert inv_an.data["delayed_purchase_orders"] >= 1

    # Forecasts via API using tmp store
    monkeypatch.setattr(
        "apps.analytics.views.run_inventory_forecast",
        lambda material_number, horizon_days, user: InventoryForecastPipeline(store=store).forecast(
            material_number, horizon_days
        ),
    )
    f_resp = api_client.post(
        reverse("analytics-forecast-inventory"),
        {"material_number": "MAT-SP-901", "horizon_days": 5},
        format="json",
    )
    assert f_resp.status_code == status.HTTP_200_OK
    assert len(f_resp.data["forecasts"]) == 5


def _train_and_reg(pipeline):
    from apps.analytics.services import register_model_version

    meta = pipeline.train()
    register_model_version(meta)
    return meta
