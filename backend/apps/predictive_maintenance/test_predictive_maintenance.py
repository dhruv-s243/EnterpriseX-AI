import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_engine.ml_models import (
    AnomalyDetectionPipeline,
    ModelArtifactStore,
    PredictiveMaintenancePipeline,
)
from apps.accounts.models import Role
from apps.predictive_maintenance.models import MachineTelemetry, MaintenanceAlert

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def pm_users(db):
    call_command("seed_sap_data")
    manager = User.objects.create_user(
        email="pm_mgr@test.local",
        password="StrongPassword#123",
        full_name="PM Manager",
        role=Role.MANAGER,
    )
    employee = User.objects.create_user(
        email="pm_emp@test.local",
        password="StrongPassword#123",
        full_name="PM Employee",
        role=Role.EMPLOYEE,
    )
    return {"manager": manager, "employee": employee}


def test_isolation_forest_and_pytorch_real_metrics_and_explainability(tmp_path):
    store = ModelArtifactStore(base_dir=tmp_path)

    anom = AnomalyDetectionPipeline(store=store)
    anom_meta = anom.train()
    assert anom_meta["metrics"]["roc_auc"] > 0.90
    assert anom_meta["metrics"]["f1"] > 0.70

    pm = PredictiveMaintenancePipeline(store=store)
    pm_meta = pm.train()
    assert pm_meta["metrics"]["roc_auc"] > 0.90
    assert pm_meta["metrics"]["f1"] > 0.80

    abnormal_reading = {
        "spindle_temp_c": 87.5,
        "vibration_rms": 7.2,
        "hydraulic_pressure_bar": 135.0,
        "motor_current_a": 55.0,
        "operating_hours": 14000.0,
        "hours_since_maintenance": 1050.0,
    }
    anom_res = anom.score_reading(abnormal_reading)
    assert anom_res["is_anomaly"] is True
    assert len(anom_res["top_feature_deviations"]) == 3

    risk_res = pm.predict_failure_risk(abnormal_reading)
    assert risk_res["failure_probability"] >= 0.75
    assert risk_res["risk_level"] == "CRITICAL"
    assert len(risk_res["top_risk_factors"]) == 3

    healthy_reading = {
        "spindle_temp_c": 60.0,
        "vibration_rms": 2.1,
        "hydraulic_pressure_bar": 210.0,
        "motor_current_a": 37.0,
        "operating_hours": 4000.0,
        "hours_since_maintenance": 150.0,
    }
    assert anom.score_reading(healthy_reading)["is_anomaly"] is False
    assert pm.predict_failure_risk(healthy_reading)["failure_probability"] < 0.3


@pytest.mark.django_db
def test_predictive_maintenance_endpoints_and_alert_workflow(api_client, pm_users, tmp_path, monkeypatch):
    store = ModelArtifactStore(base_dir=tmp_path)
    monkeypatch.setattr(
        "apps.predictive_maintenance.services.ModelArtifactStore",
        lambda *a, **kw: store,
    )
    # Also ensure default AnomalyDetectionPipeline / PredictiveMaintenancePipeline inside services use tmp store
    import apps.predictive_maintenance.services as pm_svc

    orig_train = pm_svc.train_maintenance_models
    monkeypatch.setattr(
        "apps.predictive_maintenance.views.train_maintenance_models",
        lambda: orig_train(store=store),
    )
    orig_health = pm_svc.evaluate_all_equipment_health
    monkeypatch.setattr(
        "apps.predictive_maintenance.views.evaluate_all_equipment_health",
        lambda: orig_health(store=store),
    )
    orig_ingest = pm_svc.ingest_and_score_telemetry
    monkeypatch.setattr(
        "apps.predictive_maintenance.views.ingest_and_score_telemetry",
        lambda equipment, reading: orig_ingest(equipment=equipment, reading=reading, store=store),
    )

    api_client.force_authenticate(user=pm_users["manager"])
    train_resp = api_client.post(reverse("pm-models-train"))
    assert train_resp.status_code == status.HTTP_200_OK

    # Health overview auto-seeds telemetry and detects EQ-CNC-01 & EQ-PRESS-02 as high risk
    api_client.force_authenticate(user=pm_users["employee"])
    health_resp = api_client.get(reverse("pm-health"))
    assert health_resp.status_code == status.HTTP_200_OK
    assert health_resp.data["count"] == 5
    by_id = {m["equipment_id"]: m for m in health_resp.data["machines"]}
    assert by_id["EQ-CNC-01"]["is_anomaly"] is True
    assert by_id["EQ-PRESS-02"]["failure_probability"] >= 0.70
    assert by_id["EQ-CONV-03"]["is_anomaly"] is False

    # Alerts generated and can be acknowledged only by Manager/Admin
    alerts = MaintenanceAlert.objects.filter(status=MaintenanceAlert.Status.OPEN)
    assert alerts.count() >= 2
    alert = alerts.first()
    ack_url = reverse("pm-alert-acknowledge", kwargs={"pk": str(alert.id)})
    assert api_client.post(ack_url).status_code == status.HTTP_403_FORBIDDEN

    api_client.force_authenticate(user=pm_users["manager"])
    ack_resp = api_client.post(ack_url)
    assert ack_resp.status_code == status.HTTP_200_OK
    assert ack_resp.data["status"] == MaintenanceAlert.Status.ACKNOWLEDGED

    # Direct telemetry ingestion
    tel_resp = api_client.post(
        reverse("pm-telemetry-list"),
        {
            "equipment_id": "EQ-CNC-01",
            "spindle_temp_c": 88.0,
            "vibration_rms": 7.5,
            "hydraulic_pressure_bar": 202.0,
            "motor_current_a": 52.0,
            "operating_hours": 11500.0,
            "hours_since_maintenance": 910.0,
        },
        format="json",
    )
    assert tel_resp.status_code == status.HTTP_201_CREATED
    assert tel_resp.data["prediction"]["anomaly"]["is_anomaly"] is True
    assert MachineTelemetry.objects.count() >= 6
