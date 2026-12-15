from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd


def generate_inventory_demand_df(n_days: int = 240, seed: int = 42) -> pd.DataFrame:
    """Generate realistic daily material demand dataset across enterprise materials."""
    rng = np.random.default_rng(seed)
    materials = [
        ("MAT-FG-101", 18.0, 420.0, 5),
        ("MAT-FG-102", 26.0, 310.0, 5),
        ("MAT-RAW-201", 95.0, 14.5, 7),
        ("MAT-RAW-202", 140.0, 6.8, 10),
        ("MAT-SP-901", 2.2, 1250.0, 5),
        ("MAT-SP-902", 3.0, 480.0, 14),
    ]
    start_day = date.today() - timedelta(days=n_days)
    rows = []
    for mat_idx, (mat_code, base_demand, unit_price, lead_time) in enumerate(materials):
        prev_vals: list[float] = []
        for d_idx in range(n_days):
            cur_date = start_day + timedelta(days=d_idx)
            dow = cur_date.weekday()
            weekend_factor = 0.55 if dow >= 5 else 1.08
            seasonal = 1.0 + 0.15 * np.sin(2.0 * np.pi * d_idx / 30.0)
            noise = rng.normal(0.0, base_demand * 0.10)
            demand = max(1.0, round(base_demand * weekend_factor * seasonal + noise, 2))
            prev_vals.append(demand)
            lag_1 = prev_vals[-2] if len(prev_vals) >= 2 else base_demand
            lag_7 = prev_vals[-8] if len(prev_vals) >= 8 else base_demand
            rolling_7 = float(np.mean(prev_vals[-7:]))
            rows.append(
                {
                    "date": cur_date.isoformat(),
                    "material_idx": mat_idx,
                    "material_number": mat_code,
                    "day_of_week": dow,
                    "month": cur_date.month,
                    "unit_price": unit_price,
                    "lead_time_days": lead_time,
                    "lag_1_demand": round(lag_1, 2),
                    "lag_7_demand": round(lag_7, 2),
                    "rolling_7_mean": round(rolling_7, 2),
                    "demand_qty": demand,
                }
            )
    return pd.DataFrame(rows)


def generate_production_history_df(n_days: int = 180, seed: int = 42) -> pd.DataFrame:
    """Generate realistic daily work-center production output dataset."""
    rng = np.random.default_rng(seed)
    work_centers = [
        ("WC-MACH-01", 250.0, 0),
        ("WC-PRESS-01", 400.0, 1),
        ("WC-ASSY-01", 350.0, 2),
        ("WC-WELD-01", 280.0, 3),
    ]
    start_day = date.today() - timedelta(days=n_days)
    rows = []
    for wc_name, planned_base, wc_idx in work_centers:
        actuals: list[float] = []
        for d_idx in range(n_days):
            cur_date = start_day + timedelta(days=d_idx)
            dow = cur_date.weekday()
            planned = planned_base * (0.85 if dow >= 5 else 1.0)
            maint_due = 1 if (d_idx % 30 >= 27) else 0
            shift_hours = 16.0 if dow < 5 else 12.0
            eff = 0.96 - 0.09 * maint_due + rng.normal(0.0, 0.025)
            eff = float(np.clip(eff, 0.50, 1.02))
            actual = round(planned * eff, 2)
            actuals.append(actual)
            lag_1 = actuals[-2] if len(actuals) >= 2 else actual
            rolling_7 = float(np.mean(actuals[-7:]))
            rows.append(
                {
                    "date": cur_date.isoformat(),
                    "work_center_idx": wc_idx,
                    "work_center": wc_name,
                    "day_of_week": dow,
                    "month": cur_date.month,
                    "planned_qty": round(planned, 2),
                    "shift_hours": shift_hours,
                    "maintenance_due_flag": maint_due,
                    "lag_1_actual": round(lag_1, 2),
                    "rolling_7_actual": round(rolling_7, 2),
                    "actual_qty": actual,
                }
            )
    return pd.DataFrame(rows)


def generate_machine_telemetry_df(n_samples: int = 1200, seed: int = 42) -> pd.DataFrame:
    """
    Generate realistic industrial sensor telemetry for Isolation Forest & PyTorch failure models.
    Normal operating regime vs. thermal/vibration/hydraulic degradation anomalies.
    """
    rng = np.random.default_rng(seed)
    n_normal = int(n_samples * 0.85)
    n_anom = n_samples - n_normal

    normal = pd.DataFrame(
        {
            "spindle_temp_c": rng.normal(62.0, 4.5, n_normal),
            "vibration_rms": rng.normal(2.4, 0.45, n_normal),
            "hydraulic_pressure_bar": rng.normal(210.0, 6.0, n_normal),
            "motor_current_a": rng.normal(38.0, 2.8, n_normal),
            "operating_hours": rng.uniform(1000.0, 15000.0, n_normal),
            "hours_since_maintenance": rng.uniform(10.0, 650.0, n_normal),
            "is_anomaly": np.zeros(n_normal, dtype=int),
            "failure_within_72h": (rng.random(n_normal) < 0.03).astype(int),
        }
    )

    anom = pd.DataFrame(
        {
            "spindle_temp_c": rng.normal(84.5, 4.0, n_anom),
            "vibration_rms": rng.normal(6.6, 0.85, n_anom),
            "hydraulic_pressure_bar": rng.normal(142.0, 14.0, n_anom),
            "motor_current_a": rng.normal(52.0, 4.5, n_anom),
            "operating_hours": rng.uniform(9000.0, 18000.0, n_anom),
            "hours_since_maintenance": rng.uniform(680.0, 1400.0, n_anom),
            "is_anomaly": np.ones(n_anom, dtype=int),
            "failure_within_72h": (rng.random(n_anom) < 0.92).astype(int),
        }
    )

    df = pd.concat([normal, anom], ignore_index=True).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    for col in ("spindle_temp_c", "vibration_rms", "hydraulic_pressure_bar", "motor_current_a"):
        df[col] = df[col].clip(lower=0.1).round(3)
    df["operating_hours"] = df["operating_hours"].round(1)
    df["hours_since_maintenance"] = df["hours_since_maintenance"].round(1)
    return df


def export_ml_datasets_to_csv(datasets_dir: Path) -> dict[str, str]:
    datasets_dir.mkdir(parents=True, exist_ok=True)
    inv_path = datasets_dir / "ml_inventory_demand.csv"
    prod_path = datasets_dir / "ml_production_history.csv"
    tel_path = datasets_dir / "ml_machine_telemetry.csv"

    generate_inventory_demand_df().to_csv(inv_path, index=False)
    generate_production_history_df().to_csv(prod_path, index=False)
    generate_machine_telemetry_df().to_csv(tel_path, index=False)
    return {
        "inventory_demand": str(inv_path),
        "production_history": str(prod_path),
        "machine_telemetry": str(tel_path),
    }
