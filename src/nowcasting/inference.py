"""
ATLAS Nowcasting Inference Engine
====================================
Loads trained models, conformal prediction intervals, and exact per-country
local SHAP attributions for any country on demand.
Called by the Django API endpoint: GET /api/nowcast/{country_iso3}
"""

import json
from pathlib import Path
from typing import Optional

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent.parent
RESULTS_DIR = BASE_DIR / "results" / "nowcasting"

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


def get_country_forecast(country_iso3: str, target: str = "gdp") -> Optional[dict]:
    """
    Returns the latest model forecast for a given country.

    Args:
        country_iso3 : 3-letter ISO code (e.g. 'EGY', 'USA', 'KEN')
        target       : 'gdp' or 'cpi'

    Returns:
        dict with forecast, lower_90, upper_90 or None if not found.
    """
    forecasts_path = RESULTS_DIR / f"{target}_forecasts.json"
    if not forecasts_path.exists():
        return None

    with open(forecasts_path, encoding="utf-8") as f:
        forecasts = json.load(f)

    country_fc = sorted(
        [r for r in forecasts if r["country"] == country_iso3.upper()],
        key=lambda x: x["year"],
        reverse=True,
    )
    return country_fc[0] if country_fc else None


def get_shap_explanation(
    country_iso3: str,
    target: str = "gdp",
    year: Optional[int] = None,
) -> Optional[dict]:
    """
    Returns exact per-country, per-year local SHAP attributions from
    results/nowcasting/country_local_shap.json explaining the forecast drivers
    for the requested country.
    """
    iso = country_iso3.upper()
    t = target.lower()
    local_shap_path = RESULTS_DIR / "country_local_shap.json"

    if local_shap_path.exists():
        with open(local_shap_path, encoding="utf-8") as f:
            local_shap_all = json.load(f)

        c_entry = local_shap_all.get(iso, {}).get(t)
        if c_entry:
            target_yr = str(year) if year is not None else str(c_entry.get("latest_year", 2024))
            yr_data = c_entry.get("years", {}).get(target_yr)
            if yr_data and yr_data.get("top_drivers"):
                drivers = yr_data["top_drivers"][:5]
            else:
                drivers = c_entry.get("latest_top_drivers", [])[:5]
            return {
                "target": t,
                "country": iso,
                "year": int(target_yr) if target_yr.isdigit() else c_entry.get("latest_year", 2024),
                "explanation_scope": "country_local_shap",
                "base_value": c_entry.get("base_value"),
                "top_drivers": drivers,
            }

    # Fallback to global SHAP only if local file is missing
    results_path = RESULTS_DIR / f"{t}_nowcasting_results.json"
    if not results_path.exists():
        return None

    with open(results_path, encoding="utf-8") as f:
        results = json.load(f)

    shap_dict = results.get("shap_importance", {})
    top3 = list(shap_dict.items())[:3]

    drivers = [
        {
            "feature": feat,
            "label": FEATURE_LABELS.get(feat, feat),
            "shap_value": round(imp, 4),
            "importance": round(imp, 4),
            "direction": "upward_pressure",
        }
        for feat, imp in top3
    ]

    return {
        "target": t,
        "country": iso,
        "explanation_scope": "global_shap_fallback",
        "top_drivers": drivers,
    }


def get_model_card(target: str = "gdp") -> Optional[dict]:
    """
    Returns a summary of the model's performance metrics (the 'model card').
    """
    results_path = RESULTS_DIR / f"{target}_nowcasting_results.json"
    if not results_path.exists():
        return None

    with open(results_path, encoding="utf-8") as f:
        results = json.load(f)

    target_label = "GDP Growth (%)" if target == "gdp" else "Inflation (%)"
    baseline = results.get("baseline_ridge", {})
    lgbm = results.get("lightgbm", {})
    conf = results.get("conformal", {})

    return {
        "target": target_label,
        "train_period": "2000 – 2019",
        "test_period": "2020 – 2024",
        "main_model": "LightGBM (gradient boosted trees)",
        "baseline_model": "Ridge Regression",
        "lightgbm_mae_pp": lgbm.get("mae"),
        "lightgbm_rmse_pp": lgbm.get("rmse"),
        "lightgbm_r2": lgbm.get("r2"),
        "baseline_mae_pp": baseline.get("mae"),
        "baseline_r2": baseline.get("r2"),
        "conformal_coverage": conf.get("coverage_90pct"),
        "conformal_width_pp": conf.get("avg_interval_width_pp"),
        "explainability": "Exact per-country, per-year Game-Theoretic Local SHAP attributions (214 countries)",
        "note": (
            "Prediction intervals represent a 90% confidence range. "
            "All numbers come from validated ML models, never from the AI agent."
        ),
    }


if __name__ == "__main__":
    print("=== ATLAS Nowcasting Inference ===\n")
    for iso3 in ["EGY", "USA", "KEN", "GHA", "IND"]:
        fc = get_country_forecast(iso3, "gdp")
        if fc:
            print(f"  {iso3}: GDP {fc['forecast']:+.2f}% [{fc['lower_90']:+.2f}%, {fc['upper_90']:+.2f}%]")
        else:
            print(f"  {iso3}: No forecast available — run train.py first")

    print()
    mc = get_model_card("gdp")
    if mc:
        print("=== GDP Model Card ===")
        for k, v in mc.items():
            print(f"  {k}: {v}")
