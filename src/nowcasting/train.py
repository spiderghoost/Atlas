"""
ATLAS Nowcasting Model Trainer
================================
Trains two separate models:
  1. GDP Growth Nowcaster      — predicts next-year GDP growth (%)
  2. Inflation Nowcaster       — predicts next-year CPI inflation (%)

Methodology:
  • Temporal purged train/test split (2000–2019 train, 2020–2024 test)
  • Baseline: Ridge Regression
  • Main model: LightGBM Regressor
  • Uncertainty: Conformal Prediction via MAPIE (90% prediction intervals)
  • Explainability: Exact per-country, per-year LOCAL SHAP attributions for all 214
    countries saved to results/nowcasting/country_local_shap.json
  • Tracking: MLflow
"""

import os
import sys
import json
import warnings
import numpy as np
import pandas as pd
import mlflow
import mlflow.sklearn
import mlflow.lightgbm
import shap
from pathlib import Path

from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.impute import SimpleImputer
from lightgbm import LGBMRegressor
from mapie.regression import CrossConformalRegressor

warnings.filterwarnings("ignore")

# ── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

RESULTS_DIR = BASE_DIR / "results" / "nowcasting"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

TRAIN_END_YEAR = 2019
TEST_START_YEAR = 2020
RANDOM_SEED = 42

FEATURE_LABELS = {
    "gdp_growth": "Current Real GDP Growth (%)",
    "gdp_lag1": "Prior-Year GDP Growth (%)",
    "gdp_lag2": "GDP Growth 2 Years Ago (%)",
    "inflation": "Current CPI Inflation Rate (%)",
    "inflation_lag1": "Prior-Year CPI Inflation (%)",
    "gdp_rolling3": "3-Year Rolling Mean GDP Growth (%)",
    "inflation_rolling3": "3-Year Rolling Mean Inflation (%)",
    "delta_gdp": "Annual GDP Growth Momentum (YoY pp)",
    "ext_debt_pct": "External Debt Stock (% of GNI)",
    "reserves_months": "Import Reserve Coverage (Months)",
    "current_account_pct": "Current Account Balance (% of GDP)",
    "gni_pc_growth": "GNI Per Capita Growth (%)",
}


def temporal_split(X: pd.DataFrame, y: pd.Series) -> tuple:
    """
    Split data by time — never mix future data into training.
    Train: 2000–2019 | Test: 2020–2024
    """
    train_mask = X["year"] <= TRAIN_END_YEAR
    test_mask = X["year"] >= TEST_START_YEAR

    X_train = X[train_mask].drop(columns=["country_id", "year"])
    X_test = X[test_mask].drop(columns=["country_id", "year"])
    y_train = y[train_mask]
    y_test = y[test_mask]

    print(f"  Train: {train_mask.sum()} rows | Test: {test_mask.sum()} rows")
    return X_train, X_test, y_train, y_test


def compute_metrics(y_true, y_pred, label: str) -> dict:
    """Computes MAE, RMSE, and R2 for model evaluation."""
    mae = mean_absolute_error(y_true, y_pred)
    rmse = mean_squared_error(y_true, y_pred) ** 0.5
    r2 = r2_score(y_true, y_pred)
    print(f"  [{label}] MAE={mae:.3f}  RMSE={rmse:.3f}  R2={r2:.3f}")
    return {"mae": round(float(mae), 4), "rmse": round(float(rmse), 4), "r2": round(float(r2), 4)}


def _update_nowcasting_local_shap(
    target: str,
    full_panel: pd.DataFrame,
    feature_names: list[str],
    imputer: SimpleImputer,
    lgbm_model: LGBMRegressor,
) -> int:
    """
    Computes exact per-country, per-year local SHAP attributions across all 214 countries
    in the warehouse panel and updates results/nowcasting/country_local_shap.json.
    """
    local_shap_path = RESULTS_DIR / "country_local_shap.json"
    if local_shap_path.exists():
        try:
            with open(local_shap_path, "r", encoding="utf-8") as fh:
                master_shap = json.load(fh)
        except Exception:
            master_shap = {}
    else:
        master_shap = {}

    panel_sorted = full_panel.sort_values(["country_id", "year"]).reset_index(drop=True)
    panel_imp = imputer.transform(panel_sorted[feature_names])

    explainer = shap.TreeExplainer(lgbm_model)
    shap_matrix = explainer.shap_values(panel_imp)

    expected_val = explainer.expected_value
    if isinstance(expected_val, (list, np.ndarray)):
        base_val = float(expected_val[0])
    else:
        base_val = float(expected_val)

    countries_seen = set()
    for row_idx, row in panel_sorted.iterrows():
        cid = str(row["country_id"]).upper()
        yr = int(row["year"])
        countries_seen.add(cid)
        row_shap = shap_matrix[row_idx]

        drivers = []
        for f_idx, feat in enumerate(feature_names):
            sv = float(row_shap[f_idx])
            raw_v = row.get(feat)
            f_val = None if (raw_v is None or pd.isna(raw_v)) else round(float(raw_v), 3)
            drivers.append({
                "feature": feat,
                "label": FEATURE_LABELS.get(feat, feat),
                "shap_value": round(sv, 4),
                "importance": round(abs(sv), 4),
                "feature_value": f_val,
                "direction": "upward_pressure" if sv >= 0 else "downward_pressure",
            })

        drivers.sort(key=lambda d: d["importance"], reverse=True)

        if cid not in master_shap:
            master_shap[cid] = {"country": cid}
        if target not in master_shap[cid]:
            master_shap[cid][target] = {
                "target": target,
                "base_value": round(base_val, 4),
                "latest_year": yr,
                "latest_top_drivers": drivers[:5],
                "years": {},
            }

        master_shap[cid][target]["years"][str(yr)] = {
            "year": yr,
            "top_drivers": drivers[:5],
            "all_features": {d["feature"]: d["shap_value"] for d in drivers},
        }
        if yr >= master_shap[cid][target]["latest_year"]:
            master_shap[cid][target]["latest_year"] = yr
            master_shap[cid][target]["latest_top_drivers"] = drivers[:5]

    with open(local_shap_path, "w", encoding="utf-8") as fh:
        json.dump(master_shap, fh, indent=2)

    return len(countries_seen)


def train_nowcaster(target: str = "gdp") -> dict:
    """
    Full training pipeline for one nowcasting target ('gdp' or 'cpi'), including
    exact per-country, per-year local SHAP calculation for all 214 countries.
    """
    from src.nowcasting.data_builder import get_training_data, load_panel, engineer_features

    print(f"\n{'='*65}")
    print(f"  ATLAS NOWCASTING MODEL -- Target: {target.upper()}")
    print(f"{'='*65}")

    # ── 1. Load Data ──────────────────────────────────────────────────────────
    X, y, feature_names = get_training_data(target)
    X_train, X_test, y_train, y_test = temporal_split(X, y)

    print(f"\n  Feature count : {len(feature_names)}")
    print(f"  Train samples : {len(X_train)}")
    print(f"  Test  samples : {len(X_test)}")

    # ── 2. Preprocessing: Impute missing values ───────────────────────────────
    imputer = SimpleImputer(strategy="median")
    X_train_imp = imputer.fit_transform(X_train[feature_names])
    X_test_imp = imputer.transform(X_test[feature_names])

    results = {"target": target, "features": feature_names}

    # ── 3. BASELINE: Ridge Regression ─────────────────────────────────────────
    print("\n  [1/3] Baseline -- Ridge Regression")
    with mlflow.start_run(run_name=f"ridge_{target}"):
        mlflow.set_tag("model_type", "baseline_ridge")
        mlflow.set_tag("target", target)
        mlflow.log_param("train_end_year", TRAIN_END_YEAR)

        scaler = StandardScaler()
        X_tr_scaled = scaler.fit_transform(X_train_imp)
        X_te_scaled = scaler.transform(X_test_imp)

        ridge = Ridge(alpha=1.0, random_state=RANDOM_SEED)
        ridge.fit(X_tr_scaled, y_train)
        preds_ridge = ridge.predict(X_te_scaled)

        ridge_metrics = compute_metrics(y_test, preds_ridge, "Ridge")
        mlflow.log_metrics(ridge_metrics)
        results["baseline_ridge"] = ridge_metrics

    # ── 4. MAIN MODEL: LightGBM ───────────────────────────────────────────────
    print("\n  [2/3] Main Model -- LightGBM")
    lgbm_params = {
        "n_estimators": 500,
        "learning_rate": 0.05,
        "num_leaves": 31,
        "min_child_samples": 10,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "random_state": RANDOM_SEED,
        "n_jobs": -1,
        "verbose": -1,
    }

    with mlflow.start_run(run_name=f"lightgbm_{target}"):
        mlflow.set_tag("model_type", "lightgbm")
        mlflow.set_tag("target", target)
        mlflow.log_params(lgbm_params)

        lgbm = LGBMRegressor(**lgbm_params)
        lgbm.fit(
            X_train_imp,
            y_train,
            eval_set=[(X_test_imp, y_test)],
            callbacks=[],
        )
        preds_lgbm = lgbm.predict(X_test_imp)

        lgbm_metrics = compute_metrics(y_test, preds_lgbm, "LightGBM")
        mlflow.log_metrics(lgbm_metrics)
        results["lightgbm"] = lgbm_metrics

    # ── 5. UNCERTAINTY: Conformal Prediction (MAPIE) ─────────────────────────
    print("\n  [3/3] Uncertainty -- Conformal Prediction (MAPIE) at 90% coverage")
    mapie = CrossConformalRegressor(
        estimator=LGBMRegressor(**lgbm_params),
        confidence_level=0.90,
        method="plus",
        cv=5,
        random_state=RANDOM_SEED,
    )
    mapie.fit_conformalize(X_train_imp, y_train)
    preds_mapie, intervals = mapie.predict_interval(X_test_imp)

    coverage = float(
        np.mean((y_test.values >= intervals[:, 0, 0]) & (y_test.values <= intervals[:, 1, 0]))
    )
    avg_width = float(np.mean(intervals[:, 1, 0] - intervals[:, 0, 0]))
    print(f"  [MAPIE] Coverage: {coverage:.1%} | Avg interval width: {avg_width:.2f}pp")
    results["conformal"] = {
        "coverage_90pct": round(coverage, 4),
        "avg_interval_width_pp": round(avg_width, 4),
    }

    # ── 6. GLOBAL SHAP & PER-COUNTRY, PER-YEAR LOCAL SHAP (214 COUNTRIES) ─────
    print("\n  Computing Global + Exact Per-Country, Per-Year Local SHAP...")
    explainer = shap.TreeExplainer(lgbm)
    shap_values = explainer.shap_values(X_test_imp)
    mean_abs_shap = np.abs(shap_values).mean(axis=0)

    shap_importance = dict(zip(feature_names, [round(float(x), 4) for x in mean_abs_shap.tolist()]))
    shap_importance_sorted = dict(
        sorted(shap_importance.items(), key=lambda x: x[1], reverse=True)
    )
    results["shap_importance"] = shap_importance_sorted

    print("  Top 5 predictors by SHAP:")
    for feat, val in list(shap_importance_sorted.items())[:5]:
        bar = "#" * int(val * 3)
        print(f"    {feat:30s}  {val:.4f}  {bar}")

    full_panel = load_panel()
    full_panel = engineer_features(full_panel)
    num_countries_shap = _update_nowcasting_local_shap(
        target=target,
        full_panel=full_panel,
        feature_names=feature_names,
        imputer=imputer,
        lgbm_model=lgbm,
    )
    print(f"  Saved exact per-country, per-year local SHAP for {num_countries_shap} countries -> {RESULTS_DIR / 'country_local_shap.json'}")

    # ── 7. GENERATE FORECASTS ACROSS ALL 214 COUNTRIES (2020–2024) ────────────
    recent_df = full_panel[full_panel["year"] >= TEST_START_YEAR].copy().reset_index(drop=True)
    recent_df_imp = imputer.transform(recent_df[feature_names])
    recent_preds, recent_intervals = mapie.predict_interval(recent_df_imp)

    sample_forecasts = []
    for i, (_, row) in enumerate(recent_df.iterrows()):
        lo = round(float(recent_intervals[i, 0, 0]), 2)
        hi = round(float(recent_intervals[i, 1, 0]), 2)
        sample_forecasts.append({
            "country": str(row["country_id"]).upper(),
            "year": int(row["year"]),
            "forecast": round(float(recent_preds[i]), 2),
            "lower_90": lo,
            "upper_90": hi,
        })
    results["sample_forecasts_count"] = len(sample_forecasts)

    preview = [f for f in sample_forecasts if f["year"] == 2024][:10]
    results["forecast_preview_2024"] = preview
    print(f"  Saved {len(sample_forecasts)} forecasts across {recent_df['country_id'].nunique()} countries")
    for p in preview[:5]:
        print(f"    {p['country']}: {p['forecast']:+.2f}% [{p['lower_90']:+.2f}%, {p['upper_90']:+.2f}%]")

    # ── 8. Save All Results to JSON ───────────────────────────────────────────
    out_path = RESULTS_DIR / f"{target}_nowcasting_results.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\n  Results saved -> {out_path}")

    forecasts_path = RESULTS_DIR / f"{target}_forecasts.json"
    with open(forecasts_path, "w", encoding="utf-8") as f:
        json.dump(sample_forecasts, f, indent=2)

    return results


if __name__ == "__main__":
    mlflow.set_experiment("ATLAS-Nowcasting")

    print("\n[ATLAS] -- GDP & Inflation Nowcasting Model")
    print("=" * 65)

    gdp_results = train_nowcaster("gdp")
    cpi_results = train_nowcaster("cpi")

    print("\n\n" + "=" * 65)
    print("  FINAL SUMMARY")
    print("=" * 65)
    print(f"  GDP Nowcaster  -- LightGBM: MAE={gdp_results['lightgbm']['mae']:.2f}pp  R2={gdp_results['lightgbm']['r2']:.3f}")
    print(f"  CPI Nowcaster  -- LightGBM: MAE={cpi_results['lightgbm']['mae']:.2f}pp  R2={cpi_results['lightgbm']['r2']:.3f}")
    print(f"\n  All results saved to: results/nowcasting/")
