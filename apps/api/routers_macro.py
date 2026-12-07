"""
Country Intelligence & Macro Layer Endpoints (Analyst / Policymaker)
Covers: FR-15 (3D World Globe), FR-16 (GDP/CPI 90% Fan Chart), FR-17 (Local SHAP & Model Cards),
        FR-18 (What-If Simulator), FR-19 (Compare & Similar Economies), FR-20 (Watchlists & Alerts),
        FR-21 (Food & Energy Security Monitor), FR-22 (Debt Health Check), FR-23 (Shock Studio & CSV/Brief).
"""
import csv
import io
from typing import List, Optional
from django.http import HttpResponse
from django.utils import timezone as dj_tz
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.warehouse.models import Country, IndicatorMetadata, MacroObservation, Watchlist, AlertRule, AlertHistory
from apps.platform_core.auth import require_roles, get_authenticated_user
from apps.api.milestones import require_feature
from apps.api.services.v2_engines import (
    get_globe_risk_dataset,
    get_country_latest_macro,
    get_country_citizen_stories,
    submit_citizen_story,
    run_what_if_simulation,
    find_similar_economies,
    compute_food_energy_monitor,
    compute_debt_health_check,
    run_shock_studio,
)
from src.early_warning.chronic_hardship import load_globe_history_2000_2026, load_chronic_dossiers, fetch_or_load_imf_weo
from src.early_warning.inference import get_country_crisis_risk, get_crisis_shap_explanation, get_early_warning_model_card
from src.nowcasting.inference import (
    get_active_calendar_years,
    get_country_forecast,
    get_country_multi_year_forecast,
    get_shap_explanation,
    get_model_card,
)

macro_router = Router(tags=["Country Intelligence & 3D Globe (FR-15..FR-23)"])


# ── FR-15: 3D World Globe Risk Dataset + 2000–2026 Time Slider & Voices From Inside ──
@macro_router.get("/globe/risk-data")
def get_globe_data(request):
    """Returns all 222 economies with 3-layer risk (Onset, Chronic 2000-2026, Voices From Inside), local SHAP, timelines & live news."""
    require_feature("FR-15")
    return get_globe_risk_dataset()


@macro_router.get("/globe/history-2000-2026")
def get_globe_history(request):
    """Returns compact 2000–2026 annual Chronic Hardship scores across all 222 economies for the 3D Globe Time Slider."""
    require_feature("FR-15")
    hist = load_globe_history_2000_2026()
    meta = load_chronic_dossiers().get("metadata", {})
    return {
        "years": hist.get("years", list(range(2000, 2027))),
        "by_year": hist.get("by_year", {}),
        "validation": meta,
    }


class CitizenStoryIn(Schema):
    city: str = ""
    reporter_name: str = ""
    pain_category: str = "food_prices"
    stress_level: int = 3
    story: str


@macro_router.get("/macro/country/{country_iso3}/stories")
def get_country_stories_endpoint(request, country_iso3: str):
    """Returns real resident Voices From Inside stories + 2000–2026 country timeline dossier."""
    require_feature("FR-15")
    return get_country_citizen_stories(country_iso3)


@macro_router.post("/macro/country/{country_iso3}/stories")
def submit_country_story_endpoint(request, country_iso3: str, payload: CitizenStoryIn):
    """Allows residents inside any country to submit a lived-experience economic stress report."""
    require_feature("FR-15")
    user = get_authenticated_user(request)
    try:
        return submit_citizen_story(
            country_iso3=country_iso3,
            pain_category=payload.pain_category,
            stress_level=payload.stress_level,
            story=payload.story,
            city=payload.city,
            reporter_name=payload.reporter_name,
            user=user,
        )
    except ValueError as exc:
        raise HttpError(400, str(exc))


# ── FR-16: Historical Series (through 2026 Now) + Recursive 2027 & 2028 90% Fan Chart ──
@macro_router.get("/nowcast/history/{country_iso3}")
def get_nowcast_history(request, country_iso3: str):
    require_feature("FR-16")
    iso = country_iso3.upper()
    yrs = get_active_calendar_years()
    cur_yr, next_yr, yr_after = yrs["current_year"], yrs["next_year"], yrs["year_after"]

    c = Country.objects.filter(iso3=iso).first()
    gdp_wdi = list(
        MacroObservation.objects.filter(country_id=iso, indicator_id="NY.GDP.MKTP.KD.ZG", value__isnull=False)
        .order_by("year")
        .values("year", "value")
    )
    cpi_wdi = list(
        MacroObservation.objects.filter(country_id=iso, indicator_id="FP.CPI.TOTL.ZG", value__isnull=False)
        .order_by("year")
        .values("year", "value")
    )

    # Merge official IMF WEO observed/current-year values up to CURRENT_YEAR (2026) so history never stops at 2024!
    imf_all = fetch_or_load_imf_weo(force_refresh=False)
    imf_gdp_iso = imf_all.get("gdp_growth", {}).get(iso, {})
    imf_cpi_iso = imf_all.get("cpi", {}).get(iso, {})

    gdp_by_year = {int(r["year"]): round(float(r["value"]), 2) for r in gdp_wdi if int(r["year"]) <= cur_yr}
    cpi_by_year = {int(r["year"]): round(float(r["value"]), 2) for r in cpi_wdi if int(r["year"]) <= cur_yr}
    for yr_i in range(2000, cur_yr + 1):
        ys = str(yr_i)
        if yr_i not in gdp_by_year and imf_gdp_iso.get(ys) is not None:
            gdp_by_year[yr_i] = round(float(imf_gdp_iso[ys]), 2)
        if yr_i not in cpi_by_year and imf_cpi_iso.get(ys) is not None:
            cpi_by_year[yr_i] = round(float(imf_cpi_iso[ys]), 2)

    gdp_hist_out = [{"year": y, "value": gdp_by_year[y], "is_current_year": (y == cur_yr)} for y in sorted(gdp_by_year)]
    cpi_hist_out = [{"year": y, "value": cpi_by_year[y], "is_current_year": (y == cur_yr)} for y in sorted(cpi_by_year)]

    gdp_multi = get_country_multi_year_forecast(iso, "gdp")
    cpi_multi = get_country_multi_year_forecast(iso, "cpi")
    gdp_fc = gdp_multi[0] if gdp_multi else get_country_forecast(iso, "gdp")
    cpi_fc = cpi_multi[0] if cpi_multi else get_country_forecast(iso, "cpi")
    gdp_fc_y2 = gdp_multi[1] if len(gdp_multi) > 1 else None
    cpi_fc_y2 = cpi_multi[1] if len(cpi_multi) > 1 else None

    chronic = load_chronic_dossiers().get("countries", {}).get(iso, {})
    imf = chronic.get("imf_latest") or {}

    cur_gdp = gdp_by_year.get(cur_yr, imf.get("gdp_growth_2026", imf.get("gdp_growth_2025")))
    if cur_gdp is None and gdp_hist_out:
        cur_gdp = gdp_hist_out[-1]["value"]
    cur_cpi = cpi_by_year.get(cur_yr, imf.get("cpi_2026", imf.get("cpi_2025")))
    if cur_cpi is None and cpi_hist_out:
        cur_cpi = cpi_hist_out[-1]["value"]

    pred_gdp = round(float(gdp_fc["forecast"]), 1) if (gdp_fc and gdp_fc.get("forecast") is not None) else (round(float(imf["gdp_growth_2027"]), 1) if imf.get("gdp_growth_2027") is not None else None)
    pred_cpi = round(float(cpi_fc["forecast"]), 1) if (cpi_fc and cpi_fc.get("forecast") is not None) else (round(float(imf["cpi_2027"]), 1) if imf.get("cpi_2027") is not None else None)
    pred_gdp_y2 = round(float(gdp_fc_y2["forecast"]), 1) if (gdp_fc_y2 and gdp_fc_y2.get("forecast") is not None) else (round(float(imf["gdp_growth_2028"]), 1) if imf.get("gdp_growth_2028") is not None else None)
    pred_cpi_y2 = round(float(cpi_fc_y2["forecast"]), 1) if (cpi_fc_y2 and cpi_fc_y2.get("forecast") is not None) else (round(float(imf["cpi_2028"]), 1) if imf.get("cpi_2028") is not None else None)

    return {
        "country_iso3": iso,
        "country_name": c.name if c else iso,
        "current_year": cur_yr,
        "forecast_year": next_yr,
        "forecast_year_2": yr_after,
        "forecast_years": [next_yr, yr_after],
        "current_gdp_pct": round(float(cur_gdp), 1) if cur_gdp is not None else None,
        "predicted_gdp_pct": pred_gdp,
        "predicted_gdp_2028_pct": pred_gdp_y2,
        "current_cpi_pct": round(float(cur_cpi), 1) if cur_cpi is not None else None,
        "predicted_cpi_pct": pred_cpi,
        "predicted_cpi_2028_pct": pred_cpi_y2,
        "gdp_history": gdp_hist_out,
        "cpi_history": cpi_hist_out,
        "gdp_forecast": gdp_fc,
        "cpi_forecast": cpi_fc,
        "gdp_forecasts_multi": gdp_multi,
        "cpi_forecasts_multi": cpi_multi,
        "gdp_model_card": get_model_card("gdp"),
        "cpi_model_card": get_model_card("cpi"),
    }


# ── FR-17: "Why This Number?" Local SHAP + Full Model Report Cards ────────────
@macro_router.get("/shap/{country_iso3}")
def get_country_shap_bundle(request, country_iso3: str):
    require_feature("FR-17")
    iso = country_iso3.upper()
    return {
        "country_iso3": iso,
        "crisis_risk": get_country_crisis_risk(iso, "1y"),
        "crisis_local_shap": get_crisis_shap_explanation(iso, "1y"),
        "gdp_local_shap": get_shap_explanation(iso, "gdp"),
        "cpi_local_shap": get_shap_explanation(iso, "cpi"),
        "early_warning_model_card": get_early_warning_model_card("1y"),
        "gdp_model_card": get_model_card("gdp"),
        "cpi_model_card": get_model_card("cpi"),
    }


# ── FR-18: What-If Policy Simulator (80%) ─────────────────────────────────────
class WhatIfIn(Schema):
    country_iso3: str = "EGY"
    reserves_months: float
    inflation: float
    ext_debt_pct: float
    gdp_growth: float
    current_account_pct: float


@macro_router.get("/what-if/baseline/{country_iso3}")
def get_what_if_baseline(request, country_iso3: str):
    require_feature("FR-18")
    iso = country_iso3.upper()
    return {
        "country_iso3": iso,
        "macro": get_country_latest_macro(iso),
        "risk": get_country_crisis_risk(iso, "1y"),
    }


@macro_router.post("/what-if/simulate")
def run_what_if(request, payload: WhatIfIn):
    require_feature("FR-18")
    return run_what_if_simulation(
        country_iso3=payload.country_iso3,
        reserves_months=payload.reserves_months,
        inflation=payload.inflation,
        ext_debt_pct=payload.ext_debt_pct,
        gdp_growth=payload.gdp_growth,
        current_account_pct=payload.current_account_pct,
    )


# ── FR-19: Country Comparison & "Find Similar Economies" (100%) ───────────────
@macro_router.get("/macro/peers/{country_iso3}")
def get_similar_economies(request, country_iso3: str, top_k: int = 5):
    require_feature("FR-19")
    return find_similar_economies(country_iso3, top_k=max(1, min(top_k, 10)))


@macro_router.get("/macro/compare")
def compare_countries(request, countries: str = "EGY,TUR,MAR,KEN"):
    require_feature("FR-19")
    isos = [c.strip().upper() for c in countries.split(",") if c.strip()][:5]
    if len(isos) < 2:
        raise HttpError(400, "Provide 2 to 5 comma-separated ISO3 country codes.")
    rows = []
    for iso in isos:
        c = Country.objects.filter(iso3=iso).first()
        m = get_country_latest_macro(iso)
        r = get_country_crisis_risk(iso, "1y") or {}
        g = get_country_forecast(iso, "gdp") or {}
        cp = get_country_forecast(iso, "cpi") or {}
        rows.append({
            "iso3": iso,
            "name": c.name if c else iso,
            "region": c.region if c else "",
            "effective_risk_pct": r.get("effective_realtime_risk_pct", 0.0),
            "structural_risk_pct": r.get("structural_macro_probability_pct", 0.0),
            "geo_boost_pct": r.get("live_geopolitical_boost_pct", 0.0),
            "risk_tier": r.get("risk_tier", "Low"),
            "gdp_growth": m["gdp_growth"],
            "predicted_gdp_pct": round(float(g["forecast"]), 1) if g.get("forecast") is not None else None,
            "inflation": m["inflation"],
            "predicted_cpi_pct": round(float(cp["forecast"]), 1) if cp.get("forecast") is not None else None,
            "ext_debt_pct": m["ext_debt_pct"],
            "reserves_months": m["reserves_months"],
            "current_account_pct": m["current_account_pct"],
            "gdp_forecast_90": [g.get("lower_90"), g.get("upper_90")] if g else None,
            "cpi_forecast_90": [cp.get("lower_90"), cp.get("upper_90")] if cp else None,
        })
    return {"countries": rows}


# ── FR-20: Watchlists & Alerts (80%, Analyst/Admin RBAC) ──────────────────────
class WatchlistIn(Schema):
    name: str
    description: str = ""
    countries: List[str]


class AlertRuleIn(Schema):
    watchlist_id: Optional[int] = None
    country_iso3: Optional[str] = None
    indicator_code: str = "FI.RES.TOTL.MO"
    operator: str = "LT"  # GT | GTE | LT | LTE
    threshold_value: float = 3.0
    channel: str = "in_app"


@macro_router.get("/watchlists")
def list_watchlists(request):
    require_feature("FR-20")
    user = get_authenticated_user(request)
    qs = Watchlist.objects.prefetch_related("countries", "alerts").all()
    if user:
        profile = getattr(user, "atlas_profile", None)
        if profile and profile.role not in ("admin", "analyst"):
            qs = qs.filter(user=user)
    return {
        "watchlists": [
            {
                "id": w.id,
                "name": w.name,
                "description": w.description,
                "countries": [{"iso3": c.iso3, "name": c.name} for c in w.countries.all()],
                "alert_count": w.alerts.count(),
                "created_at": w.created_at.isoformat(),
            }
            for w in qs
        ]
    }


@macro_router.post("/watchlists")
def create_watchlist(request, payload: WatchlistIn):
    require_feature("FR-20")
    user, _ = require_roles(request, ["analyst", "teacher"])
    wl = Watchlist.objects.create(user=user, name=payload.name.strip(), description=payload.description.strip())
    for iso in payload.countries:
        c = Country.objects.filter(iso3=iso.upper()).first()
        if c:
            wl.countries.add(c)
    return {"id": wl.id, "name": wl.name, "countries": [c.iso3 for c in wl.countries.all()]}


@macro_router.delete("/watchlists/{watchlist_id}")
def delete_watchlist(request, watchlist_id: int):
    require_feature("FR-20")
    require_roles(request, ["analyst"])
    deleted, _ = Watchlist.objects.filter(id=watchlist_id).delete()
    if not deleted:
        raise HttpError(404, "Watchlist not found.")
    return {"status": "deleted", "id": watchlist_id}


@macro_router.get("/alerts/rules")
def list_alert_rules(request):
    require_feature("FR-20")
    rules = AlertRule.objects.select_related("watchlist", "country", "indicator").all()
    history = AlertHistory.objects.select_related("rule", "country", "rule__indicator").all()[:25]
    return {
        "rules": [
            {
                "id": r.id,
                "watchlist": r.watchlist.name if r.watchlist else None,
                "country_iso3": r.country_id,
                "indicator_code": r.indicator_id,
                "indicator_name": r.indicator.name,
                "operator": r.operator,
                "threshold_value": r.threshold_value,
                "channel": r.channel,
                "is_active": r.is_active,
                "last_triggered": r.last_triggered.isoformat() if r.last_triggered else None,
            }
            for r in rules
        ],
        "history": [
            {
                "id": h.id,
                "country_iso3": h.country_id,
                "country_name": h.country.name,
                "indicator_code": h.rule.indicator_id,
                "indicator_value": h.indicator_value,
                "operator": h.rule.operator,
                "threshold_value": h.rule.threshold_value,
                "shap_summary": h.shap_summary,
                "triggered_at": h.triggered_at.isoformat(),
            }
            for h in history
        ],
    }


@macro_router.post("/alerts/rules")
def create_alert_rule(request, payload: AlertRuleIn):
    require_feature("FR-20")
    require_roles(request, ["analyst"])
    ind = IndicatorMetadata.objects.filter(indicator_code=payload.indicator_code).first()
    if not ind:
        raise HttpError(400, f"Unknown indicator_code '{payload.indicator_code}'.")
    wl = Watchlist.objects.filter(id=payload.watchlist_id).first() if payload.watchlist_id else None
    c = Country.objects.filter(iso3=payload.country_iso3.upper()).first() if payload.country_iso3 else None
    rule = AlertRule.objects.create(
        watchlist=wl,
        country=c,
        indicator=ind,
        operator=payload.operator if payload.operator in ("GT", "GTE", "LT", "LTE") else "LT",
        threshold_value=payload.threshold_value,
        channel=payload.channel if payload.channel in ("in_app", "email") else "in_app",
        is_active=True,
    )
    return {"id": rule.id, "indicator_code": rule.indicator_id, "operator": rule.operator, "threshold_value": rule.threshold_value}


@macro_router.post("/alerts/evaluate")
def evaluate_alert_rules(request):
    """Evaluates all active AlertRule thresholds against latest MacroObservation values and logs triggered AlertHistory."""
    require_feature("FR-20")
    require_roles(request, ["analyst"])
    triggered_list = []
    for rule in AlertRule.objects.filter(is_active=True).select_related("watchlist", "country", "indicator"):
        targets = []
        if rule.country:
            targets = [rule.country]
        elif rule.watchlist:
            targets = list(rule.watchlist.countries.all())
        for c in targets:
            obs = (
                MacroObservation.objects.filter(country=c, indicator=rule.indicator, value__isnull=False)
                .order_by("-year")
                .first()
            )
            if not obs or obs.value is None:
                continue
            v = float(obs.value)
            t = float(rule.threshold_value)
            hit = (
                (rule.operator == "GT" and v > t)
                or (rule.operator == "GTE" and v >= t)
                or (rule.operator == "LT" and v < t)
                or (rule.operator == "LTE" and v <= t)
            )
            if hit:
                shap_exp = get_crisis_shap_explanation(c.iso3, "1y") or {}
                top_d = shap_exp.get("drivers", [])[:2]
                shap_txt = (
                    f"{rule.indicator.name} reached {v:.2f} ({rule.operator} {t}). Top SHAP drivers: "
                    + ", ".join(d.get("label", d.get("indicator", "")) for d in top_d)
                )
                ah = AlertHistory.objects.create(rule=rule, country=c, indicator_value=round(v, 2), shap_summary=shap_txt)
                rule.last_triggered = dj_tz.now()
                rule.save(update_fields=["last_triggered"])
                triggered_list.append({"id": ah.id, "country": c.iso3, "value": round(v, 2), "summary": shap_txt})
    return {"evaluated_at": dj_tz.now().isoformat(), "triggered_count": len(triggered_list), "triggered": triggered_list}


# ── FR-21: Food & Energy Security Monitor (80%) ───────────────────────────────
@macro_router.get("/macro/food-energy/{country_iso3}")
def get_food_energy_security(request, country_iso3: str):
    require_feature("FR-21")
    return compute_food_energy_monitor(country_iso3)


# ── FR-22: Debt Health Check (100%) ───────────────────────────────────────────
@macro_router.get("/macro/debt-health/{country_iso3}")
def get_debt_health(request, country_iso3: str):
    require_feature("FR-22")
    return compute_debt_health_check(country_iso3)


# ── FR-23: Shock Studio & One-Click Country Brief CSV (100%) ──────────────────
class ShockStudioIn(Schema):
    country_iso3: str = "EGY"
    shock_type: str = "port_blockade"  # port_blockade | oil_spike | grain_shock | drought_climate | fx_sudden_stop
    severity_pct: float = 30.0


@macro_router.post("/macro/shock-studio")
def shock_studio(request, payload: ShockStudioIn):
    require_feature("FR-23")
    return run_shock_studio(payload.country_iso3, payload.shock_type, payload.severity_pct)


@macro_router.get("/macro/country-brief/{country_iso3}/csv")
def export_country_brief_csv(request, country_iso3: str):
    """FR-23: One-click CSV export of a country's WDI macro history + ATLAS crisis risk & nowcasts."""
    require_feature("FR-23")
    iso = country_iso3.upper()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["country_iso3", "indicator_code", "year", "value", "source", "is_imputed"])
    for o in MacroObservation.objects.filter(country_id=iso).order_by("indicator_id", "year"):
        writer.writerow([o.country_id, o.indicator_id, o.year, o.value, o.source, o.is_imputed])

    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="ATLAS_Country_Brief_{iso}.csv"'
    return resp
