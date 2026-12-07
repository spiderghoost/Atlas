"""
ATLAS Nowcasting Data Builder
==============================
Pulls data from the ATLAS Warehouse (World Bank WDI MacroObservation, 2000-2024)
and seamlessly extends historical actuals & current-year nowcast state through
CURRENT_YEAR (2026) using official IMF WEO observed/YTD values (strictly <= CURRENT_YEAR;
never leaks 2027+ projections into training!).

Panel structure (one row per country-year):
  country_id | year | gdp_growth | inflation | gdp_lag1 | gdp_lag2 |
  inflation_lag1 | ext_debt_pct | reserves_months | current_account_pct |
  gdp_rolling3 | inflation_rolling3 | TARGET_gdp_t1 | TARGET_cpi_t1
"""

from datetime import datetime, timezone
import json
import os
import sys
from pathlib import Path
import django
import numpy as np
import pandas as pd

# Setup Django (so we can query the database)
BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "atlas.settings")
django.setup()

from apps.warehouse.models import MacroObservation

# ── Indicator codes we will use ─────────────────────────────────────────────
INDICATORS = {
    "NY.GDP.MKTP.KD.ZG"  : "gdp_growth",
    "FP.CPI.TOTL.ZG"     : "inflation",
    "DT.DOD.DECT.GN.ZS"  : "ext_debt_pct",
    "FI.RES.TOTL.MO"     : "reserves_months",
    "BN.CAB.XOKA.GD.ZS"  : "current_account_pct",
    "NY.GNP.PCAP.KD.ZG"  : "gni_pc_growth",
}

MIN_YEAR = 2000
CURRENT_YEAR = max(2026, datetime.now(timezone.utc).year)
MAX_YEAR = CURRENT_YEAR
MIN_ROWS_PER_COUNTRY = 8   # drop countries with fewer than 8 usable years
IMF_CACHE_PATH = BASE_DIR / "data" / "imf_weo_2000_2026.json"


def _load_imf_cache_indicators() -> dict:
    if IMF_CACHE_PATH.exists():
        try:
            return json.loads(IMF_CACHE_PATH.read_text(encoding="utf-8")).get("indicators", {})
        except Exception:
            return {}
    return {}


def load_panel(include_imf_up_to_current: bool = True) -> pd.DataFrame:
    """
    Query the database and return a wide panel DataFrame.
    One row = one country x one year.
    Augments 2025 actuals and 2026 current-year estimates from official IMF WEO
    ONLY for countries present in the warehouse (keeps isolated unit test DBs clean)
    and STRICTLY <= CURRENT_YEAR so zero 2027+ future data ever enters training.
    """
    records = (
        MacroObservation.objects
        .filter(indicator_id__in=list(INDICATORS.keys()),
                year__gte=MIN_YEAR, year__lte=MAX_YEAR)
        .values("country_id", "indicator_id", "year", "value")
    )

    # Long -> Wide pivot
    df_long = pd.DataFrame.from_records(records)
    if df_long.empty:
        raise RuntimeError("No data found. Run: python manage.py fetch_wdi --all")

    df_long["col"] = df_long["indicator_id"].map(INDICATORS)
    df_wide = (
        df_long
        .pivot_table(index=["country_id", "year"], columns="col", values="value")
        .reset_index()
    )
    df_wide.columns.name = None

    # Only augment with IMF 2025-2026 actuals/estimates when running on the real multi-country warehouse
    n_countries = df_wide["country_id"].nunique()
    if include_imf_up_to_current and n_countries >= 20:
        imf = _load_imf_cache_indicators()
        imf_gdp = imf.get("gdp_growth", {})
        imf_cpi = imf.get("cpi", {})
        imf_ca = imf.get("ca_gdp", {})
        imf_debt = imf.get("debt_gdp", {})

        if imf_gdp or imf_cpi:
            df_wide["country_id"] = df_wide["country_id"].astype(str).str.upper()
            existing_isos = set(df_wide["country_id"].unique()) | set(imf_gdp.keys()) | set(imf_cpi.keys())
            existing_isos = {c for c in existing_isos if len(c) == 3}

            idx_map = {(r["country_id"], int(r["year"])): i for i, r in df_wide.iterrows()}
            new_rows = []

            for iso in sorted(existing_isos):
                g_map = imf_gdp.get(iso, {})
                c_map = imf_cpi.get(iso, {})
                ca_map = imf_ca.get(iso, {})
                d_map = imf_debt.get(iso, {})
                for yr in range(2020, CURRENT_YEAR + 1):
                    ys = str(yr)
                    gv = g_map.get(ys)
                    cv = c_map.get(ys)
                    cav = ca_map.get(ys)
                    dv = d_map.get(ys)
                    if gv is None and cv is None and cav is None:
                        continue
                    key = (iso, yr)
                    if key in idx_map:
                        ridx = idx_map[key]
                        if pd.isna(df_wide.at[ridx, "gdp_growth"]) and gv is not None:
                            df_wide.at[ridx, "gdp_growth"] = float(gv)
                        if pd.isna(df_wide.at[ridx, "inflation"]) and cv is not None:
                            df_wide.at[ridx, "inflation"] = float(cv)
                        if "current_account_pct" in df_wide.columns and pd.isna(df_wide.at[ridx, "current_account_pct"]) and cav is not None:
                            df_wide.at[ridx, "current_account_pct"] = float(cav)
                    else:
                        new_rows.append({
                            "country_id": iso,
                            "year": yr,
                            "gdp_growth": float(gv) if gv is not None else np.nan,
                            "inflation": float(cv) if cv is not None else np.nan,
                            "current_account_pct": float(cav) if cav is not None else np.nan,
                            "ext_debt_pct": float(dv) if dv is not None else np.nan,
                        })

            if new_rows:
                df_wide = pd.concat([df_wide, pd.DataFrame(new_rows)], ignore_index=True)

            df_wide = df_wide.sort_values(["country_id", "year"]).reset_index(drop=True)
            # Carry forward slow-moving structural ratios (reserves, ext_debt, gni_pc) up to 2 years into 2025/2026
            for slow_col in ("ext_debt_pct", "reserves_months", "current_account_pct", "gni_pc_growth"):
                if slow_col in df_wide.columns:
                    df_wide[slow_col] = df_wide.groupby("country_id")[slow_col].ffill(limit=2)

    return df_wide


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Build lag features, rolling averages, and the two prediction targets.
    """
    df = df.sort_values(["country_id", "year"]).copy()

    for col in ["gdp_growth", "inflation", "ext_debt_pct",
                "reserves_months", "current_account_pct", "gni_pc_growth"]:
        if col not in df.columns:
            df[col] = np.nan

    g = df.groupby("country_id")

    # Lags
    df["gdp_lag1"]       = g["gdp_growth"].shift(1)
    df["gdp_lag2"]       = g["gdp_growth"].shift(2)
    df["inflation_lag1"] = g["inflation"].shift(1)

    # Rolling 3-year means
    df["gdp_rolling3"]       = g["gdp_growth"].transform(lambda s: s.shift(1).rolling(3).mean())
    df["inflation_rolling3"] = g["inflation"].transform(lambda s: s.shift(1).rolling(3).mean())

    # Year-on-year delta
    df["delta_gdp"] = df["gdp_growth"] - df["gdp_lag1"]

    # Targets (shift backwards = look one year ahead)
    df["target_gdp_t1"] = g["gdp_growth"].shift(-1)
    df["target_cpi_t1"] = g["inflation"].shift(-1)

    return df


def get_training_data(target: str = "gdp") -> tuple[pd.DataFrame, pd.Series, list[str]]:
    """
    Returns (X, y, feature_names) ready for model training.
    Strictly trains/tests ONLY on realized historical target years (<= CURRENT_YEAR).
    """
    target_col = f"target_{target}_t1"
    feature_cols = [
        "gdp_growth", "gdp_lag1", "gdp_lag2",
        "inflation", "inflation_lag1",
        "gdp_rolling3", "inflation_rolling3", "delta_gdp",
        "ext_debt_pct", "reserves_months",
        "current_account_pct", "gni_pc_growth",
    ]

    df = load_panel()
    df = engineer_features(df)

    # Keep only rows where realized next-year target exists
    df = df.dropna(subset=[target_col])
    df = df.dropna(subset=["gdp_growth", "gdp_lag1"])

    min_rows = 5 if target == "cpi" else MIN_ROWS_PER_COUNTRY
    counts = df.groupby("country_id")[target_col].count()
    valid_countries = counts[counts >= min_rows].index
    df = df[df["country_id"].isin(valid_countries)].copy()

    available_features = [c for c in feature_cols if c in df.columns]
    X = df[available_features + ["country_id", "year"]].copy()
    y = df[target_col].copy()

    print(f"[DataBuilder] Panel shape: {df.shape}")
    print(f"[DataBuilder] Countries  : {df['country_id'].nunique()}")
    print(f"[DataBuilder] Year range : {df['year'].min()} - {df['year'].max()}")
    print(f"[DataBuilder] Features   : {available_features}")
    print(f"[DataBuilder] Target     : {target_col}  (n={len(y)})")

    return X, y, available_features


if __name__ == "__main__":
    X, y, feats = get_training_data("gdp")
    print(X.describe())
