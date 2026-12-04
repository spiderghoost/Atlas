from datetime import datetime, timezone
from typing import List, Optional
from ninja import NinjaAPI, Query
from django.shortcuts import get_object_or_404
from django.db.models import Q

from apps.warehouse.models import Country, IndicatorMetadata, MacroObservation, DataQualityAudit
from apps.realtime.models import NewsHeadline, CommodityLivePrice, WeatherObservation, HistoricalCrisis, AnalysisCache, UserHousehold
from apps.api.schemas import (
    CountrySchema, IndicatorSchema, MacroObservationSchema, DataQualityAuditSchema,
    HeadlineSchema, CommodityPriceSchema, WeatherObservationSchema, HistoricalCrisisSchema,
    HeadlineDetailSchema, HouseholdInputSchema, HouseholdBasketResponseSchema, BasketItemSchema,
    WealthAllocationSchema
)

from apps.api.milestones import get_milestone_summary
from apps.api.routers_auth import auth_router
from apps.api.routers_household import household_router
from apps.api.routers_macro import macro_router
from apps.api.routers_admin_lab import lab_admin_router

api = NinjaAPI(
    title="ATLAS Global Economic Intelligence API",
    version="2.0.0",
    description="Dual-layer Macro & Household Economic Intelligence Platform (26 FRs, RBAC, 3D World Globe, PocketRipple, Teaching Lab)."
)

api.add_router("/auth", auth_router)
api.add_router("", household_router)
api.add_router("", macro_router)
api.add_router("", lab_admin_router)


@api.get("/health", tags=["System"])
def health_check(request):
    return {
        "status": "healthy",
        "service": "ATLAS Backend API v2",
        "milestone": get_milestone_summary()["active_milestone"],
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@api.get("/config/milestone", tags=["System"])
def milestone_config_endpoint(request):
    """Returns active milestone (60/80/100) and enabled FR flags so frontend dynamically adapts."""
    return get_milestone_summary()


# ============================================================================
# MACRO DATA WAREHOUSE ENDPOINTS
# ============================================================================

@api.get("/macro/countries", response=List[CountrySchema], tags=["Macro Warehouse"])
def list_countries(request, region: Optional[str] = None, income_group: Optional[str] = None):
    qs = Country.objects.all()
    if region:
        qs = qs.filter(region__icontains=region)
    if income_group:
        qs = qs.filter(income_group__icontains=income_group)
    return [
        CountrySchema(
            iso3=c.iso3, iso2=c.iso2, name=c.name, region=c.region,
            income_group=c.income_group, capital=c.capital,
            latitude=c.latitude, longitude=c.longitude
        ) for c in qs
    ]


@api.get("/macro/indicators", response=List[IndicatorSchema], tags=["Macro Warehouse"])
def list_indicators(request, category: Optional[str] = None, search: Optional[str] = None):
    qs = IndicatorMetadata.objects.all()
    if category:
        qs = qs.filter(category=category)
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(indicator_code__icontains=search))
    return [
        IndicatorSchema(
            indicator_code=i.indicator_code, name=i.name, category=i.category,
            source=i.source, unit=i.unit, periodicity=i.periodicity,
            description=i.description, quality_score=i.quality_score
        ) for i in qs
    ]


@api.get("/macro/observations", response=List[MacroObservationSchema], tags=["Macro Warehouse"])
def get_observations(request, country: str, indicator: str, start_year: Optional[int] = None, end_year: Optional[int] = None):
    qs = MacroObservation.objects.filter(country_id=country.upper(), indicator_id=indicator)
    if start_year:
        qs = qs.filter(year__gte=start_year)
    if end_year:
        qs = qs.filter(year__lte=end_year)
    return [
        MacroObservationSchema(
            country_iso3=o.country_id, indicator_code=o.indicator_id,
            year=o.year, value=o.value, source=o.source, is_imputed=o.is_imputed
        ) for o in qs.order_by('year')
    ]


@api.get("/macro/quality-audits", response=List[DataQualityAuditSchema], tags=["Macro Warehouse"])
def get_quality_audits(request, country: Optional[str] = None, indicator: Optional[str] = None):
    qs = DataQualityAudit.objects.all()
    if country:
        qs = qs.filter(country_id=country.upper())
    if indicator:
        qs = qs.filter(indicator_id=indicator)
    return [
        DataQualityAuditSchema(
            country_iso3=q.country_id, indicator_code=q.indicator_id,
            missing_fraction=q.missing_fraction, last_observed_year=q.last_observed_year,
            staleness_score=q.staleness_score, is_anomaly_detected=q.is_anomaly_detected
        ) for q in qs
    ]


# ============================================================================
# REAL-TIME & PERSONAL LAYER ENDPOINTS (§16)
# ============================================================================

@api.get("/realtime/headlines", response=List[HeadlineSchema], tags=["PocketRipple (Real-Time)"])
def list_headlines(request, relevant_only: bool = True, limit: int = 50):
    qs = NewsHeadline.objects.all()
    if relevant_only:
        qs = qs.filter(is_relevant=True)
    return [
        HeadlineSchema(
            id=h.id, title=h.title, source=h.source, url=h.url,
            location=h.location, published_at=h.published_at,
            topic_cluster=h.topic_cluster, is_relevant=h.is_relevant
        ) for h in qs[:limit]
    ]


@api.get("/realtime/headlines/{headline_id}", response=HeadlineDetailSchema, tags=["PocketRipple (Real-Time)"])
def get_headline_detail(request, headline_id: int):
    h = NewsHeadline.objects.get(id=headline_id)
    cache = getattr(h, 'analysis', None)
    return HeadlineDetailSchema(
        id=h.id,
        title=h.title,
        source=h.source,
        url=h.url,
        location=h.location,
        published_at=h.published_at,
        is_relevant=h.is_relevant,
        status=cache.status if cache else "PENDING",
        stage_1_trigger=cache.stage_1_trigger if cache else None,
        stage_2_actors=cache.stage_2_actors if cache else None,
        stage_3_transmission=cache.stage_3_transmission if cache else None,
        stage_4_impact_matrix=cache.stage_4_impact_matrix if cache else None,
        stage_5_cascade=cache.stage_5_cascade if cache else None,
        stage_6_pocketbook=cache.stage_6_pocketbook if cache else None,
        historical_matches=cache.historical_matches if cache else [],
    )


@api.get("/realtime/commodities", response=List[CommodityPriceSchema], tags=["PocketRipple (Real-Time)"])
def get_commodity_prices(request):
    # Return latest price per unique symbol
    symbols = CommodityLivePrice.objects.values_list('symbol', flat=True).distinct()
    latest_prices = []
    for sym in symbols:
        p = CommodityLivePrice.objects.filter(symbol=sym).order_by('-timestamp').first()
        if p:
            latest_prices.append(CommodityPriceSchema(
                symbol=p.symbol, name=p.name, price=p.price,
                currency=p.currency, change_24h_pct=p.change_24h_pct,
                timestamp=p.timestamp
            ))
    return latest_prices


@api.get("/realtime/weather", response=List[WeatherObservationSchema], tags=["PocketRipple (Real-Time)"])
def get_weather(request, city: Optional[str] = None):
    qs = WeatherObservation.objects.all()
    if city:
        qs = qs.filter(city__icontains=city)
    # Return most recent observation per city
    cities = qs.values_list('city', flat=True).distinct()
    obs_list = []
    for c in cities:
        w = WeatherObservation.objects.filter(city=c).order_by('-timestamp').first()
        if w:
            obs_list.append(WeatherObservationSchema(
                city=w.city, country_code=w.country_code,
                temperature_c=w.temperature_c, precipitation_mm=w.precipitation_mm,
                wind_speed_kmh=w.wind_speed_kmh, weather_code=w.weather_code,
                timestamp=w.timestamp
            ))
    return obs_list


@api.get("/realtime/crises", response=List[HistoricalCrisisSchema], tags=["Historical Crises Grounding"])
def list_historical_crises(request, region: Optional[str] = None):
    qs = HistoricalCrisis.objects.all()
    if region:
        qs = qs.filter(region__icontains=region)
    return [
        HistoricalCrisisSchema(
            crisis_id=c.crisis_id, name=c.name, year=c.year,
            region=c.region, crisis_types=c.crisis_types,
            summary=c.summary, what_happened=c.what_happened,
            transmission_channels=c.transmission_channels,
            real_world_outcomes=c.real_world_outcomes
        ) for c in qs
    ]


# ============================================================================
# PERSONAL RESILIENCE: BASKET & WEALTH GUARD (§16)
# ============================================================================

@api.post("/personal/basket/optimize", response=HouseholdBasketResponseSchema, tags=["Personal Resilience"])
def optimize_household_basket(request, payload: HouseholdInputSchema):
    """
    Deterministic household basket optimizer (FR-07): incorporates family_size, dietary_constraints,
    and Anti-Panic Guard (NFR-05: <= 1 extra month bulk buffer, never hoarding).
    """
    disposable = max(0.0, payload.monthly_salary - payload.monthly_rent)
    fam_boost = min(0.12, max(0, payload.family_size - 2) * 0.03)
    kitchen_share = round(0.50 + fam_boost, 2)
    transport_share = round((1.0 - kitchen_share) * 0.52, 2)
    utilities_share = round(1.0 - kitchen_share - transport_share, 2)

    kitchen_budget = disposable * kitchen_share
    transport_budget = disposable * transport_share
    utilities_budget = disposable * utilities_share

    diets = [d.lower() for d in (payload.dietary_constraints or [])]
    protein_label = "Plant Proteins, Legumes & Dairy (Vegetarian)" if "vegetarian" in diets else "Proteins, Poultry, Legumes & Dairy"
    protein_tip = (
        "Prioritize local lentils, chickpeas, and eggs; saves 12–18% versus imported meat."
        if "vegetarian" in diets
        else "Substitute imported beef with local chicken, eggs, or legumes (saves ~10–16% monthly)."
    )

    items = [
        BasketItemSchema(
            category="Kitchen",
            item="Staple Grains & Bread (Rice, Flour)",
            allocated_amount=round(kitchen_budget * 0.35, 2),
            share_of_budget_pct=round(kitchen_share * 0.35 * 100, 1),
            action_badge="PRE-EMPT",
            rationale="Anti-Panic Guard (NFR-05): hold at most 1 extra month of dry grains before seasonal spikes."
        ),
        BasketItemSchema(
            category="Kitchen",
            item=protein_label,
            allocated_amount=round(kitchen_budget * 0.40, 2),
            share_of_budget_pct=round(kitchen_share * 0.40 * 100, 1),
            action_badge="SUBSTITUTE",
            rationale=protein_tip
        ),
        BasketItemSchema(
            category="Kitchen",
            item="Cooking Oil & Condiments",
            allocated_amount=round(kitchen_budget * 0.25, 2),
            share_of_budget_pct=round(kitchen_share * 0.25 * 100, 1),
            action_badge="PROTECT",
            rationale="Edible oil prices track Black Sea freight; lock in 30-day household inventory (max 1-month cap)."
        ),
        BasketItemSchema(
            category="Transport",
            item="Commute & Fuel",
            allocated_amount=round(transport_budget * 0.75, 2),
            share_of_budget_pct=round(transport_share * 0.75 * 100, 1),
            action_badge="ADAPT",
            rationale="Brent crude movements pass through to fuel; bundle errands and use transit passes."
        ),
        BasketItemSchema(
            category="Transport",
            item="Vehicle Maintenance & Spares",
            allocated_amount=round(transport_budget * 0.25, 2),
            share_of_budget_pct=round(transport_share * 0.25 * 100, 1),
            action_badge="PRE-EMPT",
            rationale="Imported spare parts carry FX depreciation risk; complete routine preventive checks early."
        ),
        BasketItemSchema(
            category="Utilities",
            item="Electricity & Gas Bills",
            allocated_amount=round(utilities_budget * 0.70, 2),
            share_of_budget_pct=round(utilities_share * 0.70 * 100, 1),
            action_badge="ADAPT",
            rationale="Shift heavy appliances off peak hours and keep AC at 25°C to stay in lower tariff tiers."
        ),
        BasketItemSchema(
            category="Utilities",
            item="Water, Internet & Municipal Services",
            allocated_amount=round(utilities_budget * 0.30, 2),
            share_of_budget_pct=round(utilities_share * 0.30 * 100, 1),
            action_badge="PROTECT",
            rationale="Fixed essential monthly services allocation."
        )
    ]

    return HouseholdBasketResponseSchema(
        city=payload.city,
        currency=payload.currency,
        disposable_income=disposable,
        items=items,
        generated_at=datetime.now(timezone.utc)
    )


@api.post("/personal/wealth/allocate", response=WealthAllocationSchema, tags=["Personal Resilience"])
def allocate_personal_wealth(request, payload: HouseholdInputSchema):
    """
    Deterministic Wealth Guard allocation card (FR-07): local-currency emergency cash buffer,
    fractional gold hedge, and 1-month capped staple buffer (NFR-04 / NFR-05).
    """
    disposable = max(0.0, payload.monthly_salary - payload.monthly_rent)
    liquid_pct = 0.50
    gold_pct = 0.25
    bulk_pct = 0.25
    liq = round(disposable * liquid_pct, 2)
    gld = round(disposable * gold_pct, 2)
    blk = round(disposable * bulk_pct, 2)

    return WealthAllocationSchema(
        liquid_currency_buffer_pct=liquid_pct,
        gold_pct=gold_pct,
        bulk_buying_buffer_pct=bulk_pct,
        liquid_currency_buffer_amount=liq,
        gold_amount=gld,
        bulk_buying_buffer_amount=blk,
        recommendations=[
            f"Cash Emergency Buffer (50% ≈ {int(liq*0.9)}–{int(liq*1.1)} {payload.currency}): maintain liquid cover for 3–6 months of fixed obligations.",
            f"Physical Gold Hedge (25% ≈ {int(gld*0.9)}–{int(gld*1.1)} {payload.currency}): stagger fractional 21K/24K gram purchases against inflation.",
            f"Essential Pantry Buffer (25% ≈ {int(blk*0.9)}–{int(blk*1.1)} {payload.currency}): Anti-Panic cap <= 1 extra month of non-perishable staples.",
            "Guidance only — not personalized financial advice (NFR-04)."
        ]
    )


# ============================================================================
# NOWCASTING & FORECASTING ENDPOINTS (Module 2)
# ============================================================================

@api.get("/nowcast/{country_iso3}", tags=["Nowcasting (Module 2)"])
def get_nowcast(request, country_iso3: str, target: str = "gdp"):
    """
    Returns next-year prediction with 90% conformal uncertainty range for a country.
    Calculated deterministically by the validated LightGBM + MAPIE model.
    """
    from src.nowcasting.inference import get_country_forecast, get_shap_explanation
    fc = get_country_forecast(country_iso3, target)
    if not fc:
        return {"error": f"No forecast available for country {country_iso3}. Run model training first."}
    
    explanation = get_shap_explanation(country_iso3, target)
    return {
        "country": country_iso3.upper(),
        "target": target.upper(),
        "forecast": fc["forecast"],
        "unit": "%",
        "uncertainty_interval_90pct": {
            "lower": fc["lower_90"],
            "upper": fc["upper_90"]
        },
        "forecast_year": fc["year"] + 1,
        "base_year": fc["year"],
        "top_drivers": explanation.get("top_drivers", []) if explanation else []
    }


@api.get("/nowcast/model-card/{target}", tags=["Nowcasting (Module 2)"])
def get_model_performance(request, target: str):
    """
    Returns transparent audit card for the nowcasting model:
    evaluates LightGBM against the Ridge baseline with 90% conformal coverage.
    """
    from src.nowcasting.inference import get_model_card
    card = get_model_card(target)
    if not card:
        return {"error": f"No model card available for target {target}."}
    return card


# ============================================================================
# CRISIS EARLY WARNING SYSTEM (Module 1)
# ============================================================================

@api.get("/crisis-early-warning/{country_iso3}", tags=["Crisis Early Warning (Module 1)"])
def get_crisis_risk(request, country_iso3: str):
    """
    Returns next 1-2 year systemic crisis probability, risk tier (Low/Moderate/High),
    and SHAP-computed leading vulnerability drivers (IMF Laeven & Valencia ground truth).
    """
    from src.early_warning.inference import get_country_crisis_risk
    risk = get_country_crisis_risk(country_iso3, "1y")
    if not risk:
        return {"error": f"No early warning risk score available for {country_iso3}."}
    return risk


@api.get("/crisis-early-warning/rankings/global", tags=["Crisis Early Warning (Module 1)"])
def get_crisis_rankings(request, limit: int = 25):
    """
    Returns global crisis risk rankings for the Global Risk Map,
    identifying countries with the highest systemic distress vulnerability.
    """
    from src.early_warning.inference import get_global_risk_rankings
    return get_global_risk_rankings("1y", limit=limit)


@api.get("/crisis-early-warning/audit/model-card", tags=["Crisis Early Warning (Module 1)"])
def get_early_warning_audit(request):
    """
    Returns institutional model audit card benchmarking XGBoost against the
    IMF Logistic Regression baseline with ROC-AUC, PR-AUC, and Brier scores.
    """
    from src.early_warning.inference import get_early_warning_model_card
    card = get_early_warning_model_card("1y")
    if not card:
        return {"error": "Early warning model card not found."}
    return card


