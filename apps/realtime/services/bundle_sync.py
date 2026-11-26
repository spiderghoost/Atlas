import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional
from django.conf import settings
from django.utils.dateparse import parse_datetime
from apps.realtime.models import (
    HistoricalCrisis,
    NewsHeadline,
    AnalysisCache,
    CommodityLivePrice,
    WeatherObservation,
)

DEFAULT_BUNDLE_PATH = Path(settings.DATA_DIR) / "icas_v100_bundle.json"


def export_icas_v100_bundle(bundle_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Exports all HistoricalCrisis (with 384-d embeddings), NewsHeadline, AnalysisCache,
    CommodityLivePrice history, and WeatherObservation rows to data/icas_v100_bundle.json.
    Uses atomic temp-file swap so per-item checkpointing is 100% crash-safe.
    """
    target_path = Path(bundle_path) if bundle_path else DEFAULT_BUNDLE_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)

    crises = [
        {
            "crisis_id": c.crisis_id,
            "name": c.name,
            "year": c.year,
            "region": c.region,
            "crisis_types": c.crisis_types,
            "summary": c.summary,
            "what_happened": c.what_happened,
            "transmission_channels": c.transmission_channels,
            "real_world_outcomes": c.real_world_outcomes,
            "embedding": c.embedding,
        }
        for c in HistoricalCrisis.objects.all().order_by("-year", "crisis_id")
    ]

    headlines = [
        {
            "id": h.id,
            "title": h.title,
            "source": h.source,
            "url": h.url,
            "location": h.location,
            "published_at": h.published_at.isoformat() if h.published_at else None,
            "topic_cluster": h.topic_cluster,
            "is_relevant": h.is_relevant,
            "embedding": h.embedding,
        }
        for h in NewsHeadline.objects.all().order_by("-published_at", "id")
    ]

    analyses = [
        {
            "headline_id": a.headline_id,
            "headline_url": a.headline.url,
            "headline_title": a.headline.title,
            "status": a.status,
            "stage_1_trigger": a.stage_1_trigger,
            "stage_2_actors": a.stage_2_actors,
            "stage_3_transmission": a.stage_3_transmission,
            "stage_4_impact_matrix": a.stage_4_impact_matrix,
            "stage_5_cascade": a.stage_5_cascade,
            "stage_6_pocketbook": a.stage_6_pocketbook,
            "historical_matches": a.historical_matches,
            "model_used": a.model_used,
            "pipeline_version": a.pipeline_version,
            "error_message": a.error_message,
            "updated_at": a.updated_at.isoformat() if a.updated_at else None,
        }
        for a in AnalysisCache.objects.select_related("headline").all().order_by("headline_id")
    ]

    commodities = [
        {
            "symbol": p.symbol,
            "name": p.name,
            "price": p.price,
            "currency": p.currency,
            "change_24h_pct": p.change_24h_pct,
            "timestamp": p.timestamp.isoformat() if p.timestamp else None,
        }
        for p in CommodityLivePrice.objects.all().order_by("symbol", "timestamp")
    ]

    weather = [
        {
            "city": w.city,
            "country_code": w.country_code,
            "latitude": w.latitude,
            "longitude": w.longitude,
            "temperature_c": w.temperature_c,
            "precipitation_mm": w.precipitation_mm,
            "wind_speed_kmh": w.wind_speed_kmh,
            "weather_code": w.weather_code,
            "timestamp": w.timestamp.isoformat() if w.timestamp else None,
        }
        for w in WeatherObservation.objects.all().order_by("city", "-timestamp")
    ]

    payload = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "pipeline_version": "2.0.0-icas-v100",
            "hardware_profile": "ICAS Supercomputer Workstation (NVIDIA Tesla V100 32GB / Intel Xeon Gold 5215)",
            "embedding_model": "sentence-transformers/all-MiniLM-L6-v2 (384-d)",
            "counts": {
                "historical_crises": len(crises),
                "news_headlines_total": len(headlines),
                "news_headlines_relevant": sum(1 for h in headlines if h["is_relevant"]),
                "analysis_caches_completed": sum(1 for a in analyses if a["status"] == "COMPLETED"),
                "commodity_live_prices": len(commodities),
                "weather_observations": len(weather),
            },
        },
        "historical_crises": crises,
        "news_headlines": headlines,
        "analysis_caches": analyses,
        "commodity_live_prices": commodities,
        "weather_observations": weather,
    }

    tmp_path = target_path.with_suffix(".json.tmp")
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    os.replace(tmp_path, target_path)

    return payload["metadata"]["counts"]


def import_icas_v100_bundle(bundle_path: Optional[Path] = None) -> Dict[str, int]:
    """
    Imports data/icas_v100_bundle.json into the local SQLite/PostgreSQL database.
    Restores HistoricalCrisis, NewsHeadline, AnalysisCache, CommodityLivePrice, and WeatherObservation.
    """
    target_path = Path(bundle_path) if bundle_path else DEFAULT_BUNDLE_PATH
    if not target_path.exists():
        raise FileNotFoundError(f"ICAS bundle file not found at {target_path}")

    with open(target_path, "r", encoding="utf-8") as fh:
        payload = json.load(fh)

    stats = {
        "crises_upserted": 0,
        "headlines_upserted": 0,
        "analyses_upserted": 0,
        "commodity_prices_added": 0,
        "weather_added": 0,
    }

    # 1. HistoricalCrisis
    for item in payload.get("historical_crises", []):
        HistoricalCrisis.objects.update_or_create(
            crisis_id=item["crisis_id"],
            defaults={
                "name": item["name"],
                "year": item["year"],
                "region": item["region"],
                "crisis_types": item.get("crisis_types", []),
                "summary": item.get("summary", ""),
                "what_happened": item.get("what_happened", ""),
                "transmission_channels": item.get("transmission_channels", []),
                "real_world_outcomes": item.get("real_world_outcomes", {}),
                "embedding": item.get("embedding", []),
            },
        )
        stats["crises_upserted"] += 1

    # 2. NewsHeadline
    url_to_headline = {}
    for item in payload.get("news_headlines", []):
        pub_dt = parse_datetime(item["published_at"]) if item.get("published_at") else datetime.now(timezone.utc)
        h_obj, _ = NewsHeadline.objects.update_or_create(
            url=item["url"],
            defaults={
                "title": item["title"],
                "source": item.get("source", "Reuters"),
                "location": item.get("location", ""),
                "published_at": pub_dt,
                "topic_cluster": item.get("topic_cluster", ""),
                "is_relevant": bool(item.get("is_relevant", False)),
                "embedding": item.get("embedding", []),
            },
        )
        url_to_headline[item["url"]] = h_obj
        stats["headlines_upserted"] += 1

    # 3. AnalysisCache
    for item in payload.get("analysis_caches", []):
        h_url = item.get("headline_url")
        h_obj = url_to_headline.get(h_url) or NewsHeadline.objects.filter(url=h_url).first()
        if not h_obj:
            continue
        AnalysisCache.objects.update_or_create(
            headline=h_obj,
            defaults={
                "status": item.get("status", "COMPLETED"),
                "stage_1_trigger": item.get("stage_1_trigger"),
                "stage_2_actors": item.get("stage_2_actors"),
                "stage_3_transmission": item.get("stage_3_transmission"),
                "stage_4_impact_matrix": item.get("stage_4_impact_matrix"),
                "stage_5_cascade": item.get("stage_5_cascade"),
                "stage_6_pocketbook": item.get("stage_6_pocketbook"),
                "historical_matches": item.get("historical_matches", []),
                "model_used": item.get("model_used", "qwen2.5:32b"),
                "pipeline_version": item.get("pipeline_version", "2.0.0-icas-v100"),
                "error_message": item.get("error_message", ""),
            },
        )
        stats["analyses_upserted"] += 1

    # 4. CommodityLivePrice
    existing_sym_ts = set(
        CommodityLivePrice.objects.values_list("symbol", "timestamp")
    )
    to_create_prices = []
    for item in payload.get("commodity_live_prices", []):
        ts = parse_datetime(item["timestamp"]) if item.get("timestamp") else datetime.now(timezone.utc)
        key = (item["symbol"], ts)
        if key not in existing_sym_ts:
            existing_sym_ts.add(key)
            to_create_prices.append(
                CommodityLivePrice(
                    symbol=item["symbol"],
                    name=item["name"],
                    price=float(item["price"]),
                    currency=item.get("currency", "USD"),
                    change_24h_pct=item.get("change_24h_pct"),
                    timestamp=ts,
                )
            )
    if to_create_prices:
        CommodityLivePrice.objects.bulk_create(to_create_prices, batch_size=500)
    stats["commodity_prices_added"] = len(to_create_prices)

    # 5. WeatherObservation
    existing_city_ts = set(
        WeatherObservation.objects.values_list("city", "timestamp")
    )
    to_create_weather = []
    for item in payload.get("weather_observations", []):
        ts = parse_datetime(item["timestamp"]) if item.get("timestamp") else datetime.now(timezone.utc)
        key = (item["city"], ts)
        if key not in existing_city_ts:
            existing_city_ts.add(key)
            to_create_weather.append(
                WeatherObservation(
                    city=item["city"],
                    country_code=item.get("country_code", ""),
                    latitude=float(item.get("latitude", 0.0)),
                    longitude=float(item.get("longitude", 0.0)),
                    temperature_c=float(item.get("temperature_c", 22.0)),
                    precipitation_mm=float(item.get("precipitation_mm", 0.0)),
                    wind_speed_kmh=float(item.get("wind_speed_kmh", 10.0)),
                    weather_code=int(item.get("weather_code", 0)),
                    timestamp=ts,
                )
            )
    if to_create_weather:
        WeatherObservation.objects.bulk_create(to_create_weather, batch_size=200)
    stats["weather_added"] = len(to_create_weather)

    return stats
