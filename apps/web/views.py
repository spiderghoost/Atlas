from functools import wraps
import json
from datetime import datetime, timezone
from urllib.parse import quote
from django.http import JsonResponse, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie

from apps.platform_core.auth import get_authenticated_user
from apps.warehouse.models import Country
from apps.api.milestones import get_milestone_summary
from apps.api.services.v2_engines import (
    get_country_latest_macro,
    get_country_citizen_stories,
    get_globe_risk_dataset,
    compute_debt_health_check,
    compute_food_energy_monitor,
    find_similar_economies,
    humanize_driver_label,
)
from src.early_warning.inference import get_country_crisis_risk, get_crisis_shap_explanation
from src.nowcasting.inference import get_country_forecast, get_active_calendar_years


def _base_context(active_page: str) -> dict:
    from django.conf import settings as dj_settings
    ms = get_milestone_summary()
    return {
        "milestone_json": json.dumps(ms),
        "active_milestone": ms["active_milestone"],
        "enabled_count": ms["enabled_count"],
        "active_page": active_page,
        "google_client_id": getattr(dj_settings, "GOOGLE_CLIENT_ID", ""),
    }


def require_web_session(view_fn):
    """
    Strict authentication gate for all ATLAS workspace routes:
    blocks unauthenticated access and expired 60s Guest or 60-min Idle sessions,
    redirecting cleanly back to the landing Sign-In page with context flags.
    """
    @wraps(view_fn)
    def _wrapped(request, *args, **kwargs):
        user = get_authenticated_user(request)
        if not user:
            reason = getattr(request, "_atlas_expired_reason", "")
            if reason == "guest_expired":
                return redirect("/?expired=guest")
            if reason == "idle_timeout":
                return redirect("/?expired=idle")
            nxt = quote(request.get_full_path() or "/app/", safe="/?=&")
            return redirect(f"/?auth_required=1&next={nxt}")
        return view_fn(request, *args, **kwargs)
    return _wrapped


@ensure_csrf_cookie
def landing_view(request):
    """Editorial 3D Liquid Obsidian Landing Page with integrated Login, Google Sign-In, Email OTP & Timed 60s Guest."""
    return render(request, "web/landing.html", _base_context("landing"))


@require_web_session
@ensure_csrf_cookie
def overview_view(request):
    """Executive Overview & Household Pulse (Handsell + Humanvest clean studio aesthetic)."""
    return render(request, "web/overview.html", _base_context("overview"))


@require_web_session
@ensure_csrf_cookie
def globe_view(request):
    """Full-Viewport Interactive 3D World Globe built with vasturiano/globe.gl."""
    return render(request, "web/globe.html", _base_context("globe"))


@require_web_session
@ensure_csrf_cookie
def news_view(request):
    """TikTok / Reels-style Vertical Snap-Scroll PocketRipple News Feed with iOS Glass controls."""
    return render(request, "web/news.html", _base_context("news"))


@require_web_session
@ensure_csrf_cookie
def market_view(request):
    """Amazon-style E-Commerce Grocery Basket, Community Prices & Smart Shopper Storefront."""
    return render(request, "web/market.html", _base_context("market"))


@require_web_session
@ensure_csrf_cookie
def analytics_view(request):
    """Relaxed Deep Analytics & Forecasting Studio (Humanvest + Monarch inspired)."""
    return render(request, "web/analytics.html", _base_context("analytics"))


@require_web_session
@ensure_csrf_cookie
def indexes_view(request):
    """Live Market Indexes Hub: Gold Carats (24K/22K/21K/18K/14K/Pound), Silver, Currencies, Oil & Everyday Staples."""
    return render(request, "web/indexes.html", _base_context("indexes"))


@require_web_session
@ensure_csrf_cookie
def wallet_inflation_view(request):
    """Dedicated Page 1: Personal Inflation & Survival Runway Studio (FR-08, FR-09)."""
    return render(request, "web/wallet_inflation.html", _base_context("wallet_inflation"))


@require_web_session
@ensure_csrf_cookie
def wallet_telegram_view(request):
    """Dedicated Page 2: Real Telegram Wallet Bot Hub & Account Linking (FR-11)."""
    return render(request, "web/wallet_telegram.html", _base_context("wallet_telegram"))


@require_web_session
@ensure_csrf_cookie
def wallet_ask_view(request):
    """Dedicated Page 3: Ask ATLAS Real Neural LLM Concierge & Wallet Dictionary (FR-06)."""
    return render(request, "web/wallet_ask.html", _base_context("wallet_ask"))


@require_web_session
@ensure_csrf_cookie
def wallet_seasonal_view(request):
    """Dedicated Page 4: Seasonal Cost Buffer Planner Studio (FR-10)."""
    return render(request, "web/wallet_seasonal.html", _base_context("wallet_seasonal"))


@require_web_session
@ensure_csrf_cookie
def lab_view(request):
    """University Teaching & Simulation Lab (FR-24 — Strictly Student/Teacher/OrgAdmin/Admin)."""
    return render(request, "web/lab.html", _base_context("lab"))


@require_web_session
@ensure_csrf_cookie
def org_portal_view(request):
    """Multi-Tenant Organization Portal (Manage Teachers, Students & Classrooms — OrgAdmin/Admin)."""
    return render(request, "web/org_portal.html", _base_context("org"))


@require_web_session
@ensure_csrf_cookie
def trust_view(request):
    """Public ATLAS Track Record & Transparency Ledger (FR-25)."""
    return render(request, "web/trust.html", _base_context("trust"))


@require_web_session
@ensure_csrf_cookie
def admin_panel_view(request):
    """RBAC-Protected Admin Control Panel (FR-26)."""
    return render(request, "web/admin_panel.html", _base_context("admin"))


@require_web_session
def country_brief_view(request, country_iso3: str):
    """Printable One-Click Plain-Language Country Story & Action Brief (Save as PDF)."""
    iso = country_iso3.upper()
    country = Country.objects.filter(iso3=iso).first()
    risk = get_country_crisis_risk(iso, "1y") or {}
    shap_data = get_crisis_shap_explanation(iso, "1y") or {}
    gdp_fc = get_country_forecast(iso, "gdp") or {}
    cpi_fc = get_country_forecast(iso, "cpi") or {}
    macro = get_country_latest_macro(iso)
    debt = compute_debt_health_check(iso)
    fe = compute_food_energy_monitor(iso)
    peers = find_similar_economies(iso, top_k=5)
    stories_bundle = get_country_citizen_stories(iso, limit=4)

    # Pull unified Current vs. Predicted & 2000-2026 Story + Actions from globe dataset
    globe_countries = {c["iso3"]: c for c in get_globe_risk_dataset().get("countries", [])}
    grec = globe_countries.get(iso, {})

    raw_drivers = shap_data.get("drivers", [])[:5]
    plain_drivers = []
    for d in raw_drivers:
        pl_en, pl_ar = humanize_driver_label(d.get("label") or d.get("indicator") or "")
        val = float(d.get("shap_value", d.get("shap_importance", 0.0)) or 0.0)
        plain_drivers.append({
            **d,
            "plain_label_en": pl_en,
            "plain_label_ar": pl_ar,
            "raises_risk": val >= 0,
            "effect_en": "Pushes pressure higher" if val >= 0 else "Helps keep economy steady",
            "effect_ar": "يرفع مستوى الضغط" if val >= 0 else "يساعد في استقرار الاقتصاد",
        })

    yrs = get_active_calendar_years()
    return render(
        request,
        "web/country_brief.html",
        {
            "iso3": iso,
            "country": country,
            "grec": grec,
            "risk": risk,
            "shap_drivers": plain_drivers,
            "gdp_fc": gdp_fc,
            "cpi_fc": cpi_fc,
            "current_year": grec.get("current_year") or yrs["current_year"],
            "forecast_year": grec.get("forecast_year") or yrs["next_year"],
            "forecast_year_2": grec.get("forecast_year_2") or yrs["year_after"],
            "macro": macro,
            "debt": debt,
            "food_energy": fe,
            "peers": peers.get("peers", []),
            "stories_bundle": stories_bundle,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        },
    )


def manifest_view(request):
    """NFR-07: Installable Progressive Web App (Add to Home Screen)."""
    return JsonResponse(
        {
            "name": "ATLAS Economic Intelligence",
            "short_name": "ATLAS",
            "description": "Dual-layer Macro & Household Economic Intelligence Platform",
            "start_url": "/",
            "display": "standalone",
            "background_color": "#EAE9E4",
            "theme_color": "#0B1117",
            "icons": [{"src": "/static/web/img/atlas_logo.png", "sizes": "512x512", "type": "image/png"}],
        }
    )


def service_worker_view(request):
    js = """
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(clients.claim()));
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
"""
    return HttpResponse(js.strip(), content_type="application/javascript")
