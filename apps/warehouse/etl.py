import json
from pathlib import Path
from typing import Dict, Any, List, Optional
import requests
import polars as pl
from django.conf import settings
from apps.warehouse.models import Country, IndicatorMetadata, MacroObservation

WORLD_BANK_BASE_URL = "http://api.worldbank.org/v2"

# Key core indicators across the 8 macro dimensions required by ATLAS
CORE_INDICATORS = [
    {
        "indicator_code": "NY.GDP.MKTP.KD.ZG",
        "name": "GDP Growth (Annual %)",
        "category": "economy",
        "source": "WDI",
        "unit": "%",
        "periodicity": "Annual",
        "description": "Annual percentage growth rate of GDP at market prices based on constant local currency."
    },
    {
        "indicator_code": "FP.CPI.TOTL.ZG",
        "name": "Inflation, Consumer Prices (Annual %)",
        "category": "inflation",
        "source": "WDI",
        "unit": "%",
        "periodicity": "Annual",
        "description": "Inflation as measured by the consumer price index reflects the annual percentage change in the cost to the average consumer."
    },
    {
        "indicator_code": "DT.DOD.DECT.GN.ZS",
        "name": "External Debt Stocks (% of GNI)",
        "category": "debt",
        "source": "WDI",
        "unit": "% of GNI",
        "periodicity": "Annual",
        "description": "Total external debt stocks to gross national income. Indicator of long-term external solvency."
    },
    {
        "indicator_code": "BN.CAB.XOKA.GD.ZS",
        "name": "Current Account Balance (% of GDP)",
        "category": "trade",
        "source": "WDI",
        "unit": "% of GDP",
        "periodicity": "Annual",
        "description": "Current account balance is the sum of net exports of goods and services, net primary income, and net secondary income."
    },
    {
        "indicator_code": "FI.RES.TOTL.MO",
        "name": "Total Reserves in Months of Imports",
        "category": "debt",
        "source": "WDI",
        "unit": "Months",
        "periodicity": "Annual",
        "description": "Total reserves comprise holdings of monetary gold, SDRs, and reserve position in the IMF, measured in months of imports."
    },
    {
        "indicator_code": "AG.PRD.FOOD.XD",
        "name": "Food Production Index (2014-2016 = 100)",
        "category": "food_energy",
        "source": "WDI",
        "unit": "Index",
        "periodicity": "Annual",
        "description": "Food production index covers food crops that are considered edible and that contain nutrients."
    },
    {
        "indicator_code": "SI.POV.DDAY",
        "name": "Poverty Headcount Ratio at $2.15 a Day (2017 PPP) (% of population)",
        "category": "social",
        "source": "WDI",
        "unit": "%",
        "periodicity": "Annual",
        "description": "Percentage of the population living on less than $2.15 a day at 2017 international prices."
    },
    {
        "indicator_code": "NY.GNP.PCAP.KD.ZG",
        "name": "GNI per Capita Growth (Annual %)",
        "category": "economy",
        "source": "WDI",
        "unit": "%",
        "periodicity": "Annual",
        "description": "Annual percentage growth rate of GNI per capita based on constant local currency."
    },
]


def seed_indicators() -> int:
    """Populates master IndicatorMetadata table with the core ATLAS indicator set."""
    created_count = 0
    for meta in CORE_INDICATORS:
        _, created = IndicatorMetadata.objects.update_or_create(
            indicator_code=meta["indicator_code"],
            defaults={
                "name": meta["name"],
                "category": meta["category"],
                "source": meta["source"],
                "unit": meta["unit"],
                "periodicity": meta["periodicity"],
                "description": meta["description"],
                "quality_score": 1.0,
            }
        )
        if created:
            created_count += 1
    return created_count


CSV_INDICATOR_MAP = {
    "NY.GDP.MKTP.KD.ZG": "gdp_growth_pct",
    "FP.CPI.TOTL.ZG": "inflation_rate_cpi_pct",
    "DT.DOD.DECT.GN.ZS": "external_debt_pct_gni",
    "BN.CAB.XOKA.GD.ZS": "current_account_pct_gdp",
    "FI.RES.TOTL.MO": "foreign_reserves_months_imports",
    "NY.GNP.PCAP.KD.ZG": "gni_per_capita_growth_pct",
}


def seed_countries_from_local_csv() -> int:
    """Seeds/updates countries from data/atlas_macroeconomic_database_2000_2024.csv."""
    csv_path = settings.DATA_DIR / "atlas_macroeconomic_database_2000_2024.csv"
    if not csv_path.exists():
        return 0
    df = pl.read_csv(csv_path)
    unique_c = df.select(["country_code", "country_name", "region", "income_group"]).unique(subset=["country_code"])
    created_count = 0
    for row in unique_c.iter_rows(named=True):
        iso3 = (row["country_code"] or "").strip().upper()
        if not iso3 or len(iso3) != 3:
            continue
        _, created = Country.objects.update_or_create(
            iso3=iso3,
            defaults={
                "name": (row["country_name"] or iso3).strip(),
                "region": (row["region"] or "").strip(),
                "income_group": (row["income_group"] or "").strip(),
            }
        )
        if created:
            created_count += 1
    return created_count


def fetch_and_seed_countries() -> int:
    """
    Fetches global sovereign country metadata from the World Bank API,
    caching raw payload to data/raw/countries_wb.json and loading Country records.
    Falls back to data/atlas_macroeconomic_database_2000_2024.csv if offline.
    """
    created_count = seed_countries_from_local_csv()
    try:
        url = f"{WORLD_BANK_BASE_URL}/country?format=json&per_page=350"
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        payload = resp.json()

        raw_cache_path = settings.RAW_DATA_DIR / "countries_wb.json"
        with open(raw_cache_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)

        data_entries = payload[1] if len(payload) > 1 else []

        for item in data_entries:
            iso3 = item.get("id", "").strip().upper()
            if not iso3 or len(iso3) != 3:
                continue

            region_info = item.get("region", {})
            region_name = region_info.get("value", "") if isinstance(region_info, dict) else ""
            if region_name == "Aggregates":
                continue  # Prioritize sovereign states

            income_info = item.get("incomeLevel", {})
            income_name = income_info.get("value", "") if isinstance(income_info, dict) else ""

            lat = None
            lon = None
            try:
                if item.get("latitude"):
                    lat = float(item["latitude"])
                if item.get("longitude"):
                    lon = float(item["longitude"])
            except ValueError:
                pass

            _, created = Country.objects.update_or_create(
                iso3=iso3,
                defaults={
                    "iso2": item.get("iso2Code", "").strip().upper(),
                    "name": item.get("name", "").strip(),
                    "region": region_name,
                    "income_group": income_name,
                    "capital": item.get("capitalCity", "").strip(),
                    "latitude": lat,
                    "longitude": lon,
                }
            )
            if created:
                created_count += 1
    except Exception:
        if Country.objects.count() == 0:
            raise
    return Country.objects.count()


def fetch_wdi_observations(indicator_code: str, start_year: int = 1995, end_year: int = 2026) -> int:
    """
    Fetches historical macro observations for a given indicator across all countries
    from the World Bank API (or local parquet/CSV cache), uses Polars for validation,
    caches to Parquet, and upserts to database.
    """
    records = []
    cache_path = settings.RAW_DATA_DIR / f"{indicator_code}.parquet"

    try:
        url = f"{WORLD_BANK_BASE_URL}/country/all/indicator/{indicator_code}?date={start_year}:{end_year}&format=json&per_page=15000"
        resp = requests.get(url, timeout=20)
        resp.raise_for_status()
        payload = resp.json()

        if len(payload) >= 2 and payload[1]:
            for row in payload[1]:
                country_id = row.get("countryiso3code", "").strip().upper()
                val = row.get("value")
                date_str = row.get("date")
                if country_id and val is not None and date_str:
                    try:
                        yr = int(date_str)
                        records.append({
                            "country_id": country_id,
                            "year": yr,
                            "value": float(val)
                        })
                    except (ValueError, TypeError):
                        continue
    except Exception:
        records = []

    df = None
    if records:
        df = pl.DataFrame(records)
        df.write_parquet(cache_path)
    elif cache_path.exists():
        df = pl.read_parquet(cache_path)
    else:
        csv_path = settings.DATA_DIR / "atlas_macroeconomic_database_2000_2024.csv"
        csv_col = CSV_INDICATOR_MAP.get(indicator_code)
        if csv_path.exists() and csv_col:
            raw_csv = pl.read_csv(csv_path)
            if csv_col in raw_csv.columns:
                df = (
                    raw_csv
                    .select([
                        pl.col("country_code").alias("country_id"),
                        pl.col("year").cast(pl.Int64),
                        pl.col(csv_col).cast(pl.Float64).alias("value"),
                    ])
                    .drop_nulls(subset=["value"])
                )
                df.write_parquet(cache_path)

    if df is None or df.is_empty():
        return 0

    # Filter to countries present in the Country table
    existing_countries = set(Country.objects.values_list('iso3', flat=True))
    valid_rows = df.filter(pl.col("country_id").is_in(existing_countries))

    indicator_obj = IndicatorMetadata.objects.get(indicator_code=indicator_code)

    # Bulk upsert observations
    obs_to_create = []
    existing_keys = set(
        MacroObservation.objects.filter(indicator=indicator_obj)
        .values_list('country_id', 'year')
    )

    for row in valid_rows.iter_rows(named=True):
        key = (row["country_id"], int(row["year"]))
        if key not in existing_keys and row["value"] is not None:
            existing_keys.add(key)
            obs_to_create.append(
                MacroObservation(
                    country_id=row["country_id"],
                    indicator=indicator_obj,
                    year=int(row["year"]),
                    value=float(row["value"]),
                    source="WDI",
                    is_imputed=False
                )
            )

    MacroObservation.objects.bulk_create(obs_to_create, batch_size=2000)
    return len(obs_to_create)


def sync_world_bank_latest_releases(
    indicators: Optional[List[str]] = None,
    min_year: int = 2025,
    max_year: Optional[int] = None,
    seed_observations: Optional[List[Dict[str, Any]]] = None,
    fetch_remote: bool = True,
) -> Dict[str, Any]:
    """
    Ingests newer official World Bank WDI observations (e.g., 2025+) directly into the
    ATLAS MacroObservation warehouse table and returns an exact rollback snapshot so
    any automated or admin-triggered sync can be cleanly reverted in one click.
    """
    from datetime import datetime, timezone as dt_tz
    from django.db import transaction

    seed_indicators()
    target_max = max_year or max(min_year, datetime.now(dt_tz.utc).year)
    target_codes = indicators or [
        "FP.CPI.TOTL.ZG",
        "NY.GDP.MKTP.KD.ZG",
        "BN.CAB.XOKA.GD.ZS",
        "FI.RES.TOTL.MO",
        "DT.DOD.DECT.GN.ZS",
    ]
    existing_countries = set(Country.objects.values_list("iso3", flat=True))
    ind_map = {
        im.indicator_code: im
        for im in IndicatorMetadata.objects.filter(indicator_code__in=target_codes)
    }

    # Collect (country_id, indicator_code, year) -> value
    staged: Dict[tuple, float] = {}

    # 1. Include explicit observations already spotted by WebRelease-Scout (guaranteed offline/test deterministic)
    for row in (seed_observations or []):
        try:
            iso = str(row.get("iso3") or row.get("country_id") or "").strip().upper()
            code = str(row.get("indicator_code") or "FP.CPI.TOTL.ZG").strip()
            yr = int(row.get("year") or 0)
            val = float(row.get("value"))
            if iso in existing_countries and code in ind_map and yr >= min_year:
                staged[(iso, code, yr)] = round(val, 4)
        except (TypeError, ValueError):
            continue

    # 2. Pull full official global release from World Bank API v2 across all tracked countries
    remote_fetched = 0
    if fetch_remote:
        for code in target_codes:
            if code not in ind_map:
                continue
            try:
                url = (
                    f"https://api.worldbank.org/v2/country/all/indicator/{code}"
                    f"?date={min_year}:{target_max}&format=json&per_page=10000"
                )
                resp = requests.get(url, timeout=15)
                if resp.status_code != 200:
                    continue
                payload = resp.json()
                rows = payload[1] if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list) else []
                for row in rows:
                    iso = str(row.get("countryiso3code") or "").strip().upper()
                    val = row.get("value")
                    yr_raw = row.get("date")
                    if iso in existing_countries and val is not None and yr_raw:
                        try:
                            yr = int(yr_raw)
                            if yr >= min_year:
                                staged[(iso, code, yr)] = round(float(val), 4)
                                remote_fetched += 1
                        except (TypeError, ValueError):
                            continue
            except Exception:
                continue

    created_ids: List[int] = []
    updated_prev: List[Dict[str, Any]] = []
    affected_isos = set()
    affected_years = set()

    with transaction.atomic():
        for (iso, code, yr), new_val in sorted(staged.items()):
            ind_obj = ind_map[code]
            existing = MacroObservation.objects.filter(
                country_id=iso, indicator=ind_obj, year=yr
            ).first()
            if existing is None:
                created = MacroObservation.objects.create(
                    country_id=iso,
                    indicator=ind_obj,
                    year=yr,
                    value=new_val,
                    source="WDI_WB_API",
                    is_imputed=False,
                )
                created_ids.append(created.id)
                affected_isos.add(iso)
                affected_years.add(yr)
            else:
                old_val = existing.value
                if old_val is None or abs(float(old_val) - new_val) > 1e-4 or existing.is_imputed:
                    updated_prev.append({
                        "id": existing.id,
                        "old_value": old_val,
                        "old_source": existing.source,
                        "old_is_imputed": existing.is_imputed,
                    })
                    existing.value = new_val
                    existing.source = "WDI_WB_API"
                    existing.is_imputed = False
                    existing.save(update_fields=["value", "source", "is_imputed", "updated_at"])
                    affected_isos.add(iso)
                    affected_years.add(yr)

    return {
        "created_count": len(created_ids),
        "updated_count": len(updated_prev),
        "remote_rows_seen": remote_fetched,
        "affected_countries": sorted(affected_isos),
        "affected_years": sorted(affected_years),
        "rollback_snapshot": {
            "kind": "world_bank_sync",
            "created_observation_ids": created_ids,
            "updated_observations": updated_prev,
        },
    }


def rollback_world_bank_sync(snapshot: Dict[str, Any]) -> Dict[str, int]:
    """Reverts a prior sync_world_bank_latest_releases() operation cleanly inside a single DB transaction."""
    from django.db import transaction

    created_ids = list(snapshot.get("created_observation_ids") or [])
    updated_prev = list(snapshot.get("updated_observations") or [])
    deleted_cnt = 0
    restored_cnt = 0

    with transaction.atomic():
        if created_ids:
            deleted_cnt, _ = MacroObservation.objects.filter(id__in=created_ids).delete()
        for item in updated_prev:
            obs = MacroObservation.objects.filter(id=item.get("id")).first()
            if obs:
                obs.value = item.get("old_value")
                obs.source = item.get("old_source") or "WDI"
                obs.is_imputed = bool(item.get("old_is_imputed", False))
                obs.save(update_fields=["value", "source", "is_imputed", "updated_at"])
                restored_cnt += 1

    return {"deleted": deleted_cnt, "restored": restored_cnt}

