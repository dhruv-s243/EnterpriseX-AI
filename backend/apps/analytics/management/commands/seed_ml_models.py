from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from ai_engine.ml_models.datasets import export_ml_datasets_to_csv
from apps.analytics.services import train_analytics_models
from apps.predictive_maintenance.services import seed_equipment_telemetry, train_maintenance_models


class Command(BaseCommand):
    help = "Export synthetic ML datasets, train all 4 ML models, and seed equipment telemetry."

    def handle(self, *args, **options):
        datasets = export_ml_datasets_to_csv(Path(settings.PROJECT_ROOT) / "datasets")
        a_res = train_analytics_models()
        pm_res = train_maintenance_models()
        tel_count = seed_equipment_telemetry()

        self.stdout.write(
            self.style.SUCCESS(
                f"ML training complete. Datasets={list(datasets.keys())}, "
                f"XGBoost R2={a_res['inventory_forecaster']['metrics']['r2']}, "
                f"ProdForecast R2={a_res['production_forecaster']['metrics']['r2']}, "
                f"IsoForest F1={pm_res['anomaly_detector']['metrics']['f1']}, "
                f"PyTorch AUC={pm_res['failure_risk_predictor']['metrics']['roc_auc']}, "
                f"TelemetrySeeded={tel_count}"
            )
        )
