from datetime import timedelta
from typing import Any

from django.utils import timezone

from ai_engine.ml_models import (
    AnomalyDetectionPipeline,
    ModelArtifactStore,
    PredictiveMaintenancePipeline,
)
from apps.sap_integration.models import Equipment

from .models import MachineTelemetry, MaintenanceAlert


def train_maintenance_models(*, store: ModelArtifactStore | None = None) -> dict[str, Any]:
    from apps.analytics.services import register_model_version

    anom_meta = AnomalyDetectionPipeline(store=store).train()
    pm_meta = PredictiveMaintenancePipeline(store=store).train()
    register_model_version(anom_meta)
    register_model_version(pm_meta)
    return {
        "anomaly_detector": anom_meta,
        "failure_risk_predictor": pm_meta,
    }


def predict_equipment_telemetry(
    *,
    reading: dict[str, float],
    store: ModelArtifactStore | None = None,
) -> dict[str, Any]:
    anom_res = AnomalyDetectionPipeline(store=store).score_reading(reading)
    risk_res = PredictiveMaintenancePipeline(store=store).predict_failure_risk(reading)
    return {
        "anomaly": anom_res,
        "failure_risk": risk_res,
    }


def ingest_and_score_telemetry(
    *,
    equipment: Equipment,
    reading: dict[str, float],
    recorded_at=None,
    store: ModelArtifactStore | None = None,
) -> dict[str, Any]:
    prediction = predict_equipment_telemetry(reading=reading, store=store)
    anom = prediction["anomaly"]
    risk = prediction["failure_risk"]

    telemetry = MachineTelemetry.objects.create(
        equipment=equipment,
        recorded_at=recorded_at or timezone.now(),
        spindle_temp_c=reading["spindle_temp_c"],
        vibration_rms=reading["vibration_rms"],
        hydraulic_pressure_bar=reading["hydraulic_pressure_bar"],
        motor_current_a=reading["motor_current_a"],
        operating_hours=reading["operating_hours"],
        hours_since_maintenance=reading["hours_since_maintenance"],
        is_anomaly=anom["is_anomaly"],
        anomaly_score=anom["anomaly_score"],
    )

    alert = None
    if anom["is_anomaly"] or risk["failure_probability"] >= 0.45:
        severity = (
            MaintenanceAlert.Severity.CRITICAL
            if risk["failure_probability"] >= 0.75 or anom["severity"] == "CRITICAL"
            else MaintenanceAlert.Severity.HIGH
        )
        actions = _build_recommendations(equipment, anom, risk)
        alert, _ = MaintenanceAlert.objects.update_or_create(
            equipment=equipment,
            status=MaintenanceAlert.Status.OPEN,
            defaults={
                "alert_type": (
                    MaintenanceAlert.AlertType.FAILURE_RISK_HIGH
                    if risk["failure_probability"] >= 0.45
                    else MaintenanceAlert.AlertType.ANOMALY_DETECTED
                ),
                "severity": severity,
                "risk_score": risk["failure_probability"],
                "anomaly_score": anom["anomaly_score"],
                "estimated_rul_hours": risk["estimated_rul_hours"],
                "explanation": {
                    "top_deviations": anom["top_feature_deviations"],
                    "top_risk_factors": risk["top_risk_factors"],
                },
                "recommended_actions": actions,
            },
        )

    return {
        "telemetry_id": str(telemetry.id),
        "equipment_id": equipment.equipment_id,
        "prediction": prediction,
        "alert_id": str(alert.id) if alert else None,
    }


def _build_recommendations(
    equipment: Equipment, anom: dict[str, Any], risk: dict[str, Any]
) -> list[str]:
    top_feat = (
        anom["top_feature_deviations"][0]["feature"]
        if anom.get("top_feature_deviations")
        else "sensor_profile"
    )
    recs = [
        f"Inspect {equipment.equipment_id} ({equipment.name}) focusing on anomalous feature '{top_feat}'.",
        f"Estimated Remaining Useful Life (RUL): ~{risk['estimated_rul_hours']} hours; schedule preventive/corrective intervention.",
    ]
    if "CNC" in equipment.equipment_id:
        recs.append("Verify spindle cooling flow and inspect ceramic bearing kit (MAT-SP-901).")
    elif "PRESS" in equipment.equipment_id:
        recs.append("Bleed accumulator and inspect hydraulic proportional valve seal (MAT-SP-902).")
    return recs


def seed_equipment_telemetry(*, store: ModelArtifactStore | None = None) -> int:
    """Seed realistic sensor telemetry for all SAP machines and compute initial health alerts."""
    if MachineTelemetry.objects.exists():
        return 0

    now = timezone.now()
    profiles = {
        "EQ-CNC-01": {
            "spindle_temp_c": 84.2,
            "vibration_rms": 6.8,
            "hydraulic_pressure_bar": 204.0,
            "motor_current_a": 49.5,
            "operating_hours": 11420.5,
            "hours_since_maintenance": 890.0,
        },
        "EQ-PRESS-02": {
            "spindle_temp_c": 73.0,
            "vibration_rms": 5.4,
            "hydraulic_pressure_bar": 138.0,
            "motor_current_a": 54.0,
            "operating_hours": 15890.0,
            "hours_since_maintenance": 1020.0,
        },
        "EQ-CONV-03": {
            "spindle_temp_c": 58.0,
            "vibration_rms": 2.1,
            "hydraulic_pressure_bar": 212.0,
            "motor_current_a": 36.2,
            "operating_hours": 9310.0,
            "hours_since_maintenance": 210.0,
        },
        "EQ-CHILL-04": {
            "spindle_temp_c": 54.5,
            "vibration_rms": 1.9,
            "hydraulic_pressure_bar": 209.0,
            "motor_current_a": 35.0,
            "operating_hours": 14200.0,
            "hours_since_maintenance": 180.0,
        },
        "EQ-ROBOT-05": {
            "spindle_temp_c": 61.0,
            "vibration_rms": 2.3,
            "hydraulic_pressure_bar": 211.0,
            "motor_current_a": 37.8,
            "operating_hours": 5120.0,
            "hours_since_maintenance": 140.0,
        },
    }

    created = 0
    for eq in Equipment.objects.all():
        reading = profiles.get(eq.equipment_id, profiles["EQ-CONV-03"])
        ingest_and_score_telemetry(
            equipment=eq,
            reading=reading,
            recorded_at=now - timedelta(minutes=15),
            store=store,
        )
        created += 1
    return created


def evaluate_all_equipment_health(*, store: ModelArtifactStore | None = None) -> list[dict[str, Any]]:
    """Return latest ML-evaluated health status, failure risk, and explanations per machine."""
    if not MachineTelemetry.objects.exists() and Equipment.objects.exists():
        seed_equipment_telemetry(store=store)

    results = []
    for eq in Equipment.objects.all():
        latest = eq.telemetry.first()
        if not latest:
            continue
        reading = {
            "spindle_temp_c": latest.spindle_temp_c,
            "vibration_rms": latest.vibration_rms,
            "hydraulic_pressure_bar": latest.hydraulic_pressure_bar,
            "motor_current_a": latest.motor_current_a,
            "operating_hours": latest.operating_hours,
            "hours_since_maintenance": latest.hours_since_maintenance,
        }
        pred = predict_equipment_telemetry(reading=reading, store=store)
        health_score = round((1.0 - pred["failure_risk"]["failure_probability"]) * 100.0, 1)
        results.append(
            {
                "equipment_id": eq.equipment_id,
                "name": eq.name,
                "sap_status": eq.status,
                "criticality": eq.criticality,
                "health_score": health_score,
                "is_anomaly": pred["anomaly"]["is_anomaly"],
                "anomaly_score": pred["anomaly"]["anomaly_score"],
                "failure_probability": pred["failure_risk"]["failure_probability"],
                "risk_level": pred["failure_risk"]["risk_level"],
                "estimated_rul_hours": pred["failure_risk"]["estimated_rul_hours"],
                "top_feature_deviations": pred["anomaly"]["top_feature_deviations"],
                "top_risk_factors": pred["failure_risk"]["top_risk_factors"],
                "latest_reading_at": latest.recorded_at.isoformat(),
            }
        )

    results.sort(key=lambda x: x["failure_probability"], reverse=True)
    return results
