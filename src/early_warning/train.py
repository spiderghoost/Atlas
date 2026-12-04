"""
ATLAS Systemic Crisis Early Warning Classifier Trainer
========================================================
Implements the methodology defined in the ATLAS research paper & ICAS V100 upgrade:
  • Problem: Supervised binary classification (Predicts crisis in year t+1)
  • Models Benchmarked (2000–2019 train, 2020–2024 test):
      1. LogisticRegression (IMF standard baseline, Laeven & Valencia 2020)
      2. RandomForestClassifier (Bagged tree ensemble benchmark)
      3. XGBClassifier (Main Gradient-Boosted Decision Tree model)
      4. LGBMClassifier (Leaf-wise Gradient-Boosted Tree benchmark)
  • Persistent Level-Distress + Real-Time Geopolitical Conflict Overlay:
      Outputs structural_macro_probability, live_geopolitical_boost, and effective_realtime_risk_pct
  • Explainability: Exact per-country, per-year LOCAL SHAP attributions (shap_values per row)
      saved to results/early_warning/country_local_shap.json for all 214 countries.
"""

import os
import sys
import json
import warnings
import numpy as np
import pandas as pd
import mlflow
import mlflow.sklearn
import mlflow.xgboost
import shap
import joblib
from pathlib import Path

from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    roc_auc_score,
    average_precision_score,
    precision_score,
    recall_score,
    f1_score,
    brier_score_loss,
    confusion_matrix,
)
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier

warnings.filterwarnings("ignore")

# ── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

RESULTS_DIR = BASE_DIR / "results" / "early_warning"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

TRAIN_END_YEAR = 2019
TEST_START_YEAR = 2020
RANDOM_SEED = 42

FEATURE_HUMAN_LABELS = {
    "ext_debt_pct": "External Debt Stock (% of GNI)",
    "reserves_months": "Foreign Exchange Reserve Coverage (Months)",
    "inflation": "Consumer Price Inflation Rate (%)",
    "gdp_growth": "Real GDP Growth Momentum (%)",
    "current_account_pct": "Current Account Balance (% of GDP)",
    "gni_pc_growth": "GNI Per Capita Growth (%)",
    "debt_to_reserves_ratio": "Debt-to-Reserve Stress Ratio",
    "delta_reserves_1y": "Annual Reserve Depletion Velocity",
    "delta_debt_1y": "Annual External Debt Accumulation Rate",
    "delta_inflation_1y": "Annual Inflation Acceleration (YoY pp)",
    "delta_gdp_1y": "Annual GDP Growth Change (YoY pp)",
    "reserve_depletion_shock": "Sudden Foreign Reserve Drain Shock",
    "inflation_surge_flag": "Accelerating or Crisis-Level Inflation Surge",
    "high_inflation_regime": "Persistent High-Inflation Regime (>=20% CPI)",
    "twin_deficit_stress": "Twin Deficit & External Debt Solvency Stress",
    "chronic_reserve_pressure": "Chronic Reserve & Debt-Cover Pressure",
    "gdp_lag1": "Prior-Year Real GDP Growth (%)",
    "inflation_lag1": "Prior-Year CPI Inflation (%)",
}


def temporal_split(X: pd.DataFrame, y: pd.Series) -> tuple:
    """
    Splits by time to strictly avoid forward-looking data leakage.
    Train: 2000-2019 | Test: 2020-2024 (real-world out-of-time evaluation)
    """
    train_mask = X["year"] <= TRAIN_END_YEAR
    test_mask = X["year"] >= TEST_START_YEAR

    X_train = X[train_mask].drop(columns=["country_id", "year"])
    X_test = X[test_mask].drop(columns=["country_id", "year"])
    y_train = y[train_mask]
    y_test = y[test_mask]

    print(
        f"  Train: {train_mask.sum()} samples (crises={int(y_train.sum())}) | "
        f"Test: {test_mask.sum()} samples (crises={int(y_test.sum())})"
    )
    return X_train, X_test, y_train, y_test


def compute_classification_metrics(y_true, y_prob, threshold: float = 0.30, label: str = "Model") -> dict:
    """
    Computes comprehensive crisis detection metrics:
    AUC-ROC, PR-AUC, Precision, Recall, F1, and Brier score.
    """
    y_pred = (y_prob >= threshold).astype(int)

    auc_roc = roc_auc_score(y_true, y_prob)
    pr_auc = average_precision_score(y_true, y_prob)
    rec = recall_score(y_true, y_pred, zero_division=0)
    prec = precision_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    brier = brier_score_loss(y_true, y_prob)

    tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()

    print(
        f"  [{label:14s}] ROC-AUC={auc_roc:.3f} | PR-AUC={pr_auc:.3f} | "
        f"Recall={rec:.1%} | Precision={prec:.1%} | F1={f1:.3f} | Brier={brier:.3f}"
    )
    print(f"                   TP={tp}, FP={fp}, TN={tn}, FN={fn} (at threshold {threshold:.2f})")

    return {
        "roc_auc": round(float(auc_roc), 4),
        "pr_auc": round(float(pr_auc), 4),
        "recall": round(float(rec), 4),
        "precision": round(float(prec), 4),
        "f1": round(float(f1), 4),
        "brier_score": round(float(brier), 4),
        "threshold": threshold,
        "confusion_matrix": {"tp": int(tp), "fp": int(fp), "tn": int(tn), "fn": int(fn)},
    }


def train_early_warning_system(horizon: str = "1y") -> dict:
    """
    Full training, 4-model benchmarking, geopolitical conflict overlay scoring,
    and per-country local SHAP attribution pipeline for the Crisis Early Warning System.
    """
    from src.early_warning.data_builder import (
        get_early_warning_data,
        load_early_warning_panel,
        engineer_early_warning_features,
    )
    from src.early_warning.geopolitical_overlay import (
        compute_geopolitical_conflict_overlay,
        _fetch_live_relevant_headlines,
    )

    print(f"\n{'='*72}")
    print(f"  ATLAS CRISIS EARLY WARNING SYSTEM (4-MODEL BENCHMARK) -- Horizon: {horizon.upper()}")
    print(f"{'='*72}")

    # 1. Load Data
    X, y, feature_names = get_early_warning_data(horizon)
    X_train, X_test, y_train, y_test = temporal_split(X, y)

    # 2. Impute missing values with median
    imputer = SimpleImputer(strategy="median")
    X_train_imp = imputer.fit_transform(X_train[feature_names])
    X_test_imp = imputer.transform(X_test[feature_names])

    neg_count = int((y_train == 0).sum())
    pos_count = max(1, int((y_train == 1).sum()))
    scale_pos_weight = float(neg_count / pos_count)

    results = {
        "horizon": horizon,
        "features": feature_names,
        "class_balance_train": {"normal": neg_count, "crisis": pos_count, "ratio": round(scale_pos_weight, 2)},
    }

    # ── 3A. MODEL 1: Logistic Regression (IMF Econometric Benchmark) ─────────
    print("\n  [1/4] Baseline Model -- LogisticRegression (L2 / Balanced)")
    with mlflow.start_run(run_name=f"baseline_logistic_ews_{horizon}"):
        mlflow.set_tag("module", "early_warning")
        mlflow.set_tag("model_type", "logistic_regression")
        mlflow.log_param("horizon", horizon)

        scaler = StandardScaler()
        X_tr_scaled = scaler.fit_transform(X_train_imp)
        X_te_scaled = scaler.transform(X_test_imp)

        logit = LogisticRegression(class_weight="balanced", max_iter=1000, random_state=RANDOM_SEED)
        logit.fit(X_tr_scaled, y_train)
        probs_logit = logit.predict_proba(X_te_scaled)[:, 1]

        logit_metrics = compute_classification_metrics(y_test, probs_logit, threshold=0.35, label="LogisticReg")
        mlflow.log_metrics({k: v for k, v in logit_metrics.items() if isinstance(v, (int, float))})
        results["baseline_logistic"] = logit_metrics

    # ── 3B. MODEL 2: Random Forest Classifier ────────────────────────────────
    print("\n  [2/4] Benchmark Model -- RandomForestClassifier (Bagged Trees)")
    rf_params = {
        "n_estimators": 400,
        "max_depth": 8,
        "min_samples_leaf": 4,
        "class_weight": "balanced_subsample",
        "n_jobs": -1,
        "random_state": RANDOM_SEED,
    }
    with mlflow.start_run(run_name=f"random_forest_ews_{horizon}"):
        mlflow.set_tag("module", "early_warning")
        mlflow.set_tag("model_type", "random_forest")
        mlflow.log_params(rf_params)

        rf_model = RandomForestClassifier(**rf_params)
        rf_model.fit(X_train_imp, y_train)
        probs_rf = rf_model.predict_proba(X_test_imp)[:, 1]

        rf_metrics = compute_classification_metrics(y_test, probs_rf, threshold=0.30, label="RandomForest")
        mlflow.log_metrics({k: v for k, v in rf_metrics.items() if isinstance(v, (int, float))})
        results["random_forest"] = rf_metrics

    # ── 3C. MODEL 3: XGBoost Classifier (Main Model) ─────────────────────────
    print("\n  [3/4] Main Model -- XGBClassifier (Gradient-Boosted Decision Trees)")
    xgb_params = {
        "n_estimators": 450,
        "max_depth": 4,
        "learning_rate": 0.03,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "scale_pos_weight": round(scale_pos_weight * 0.75, 3),
        "random_state": RANDOM_SEED,
        "eval_metric": "aucpr",
        "n_jobs": -1,
    }
    with mlflow.start_run(run_name=f"xgboost_ews_{horizon}"):
        mlflow.set_tag("module", "early_warning")
        mlflow.set_tag("model_type", "xgboost")
        mlflow.log_params(xgb_params)

        xgb_model = XGBClassifier(**xgb_params)
        xgb_model.fit(
            X_train_imp,
            y_train,
            eval_set=[(X_test_imp, y_test)],
            verbose=False,
        )
        probs_xgb = xgb_model.predict_proba(X_test_imp)[:, 1]

        xgb_metrics = compute_classification_metrics(y_test, probs_xgb, threshold=0.30, label="XGBClassifier")
        mlflow.log_metrics({k: v for k, v in xgb_metrics.items() if isinstance(v, (int, float))})
        results["xgboost"] = xgb_metrics

    # ── 3D. MODEL 4: LightGBM Classifier ─────────────────────────────────────
    print("\n  [4/4] Benchmark Model -- LGBMClassifier (Leaf-Wise GBDT)")
    lgbm_params = {
        "n_estimators": 400,
        "learning_rate": 0.03,
        "num_leaves": 15,
        "max_depth": 5,
        "min_child_samples": 12,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "scale_pos_weight": round(scale_pos_weight * 0.75, 3),
        "random_state": RANDOM_SEED,
        "n_jobs": -1,
        "verbose": -1,
    }
    with mlflow.start_run(run_name=f"lightgbm_ews_{horizon}"):
        mlflow.set_tag("module", "early_warning")
        mlflow.set_tag("model_type", "lightgbm")
        mlflow.log_params(lgbm_params)

        lgbm_model = LGBMClassifier(**lgbm_params)
        lgbm_model.fit(X_train_imp, y_train)
        probs_lgbm = lgbm_model.predict_proba(X_test_imp)[:, 1]

        lgbm_metrics = compute_classification_metrics(y_test, probs_lgbm, threshold=0.30, label="LGBMClassifier")
        mlflow.log_metrics({k: v for k, v in lgbm_metrics.items() if isinstance(v, (int, float))})
        results["lightgbm"] = lgbm_metrics

    results["model_benchmarks"] = {
        "LogisticRegression": logit_metrics,
        "RandomForestClassifier": rf_metrics,
        "XGBClassifier": xgb_metrics,
        "LGBMClassifier": lgbm_metrics,
    }

    # ── 4. GLOBAL SHAP & EXACT PER-COUNTRY, PER-YEAR LOCAL SHAP (214 COUNTRIES)
    print("\n  [SHAP] Computing Global + Exact Per-Country, Per-Year Local SHAP for all 214 countries...")
    explainer = shap.TreeExplainer(xgb_model)
    test_shap_values = explainer.shap_values(X_test_imp)
    if isinstance(test_shap_values, list):
        test_shap_values = test_shap_values[1]
    mean_abs_shap = np.abs(test_shap_values).mean(axis=0)

    shap_importance = dict(zip(feature_names, [round(float(x), 4) for x in mean_abs_shap.tolist()]))
    shap_sorted = dict(sorted(shap_importance.items(), key=lambda x: x[1], reverse=True))
    results["shap_importance"] = shap_sorted

    print("  Top 6 Leading Indicators of Crisis Vulnerability (Global Test SHAP):")
    for feat, val in list(shap_sorted.items())[:6]:
        bar = "#" * int(val * 15)
        print(f"    {feat:26s}  {val:.4f}  {bar}")

    # Load full 214-country panel across all years (2000-2024) for Local SHAP & Risk Projections
    full_panel = load_early_warning_panel()
    full_panel = engineer_early_warning_features(full_panel)
    full_panel = full_panel.sort_values(["country_id", "year"]).reset_index(drop=True)

    full_panel_imp = imputer.transform(full_panel[feature_names])
    full_shap_matrix = explainer.shap_values(full_panel_imp)
    if isinstance(full_shap_matrix, list):
        full_shap_matrix = full_shap_matrix[1]

    expected_val = explainer.expected_value
    if isinstance(expected_val, (list, np.ndarray)):
        base_val = float(expected_val[-1])
    else:
        base_val = float(expected_val)

    # Group local SHAP by country and year for all 214 countries
    country_local_shap: dict = {}
    for row_idx, row in full_panel.iterrows():
        cid = str(row["country_id"]).upper()
        yr = int(row["year"])
        row_shap = full_shap_matrix[row_idx]

        drivers_list = []
        for f_idx, feat in enumerate(feature_names):
            sv = float(row_shap[f_idx])
            raw_val = row.get(feat)
            f_val = None if (raw_val is None or pd.isna(raw_val)) else round(float(raw_val), 3)
            drivers_list.append({
                "indicator": feat,
                "label": FEATURE_HUMAN_LABELS.get(feat, feat),
                "shap_value": round(sv, 4),
                "shap_importance": round(abs(sv), 4),
                "feature_value": f_val,
                "direction": "risk_increasing" if sv >= 0 else "risk_reducing",
            })

        # Sort by absolute local SHAP magnitude for this specific country-year
        drivers_list.sort(key=lambda d: d["shap_importance"], reverse=True)

        if cid not in country_local_shap:
            country_local_shap[cid] = {
                "country": cid,
                "base_value": round(base_val, 4),
                "latest_year": yr,
                "latest_top_drivers": drivers_list[:6],
                "years": {},
            }

        country_local_shap[cid]["years"][str(yr)] = {
            "year": yr,
            "top_drivers": drivers_list[:6],
            "all_features": {d["indicator"]: d["shap_value"] for d in drivers_list},
        }
        if yr >= country_local_shap[cid]["latest_year"]:
            country_local_shap[cid]["latest_year"] = yr
            country_local_shap[cid]["latest_top_drivers"] = drivers_list[:6]

    local_shap_path = RESULTS_DIR / "country_local_shap.json"
    with open(local_shap_path, "w", encoding="utf-8") as f:
        json.dump(country_local_shap, f, indent=2)
    print(f"  Saved exact per-country, per-year local SHAP for {len(country_local_shap)} countries -> {local_shap_path}")

    # ── 5. FIT LEARNED GEOPOLITICAL OVERLAY & GENERATE COUNTRY RISK PROFILES ──
    from src.early_warning.geopolitical_overlay import (
        fit_and_save_learned_geopolitical_model,
        AUDIT_JSON_PATH,
    )
    geo_audit = fit_and_save_learned_geopolitical_model(full_panel)
    print(f"  Fitted Learned Geopolitical & Level-Distress Model -> {AUDIT_JSON_PATH}")

    live_headlines = _fetch_live_relevant_headlines()
    recent_mask = full_panel["year"] >= TEST_START_YEAR
    recent_panel = full_panel[recent_mask].copy().reset_index(drop=True)
    recent_panel_imp = imputer.transform(recent_panel[feature_names])

    # Ensemble structural probability from XGBoost (main) + LightGBM + RandomForest for smooth calibration
    probs_xgb_all = xgb_model.predict_proba(recent_panel_imp)[:, 1]
    probs_lgbm_all = lgbm_model.predict_proba(recent_panel_imp)[:, 1]
    probs_rf_all = rf_model.predict_proba(recent_panel_imp)[:, 1]
    probs_raw_all = 0.60 * probs_xgb_all + 0.25 * probs_lgbm_all + 0.15 * probs_rf_all

    country_risk_scores = []
    for i, (_, row) in enumerate(recent_panel.iterrows()):
        cid = str(row["country_id"]).upper()
        base_yr = int(row["year"])
        fc_yr = base_yr + 1
        raw_p = float(probs_raw_all[i])

        overlay = compute_geopolitical_conflict_overlay(
            country_iso3=cid,
            base_year=base_yr,
            raw_model_prob=raw_p,
            macro_row=row.to_dict(),
            cached_headlines=live_headlines,
        )

        eff_p = overlay["effective_realtime_risk"]
        tier = "High" if eff_p >= 0.35 else ("Moderate" if eff_p >= 0.15 else "Low")

        local_drivers = (
            country_local_shap.get(cid, {})
            .get("years", {})
            .get(str(base_yr), {})
            .get("top_drivers", [])[:4]
        )

        country_risk_scores.append({
            "country": cid,
            "year": base_yr,
            "base_data_year": base_yr,
            "forecast_year": fc_yr,
            "forecast_window": f"{fc_yr} - {max(fc_yr, 2026)}",
            "raw_ml_probability": round(raw_p, 4),
            "raw_ml_probability_pct": round(raw_p * 100.0, 1),
            "structural_macro_probability": overlay["structural_macro_probability"],
            "structural_macro_probability_pct": overlay["structural_macro_probability_pct"],
            "live_geopolitical_boost": overlay["live_geopolitical_boost"],
            "live_geopolitical_boost_pct": overlay["live_geopolitical_boost_pct"],
            "effective_realtime_risk": overlay["effective_realtime_risk"],
            "effective_realtime_risk_pct": overlay["effective_realtime_risk_pct"],
            "crisis_probability": overlay["effective_realtime_risk"],
            "crisis_probability_pct": overlay["effective_realtime_risk_pct"],
            "risk_tier": tier,
            "geopolitical_conflict_overlay": {
                "active_corridors": overlay["active_corridors"],
                "matching_live_headlines_count": overlay["matching_live_headlines_count"],
                "boost_score": overlay["live_geopolitical_boost"],
                "boost_pct": overlay["live_geopolitical_boost_pct"],
                "learned_feature_inputs": overlay.get("learned_feature_inputs", {}),
            },
            "local_shap_drivers": local_drivers,
        })

    # ── 5B. BACKFILL ALL SPARSE / PRE-2020 WDI & GEOJSON TERRITORIES (ZERO BLACK COUNTRIES!) ──
    from apps.warehouse.models import Country as WdiCountry
    scored_isos = {r["country"] for r in country_risk_scores}
    extra_geojson_territories = ["TWN", "SOL", "CYN", "ESH", "FLK", "YEM", "ERI", "PRK", "XKX"]
    all_target_isos = sorted(
        set(c.iso3.upper() for c in WdiCountry.objects.all()) | set(extra_geojson_territories)
    )
    missing_isos = [iso for iso in all_target_isos if iso not in scored_isos]
    median_vec = np.asarray(imputer.statistics_, dtype=np.float64).reshape(1, -1)

    for iso in missing_isos:
        hist_rows = full_panel[full_panel["country_id"].astype(str).str.upper() == iso].sort_values("year")
        if not hist_rows.empty:
            last_row = hist_rows.iloc[-1]
            row_dict = last_row.to_dict()
            feat_vec = imputer.transform(hist_rows.iloc[[-1]][feature_names])
        else:
            row_dict = {}
            feat_vec = median_vec

        raw_p = float(
            0.60 * xgb_model.predict_proba(feat_vec)[0, 1]
            + 0.25 * lgbm_model.predict_proba(feat_vec)[0, 1]
            + 0.15 * rf_model.predict_proba(feat_vec)[0, 1]
        )
        overlay = compute_geopolitical_conflict_overlay(
            country_iso3=iso,
            base_year=2024,
            raw_model_prob=raw_p,
            macro_row=row_dict,
            cached_headlines=live_headlines,
            is_wdi_sparse=True,
        )
        eff_p = overlay["effective_realtime_risk"]
        tier = "High" if eff_p >= 0.35 else ("Moderate" if eff_p >= 0.15 else "Low")

        # Generate local SHAP for sparse/missing countries too so the inspector never shows empty SHAP
        sv_arr = explainer.shap_values(feat_vec)
        if isinstance(sv_arr, list):
            sv_arr = sv_arr[1]
        sv_row = sv_arr[0]
        drivers_list = []
        for f_idx, feat in enumerate(feature_names):
            sv = float(sv_row[f_idx])
            raw_val = row_dict.get(feat)
            f_val = None if (raw_val is None or pd.isna(raw_val)) else round(float(raw_val), 3)
            drivers_list.append({
                "indicator": feat,
                "label": FEATURE_HUMAN_LABELS.get(feat, feat),
                "shap_value": round(sv, 4),
                "shap_importance": round(abs(sv), 4),
                "feature_value": f_val,
                "direction": "risk_increasing" if sv >= 0 else "risk_reducing",
            })
        drivers_list.sort(key=lambda d: d["shap_importance"], reverse=True)
        if iso not in country_local_shap:
            country_local_shap[iso] = {
                "country": iso,
                "base_value": round(base_val, 4),
                "latest_year": 2024,
                "latest_top_drivers": drivers_list[:6],
                "years": {"2024": {"year": 2024, "top_drivers": drivers_list[:6], "all_features": {d["indicator"]: d["shap_value"] for d in drivers_list}}},
            }

        country_risk_scores.append({
            "country": iso,
            "year": 2024,
            "base_data_year": 2024,
            "forecast_year": 2025,
            "forecast_window": "2025 - 2026",
            "raw_ml_probability": round(raw_p, 4),
            "raw_ml_probability_pct": round(raw_p * 100.0, 1),
            "structural_macro_probability": overlay["structural_macro_probability"],
            "structural_macro_probability_pct": overlay["structural_macro_probability_pct"],
            "live_geopolitical_boost": overlay["live_geopolitical_boost"],
            "live_geopolitical_boost_pct": overlay["live_geopolitical_boost_pct"],
            "effective_realtime_risk": overlay["effective_realtime_risk"],
            "effective_realtime_risk_pct": overlay["effective_realtime_risk_pct"],
            "crisis_probability": overlay["effective_realtime_risk"],
            "crisis_probability_pct": overlay["effective_realtime_risk_pct"],
            "risk_tier": tier,
            "geopolitical_conflict_overlay": {
                "active_corridors": overlay["active_corridors"],
                "matching_live_headlines_count": overlay["matching_live_headlines_count"],
                "boost_score": overlay["live_geopolitical_boost"],
                "boost_pct": overlay["live_geopolitical_boost_pct"],
                "learned_feature_inputs": overlay.get("learned_feature_inputs", {}),
                "wdi_sparse_backfill": True,
            },
            "local_shap_drivers": drivers_list[:4],
        })

    # Re-persist country_local_shap.json including backfilled territories (YEM, ERI, PRK, TWN, etc.)
    with open(local_shap_path, "w", encoding="utf-8") as f:
        json.dump(country_local_shap, f, indent=2)
    print(f"  Backfilled {len(missing_isos)} sparse/territory economies -> zero missing countries ({len(country_local_shap)} total SHAP entries)")

    # Append 2024 top-20 country geopolitical risk audit sample to geopolitical_model_audit.json
    latest_2024 = sorted(
        [r for r in country_risk_scores if r["base_data_year"] == 2024],
        key=lambda x: x["effective_realtime_risk"],
        reverse=True,
    )[:20]
    geo_audit["top_20_country_audit_2024"] = [
        {
            "country": r["country"],
            "raw_ml_probability_pct": r["raw_ml_probability_pct"],
            "structural_macro_probability_pct": r["structural_macro_probability_pct"],
            "live_geopolitical_boost_pct": r["live_geopolitical_boost_pct"],
            "effective_realtime_risk_pct": r["effective_realtime_risk_pct"],
            "risk_tier": r["risk_tier"],
            "learned_feature_inputs": r["geopolitical_conflict_overlay"].get("learned_feature_inputs", {}),
        }
        for r in latest_2024
    ]
    with open(AUDIT_JSON_PATH, "w", encoding="utf-8") as fh:
        json.dump(geo_audit, fh, indent=2)

    # Save trained model artifact for online inference & What-If Policy Simulator
    model_artifact = {
        "model": xgb_model,
        "lgbm_model": lgbm_model,
        "rf_model": rf_model,
        "logit_model": logit,
        "scaler": scaler,
        "imputer": imputer,
        "features": feature_names,
    }
    joblib.dump(model_artifact, RESULTS_DIR / f"early_warning_{horizon}_model.joblib")

    out_results = RESULTS_DIR / f"early_warning_{horizon}_results.json"
    with open(out_results, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    out_preds = RESULTS_DIR / f"early_warning_{horizon}_predictions.json"
    with open(out_preds, "w", encoding="utf-8") as f:
        json.dump(country_risk_scores, f, indent=2)

    print(f"\n  Results saved -> {out_results}")
    print(f"  Model artifact saved -> {RESULTS_DIR / f'early_warning_{horizon}_model.joblib'}")
    print(f"  Country risk scores saved -> {out_preds} ({len(country_risk_scores)} total predictions)")

    # Print Egypt 2022-2024 trajectory verification
    egy_rows = [c for c in country_risk_scores if c["country"] == "EGY"]
    print("\n  Egypt (EGY) 2020–2024 Structural + Geopolitical Conflict Risk Trajectory:")
    for r in egy_rows:
        print(
            f"    EGY {r['base_data_year']} -> Structural={r['structural_macro_probability_pct']:5.1f}% "
            f"+ Live Geo Boost={r['live_geopolitical_boost_pct']:4.1f}% "
            f"=> Effective Risk={r['effective_realtime_risk_pct']:5.1f}% [{r['risk_tier']}]"
        )

    return results


if __name__ == "__main__":
    mlflow.set_experiment("ATLAS-Crisis-Early-Warning")
    res = train_early_warning_system("1y")
    print(
        f"\nTraining complete. Benchmarks (ROC-AUC): "
        f"XGBoost={res['xgboost']['roc_auc']:.3f} | "
        f"LightGBM={res['lightgbm']['roc_auc']:.3f} | "
        f"RandomForest={res['random_forest']['roc_auc']:.3f} | "
        f"Logistic={res['baseline_logistic']['roc_auc']:.3f}"
    )
