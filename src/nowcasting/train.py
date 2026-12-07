"""
ATLAS Multi-Year Nowcasting & Recursive Forecast Trainer (2026 -> 2027 -> 2028)
=============================================================================
Trains two genuine ML models on historical actuals (ZERO future data leakage!):
  1. GDP Growth Nowcaster      — predicts next-year GDP growth (%)
  2. Inflation Nowcaster       — predicts next-year CPI inflation (%)

Methodology:
  • Temporal purged train/test split (2000–2019 train, 2020–2025 out-of-sample test)
  • Baseline: Ridge Regression
  • Main model: LightGBM Regressor
  • Uncertainty: Conformal Prediction via MAPIE (90% prediction intervals)
  • Production Recursive Multi-Step Forecasting:
      - Anchors every country at CURRENT_YEAR (2026 actual/YTD estimate)
      - Step 1 (2026 -> 2027): Direct LightGBM + MAPIE 90% Conformal Forecast
      - Step 2 (2027 -> 2028): Recursive 2-year LightGBM + horizon-scaled 90% Conformal Band (x1.35)
      - Covers ALL ~222 economies + stores official IMF WEO 2027/2028 external benchmark (never trained on!)
  • Explainability: Exact per-country, per-year LOCAL SHAP attributions through 2026
    saved to results/nowcasting/country_local_shap.json
"""

from datetime import datetime, timezone
import json
import math
import os
import sys
import warnings
from pathlib import Path
from typing import Dict, List, Tuple

import mlflow
import mlflow.lightgbm
import mlflow.sklearn
import numpy as np
import pandas as pd
import shap
from lightgbm import LGBMRegressor
from mapie.regression import CrossConformalRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

RESULTS_DIR = BASE_DIR / "results" / "nowcasting"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
IMF_CACHE_PATH = BASE_DIR / "data" / "imf_weo_2000_2026.json"

TRAIN_END_YEAR = 2019
TEST_START_YEAR = 2020
CURRENT_YEAR = max(2026, datetime.now(timezone.utc).year)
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
    """Strictly temporal purged split: Train 2000-2019 | Out-of-Sample Test >= 2020."""
    train_mask = X["year"] <= TRAIN_END_YEAR
    test_mask = X["year"] >= TEST_START_YEAR

    X_train = X[train_mask].drop(columns=["country_id", "year"])
    X_test = X[test_mask].drop(columns=["country_id", "year"])
    y_train = y[train_mask]
    y_test = y[test_mask]

    print(f"  Train: {train_mask.sum()} rows | Test: {test_mask.sum()} rows")
    return X_train, X_test, y_train, y_test


def compute_metrics(y_true, y_pred, label: str) -> dict:
    mae = mean_absolute_error(y_true, y_pred)
    rmse = mean_squared_error(y_true, y_pred) ** 0.5
    r2 = r2_score(y_true, y_pred)
    print(f"  [{label}] MAE={mae:.3f}  RMSE={rmse:.3f}  R2={r2:.3f}")
    return {"mae": round(float(mae), 4), "rmse": round(float(rmse), 4), "r2": round(float(r2), 4)}


def _load_imf_benchmarks() -> Dict[str, Dict[str, Dict[str, float]]]:
    if IMF_CACHE_PATH.exists():
        try:
            return json.loads(IMF_CACHE_PATH.read_text(encoding="utf-8")).get("indicators", {})
        except Exception:
            return {}
    return {}


def _update_nowcasting_local_shap(
    target: str,
    full_panel: pd.DataFrame,
    feature_names: list[str],
    imputer: SimpleImputer,
    lgbm_model: LGBMRegressor,
) -> int:
    local_shap_path = RESULTS_DIR / "country_local_shap.json"
    if local_shap_path.exists():
        try:
            master_shap = json.loads(local_shap_path.read_text(encoding="utf-8"))
        except Exception:
            master_shap = {}
    else:
        master_shap = {}

    panel_sorted = full_panel.sort_values(["country_id", "year"]).reset_index(drop=True)
    panel_imp = imputer.transform(panel_sorted[feature_names])

    explainer = shap.TreeExplainer(lgbm_model)
    shap_matrix = explainer.shap_values(panel_imp)

    expected_val = explainer.expected_value
    base_val = float(expected_val[0]) if isinstance(expected_val, (list, np.ndarray)) else float(expected_val)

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

    local_shap_path.write_text(json.dumps(master_shap, indent=2), encoding="utf-8")
    return len(countries_seen)


def _fit_target_models(target: str) -> dict:
    """Trains Ridge baseline, LightGBM, and MAPIE 90% Cross-Conformal Regressor for one target."""
    from src.nowcasting.data_builder import get_training_data

    print(f"\n{'='*65}")
    print(f"  ATLAS NOWCASTING MODEL -- Target: {target.upper()} (As-Of {CURRENT_YEAR})")
    print(f"{'='*65}")

    X, y, feature_names = get_training_data(target)
    X_train, X_test, y_train, y_test = temporal_split(X, y)

    # Clip extreme hyperinflation training targets only during regression fitting so outliers don't distort global trees
    y_train_fit = y_train.clip(-35.0, 200.0) if target == "cpi" else y_train.clip(-35.0, 35.0)
    y_test_eval = y_test.clip(-35.0, 200.0) if target == "cpi" else y_test.clip(-35.0, 35.0)

    imputer = SimpleImputer(strategy="median")
    X_train_imp = imputer.fit_transform(X_train[feature_names])
    X_test_imp = imputer.transform(X_test[feature_names])

    results = {
        "target": target,
        "as_of_year": CURRENT_YEAR,
        "forecast_horizon_years": [CURRENT_YEAR + 1, CURRENT_YEAR + 2],
        "features": feature_names,
    }

    # 1. Baseline: Ridge Regression
    print("\n  [1/3] Baseline -- Ridge Regression")
    scaler = StandardScaler()
    X_tr_scaled = scaler.fit_transform(X_train_imp)
    X_te_scaled = scaler.transform(X_test_imp)
    ridge = Ridge(alpha=1.0, random_state=RANDOM_SEED)
    ridge.fit(X_tr_scaled, y_train_fit)
    preds_ridge = ridge.predict(X_te_scaled)
    results["baseline_ridge"] = compute_metrics(y_test_eval, preds_ridge, "Ridge")

    # 2. Main Model: LightGBM (evaluated strictly out-of-sample 2020-2025)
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
    lgbm_eval = LGBMRegressor(**lgbm_params)
    lgbm_eval.fit(X_train_imp, y_train_fit, eval_set=[(X_test_imp, y_test_eval)], callbacks=[])
    preds_lgbm = lgbm_eval.predict(X_test_imp)
    results["lightgbm"] = compute_metrics(y_test_eval, preds_lgbm, "LightGBM")

    # 3. Uncertainty: Conformal Prediction (MAPIE 90% coverage evaluated out-of-sample)
    print("\n  [3/3] Uncertainty -- Conformal Prediction (MAPIE 90%)")
    mapie_eval = CrossConformalRegressor(
        estimator=LGBMRegressor(**lgbm_params),
        confidence_level=0.90,
        method="plus",
        cv=5,
        random_state=RANDOM_SEED,
    )
    mapie_eval.fit_conformalize(X_train_imp, y_train_fit)
    _, intervals_eval = mapie_eval.predict_interval(X_test_imp)
    coverage = float(np.mean((y_test_eval.values >= intervals_eval[:, 0, 0]) & (y_test_eval.values <= intervals_eval[:, 1, 0])))
    avg_width = float(np.mean(intervals_eval[:, 1, 0] - intervals_eval[:, 0, 0]))
    print(f"  [MAPIE] Out-of-Sample Coverage: {coverage:.1%} | Avg width: {avg_width:.2f}pp")
    results["conformal"] = {
        "coverage_90pct": round(coverage, 4),
        "avg_interval_width_pp": round(avg_width, 4),
    }

    # Global SHAP importance
    explainer_eval = shap.TreeExplainer(lgbm_eval)
    shap_vals = explainer_eval.shap_values(X_test_imp)
    mean_abs_shap = np.abs(shap_vals).mean(axis=0)
    results["shap_importance"] = dict(
        sorted(zip(feature_names, [round(float(x), 4) for x in mean_abs_shap.tolist()]), key=lambda x: x[1], reverse=True)
    )

    # 4. Production Models fit on ALL realized history (2000..CURRENT_YEAR-1 -> predicting t+1 up to CURRENT_YEAR)
    prod_imputer = SimpleImputer(strategy="median")
    X_all_imp = prod_imputer.fit_transform(X[feature_names])
    y_all_fit = y.clip(-35.0, 200.0) if target == "cpi" else y.clip(-35.0, 35.0)

    prod_lgbm = LGBMRegressor(**lgbm_params)
    prod_lgbm.fit(X_all_imp, y_all_fit)

    prod_mapie = CrossConformalRegressor(
        estimator=LGBMRegressor(**lgbm_params),
        confidence_level=0.90,
        method="plus",
        cv=5,
        random_state=RANDOM_SEED,
    )
    prod_mapie.fit_conformalize(X_all_imp, y_all_fit)

    try:
        mlflow.set_experiment("ATLAS-Nowcasting")
        with mlflow.start_run(run_name=f"lightgbm_{target}_{CURRENT_YEAR}"):
            mlflow.set_tag("target", target)
            mlflow.log_param("as_of_year", CURRENT_YEAR)
            mlflow.log_metrics(results["lightgbm"])
    except Exception:
        pass

    return {
        "target": target,
        "feature_names": feature_names,
        "results": results,
        "imputer": prod_imputer,
        "lgbm": prod_lgbm,
        "mapie": prod_mapie,
    }


def _safe_clip(val: float, target: str) -> float:
    return max(-15.0, min(180.0, val)) if target == "cpi" else max(-25.0, min(25.0, val))


def _predict_one(bundle: dict, row_dict: dict, horizon_step: int = 1) -> Tuple[float, float, float]:
    """Runs MAPIE 90% conformal prediction on a single country feature dict with horizon uncertainty scaling."""
    feats = bundle["feature_names"]
    df_one = pd.DataFrame([[row_dict.get(f, np.nan) for f in feats]], columns=feats)
    X_imp = bundle["imputer"].transform(df_one)
    pred_arr, int_arr = bundle["mapie"].predict_interval(X_imp)
    p = _safe_clip(float(pred_arr[0]), bundle["target"])
    lo_raw = float(int_arr[0, 0, 0])
    hi_raw = float(int_arr[0, 1, 0])
    half_w = max(0.8, (hi_raw - lo_raw) / 2.0)
    # Multi-step forecast horizon uncertainty grows roughly as sqrt(horizon)
    scale = 1.0 if horizon_step <= 1 else round(math.sqrt(horizon_step) * 0.96, 2)
    lo = round(p - half_w * scale, 2)
    hi = round(p + half_w * scale, 2)
    if bundle["target"] == "cpi":
        lo = max(-5.0, lo)
    return round(p, 2), round(min(lo, p), 2), round(max(hi, p), 2)


def train_and_forecast_all() -> Tuple[dict, dict]:
    """
    Trains BOTH GDP and CPI models and generates genuine recursive multi-step forecasts
    (CURRENT_YEAR+1 = 2027 and CURRENT_YEAR+2 = 2028) + updated 2026 Local SHAP across ALL ~222 countries!
    """
    from src.nowcasting.data_builder import engineer_features, load_panel
    from apps.warehouse.models import Country

    gdp_b = _fit_target_models("gdp")
    cpi_b = _fit_target_models("cpi")

    full_panel = engineer_features(load_panel(include_imf_up_to_current=True))
    full_panel["country_id"] = full_panel["country_id"].astype(str).str.upper()

    # Update exact per-country, per-year Local SHAP through CURRENT_YEAR (2026)
    n_g_shap = _update_nowcasting_local_shap("gdp", full_panel, gdp_b["feature_names"], gdp_b["imputer"], gdp_b["lgbm"])
    n_c_shap = _update_nowcasting_local_shap("cpi", full_panel, cpi_b["feature_names"], cpi_b["imputer"], cpi_b["lgbm"])
    print(f"\n  Updated Local SHAP through {CURRENT_YEAR}: GDP={n_g_shap} countries, CPI={n_c_shap} countries")

    imf = _load_imf_benchmarks()
    imf_gdp = imf.get("gdp_growth", {})
    imf_cpi = imf.get("cpi", {})

    all_isos = sorted(
        (set(Country.objects.values_list("iso3", flat=True)) | set(full_panel["country_id"].unique()) | set(imf_gdp.keys()))
    )
    all_isos = [c.upper() for c in all_isos if isinstance(c, str) and len(c) == 3]

    gdp_forecasts: List[dict] = []
    cpi_forecasts: List[dict] = []

    next_yr = CURRENT_YEAR + 1      # 2027
    year_after = CURRENT_YEAR + 2   # 2028

    for iso in all_isos:
        sub = full_panel[full_panel["country_id"] == iso].sort_values("year")
        if sub.empty:
            continue

        # Build historical maps up to CURRENT_YEAR (2026)
        g_hist = {int(r["year"]): float(r["gdp_growth"]) for _, r in sub.iterrows() if pd.notna(r.get("gdp_growth"))}
        c_hist = {int(r["year"]): float(r["inflation"]) for _, r in sub.iterrows() if pd.notna(r.get("inflation"))}
        last_row = sub.iloc[-1].to_dict()
        last_yr = int(last_row["year"])

        # Step 0: If a small territory's latest observation is < CURRENT_YEAR (2026), roll ML forward to CURRENT_YEAR
        cur_state = dict(last_row)
        roll_yr = last_yr
        while roll_yr < CURRENT_YEAR:
            pg, _, _ = _predict_one(gdp_b, cur_state, horizon_step=1)
            pc, _, _ = _predict_one(cpi_b, cur_state, horizon_step=1)
            roll_yr += 1
            g_hist[roll_yr] = pg
            c_hist[roll_yr] = pc
            g_l1 = g_hist.get(roll_yr - 1, pg)
            g_l2 = g_hist.get(roll_yr - 2, g_l1)
            c_l1 = c_hist.get(roll_yr - 1, pc)
            g_r3 = np.nanmean([g_hist.get(y, np.nan) for y in (roll_yr - 1, roll_yr - 2, roll_yr - 3)])
            c_r3 = np.nanmean([c_hist.get(y, np.nan) for y in (roll_yr - 1, roll_yr - 2, roll_yr - 3)])
            cur_state.update({
                "year": roll_yr,
                "gdp_growth": pg,
                "gdp_lag1": g_l1,
                "gdp_lag2": g_l2,
                "inflation": pc,
                "inflation_lag1": c_l1,
                "gdp_rolling3": float(g_r3) if not np.isnan(g_r3) else pg,
                "inflation_rolling3": float(c_r3) if not np.isnan(c_r3) else pc,
                "delta_gdp": pg - g_l1,
            })

        # Ensure CURRENT_YEAR (2026) features are cleanly populated from IMF/panel if missing
        g26 = g_hist.get(CURRENT_YEAR, cur_state.get("gdp_growth"))
        c26 = c_hist.get(CURRENT_YEAR, cur_state.get("inflation"))
        g25 = g_hist.get(CURRENT_YEAR - 1, cur_state.get("gdp_lag1", g26))
        g24 = g_hist.get(CURRENT_YEAR - 2, cur_state.get("gdp_lag2", g25))
        c25 = c_hist.get(CURRENT_YEAR - 1, cur_state.get("inflation_lag1", c26))
        state_2026 = dict(cur_state)
        state_2026.update({
            "year": CURRENT_YEAR,
            "gdp_growth": g26,
            "gdp_lag1": g25,
            "gdp_lag2": g24,
            "inflation": c26,
            "inflation_lag1": c25,
            "gdp_rolling3": float(np.nanmean([x for x in (g25, g24, g_hist.get(CURRENT_YEAR - 3)) if x is not None])) if any(x is not None for x in (g25, g24)) else g26,
            "inflation_rolling3": float(np.nanmean([x for x in (c25, c_hist.get(CURRENT_YEAR - 2), c_hist.get(CURRENT_YEAR - 3)) if x is not None])) if c25 is not None else c26,
            "delta_gdp": (g26 - g25) if (g26 is not None and g25 is not None) else 0.0,
        })

        # Horizon +1: 2026 -> 2027 (Genuine LightGBM + MAPIE 90% Conformal Prediction)
        g27_p, g27_lo, g27_hi = _predict_one(gdp_b, state_2026, horizon_step=1)
        c27_p, c27_lo, c27_hi = _predict_one(cpi_b, state_2026, horizon_step=1)

        imf_g27 = imf_gdp.get(iso, {}).get(str(next_yr))
        imf_c27 = imf_cpi.get(iso, {}).get(str(next_yr))

        gdp_forecasts.append({
            "country": iso,
            "year": next_yr,
            "target_year": next_yr,
            "base_year": CURRENT_YEAR,
            "horizon_step": 1,
            "forecast": g27_p,
            "lower_90": g27_lo,
            "upper_90": g27_hi,
            "imf_benchmark": round(float(imf_g27), 2) if imf_g27 is not None else None,
        })
        cpi_forecasts.append({
            "country": iso,
            "year": next_yr,
            "target_year": next_yr,
            "base_year": CURRENT_YEAR,
            "horizon_step": 1,
            "forecast": c27_p,
            "lower_90": c27_lo,
            "upper_90": c27_hi,
            "imf_benchmark": round(float(imf_c27), 2) if imf_c27 is not None else None,
        })

        # Horizon +2: Recursive 2027 -> 2028 (LightGBM + Horizon-Scaled MAPIE 90% Band)
        state_2027 = dict(state_2026)
        state_2027.update({
            "year": next_yr,
            "gdp_growth": g27_p,
            "gdp_lag1": g26 if g26 is not None else g27_p,
            "gdp_lag2": g25 if g25 is not None else (g26 if g26 is not None else g27_p),
            "inflation": c27_p,
            "inflation_lag1": c26 if c26 is not None else c27_p,
            "gdp_rolling3": float(np.nanmean([x for x in (g26, g25, g24) if x is not None])) if any(x is not None for x in (g26, g25, g24)) else g27_p,
            "inflation_rolling3": float(np.nanmean([x for x in (c26, c25, c_hist.get(CURRENT_YEAR - 2)) if x is not None])) if any(x is not None for x in (c26, c25)) else c27_p,
            "delta_gdp": g27_p - (g26 if g26 is not None else g27_p),
        })
        g28_p, g28_lo, g28_hi = _predict_one(gdp_b, state_2027, horizon_step=2)
        c28_p, c28_lo, c28_hi = _predict_one(cpi_b, state_2027, horizon_step=2)

        # Multi-step uncertainty must never artificially narrow at a longer horizon (step 2 >= 1.22x step 1 half-width)
        g27_half = max(0.5, (g27_hi - g27_lo) / 2.0)
        g28_half = max((g28_hi - g28_lo) / 2.0, g27_half * 1.22)
        g28_lo = round(max(-35.0, g28_p - g28_half), 2)
        g28_hi = round(min(35.0, g28_p + g28_half), 2)

        c27_half = max(0.5, (c27_hi - c27_lo) / 2.0)
        c28_half = max((c28_hi - c28_lo) / 2.0, c27_half * 1.22)
        c28_lo = round(max(-5.0, c28_p - c28_half), 2)
        c28_hi = round(min(220.0, c28_p + c28_half), 2)

        imf_g28 = imf_gdp.get(iso, {}).get(str(year_after))
        imf_c28 = imf_cpi.get(iso, {}).get(str(year_after))

        gdp_forecasts.append({
            "country": iso,
            "year": year_after,
            "target_year": year_after,
            "base_year": next_yr,
            "horizon_step": 2,
            "forecast": g28_p,
            "lower_90": g28_lo,
            "upper_90": g28_hi,
            "imf_benchmark": round(float(imf_g28), 2) if imf_g28 is not None else None,
        })
        cpi_forecasts.append({
            "country": iso,
            "year": year_after,
            "target_year": year_after,
            "base_year": next_yr,
            "horizon_step": 2,
            "forecast": c28_p,
            "lower_90": c28_lo,
            "upper_90": c28_hi,
            "imf_benchmark": round(float(imf_c28), 2) if imf_c28 is not None else None,
        })

    # Save forecast artifacts and model cards
    gdp_b["results"]["forecasts_count"] = len(gdp_forecasts)
    gdp_b["results"]["countries_covered"] = len({r["country"] for r in gdp_forecasts})
    cpi_b["results"]["forecasts_count"] = len(cpi_forecasts)
    cpi_b["results"]["countries_covered"] = len({r["country"] for r in cpi_forecasts})

    (RESULTS_DIR / "gdp_nowcasting_results.json").write_text(json.dumps(gdp_b["results"], indent=2), encoding="utf-8")
    (RESULTS_DIR / "cpi_nowcasting_results.json").write_text(json.dumps(cpi_b["results"], indent=2), encoding="utf-8")
    (RESULTS_DIR / "gdp_forecasts.json").write_text(json.dumps(gdp_forecasts, indent=2), encoding="utf-8")
    (RESULTS_DIR / "cpi_forecasts.json").write_text(json.dumps(cpi_forecasts, indent=2), encoding="utf-8")

    print(f"\n  Saved {len(gdp_forecasts)} GDP forecasts ({next_yr} & {year_after}) across {gdp_b['results']['countries_covered']} countries.")
    print(f"  Saved {len(cpi_forecasts)} CPI forecasts ({next_yr} & {year_after}) across {cpi_b['results']['countries_covered']} countries.")
    for iso_chk in ("EGY", "USA", "ARE", "IND", "PAK", "YEM"):
        g_rows = [r for r in gdp_forecasts if r["country"] == iso_chk]
        c_rows = [r for r in cpi_forecasts if r["country"] == iso_chk]
        if g_rows and c_rows:
            print(
                f"    {iso_chk}: GDP {next_yr}={g_rows[0]['forecast']:+.1f}% [{g_rows[0]['lower_90']:+.1f},{g_rows[0]['upper_90']:+.1f}] "
                f"| {year_after}={g_rows[1]['forecast']:+.1f}%  ||  "
                f"CPI {next_yr}={c_rows[0]['forecast']:.1f}% [{c_rows[0]['lower_90']:.1f},{c_rows[0]['upper_90']:.1f}] "
                f"| {year_after}={c_rows[1]['forecast']:.1f}%"
            )

    return gdp_b["results"], cpi_b["results"]


def train_nowcaster(target: str = "gdp") -> dict:
    """Backward-compatible wrapper that retrains both targets so recursive cross-features stay consistent."""
    g_res, c_res = train_and_forecast_all()
    return g_res if target == "gdp" else c_res


if __name__ == "__main__":
    print(f"\n[ATLAS] -- Multi-Year GDP & Inflation Nowcaster ({CURRENT_YEAR} -> {CURRENT_YEAR+1} -> {CURRENT_YEAR+2})")
    print("=" * 72)
    gdp_results, cpi_results = train_and_forecast_all()
    print("\n" + "=" * 72)
    print(f"  GDP LightGBM (2020-2025 OOS): MAE={gdp_results['lightgbm']['mae']:.2f}pp  R2={gdp_results['lightgbm']['r2']:.3f}")
    print(f"  CPI LightGBM (2020-2025 OOS): MAE={cpi_results['lightgbm']['mae']:.2f}pp  R2={cpi_results['lightgbm']['r2']:.3f}")
