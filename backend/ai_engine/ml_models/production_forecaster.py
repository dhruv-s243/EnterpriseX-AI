from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from .datasets import generate_production_history_df
from .registry import ModelArtifactStore


class ProductionForecastPipeline:
    """Time-series production output forecasting with confidence intervals and real test metrics."""

    MODEL_NAME = "production_output_forecaster"
    FEATURES = [
        "work_center_idx",
        "day_of_week",
        "month",
        "planned_qty",
        "shift_hours",
        "maintenance_due_flag",
        "lag_1_actual",
        "rolling_7_actual",
    ]

    def __init__(self, store: ModelArtifactStore | None = None):
        self.store = store or ModelArtifactStore()

    def train(self, df: pd.DataFrame | None = None) -> dict[str, Any]:
        data = (df if df is not None else generate_production_history_df()).copy()
        data = data.sort_values(["date", "work_center_idx"]).reset_index(drop=True)

        unique_dates = sorted(data["date"].unique())
        split_idx = max(1, int(len(unique_dates) * 0.8))
        cutoff_date = unique_dates[split_idx]

        train_df = data[data["date"] < cutoff_date]
        test_df = data[data["date"] >= cutoff_date]

        X_train, y_train = train_df[self.FEATURES], train_df["actual_qty"]
        X_test, y_test = test_df[self.FEATURES], test_df["actual_qty"]

        model = GradientBoostingRegressor(
            n_estimators=120, max_depth=3, learning_rate=0.07, random_state=42
        )
        model.fit(X_train, y_train)

        preds = model.predict(X_test)
        residuals = y_test.to_numpy() - preds
        residual_std = float(np.std(residuals))

        metrics = {
            "mae": round(float(mean_absolute_error(y_test, preds)), 4),
            "rmse": round(float(np.sqrt(mean_squared_error(y_test, preds))), 4),
            "r2": round(float(r2_score(y_test, preds)), 4),
            "residual_std": round(residual_std, 4),
        }
        importances = {
            feat: round(float(imp), 4)
            for feat, imp in zip(self.FEATURES, model.feature_importances_)
        }

        wc_map = {
            row["work_center"]: {
                "work_center_idx": int(row["work_center_idx"]),
                "planned_qty": float(row["planned_qty"]),
                "recent_actual": float(row["actual_qty"]),
                "rolling_7_actual": float(row["rolling_7_actual"]),
            }
            for _, row in data.groupby("work_center", as_index=False).last().iterrows()
        }

        return self.store.save_joblib_model(
            model_name=self.MODEL_NAME,
            artifact={"model": model, "wc_map": wc_map, "residual_std": residual_std},
            algorithm="GradientBoostingTimeSeriesRegressor",
            metrics=metrics,
            feature_names=self.FEATURES,
            feature_importances=importances,
            train_samples=len(train_df),
            test_samples=len(test_df),
        )

    def forecast(self, work_center: str = "WC-MACH-01", horizon_days: int = 7) -> dict[str, Any]:
        try:
            artifact, metadata = self.store.load_latest_joblib(self.MODEL_NAME)
        except FileNotFoundError:
            self.train()
            artifact, metadata = self.store.load_latest_joblib(self.MODEL_NAME)

        model: GradientBoostingRegressor = artifact["model"]
        wc_map = artifact["wc_map"]
        residual_std = float(artifact.get("residual_std", 10.0))
        wc_info = wc_map.get(work_center) or next(iter(wc_map.values()))

        history = [wc_info["rolling_7_actual"]] * 7
        history[-1] = wc_info["recent_actual"]

        forecasts = []
        today = date.today()
        for step in range(1, horizon_days + 1):
            target_date = today + timedelta(days=step)
            dow = target_date.weekday()
            planned = wc_info["planned_qty"] * (0.85 if dow >= 5 else 1.0)
            row = pd.DataFrame(
                [
                    {
                        "work_center_idx": wc_info["work_center_idx"],
                        "day_of_week": dow,
                        "month": target_date.month,
                        "planned_qty": planned,
                        "shift_hours": 16.0 if dow < 5 else 12.0,
                        "maintenance_due_flag": 0,
                        "lag_1_actual": history[-1],
                        "rolling_7_actual": float(np.mean(history[-7:])),
                    }
                ]
            )
            pred = max(0.0, round(float(model.predict(row)[0]), 2))
            history.append(pred)
            margin = 1.96 * residual_std
            forecasts.append(
                {
                    "date": target_date.isoformat(),
                    "planned_qty": round(planned, 2),
                    "predicted_actual_qty": pred,
                    "lower_95": max(0.0, round(pred - margin, 2)),
                    "upper_95": round(pred + margin, 2),
                }
            )

        return {
            "work_center": work_center,
            "horizon_days": horizon_days,
            "model_version": metadata["version"],
            "algorithm": metadata["algorithm"],
            "evaluation_metrics": metadata["metrics"],
            "feature_importances": metadata["feature_importances"],
            "forecasts": forecasts,
        }
