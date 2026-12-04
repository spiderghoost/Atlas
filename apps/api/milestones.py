"""
ATLAS Milestone Feature Registry (60% / 80% / 100%)
===================================================
Maps every single Functional Requirement (FR-01 .. FR-26) from ATLAS_Features_v2.txt
to its official delivery milestone so 60%, 80%, and 100% builds enforce exact scope
across both backend API endpoints and frontend navigation.
"""
from django.conf import settings
from ninja.errors import HttpError

FEATURE_MILESTONES = {
    # 60% Core Platform (8 features)
    "FR-01": {"milestone": 60, "name": "60-Second Start & Guest Mode", "area": "A"},
    "FR-02": {"milestone": 60, "name": "Arabic-First Bilingual App", "area": "A"},
    "FR-03": {"milestone": 60, "name": "PocketRipple News Feed (60% basic -> 80% full 6-stage AI)", "area": "B", "upgrade_milestone": 80},
    "FR-04": {"milestone": 60, "name": "Country-Adaptive Live Bar (FX + 24K/21K Gold/g + Oil + Weather)", "area": "B"},
    "FR-07": {"milestone": 60, "name": "Smart Monthly Basket & Wealth Guard (80% adds Family Mode)", "area": "C", "upgrade_milestone": 80},
    "FR-15": {"milestone": 60, "name": "Global Crisis Risk 3D World Globe & Ranking", "area": "E"},
    "FR-16": {"milestone": 60, "name": "GDP & Inflation Forecast with 90% Range", "area": "E"},
    "FR-17": {"milestone": 60, "name": "'Why This Number?' Local SHAP Explainer & Model Report Card", "area": "E"},
    # 80% Interactive + Telegram (+10 = 18 features)
    "FR-05": {"milestone": 80, "name": "Daily Wallet Brief", "area": "B"},
    "FR-06": {"milestone": 80, "name": "Ask ATLAS Chat + Wallet Dictionary", "area": "B"},
    "FR-08": {"milestone": 80, "name": "My Personal Inflation & Salary-Raise Calculator", "area": "C"},
    "FR-11": {"milestone": 80, "name": "Telegram Wallet Bot (80% text -> 100% voice notes)", "area": "C", "upgrade_milestone": 100},
    "FR-12": {"milestone": 80, "name": "Community Price Reports", "area": "D"},
    "FR-14": {"milestone": 80, "name": "'Buy Now or Wait?' Advisor", "area": "D"},
    "FR-18": {"milestone": 80, "name": "What-If Policy Simulator", "area": "E"},
    "FR-20": {"milestone": 80, "name": "Watchlists & Alerts", "area": "E"},
    "FR-21": {"milestone": 80, "name": "Food & Energy Security Monitor", "area": "E"},
    "FR-26": {"milestone": 80, "name": "Admin Control Panel", "area": "G"},
    # 100% Full Showcase (+8 = 26 features)
    "FR-09": {"milestone": 100, "name": "Savings Protection & Family Survival Runway", "area": "C"},
    "FR-10": {"milestone": 100, "name": "Seasonal Planner (Ramadan, Eid, School, Summer Bills)", "area": "C"},
    "FR-13": {"milestone": 100, "name": "Fair Price Range Checker", "area": "D"},
    "FR-19": {"milestone": 100, "name": "Country Comparison & 'Find Similar Economies'", "area": "E"},
    "FR-22": {"milestone": 100, "name": "Debt Health Check", "area": "E"},
    "FR-23": {"milestone": 100, "name": "Shock Studio & One-Click Country Brief (PDF / CSV)", "area": "E"},
    "FR-24": {"milestone": 100, "name": "Teaching & Simulation Lab", "area": "F"},
    "FR-25": {"milestone": 100, "name": "ATLAS Track Record & 'Was This Useful?'", "area": "G"},
}


def current_milestone() -> int:
    return int(getattr(settings, "ATLAS_MILESTONE", 100))


def is_feature_enabled(fr_code: str) -> bool:
    meta = FEATURE_MILESTONES.get(fr_code)
    if not meta:
        return True
    return current_milestone() >= meta["milestone"]


def require_feature(fr_code: str) -> None:
    meta = FEATURE_MILESTONES.get(fr_code)
    if meta and current_milestone() < meta["milestone"]:
        raise HttpError(
            403,
            f"Feature {fr_code} ({meta['name']}) requires ATLAS {meta['milestone']}% milestone (active build: {current_milestone()}%).",
        )


def get_milestone_summary() -> dict:
    m = current_milestone()
    enabled = [k for k, v in FEATURE_MILESTONES.items() if m >= v["milestone"]]
    locked = [k for k, v in FEATURE_MILESTONES.items() if m < v["milestone"]]
    return {
        "active_milestone": m,
        "enabled_count": len(enabled),
        "total_features": len(FEATURE_MILESTONES),
        "enabled_features": enabled,
        "locked_features": locked,
        "upgrades": {
            "fr03_full_6stage_ai": m >= 80,
            "fr07_family_mode": m >= 80,
            "fr11_voice_notes": m >= 100,
        },
    }
