from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from xgboost import XGBRegressor

from .datasets import generate_inventory_demand_df
from .registry import ModelArtifactStore


class InventoryForecastPipeline:
    """XGBoost inventory demand forecasting with temporal train/test split and explainability."""

    MODEL_NAME = "inventory_demand_xgboost"
    FEATURES = [
        "material_idx",
        "day_of_week",
        "month",
        "unit_price",
        "lead_time_days",
        "lag_1_demand",
        "lag_7_demand",
        "rolling_7_mean",
    ]

    def __init__(self, store: ModelArtifactStore | None = None):
        self.store = store or ModelArtifactStore()

    def train(self, df: pd.DataFrame | None = None) -> dict[str, Any]:
        data = (df if df is not None else generate_inventory_demand_df()).copy()
        data = data.sort_values(["date", "material_idx"]).reset_index(drop=True)

        # Temporal 80/20 split by date (no future leakage)
        unique_dates = sorted(data["date"].unique())
        split_idx = max(1, int(len(unique_dates) * 0.8))
        cutoff_date = unique_dates[split_idx]

        train_df = data[data["date"] < cutoff_date]
        test_df = data[data["date"] >= cutoff_date]

        X_train, y_train = train_df[self.FEATURES], train_df["demand_qty"]
        X_test, y_test = test_df[self.FEATURES], test_df["demand_qty"]

        model = XGBRegressor(
            n_estimators=120,
            max_depth=4,
            learning_rate=0.08,
            subsample=0.9,
            colsample_bytree=0.9,
            random_state=42,
            n_jobs=2,
        )
        model.fit(X_train, y_train)

        preds = model.predict(X_test)
        mae = float(mean_absolute_error(y_test, preds))
        rmse = float(np.sqrt(mean_squared_error(y_test, preds)))
        r2 = float(r2_score(y_test, preds))
        non_zero = y_test.to_numpy() > 0
        mape = (
            float(np.mean(np.abs((y_test.to_numpy()[non_zero] - preds[non_zero]) / y_test.to_numpy()[non_zero])) * 100.0)
            if np.any(non_zero)
            else 0.0
        )

        importances = {
            feat: round(float(imp), 4)
            for feat, imp in zip(self.FEATURES, model.feature_importances_)
        }
        metrics = {
            "mae": round(mae, 4),
            "rmse": round(rmse, 4),
            "r2": round(r2, 4),
            "mape_pct": round(mape, 2),
        }

        material_map = {
            row["material_number"]: {
                "material_idx": int(row["material_idx"]),
                "unit_price": float(row["unit_price"]),
                "lead_time_days": int(row["lead_time_days"]),
                "recent_demand": float(row["demand_qty"]),
                "rolling_7_mean": float(row["rolling_7_mean"]),
            }
            for _, row in data.groupby("material_number", as_index=False).last().iterrows()
        }

        return self.store.save_joblib_model(
            model_name=self.MODEL_NAME,
            artifact={"model": model, "material_map": material_map},
            algorithm="XGBoostRegressor",
            metrics=metrics,
            feature_names=self.FEATURES,
            feature_importances=importances,
            train_samples=len(train_df),
            test_samples=len(test_df),
        )

    def forecast(self, material_number: str, horizon_days: int = 7) -> dict[str, Any]:
        try:
            artifact, metadata = self.store.load_latest_joblib(self.MODEL_NAME)
        except FileNotFoundError:
            metadata = self.train()
            artifact, metadata = self.store.load_latest_joblib(self.MODEL_NAME)

        model: XGBRegressor = artifact["model"]
        material_map = artifact["material_map"]
        mat_info = material_map.get(material_number) or next(iter(material_map.values()))

        history = [mat_info["rolling_7_mean"]] * 7
        history[-1] = mat_info["recent_demand"]

        forecasts = []
        today = date.today()
        for step in range(1, horizon_days + 1):
            target_date = today + timedelta(days=step)
            row = pd.DataFrame(
                [
                    {
                        "material_idx": mat_info["material_idx"],
                        "day_of_week": target_date.weekday(),
                        "month": target_date.month,
                        "unit_price": mat_info["unit_price"],
                        "lead_time_days": mat_info["lead_time_days"],
                        "lag_1_demand": history[-1],
                        "lag_7_demand": history[-7],
                        "rolling_7_mean": float(np.mean(history[-7:])),
                    }
                ]
            )
            pred = max(0.0, round(float(model.predict(row)[0]), 2))
            history.append(pred)
            forecasts.append(
                {
                    "date": target_date.isoformat(),
                    "predicted_demand": pred,
                }
            )

        return {
            "material_number": material_number,
            "horizon_days": horizon_days,
            "total_predicted_demand": round(sum(f["predicted_demand"] for f in forecasts), 2),
            "model_version": metadata["version"],
            "algorithm": metadata["algorithm"],
            "evaluation_metrics": metadata["metrics"],
            "feature_importances": metadata["feature_importances"],
            "forecasts": forecasts,
        }
