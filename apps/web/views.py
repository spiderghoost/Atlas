import json
from datetime import datetime, timezone
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from apps.warehouse.models import Country
from apps.api.milestones import get_milestone_summary
from apps.api.services.v2_engines import (
    get_country_latest_macro,
    compute_debt_health_check,
    compute_food_energy_monitor,
    find_similar_economies,
)
from src.early_warning.inference import get_country_crisis_risk, get_crisis_shap_explanation
from src.nowcasting.inference import get_country_forecast


def _base_context(active_page: str) -> dict:
    ms = get_milestone_summary()
    return {
        "milestone_json": json.dumps(ms),
        "active_milestone": ms["active_milestone"],
        "enabled_count": ms["enabled_count"],
        "active_page": active_page,
    }


@ensure_csrf_cookie
def landing_view(request):
    """Editorial 3D Liquid Obsidian Landing Page with integrated Login, Guest Start & Skippable Demo."""
    return render(request, "web/landing.html", _base_context("landing"))


@ensure_csrf_cookie
def overview_view(request):
    """Executive Overview & Household Pulse (Handsell + Humanvest clean studio aesthetic)."""
    return render(request, "web/overview.html", _base_context("overview"))


@ensure_csrf_cookie
def globe_view(request):
    """Full-Viewport Interactive 3D World Globe built with vasturiano/globe.gl."""
    return render(request, "web/globe.html", _base_context("globe"))


@ensure_csrf_cookie
def news_view(request):
    """TikTok / Reels-style Vertical Snap-Scroll PocketRipple News Feed with iOS Glass controls."""
    return render(request, "web/news.html", _base_context("news"))


@ensure_csrf_cookie
def market_view(request):
    """Amazon-style E-Commerce Grocery Basket, Community Prices & Smart Shopper Storefront."""
    return render(request, "web/market.html", _base_context("market"))


@ensure_csrf_cookie
def analytics_view(request):
    """Relaxed Deep Analytics & Forecasting Studio (Humanvest + Monarch inspired)."""
    return render(request, "web/analytics.html", _base_context("analytics"))


@ensure_csrf_cookie
def wallet_inflation_view(request):
    """Dedicated Page 1: Personal Inflation & Survival Runway Studio (FR-08, FR-09)."""
    return render(request, "web/wallet_inflation.html", _base_context("wallet_inflation"))


@ensure_csrf_cookie
def wallet_telegram_view(request):
    """Dedicated Page 2: Real Telegram Wallet Bot Hub & Account Linking (FR-11)."""
    return render(request, "web/wallet_telegram.html", _base_context("wallet_telegram"))


@ensure_csrf_cookie
def wallet_ask_view(request):
    """Dedicated Page 3: Ask ATLAS Real Neural LLM Concierge & Wallet Dictionary (FR-06)."""
    return render(request, "web/wallet_ask.html", _base_context("wallet_ask"))


@ensure_csrf_cookie
def wallet_seasonal_view(request):
    """Dedicated Page 4: Seasonal Cost Buffer Planner Studio (FR-10)."""
    return render(request, "web/wallet_seasonal.html", _base_context("wallet_seasonal"))


@ensure_csrf_cookie
def lab_view(request):
    """University Teaching & Simulation Lab (FR-24)."""
    return render(request, "web/lab.html", _base_context("lab"))


@ensure_csrf_cookie
def trust_view(request):
    """Public ATLAS Track Record & Transparency Ledger (FR-25)."""
    return render(request, "web/trust.html", _base_context("trust"))


@ensure_csrf_cookie
def admin_panel_view(request):
    """RBAC-Protected Admin Control Panel (FR-26)."""
    return render(request, "web/admin_panel.html", _base_context("admin"))


def country_brief_view(request, country_iso3: str):
    """FR-23: Printable One-Click Country Intelligence Brief (browser Print -> Save as PDF)."""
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

    return render(
        request,
        "web/country_brief.html",
        {
            "iso3": iso,
            "country": country,
            "risk": risk,
            "shap_drivers": shap_data.get("drivers", [])[:5],
            "gdp_fc": gdp_fc,
            "cpi_fc": cpi_fc,
            "macro": macro,
            "debt": debt,
            "food_energy": fe,
            "peers": peers.get("peers", []),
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
