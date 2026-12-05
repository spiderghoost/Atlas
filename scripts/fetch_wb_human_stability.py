"""
Fetch official World Bank WDI & WGI Human-Reality & Stability Indicators (2000-2026)
for all 217+ countries and save to D:/graduation/Atlas/data/wb_human_stability_indicators.json.

Official indicators fetched:
  - PV.EST         : Political Stability & Absence of Violence/Terrorism (WGI, -2.5 to +2.5)
  - SL.UEM.1524.ZS : Youth Unemployment (% of labor force ages 15-24, ILO modeled)
  - SI.POV.UMIC    : Poverty headcount ratio at $6.85/day (2017 PPP, % of population)
  - SI.POV.LMIC    : Poverty headcount ratio at $3.65/day (2017 PPP, % of population)
  - SI.POV.GINI    : Gini inequality index (0-100)
"""
import json
from datetime import datetime, timezone
from pathlib import Path
import requests

OUT_PATH = Path(r"D:\graduation\Atlas\data\wb_human_stability_indicators.json")

INDICATORS = {
    "political_stability": ("GOV_WGI_PV.EST", "2000:2024", "&source=3"),
    "battle_deaths": ("VC.BTL.DETH", "2000:2024", ""),
    "youth_unemployment_pct": ("SL.UEM.1524.ZS", "2000:2025", ""),
    "vulnerable_employment_pct": ("SL.EMP.VULN.ZS", "2010:2025", ""),
    "poverty_685_pct": ("SI.POV.UMIC", "2010:2025", ""),
    "poverty_365_pct": ("SI.POV.LMIC", "2010:2025", ""),
    "gini_index": ("SI.POV.GINI", "2010:2025", ""),
    "undernourishment_pct": ("SN.ITK.DEFC.ZS", "2010:2025", ""),
}


def fetch_indicator(code: str, date_range: str, extra_q: str = ""):
    series = {}  # iso3 -> {year: value}
    latest = {}  # iso3 -> {"year": int, "value": float}
    page = 1
    while True:
        url = (
            f"https://api.worldbank.org/v2/country/all/indicator/{code}"
            f"?format=json&per_page=10000&date={date_range}&page={page}{extra_q}"
        )
        payload = None
        for attempt in range(3):
            try:
                r = requests.get(url, timeout=45)
                r.raise_for_status()
                payload = r.json()
                break
            except Exception as exc:
                if attempt == 2:
                    print(f"  [warn] {code} page {page} failed after 3 attempts: {exc}")
                    return latest, series
        if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
            break
        meta, rows = payload[0], payload[1]
        for row in rows:
            iso = (row.get("countryiso3code") or "").upper().strip()
            val = row.get("value")
            yr = row.get("date")
            if len(iso) != 3 or val is None or not yr:
                continue
            try:
                yi = int(yr)
                vf = round(float(val), 3)
            except (TypeError, ValueError):
                continue
            series.setdefault(iso, {})[str(yi)] = vf
            if iso not in latest or yi > latest[iso]["year"]:
                latest[iso] = {"year": yi, "value": vf}
        total_pages = int(meta.get("pages", 1) or 1)
        if page >= total_pages:
            break
        page += 1
    return latest, series


def main():
    out_latest = {}
    out_series = {}
    for key, (code, dr, extra_q) in INDICATORS.items():
        print(f"Fetching {code} ({key})...")
        lat, ser = fetch_indicator(code, dr, extra_q)
        out_latest[key] = lat
        # Keep full annual series for political_stability, battle_deaths, and youth_unemployment_pct (used in 2000-2026 slider!)
        if key in ("political_stability", "battle_deaths", "youth_unemployment_pct"):
            out_series[key] = ser
        print(f"  -> {len(lat)} economies loaded")

    payload = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": "World Bank Open Data API (WDI + Worldwide Governance Indicators)",
        "indicators": {k: v[0] for k, v in INDICATORS.items()},
        "latest": out_latest,
        "series": out_series,
    }
    OUT_PATH.write_text(json.dumps(payload, indent=None), encoding="utf-8")
    print(f"Saved {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes)")

    # Print quick spot check
    for iso in ("IND", "PAK", "EGY", "ARE", "SAU", "USA", "NGA", "MEX", "ZAF", "JOR", "UKR"):
        row = {k: (out_latest[k].get(iso) or {}).get("value") for k in INDICATORS}
        print(f"  {iso}: {row}")


if __name__ == "__main__":
    main()
