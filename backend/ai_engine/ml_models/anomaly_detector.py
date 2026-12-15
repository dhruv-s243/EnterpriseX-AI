from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .datasets import generate_machine_telemetry_df
from .registry import ModelArtifactStore


class AnomalyDetectionPipeline:
    """Isolation Forest machine anomaly detection with scaler preprocessing and feature z-score explanations."""

    MODEL_NAME = "machine_anomaly_isolation_forest"
    FEATURES = [
        "spindle_temp_c",
        "vibration_rms",
        "hydraulic_pressure_bar",
        "motor_current_a",
        "operating_hours",
        "hours_since_maintenance",
    ]

    def __init__(self, store: ModelArtifactStore | None = None):
        self.store = store or ModelArtifactStore()

    def train(self, df: pd.DataFrame | None = None) -> dict[str, Any]:
        data = (df if df is not None else generate_machine_telemetry_df()).copy()
        X = data[self.FEATURES]
        y = data["is_anomaly"]

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.25, random_state=42, stratify=y
        )

        # Fit IsolationForest primarily on normal samples in training split
        X_train_normal = X_train[y_train == 0]
        pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "iso_forest",
                    IsolationForest(
                        n_estimators=150,
                        contamination=0.12,
                        random_state=42,
                        n_jobs=2,
                    ),
                ),
            ]
        )
        pipeline.fit(X_train_normal)

        raw_preds = pipeline.predict(X_test)  # -1 = anomaly, 1 = normal
        y_pred = (raw_preds == -1).astype(int)
        # Negate decision_function so higher score = higher anomaly severity
        anomaly_scores = -pipeline.decision_function(X_test)

        metrics = {
            "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
            "roc_auc": round(float(roc_auc_score(y_test, anomaly_scores)), 4),
        }

        normal_means = {f: float(X_train_normal[f].mean()) for f in self.FEATURES}
        normal_stds = {f: max(1e-6, float(X_train_normal[f].std())) for f in self.FEATURES}

        return self.store.save_joblib_model(
            model_name=self.MODEL_NAME,
            artifact={
                "pipeline": pipeline,
                "normal_means": normal_means,
                "normal_stds": normal_stds,
            },
            algorithm="IsolationForest",
            metrics=metrics,
            feature_names=self.FEATURES,
            train_samples=len(X_train_normal),
            test_samples=len(X_test),
        )

    def score_reading(self, telemetry: dict[str, float]) -> dict[str, Any]:
        try:
            artifact, metadata = self.store.load_latest_joblib(self.MODEL_NAME)
        except FileNotFoundError:
            self.train()
            artifact, metadata = self.store.load_latest_joblib(self.MODEL_NAME)

        pipeline: Pipeline = artifact["pipeline"]
        means: dict[str, float] = artifact["normal_means"]
        stds: dict[str, float] = artifact["normal_stds"]

        row = pd.DataFrame([{f: float(telemetry[f]) for f in self.FEATURES}])
        pred = int(pipeline.predict(row)[0])
        raw_score = float(-pipeline.decision_function(row)[0])
        is_anomaly = pred == -1

        z_deviations = []
        for f in self.FEATURES:
            val = float(telemetry[f])
            z = (val - means[f]) / stds[f]
            z_deviations.append(
                {
                    "feature": f,
                    "value": round(val, 3),
                    "baseline_mean": round(means[f], 3),
                    "z_score": round(z, 2),
                }
            )
        z_deviations.sort(key=lambda x: abs(x["z_score"]), reverse=True)

        severity = "LOW"
        if is_anomaly and raw_score > 0.12:
            severity = "CRITICAL"
        elif is_anomaly:
            severity = "HIGH"

        return {
            "is_anomaly": is_anomaly,
            "anomaly_score": round(raw_score, 4),
            "severity": severity,
            "model_version": metadata["version"],
            "algorithm": metadata["algorithm"],
            "evaluation_metrics": metadata["metrics"],
            "top_feature_deviations": z_deviations[:3],
        }
