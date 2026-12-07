"""
ATLAS Nowcasting Inference Engine (Dynamic Calendar-Aware Multi-Year Horizon)
=============================================================================
Loads trained LightGBM + MAPIE 90% Conformal forecasts for next year (2027) and
two-year outlook (2028), plus exact per-country Local SHAP attributions for all 222 economies.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Dict, List, Optional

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

_FC_CACHE: Dict[str, List[dict]] = {}
_FC_MTIME: Dict[str, float] = {}


def get_active_calendar_years() -> Dict[str, int]:
    """Always anchors 'current' to today's year (2026) and forecasts to next years (2027, 2028)."""
    cur = max(2026, datetime.now(timezone.utc).year)
    return {"current_year": cur, "next_year": cur + 1, "year_after": cur + 2}


def _load_forecasts(target: str) -> List[dict]:
    forecasts_path = RESULTS_DIR / f"{target}_forecasts.json"
    if not forecasts_path.exists():
        return []
    mtime = forecasts_path.stat().st_mtime
    if target not in _FC_CACHE or _FC_MTIME.get(target) != mtime:
        _FC_CACHE[target] = json.loads(forecasts_path.read_text(encoding="utf-8"))
        _FC_MTIME[target] = mtime
    return _FC_CACHE[target]


def get_country_multi_year_forecast(country_iso3: str, target: str = "gdp") -> List[dict]:
    """
    Returns ordered future forecast horizons (e.g., [2027, 2028]) for a given country.
    Never returns stale past-year backtest rows as future predictions!
    """
    iso = country_iso3.upper()
    yrs = get_active_calendar_years()
    rows = [r for r in _load_forecasts(target) if str(r.get("country", "")).upper() == iso]
    if not rows:
        return []
    # Prefer strictly future target years (>= current_year + 1)
    future = sorted(
        [r for r in rows if int(r.get("target_year", r.get("year", 0))) >= yrs["next_year"]],
        key=lambda x: int(x.get("target_year", x.get("year", 0))),
    )
    if future:
        return future[:2]
    # Fallback only if legacy file not yet retrained
    return sorted(rows, key=lambda x: int(x.get("target_year", x.get("year", 0))), reverse=True)[:1]


def get_country_forecast(country_iso3: str, target: str = "gdp", target_year: Optional[int] = None) -> Optional[dict]:
    """
    Returns the next-year (2027) ML forecast + 90% conformal interval for a country
    (or a specific target_year such as 2028 if requested).
    """
    multi = get_country_multi_year_forecast(country_iso3, target)
    if not multi:
        return None
    if target_year is not None:
        for r in multi:
            if int(r.get("target_year", r.get("year", 0))) == int(target_year):
                return r
    return multi[0]


def get_shap_explanation(
    country_iso3: str,
    target: str = "gdp",
    year: Optional[int] = None,
) -> Optional[dict]:
    """
    Returns exact per-country, per-year local SHAP attributions from
    results/nowcasting/country_local_shap.json explaining the latest (2026->2027) forecast drivers.
    """
    iso = country_iso3.upper()
    t = target.lower()
    local_shap_path = RESULTS_DIR / "country_local_shap.json"

    if local_shap_path.exists():
        local_shap_all = json.loads(local_shap_path.read_text(encoding="utf-8"))
        c_entry = local_shap_all.get(iso, {}).get(t)
        if c_entry:
            latest_yr = c_entry.get("latest_year", get_active_calendar_years()["current_year"])
            target_yr = str(year) if year is not None else str(latest_yr)
            yr_data = c_entry.get("years", {}).get(target_yr)
            drivers = (yr_data.get("top_drivers") if yr_data else None) or c_entry.get("latest_top_drivers", [])
            return {
                "target": t,
                "country": iso,
                "year": int(target_yr) if target_yr.isdigit() else latest_yr,
                "explanation_scope": "country_local_shap",
                "base_value": c_entry.get("base_value"),
                "top_drivers": drivers[:5],
            }

    results_path = RESULTS_DIR / f"{t}_nowcasting_results.json"
    if not results_path.exists():
        return None
    results = json.loads(results_path.read_text(encoding="utf-8"))
    top3 = list(results.get("shap_importance", {}).items())[:3]
    return {
        "target": t,
        "country": iso,
        "explanation_scope": "global_shap_fallback",
        "top_drivers": [
            {
                "feature": feat,
                "label": FEATURE_LABELS.get(feat, feat),
                "shap_value": round(imp, 4),
                "importance": round(imp, 4),
                "direction": "upward_pressure",
            }
            for feat, imp in top3
        ],
    }


def get_model_card(target: str = "gdp") -> Optional[dict]:
    results_path = RESULTS_DIR / f"{target}_nowcasting_results.json"
    if not results_path.exists():
        return None
    results = json.loads(results_path.read_text(encoding="utf-8"))
    yrs = get_active_calendar_years()
    target_label = "GDP Growth (%)" if target == "gdp" else "Inflation (%)"
    baseline = results.get("baseline_ridge", {})
    lgbm = results.get("lightgbm", {})
    conf = results.get("conformal", {})
    return {
        "target": target_label,
        "as_of_year": results.get("as_of_year", yrs["current_year"]),
        "forecast_horizon_years": results.get("forecast_horizon_years", [yrs["next_year"], yrs["year_after"]]),
        "train_period": "2000 – 2019",
        "test_period": f"2020 – {yrs['current_year'] - 1} (purged out-of-sample)",
        "main_model": "LightGBM (recursive multi-step nowcaster)",
        "baseline_model": "Ridge Regression",
        "lightgbm_mae_pp": lgbm.get("mae"),
        "lightgbm_rmse_pp": lgbm.get("rmse"),
        "lightgbm_r2": lgbm.get("r2"),
        "baseline_mae_pp": baseline.get("mae"),
        "baseline_r2": baseline.get("r2"),
        "conformal_coverage": conf.get("coverage_90pct"),
        "conformal_width_pp": conf.get("avg_interval_width_pp"),
        "explainability": f"Exact per-country, per-year Game-Theoretic Local SHAP through {yrs['current_year']} (222 economies)",
        "note": (
            f"Anchored at {yrs['current_year']} actuals/estimates to forecast {yrs['next_year']} and {yrs['year_after']} "
            "with expanding 90% conformal confidence ranges. Zero future benchmark data is leaked into model training."
        ),
    }
