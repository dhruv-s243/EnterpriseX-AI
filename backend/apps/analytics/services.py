from datetime import timedelta
from typing import Any

from django.db.models import F, Sum
from django.utils import timezone

from ai_engine.ml_models import (
    InventoryForecastPipeline,
    ProductionForecastPipeline,
    ModelArtifactStore,
)
from apps.ai_agents.models import AgentExecutionRun
from apps.audit_logs.models import AutomationExecutionLog
from apps.predictive_maintenance.models import MaintenanceAlert
from apps.sap_integration.models import (
    BreakdownRecord,
    InventoryStock,
    MaintenanceNotification,
    ProductionOrder,
    PurchaseOrder,
    PurchaseRequisition,
)

from .models import ForecastRecord, MLModelVersion


def compute_dashboard_kpis(*, plant_code: str | None = None) -> dict[str, Any]:
    """Compute real live KPIs strictly from database records (no hardcoded fake metrics)."""
    pp_qs = ProductionOrder.objects.all()
    if plant_code:
        pp_qs = pp_qs.filter(plant_code=plant_code)

    agg_pp = pp_qs.aggregate(
        planned=Sum("planned_qty"),
        actual=Sum("actual_qty"),
        scrap=Sum("scrap_qty"),
    )
    total_planned = float(agg_pp["planned"] or 0.0)
    total_actual = float(agg_pp["actual"] or 0.0)
    total_scrap = float(agg_pp["scrap"] or 0.0)
    total_loss = max(0.0, total_planned - total_actual)
    efficiency_pct = round((total_actual / total_planned) * 100.0, 2) if total_planned > 0 else 0.0

    stock_qs = InventoryStock.objects.select_related("material").all()
    if plant_code:
        stock_qs = stock_qs.filter(plant_code=plant_code)
    total_materials = stock_qs.count()
    low_stock_count = stock_qs.filter(unrestricted_qty__lte=F("material__reorder_point")).count()
    total_inventory_value = sum(
        float(s.unrestricted_qty) * float(s.material.standard_price) for s in stock_qs
    )

    pr_qs = PurchaseRequisition.objects.filter(
        status__in=[PurchaseRequisition.Status.OPEN, PurchaseRequisition.Status.PENDING_APPROVAL]
    )
    if plant_code:
        pr_qs = pr_qs.filter(plant_code=plant_code)
    pending_prs = pr_qs.count()

    bd_qs = BreakdownRecord.objects.all()
    if plant_code:
        bd_qs = bd_qs.filter(equipment__plant_code=plant_code)
    total_downtime_minutes = int(bd_qs.aggregate(total=Sum("downtime_minutes"))["total"] or 0)
    breakdown_count = bd_qs.count()

    open_pm_alerts = MaintenanceAlert.objects.filter(
        status__in=[MaintenanceAlert.Status.OPEN, MaintenanceAlert.Status.ACKNOWLEDGED]
    ).count()
    open_sap_notifications = MaintenanceNotification.objects.filter(
        status__in=[MaintenanceNotification.Status.OPEN, MaintenanceNotification.Status.IN_PROCESS]
    ).count()

    ai_executions = AgentExecutionRun.objects.count()

    auto_total = AutomationExecutionLog.objects.count()
    auto_success = AutomationExecutionLog.objects.filter(status="SUCCESS").count()
    automation_success_rate = (
        round((auto_success / auto_total) * 100.0, 2) if auto_total > 0 else None
    )

    return {
        "total_production": {
            "planned_qty": round(total_planned, 2),
            "actual_qty": round(total_actual, 2),
            "loss_qty": round(total_loss, 2),
            "scrap_qty": round(total_scrap, 2),
        },
        "production_efficiency_pct": efficiency_pct,
        "inventory_status": {
            "total_skus": total_materials,
            "low_stock_count": low_stock_count,
            "healthy_count": max(0, total_materials - low_stock_count),
            "total_value_usd": round(total_inventory_value, 2),
        },
        "pending_purchase_requisitions": pending_prs,
        "machine_downtime": {
            "total_minutes": total_downtime_minutes,
            "breakdown_count": breakdown_count,
        },
        "maintenance_alerts": {
            "open_ml_alerts": open_pm_alerts,
            "open_sap_notifications": open_sap_notifications,
            "total_active": open_pm_alerts + open_sap_notifications,
        },
        "ai_agent_executions": ai_executions,
        "automation_success_rate": automation_success_rate,
        "automation_runs_total": auto_total,
    }


def compute_production_analytics(*, days: int = 14, plant_code: str | None = None) -> dict[str, Any]:
    cutoff = timezone.now() - timedelta(days=days)
    qs = ProductionOrder.objects.select_related("equipment", "material").filter(
        scheduled_start__gte=cutoff
    )
    if plant_code:
        qs = qs.filter(plant_code=plant_code)

    daily_map: dict[str, dict[str, Any]] = {}
    wc_map: dict[str, dict[str, Any]] = {}

    for po in qs:
        day_key = po.scheduled_start.date().isoformat()
        d_entry = daily_map.setdefault(
            day_key,
            {"date": day_key, "planned_qty": 0.0, "actual_qty": 0.0, "loss_qty": 0.0, "scrap_qty": 0.0},
        )
        d_entry["planned_qty"] += float(po.planned_qty)
        d_entry["actual_qty"] += float(po.actual_qty)
        d_entry["loss_qty"] += po.production_loss_qty
        d_entry["scrap_qty"] += float(po.scrap_qty)

        wc = po.work_center
        w_entry = wc_map.setdefault(
            wc,
            {"work_center": wc, "planned_qty": 0.0, "actual_qty": 0.0, "loss_qty": 0.0, "orders": 0},
        )
        w_entry["planned_qty"] += float(po.planned_qty)
        w_entry["actual_qty"] += float(po.actual_qty)
        w_entry["loss_qty"] += po.production_loss_qty
        w_entry["orders"] += 1

    daily_series = sorted(daily_map.values(), key=lambda x: x["date"])
    for row in daily_series:
        row["efficiency_pct"] = (
            round((row["actual_qty"] / row["planned_qty"]) * 100.0, 2)
            if row["planned_qty"] > 0
            else 0.0
        )

    work_centers = list(wc_map.values())
    for row in work_centers:
        row["efficiency_pct"] = (
            round((row["actual_qty"] / row["planned_qty"]) * 100.0, 2)
            if row["planned_qty"] > 0
            else 0.0
        )

    return {
        "window_days": days,
        "daily_trend": daily_series,
        "by_work_center": work_centers,
    }


def compute_inventory_analytics(*, plant_code: str | None = None) -> dict[str, Any]:
    qs = InventoryStock.objects.select_related("material").all()
    if plant_code:
        qs = qs.filter(plant_code=plant_code)

    items = []
    for s in qs:
        items.append(
            {
                "material_number": s.material.material_number,
                "description": s.material.description,
                "material_type": s.material.material_type,
                "unrestricted_qty": float(s.unrestricted_qty),
                "reorder_point": float(s.material.reorder_point),
                "safety_stock": float(s.material.safety_stock),
                "stock_value": round(float(s.unrestricted_qty) * float(s.material.standard_price), 2),
                "is_low_stock": s.is_low_stock,
            }
        )

    delayed_pos = PurchaseOrder.objects.filter(status=PurchaseOrder.Status.DELAYED).count()
    return {
        "materials": items,
        "low_stock_count": sum(1 for i in items if i["is_low_stock"]),
        "delayed_purchase_orders": delayed_pos,
    }


def register_model_version(meta: dict[str, Any]) -> MLModelVersion:
    MLModelVersion.objects.filter(model_name=meta["model_name"], is_active=True).update(
        is_active=False
    )
    obj, _ = MLModelVersion.objects.update_or_create(
        model_name=meta["model_name"],
        version=meta["version"],
        defaults={
            "algorithm": meta["algorithm"],
            "artifact_path": meta["artifact_path"],
            "metrics": meta["metrics"],
            "feature_importances": meta.get("feature_importances", {}),
            "train_samples": meta.get("train_samples", 0),
            "test_samples": meta.get("test_samples", 0),
            "is_active": True,
        },
    )
    return obj


def train_analytics_models(*, store: ModelArtifactStore | None = None) -> dict[str, Any]:
    inv_meta = InventoryForecastPipeline(store=store).train()
    prod_meta = ProductionForecastPipeline(store=store).train()
    register_model_version(inv_meta)
    register_model_version(prod_meta)
    return {
        "inventory_forecaster": inv_meta,
        "production_forecaster": prod_meta,
    }


def run_inventory_forecast(
    *,
    material_number: str,
    horizon_days: int = 7,
    user=None,
    store: ModelArtifactStore | None = None,
) -> dict[str, Any]:
    pipeline = InventoryForecastPipeline(store=store)
    result = pipeline.forecast(material_number=material_number, horizon_days=horizon_days)
    mv = MLModelVersion.objects.filter(
        model_name=pipeline.MODEL_NAME, version=result["model_version"]
    ).first()
    ForecastRecord.objects.create(
        forecast_type=ForecastRecord.ForecastType.INVENTORY_DEMAND,
        target_key=material_number,
        horizon_days=horizon_days,
        predictions=result["forecasts"],
        model_version=mv,
        requested_by=user if (user and getattr(user, "is_authenticated", False)) else None,
    )
    return result


def run_production_forecast(
    *,
    work_center: str = "WC-MACH-01",
    horizon_days: int = 7,
    user=None,
    store: ModelArtifactStore | None = None,
) -> dict[str, Any]:
    pipeline = ProductionForecastPipeline(store=store)
    result = pipeline.forecast(work_center=work_center, horizon_days=horizon_days)
    mv = MLModelVersion.objects.filter(
        model_name=pipeline.MODEL_NAME, version=result["model_version"]
    ).first()
    ForecastRecord.objects.create(
        forecast_type=ForecastRecord.ForecastType.PRODUCTION_OUTPUT,
        target_key=work_center,
        horizon_days=horizon_days,
        predictions=result["forecasts"],
        model_version=mv,
        requested_by=user if (user and getattr(user, "is_authenticated", False)) else None,
    )
    return result
