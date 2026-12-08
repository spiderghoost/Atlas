from django.urls import path
from apps.web import views

urlpatterns = [
    path("", views.landing_view, name="atlas_landing"),
    path("app/", views.overview_view, name="atlas_overview"),
    path("globe/", views.globe_view, name="atlas_globe"),
    path("news/", views.news_view, name="atlas_news"),
    path("market/", views.market_view, name="atlas_market"),
    path("analytics/", views.analytics_view, name="atlas_analytics"),
    path("indexes/", views.indexes_view, name="atlas_indexes"),
    path("wallet/", views.wallet_inflation_view, name="atlas_wallet"),
    path("wallet/inflation/", views.wallet_inflation_view, name="atlas_wallet_inflation"),
    path("wallet/telegram/", views.wallet_telegram_view, name="atlas_wallet_telegram"),
    path("wallet/ask/", views.wallet_ask_view, name="atlas_wallet_ask"),
    path("wallet/seasonal/", views.wallet_seasonal_view, name="atlas_wallet_seasonal"),
    path("lab/", views.lab_view, name="atlas_lab"),
    path("org/", views.org_portal_view, name="atlas_org_portal"),
    path("trust/", views.trust_view, name="atlas_trust"),
    path("admin-panel/", views.admin_panel_view, name="atlas_admin_panel"),
    path("brief/<str:country_iso3>/", views.country_brief_view, name="atlas_country_brief"),
    path("manifest.json", views.manifest_view, name="atlas_manifest"),
    path("sw.js", views.service_worker_view, name="atlas_sw"),
]
