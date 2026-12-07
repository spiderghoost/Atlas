"""
ATLAS Two-Speed Automated MLOps Pipeline
========================================
  --mode realtime (runs every 3 hours on Azure via systemd timer):
    1. Polls global & regional RSS feeds (BBC, Al Jazeera, CNBC).
    2. Sweeps priority flashpoints + rotating 1/8th slice of all remaining economies
       so ALL 222 countries refresh live news automatically every 24 hours.
    3. Refreshes live market prices (FX, Gold, Oil, Wheat).
    4. Updates results/early_warning/mlops_status.json with real UTC timestamps.

  --mode daily (runs once daily at 03:00 UTC on Azure via systemd timer):
    1. Refits Stage B Geopolitical & Live News Corridor Ridge ML model on fresh live news density.
    2. Recomputes 2000–2026 Chronic + World Bank Human/Stability/UCDP Battle index.
    3. Logs audit metrics & UTC timestamp to results/early_warning/mlops_status.json.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.realtime.models import NewsHeadline
from apps.realtime.services.rss_ingest import (
    GLOBAL_COUNTRY_NEWS_QUERIES,
    ingest_global_country_news,
    ingest_rss_feeds,
)
from apps.warehouse.models import Country

STATUS_PATH = Path(settings.BASE_DIR) / "results" / "early_warning" / "mlops_status.json"


def _load_status() -> dict:
    if STATUS_PATH.exists():
        try:
            return json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "realtime_schedule": "Every 3 hours (live news rotation across all 222 countries + live markets + NLP recency decay)",
        "daily_ml_schedule": "Daily 03:00 UTC (Stage-B geopolitical/news ML recalibration + 2000-2026 hardship/stability refresh)",
    }


def _save_status(payload: dict) -> None:
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATUS_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(STATUS_PATH)


class Command(BaseCommand):
    help = "Runs ATLAS automated two-speed MLOps jobs: 3-hour realtime sync or daily ML recalibration."

    def add_arguments(self, parser):
        parser.add_argument(
            "--mode",
            choices=["realtime", "daily"],
            default="realtime",
            help="realtime (every 3h news/markets/NLP) or daily (Stage-B ML recalibration + index refresh)",
        )
        parser.add_argument(
            "--refresh-imf",
            action="store_true",
            help="Force refresh official IMF WEO API cache during daily run.",
        )
        parser.add_argument(
            "--retrain-nowcast",
            action="store_true",
            help="Retrain multi-year GDP/CPI recursive LightGBM + MAPIE nowcasters for next 2 calendar years.",
        )

    def handle(self, *args, **options):
        mode = options["mode"]
        now_utc = datetime.now(timezone.utc)
        status = _load_status()

        if mode == "realtime":
            self.stdout.write(f"[ATLAS MLOps 3h] Starting realtime sync at {now_utc.isoformat()}...")
            rss_stats = ingest_rss_feeds()

            # Priority 61 economies + rotating 1/8th slice of the remaining ~160 countries -> 100% of 222 every 24h
            priority_isos = set(GLOBAL_COUNTRY_NEWS_QUERIES.keys())
            all_db_isos = sorted(Country.objects.values_list("iso3", flat=True))
            other_isos = [c for c in all_db_isos if c not in priority_isos]
            slot = (now_utc.hour // 3) % 8
            chunk = max(1, (len(other_isos) + 7) // 8)
            rotating_slice = other_isos[slot * chunk : (slot + 1) * chunk]
            batch_isos = sorted(priority_isos | set(rotating_slice))

            news_stats = ingest_global_country_news(iso_subset=batch_isos, max_per_country=3, max_workers=6)

            market_ok = False
            try:
                from apps.realtime.services.market_ingest import ingest_commodity_prices
                ingest_commodity_prices(include_history=False)
                market_ok = True
            except Exception as exc:
                self.stdout.write(f"  [warn] Market ingest skipped: {exc}")

            # Refresh in-process cache
            try:
                from apps.api.services.v2_engines import invalidate_globe_cache
                invalidate_globe_cache()
            except Exception:
                pass

            status["last_realtime_sync_utc"] = now_utc.isoformat()
            status["all_222_rotation_slot"] = f"{slot + 1}/8"
            status["last_realtime_stats"] = {
                "rss_new": rss_stats.get("relevant_saved", 0),
                "countries_queried": news_stats.get("countries_queried", 0),
                "headlines_created": news_stats.get("headlines_created", 0),
                "fluff_cleaned": news_stats.get("fluff_cleaned", 0),
                "market_prices_refreshed": market_ok,
                "total_relevant_headlines_db": NewsHeadline.objects.filter(is_relevant=True).count(),
            }
            _save_status(status)
            self.stdout.write(self.style.SUCCESS(f"[ATLAS MLOps 3h] Done: {status['last_realtime_stats']}"))
            return

        # Daily ML Recalibration Mode
        self.stdout.write(f"[ATLAS MLOps Daily] Starting daily ML recalibration at {now_utc.isoformat()}...")
        from src.early_warning.geopolitical_overlay import fit_and_save_learned_geopolitical_model
        from src.early_warning.chronic_hardship import compute_all_chronic_hardship

        # Weekly (Sundays) also refresh official IMF WEO API & multi-year recursive nowcaster automatically
        force_imf = bool(options["refresh_imf"] or now_utc.weekday() == 6)
        geo_audit = fit_and_save_learned_geopolitical_model()
        chronic_report = compute_all_chronic_hardship(force_imf_refresh=force_imf)

        nowcast_retrained = False
        if bool(options.get("retrain_nowcast")) or force_imf:
            try:
                from src.nowcasting.train import train_and_forecast_all
                train_and_forecast_all()
                nowcast_retrained = True
            except Exception as exc:
                self.stdout.write(f"  [warn] Multi-year nowcaster retrain skipped: {exc}")

        try:
            from apps.api.services.v2_engines import invalidate_globe_cache
            invalidate_globe_cache()
        except Exception:
            pass

        status["last_daily_ml_utc"] = now_utc.isoformat()
        status["last_daily_ml_stats"] = {
            "stage_a_panel_roc_auc": geo_audit["stage_a_level_distress_logistic"]["panel_roc_auc"],
            "stage_b_geopolitical_r2": geo_audit["stage_b_geopolitical_corridor_ridge"]["calibration_r2"],
            "economies_scored": chronic_report["economies_scored"],
            "canonical_crises_detected": chronic_report["canonical_crises_detected"],
            "imf_weo_refreshed": force_imf,
            "multi_year_nowcast_retrained": nowcast_retrained,
            "total_relevant_headlines_db": NewsHeadline.objects.filter(is_relevant=True).count(),
        }
        _save_status(status)
        self.stdout.write(self.style.SUCCESS(f"[ATLAS MLOps Daily] Done: {status['last_daily_ml_stats']}"))
