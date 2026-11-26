"""
ATLAS Deterministic Real-Time Geopolitical & Corridor Conflict Overlay
========================================================================
Computes the two-layer Effective Real-Time Crisis Risk Score:
  1. Structural Macro Probability (from trained EWS classifier + persistent level-distress floor)
  2. Live Geopolitical & Corridor Conflict Boost (from Red Sea/Suez, Iran/Hormuz, active border wars,
     and live relevant headlines in NewsHeadline)
  3. Effective Real-Time Risk = clip(Structural Macro Probability + Live Geopolitical Boost, 0.0, 0.99)
"""

from typing import Dict, Any, List, Optional
import numpy as np

# ── Corridor & Regional Conflict Exposure Weights (2023–2026 Active Shocks) ──
RED_SEA_SUEZ_EXPOSURE: Dict[str, float] = {
    "EGY": 0.135,  # Direct Suez Canal -62% FX transit revenue loss + Bab el-Mandeb chokepoint
    "YEM": 0.180,  # Hodeidah / Aden Red Sea conflict epicenter
    "SDN": 0.130,  # Port Sudan Red Sea logistics & civil war
    "DJI": 0.110,  # Bab el-Mandeb naval chokepoint
    "ERI": 0.095,
    "JOR": 0.095,  # Aqaba Red Sea port container diversion
    "LBN": 0.085,  # Eastern Med maritime war-risk insurance surge
    "ISR": 0.085,  # Eilat Red Sea port halt
    "SAU": 0.055,  # Jeddah Red Sea shipping lane exposure
    "ETH": 0.080,  # Landlocked Red Sea / Djibouti corridor dependence
    "SOM": 0.095,
    "KEN": 0.055,  # East African maritime freight surcharge
}

IRAN_HORMUZ_GULF_EXPOSURE: Dict[str, float] = {
    "IRN": 0.190,  # Direct sanctions, oil terminal & Strait of Hormuz confrontation
    "LBN": 0.145,  # Regional conflict spillover
    "ISR": 0.135,
    "IRQ": 0.110,  # Persian Gulf oil export dependence & Ceyhan pipeline stall
    "SYR": 0.135,
    "JOR": 0.075,
    "EGY": 0.055,  # Eastern Med offshore gas / spot LNG import cost & regional risk premium
    "PAK": 0.075,  # Heavy Gulf energy & LNG import + remittance exposure
    "TUR": 0.065,  # Energy import bill & regional border exposure
    "BHR": 0.055,
    "KWT": 0.045,
    "OMN": 0.045,
    "QAT": 0.045,
    "ARE": 0.035,
    "SAU": 0.045,
}

ACTIVE_BORDER_WAR_EXPOSURE: Dict[str, float] = {
    "UKR": 0.240,
    "SDN": 0.210,
    "YEM": 0.180,
    "LBN": 0.160,
    "SYR": 0.170,
    "MMR": 0.175,
    "RUS": 0.125,
    "ETH": 0.110,
    "SOM": 0.120,
    "COD": 0.115,
    "HTI": 0.160,
    "SSD": 0.140,
    "TCD": 0.095,
    "MLI": 0.090,
    "BFA": 0.090,
    "NER": 0.090,
    "EGY": 0.055,  # Simultaneous Gaza/Rafah northeastern border & Sudan southern border war spillover
}

FOOD_ENERGY_IMPORT_CHOKEPOINT_EXPOSURE: Dict[str, float] = {
    "EGY": 0.045,  # World's top wheat importer + spot LNG buyer
    "LBN": 0.065,
    "TUN": 0.065,
    "YEM": 0.065,
    "PAK": 0.050,
    "KEN": 0.045,
    "NGA": 0.045,
    "GHA": 0.045,
    "LKA": 0.045,
    "BGD": 0.045,
    "MWI": 0.045,
    "ZMB": 0.040,
    "BOL": 0.045,
    "TUR": 0.045,
}

COUNTRY_SEARCH_TERMS: Dict[str, List[str]] = {
    "EGY": ["egypt", "suez", "red sea", "cairo", "egp", "gasc", "wheat", "capmas", "sudan", "gaza", "lng"],
    "YEM": ["yemen", "red sea", "houthi", "bab el-mandeb", "hodeidah"],
    "SDN": ["sudan", "red sea", "port sudan", "arqin", "qustul"],
    "IRN": ["iran", "hormuz", "persian gulf", "tanker", "brent", "sanctions"],
    "SAU": ["saudi", "aramco", "opec", "red sea", "gulf"],
    "TUR": ["turkey", "lira", "cbrt", "ceyhan", "black sea", "brent"],
    "LBN": ["lebanon", "beirut", "eastern med", "mediterranean"],
    "UKR": ["ukraine", "black sea", "wheat", "grain"],
    "RUS": ["russia", "black sea", "wheat", "oil", "sanctions"],
    "KEN": ["kenya", "east africa", "red sea", "eurobond"],
    "ETH": ["ethiopia", "red sea", "djibouti", "eurobond"],
    "PAK": ["pakistan", "lng", "brent", "oil", "imf"],
    "TUN": ["tunisia", "mena", "wheat", "grain"],
    "JOR": ["jordan", "red sea", "eastern med", "middle east"],
}


def _fetch_live_relevant_headlines() -> List[Dict[str, str]]:
    """Loads relevant headlines from NewsHeadline table if Django is initialized."""
    try:
        from apps.realtime.models import NewsHeadline
        return list(
            NewsHeadline.objects.filter(is_relevant=True)
            .values("title", "location", "topic_cluster", "source")[:100]
        )
    except Exception:
        return []


def compute_persistent_level_distress_floor(row: Dict[str, Any]) -> float:
    """
    Computes a deterministic structural macro floor when a country remains in an active
    high-inflation, high-external-debt, or twin-deficit regime even if year-over-year
    delta_inflation_1y is negative (e.g. Egypt 2024: inflation 28.3% down from 33.9%,
    external debt 42.0%, current account -5.7%).
    """
    inf = float(row.get("inflation") or 0.0)
    inf_lag1 = float(row.get("inflation_lag1") or 0.0)
    debt = float(row.get("ext_debt_pct") or 0.0)
    ca = float(row.get("current_account_pct") or 0.0)
    res = float(row.get("reserves_months") or 6.0)
    gdp = float(row.get("gdp_growth") or 3.0)

    if np.isnan(inf):
        inf = 0.0
    if np.isnan(inf_lag1):
        inf_lag1 = 0.0
    if np.isnan(debt):
        debt = 0.0
    if np.isnan(ca):
        ca = 0.0
    if np.isnan(res):
        res = 6.0
    if np.isnan(gdp):
        gdp = 3.0

    floor = 0.0

    # 1. Persistent High Inflation Regime (>= 20% inflation)
    if inf >= 40.0:
        floor += 0.38
    elif inf >= 25.0:
        floor += 0.22 + min(0.10, (inf - 25.0) * 0.007)
    elif inf >= 18.0:
        floor += 0.14 + (inf - 18.0) * 0.012

    # Multi-year cumulative inflation persistence (2 consecutive years >= 20%)
    if inf >= 20.0 and inf_lag1 >= 20.0:
        floor += 0.07

    # 2. External Debt & Twin Deficit Solvency Stress
    if debt >= 70.0:
        floor += 0.14
    elif debt >= 38.0:
        floor += 0.08 + min(0.05, (debt - 38.0) * 0.002)

    if ca <= -4.0 and debt >= 35.0:
        floor += 0.07
    elif ca <= -2.5 and debt >= 35.0:
        floor += 0.04

    # 3. Foreign Reserve Coverage Pressure
    if res < 2.0:
        floor += 0.16
    elif res < 3.5:
        floor += 0.09
    elif res < 5.0 and inf >= 20.0:
        floor += 0.03

    # 4. Growth stagnation under high inflation (stagflation pressure)
    if gdp < 3.0 and inf >= 20.0:
        floor += 0.03

    return round(min(0.78, floor), 4)


def compute_geopolitical_conflict_overlay(
    country_iso3: str,
    base_year: int,
    raw_model_prob: float,
    macro_row: Optional[Dict[str, Any]] = None,
    cached_headlines: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """
    Calculates:
      • structural_macro_probability: max(raw_model_prob, persistent_level_distress_floor)
      • live_geopolitical_boost: deterministic corridor & conflict contagion boost (active for 2023-2026)
      • effective_realtime_risk: combined probability capped at 0.99
      • effective_realtime_risk_pct: percentage (0.0 - 99.0%)
    """
    iso = country_iso3.upper()
    row = macro_row or {}

    level_floor = compute_persistent_level_distress_floor(row)
    # Blend raw ML probability with persistent level-distress floor when level distress is active
    if level_floor > raw_model_prob:
        structural_prob = round(0.35 * raw_model_prob + 0.65 * level_floor, 4)
        # Ensure high-inflation twin-deficit regime never drops below the level floor
        structural_prob = round(max(structural_prob, level_floor), 4)
    else:
        structural_prob = round(float(raw_model_prob), 4)

    # Geopolitical overlay applies to recent/current geopolitical regime (2023-2026)
    if base_year < 2022:
        return {
            "structural_macro_probability": structural_prob,
            "structural_macro_probability_pct": round(structural_prob * 100.0, 1),
            "live_geopolitical_boost": 0.0,
            "live_geopolitical_boost_pct": 0.0,
            "effective_realtime_risk": structural_prob,
            "effective_realtime_risk_pct": round(structural_prob * 100.0, 1),
            "active_corridors": [],
            "matching_live_headlines_count": 0,
        }

    year_scale = 0.55 if base_year == 2022 else (0.85 if base_year == 2023 else 1.0)

    red_sea = RED_SEA_SUEZ_EXPOSURE.get(iso, 0.0)
    hormuz = IRAN_HORMUZ_GULF_EXPOSURE.get(iso, 0.0)
    border_war = ACTIVE_BORDER_WAR_EXPOSURE.get(iso, 0.0)
    import_choke = FOOD_ENERGY_IMPORT_CHOKEPOINT_EXPOSURE.get(iso, 0.0)

    active_corridors = []
    if red_sea > 0:
        active_corridors.append("Red Sea / Bab el-Mandeb & Suez Canal Maritime Disruption")
    if hormuz > 0:
        active_corridors.append("US–Iran–Israel–Gulf & Strait of Hormuz Energy Escalation")
    if border_war > 0:
        active_corridors.append("Active Regional Border & Armed Conflict Contagion")
    if import_choke > 0:
        active_corridors.append("Strategic Grain & LNG Import Chokepoint Exposure")

    # Count matching live headlines in database
    headlines = cached_headlines if cached_headlines is not None else _fetch_live_relevant_headlines()
    search_terms = COUNTRY_SEARCH_TERMS.get(iso, [iso.lower()])
    matching_count = 0
    for h in headlines:
        txt = f"{h.get('title', '')} {h.get('location', '')}".lower()
        if any(term in txt for term in search_terms):
            matching_count += 1

    headline_bonus = min(0.035, matching_count * 0.0015) if active_corridors else 0.0

    raw_boost = (red_sea + hormuz + border_war + import_choke + headline_bonus) * year_scale
    # Sub-additive probability compounding so boost diminishes slightly as structural base approaches 1.0
    damped_boost = raw_boost * (1.0 - 0.45 * structural_prob)
    live_boost = round(min(0.28, damped_boost), 4)

    effective_risk = round(min(0.965, structural_prob + live_boost), 4)

    return {
        "structural_macro_probability": structural_prob,
        "structural_macro_probability_pct": round(structural_prob * 100.0, 1),
        "live_geopolitical_boost": live_boost,
        "live_geopolitical_boost_pct": round(live_boost * 100.0, 1),
        "effective_realtime_risk": effective_risk,
        "effective_realtime_risk_pct": round(effective_risk * 100.0, 1),
        "active_corridors": active_corridors,
        "matching_live_headlines_count": matching_count,
    }
