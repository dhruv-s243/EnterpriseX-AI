import json
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
import torch
from torch import nn

from .datasets import generate_machine_telemetry_df
from .registry import ModelArtifactStore


class EquipmentFailureRiskNet(nn.Module):
    """Lightweight PyTorch MLP predicting 72-hour equipment failure probability."""

    def __init__(self, input_dim: int):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, 32),
            nn.ReLU(),
            nn.Dropout(0.15),
            nn.Linear(32, 16),
            nn.ReLU(),
            nn.Linear(16, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class PredictiveMaintenancePipeline:
    """PyTorch neural classifier for equipment failure risk and perturbation explainability."""

    MODEL_NAME = "predictive_maintenance_pytorch"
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

    def train(self, df: pd.DataFrame | None = None, epochs: int = 35) -> dict[str, Any]:
        torch.manual_seed(42)
        np.random.seed(42)

        data = (df if df is not None else generate_machine_telemetry_df()).copy()
        X = data[self.FEATURES].to_numpy(dtype=np.float32)
        y = data["failure_within_72h"].to_numpy(dtype=np.float32)

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.25, random_state=42, stratify=y
        )

        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train).astype(np.float32)
        X_test_scaled = scaler.transform(X_test).astype(np.float32)

        model = EquipmentFailureRiskNet(input_dim=len(self.FEATURES))
        pos_weight = torch.tensor(
            [max(1.0, float((y_train == 0).sum()) / max(1.0, float((y_train == 1).sum())))],
            dtype=torch.float32,
        )
        criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
        optimizer = torch.optim.Adam(model.parameters(), lr=0.015)

        X_t = torch.from_numpy(X_train_scaled)
        y_t = torch.from_numpy(y_train).unsqueeze(1)

        model.train()
        for _ in range(epochs):
            optimizer.zero_grad()
            logits = model(X_t)
            loss = criterion(logits, y_t)
            loss.backward()
            optimizer.step()

        model.eval()
        with torch.no_grad():
            test_logits = model(torch.from_numpy(X_test_scaled)).squeeze(1)
            probs = torch.sigmoid(test_logits).numpy()

        y_pred = (probs >= 0.5).astype(int)
        y_true = y_test.astype(int)

        metrics = {
            "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
            "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
            "roc_auc": round(float(roc_auc_score(y_true, probs)), 4),
        }

        # Persist PyTorch state_dict + scaler via ModelArtifactStore
        artifact_bundle = {
            "state_dict": {k: v.cpu() for k, v in model.state_dict().items()},
            "scaler": scaler,
            "input_dim": len(self.FEATURES),
        }
        return self.store.save_joblib_model(
            model_name=self.MODEL_NAME,
            artifact=artifact_bundle,
            algorithm="PyTorchEquipmentFailureNet",
            metrics=metrics,
            feature_names=self.FEATURES,
            train_samples=len(X_train),
            test_samples=len(X_test),
        )

    def predict_failure_risk(self, telemetry: dict[str, float]) -> dict[str, Any]:
        try:
            artifact, metadata = self.store.load_latest_joblib(self.MODEL_NAME)
        except FileNotFoundError:
            self.train()
            artifact, metadata = self.store.load_latest_joblib(self.MODEL_NAME)

        scaler: StandardScaler = artifact["scaler"]
        model = EquipmentFailureRiskNet(input_dim=artifact["input_dim"])
        model.load_state_dict(artifact["state_dict"])
        model.eval()

        raw_vec = np.array([[float(telemetry[f]) for f in self.FEATURES]], dtype=np.float32)
        scaled = scaler.transform(raw_vec).astype(np.float32)
        x_tensor = torch.from_numpy(scaled).requires_grad_(True)

        logit = model(x_tensor).squeeze()
        prob = float(torch.sigmoid(logit).item())

        # Gradient-based local feature attribution for explainability
        logit.backward()
        grads = x_tensor.grad.detach().numpy()[0]
        attributions = [
            {
                "feature": feat,
                "contribution": round(float(grads[idx] * scaled[0, idx]), 4),
            }
            for idx, feat in enumerate(self.FEATURES)
        ]
        attributions.sort(key=lambda x: abs(x["contribution"]), reverse=True)

        if prob >= 0.75:
            risk_level = "CRITICAL"
            rul_hours = 18.0
        elif prob >= 0.45:
            risk_level = "HIGH"
            rul_hours = 48.0
        elif prob >= 0.25:
            risk_level = "MEDIUM"
            rul_hours = 120.0
        else:
            risk_level = "LOW"
            rul_hours = 360.0

        return {
            "failure_probability": round(prob, 4),
            "risk_level": risk_level,
            "estimated_rul_hours": rul_hours,
            "model_version": metadata["version"],
            "algorithm": metadata["algorithm"],
            "evaluation_metrics": metadata["metrics"],
            "top_risk_factors": attributions[:3],
        }
