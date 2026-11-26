"""
ATLAS Crisis Early Warning Inference Engine
=============================================
Provides real-time crisis risk evaluation (Structural Macro Base + Live Geopolitical
Conflict Overlay), risk categorization, 4-model benchmark cards, and exact per-country
local SHAP driver breakdowns for all 214 sovereign economies.
"""

import json
from pathlib import Path
from typing import Optional, List, Dict, Any

BASE_DIR = Path(__file__).resolve().parent.parent.parent
RESULTS_DIR = BASE_DIR / "results" / "early_warning"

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


def get_country_crisis_risk(country_iso3: str, horizon: str = "1y") -> Optional[Dict[str, Any]]:
    """
    Returns the latest systemic crisis probability (structural + live geopolitical boost),
    risk tier, and exact per-country local SHAP vulnerability drivers for a country.
    """
    preds_file = RESULTS_DIR / f"early_warning_{horizon}_predictions.json"
    if not preds_file.exists():
        return None

    with open(preds_file, encoding="utf-8") as f:
        preds = json.load(f)

    iso = country_iso3.upper()
    country_records = sorted(
        [r for r in preds if r["country"] == iso],
        key=lambda x: x["year"],
        reverse=True,
    )
    if not country_records:
        return None

    latest = country_records[0]
    base_year = latest.get("base_data_year", latest.get("year", 2024))
    fc_year = latest.get("forecast_year", base_year + 1)
    fc_window = latest.get("forecast_window", f"{fc_year} - 2026")

    explanation = get_crisis_shap_explanation(iso, horizon, year=base_year)

    struct_prob = latest.get("structural_macro_probability", latest["crisis_probability"])
    geo_boost = latest.get("live_geopolitical_boost", 0.0)
    eff_prob = latest.get("effective_realtime_risk", latest["crisis_probability"])
    eff_pct = latest.get("effective_realtime_risk_pct", latest["crisis_probability_pct"])

    return {
        "country": iso,
        "horizon": "1-2 Year Forward Window",
        "structural_macro_probability": struct_prob,
        "structural_macro_probability_pct": round(struct_prob * 100.0, 1),
        "live_geopolitical_boost": geo_boost,
        "live_geopolitical_boost_pct": round(geo_boost * 100.0, 1),
        "effective_realtime_risk": eff_prob,
        "effective_realtime_risk_pct": eff_pct,
        "crisis_probability": eff_prob,
        "crisis_probability_pct": eff_pct,
        "risk_tier": latest["risk_tier"],  # Low, Moderate, High
        "base_data_year": base_year,
        "forecast_year": fc_year,
        "forecast_window": fc_window,
        "geopolitical_conflict_overlay": latest.get("geopolitical_conflict_overlay", {}),
        "top_vulnerability_drivers": explanation.get("drivers", []) if explanation else [],
    }


def get_crisis_shap_explanation(
    country_iso3: str,
    horizon: str = "1y",
    year: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    """
    Returns exact per-country, per-year local SHAP attributions from
    results/early_warning/country_local_shap.json explaining why this specific
    country is in its respective risk tier.
    """
    iso = country_iso3.upper()
    local_shap_file = RESULTS_DIR / "country_local_shap.json"

    if local_shap_file.exists():
        with open(local_shap_file, encoding="utf-8") as f:
            local_shap_all = json.load(f)

        c_entry = local_shap_all.get(iso)
        if c_entry:
            target_yr = str(year) if year is not None else str(c_entry.get("latest_year", 2024))
            yr_data = c_entry.get("years", {}).get(target_yr)
            if yr_data and yr_data.get("top_drivers"):
                drivers = yr_data["top_drivers"][:5]
            else:
                drivers = c_entry.get("latest_top_drivers", [])[:5]
            return {
                "country": iso,
                "year": int(target_yr) if target_yr.isdigit() else c_entry.get("latest_year", 2024),
                "explanation_scope": "country_local_shap",
                "base_value": c_entry.get("base_value"),
                "drivers": drivers,
            }

    # Fallback to global SHAP only if local file is missing
    results_file = RESULTS_DIR / f"early_warning_{horizon}_results.json"
    if not results_file.exists():
        return None

    with open(results_file, encoding="utf-8") as f:
        results = json.load(f)

    shap_dict = results.get("shap_importance", {})
    top4 = list(shap_dict.items())[:4]

    drivers = [
        {
            "indicator": feat,
            "label": FEATURE_HUMAN_LABELS.get(feat, feat),
            "shap_value": round(val, 4),
            "shap_importance": round(val, 4),
            "direction": "risk_increasing",
        }
        for feat, val in top4
    ]

    return {"country": iso, "explanation_scope": "global_shap_fallback", "drivers": drivers}


def get_early_warning_model_card(horizon: str = "1y") -> Optional[Dict[str, Any]]:
    """
    Returns transparent audit card benchmarking LogisticRegression, RandomForestClassifier,
    XGBClassifier, and LGBMClassifier.
    """
    results_file = RESULTS_DIR / f"early_warning_{horizon}_results.json"
    if not results_file.exists():
        return None

    with open(results_file, encoding="utf-8") as f:
        results = json.load(f)

    xgb = results.get("xgboost", {})
    lgbm = results.get("lightgbm", {})
    rf = results.get("random_forest", {})
    logit = results.get("baseline_logistic", {})

    return {
        "system": "ATLAS Systemic Crisis Early Warning System (Module 1)",
        "prediction_target": "Systemic Crisis (Banking, Currency, or Sovereign Debt Default in t+1)",
        "ground_truth_source": "IMF Systemic Banking Crises Database (Laeven & Valencia 2020)",
        "train_period": "2000 - 2019",
        "test_period": "2020 - 2024 (Out-of-sample stress evaluation)",
        "models_evaluated": {
            "main_model": "XGBClassifier (Gradient-Boosted Decision Trees)",
            "benchmark_lightgbm": "LGBMClassifier (Leaf-Wise Gradient Boosting)",
            "benchmark_random_forest": "RandomForestClassifier (Bagged Decision Trees)",
            "baseline_model": "LogisticRegression (L2 / Balanced, IMF standard)",
        },
        "performance_comparison": {
            "xgboost_roc_auc": xgb.get("roc_auc"),
            "lightgbm_roc_auc": lgbm.get("roc_auc"),
            "random_forest_roc_auc": rf.get("roc_auc"),
            "baseline_roc_auc": logit.get("roc_auc"),
            "xgboost_pr_auc": xgb.get("pr_auc"),
            "lightgbm_pr_auc": lgbm.get("pr_auc"),
            "random_forest_pr_auc": rf.get("pr_auc"),
            "baseline_pr_auc": logit.get("pr_auc"),
            "xgboost_recall": xgb.get("recall"),
            "xgboost_precision": xgb.get("precision"),
            "xgboost_f1": xgb.get("f1"),
            "xgboost_brier_score": xgb.get("brier_score"),
        },
        "model_benchmarks": results.get("model_benchmarks", {}),
        "class_balance_training": results.get("class_balance_train", {}),
        "explainability": "Exact per-country, per-year Game-Theoretic Local SHAP attributions (Lundberg & Lee 2017)",
    }


def get_global_risk_rankings(horizon: str = "1y", limit: int = 50) -> List[Dict[str, Any]]:
    """
    Returns list of countries ranked from highest to lowest effective real-time crisis risk.
    """
    preds_file = RESULTS_DIR / f"early_warning_{horizon}_predictions.json"
    if not preds_file.exists():
        return []

    with open(preds_file, encoding="utf-8") as f:
        preds = json.load(f)

    country_latest = {}
    for r in preds:
        cid = r["country"]
        yr = r.get("base_data_year", r.get("year", 0))
        if cid not in country_latest or yr > country_latest[cid].get("base_data_year", country_latest[cid].get("year", 0)):
            country_latest[cid] = r

    formatted_rankings = []
    for r in country_latest.values():
        base_yr = r.get("base_data_year", r.get("year", 2024))
        fc_yr = r.get("forecast_year", base_yr + 1)
        fc_win = r.get("forecast_window", f"{fc_yr} - 2026")
        struct_p = r.get("structural_macro_probability", r["crisis_probability"])
        geo_b = r.get("live_geopolitical_boost", 0.0)
        eff_p = r.get("effective_realtime_risk", r["crisis_probability"])
        eff_pct = r.get("effective_realtime_risk_pct", r["crisis_probability_pct"])
        formatted_rankings.append({
            "country": r["country"],
            "base_data_year": base_yr,
            "forecast_year": fc_yr,
            "forecast_window": fc_win,
            "structural_macro_probability": struct_p,
            "structural_macro_probability_pct": round(struct_p * 100.0, 1),
            "live_geopolitical_boost": geo_b,
            "live_geopolitical_boost_pct": round(geo_b * 100.0, 1),
            "effective_realtime_risk": eff_p,
            "effective_realtime_risk_pct": eff_pct,
            "crisis_probability": eff_p,
            "crisis_probability_pct": eff_pct,
            "risk_tier": r["risk_tier"],
        })

    ranked = sorted(formatted_rankings, key=lambda x: x["crisis_probability"], reverse=True)
    return ranked[:limit]


if __name__ == "__main__":
    print("=== ATLAS Crisis Early Warning Inference ===\n")
    card = get_early_warning_model_card("1y")
    if card:
        print("Model Card:", json.dumps(card, indent=2))
