"""
ATLAS Tier-2 Sub-Agents & Tier-3 Sub-Sub-Agents
===============================================
Lightweight, server-friendly autonomous agents designed to run 24/7 on a
2-vCPU / 4-GiB VM without impacting web response times.

Hierarchy:
  1. CountryWatch-Agent (Tier 2)
       - Anomaly-Scout      (Tier 3): Monitors all 222 economies, risk spikes, stale priority countries
       - SourceHealth-Scout (Tier 3): Probes configured RSS feeds & validates candidate institutional feeds
  2. StatsAudit-Agent (Tier 2)
       - Freshness-Auditor  (Tier 3): Audits live FX/Gold/Oil, MLOps age, Track Record, WDI gaps
       - UserPulse-Analyst  (Tier 3): Watches shared reel Likes/Dislikes, flagged prices, resident stress
  3. WebScout-Agent (Tier 2 — Live Outbound Internet)
       - WebRelease-Scout   (Tier 3): Queries World Bank API & external institutional RSS for new releases/breaking news
       - CoverageGap-Scout  (Tier 3): Finds missing RAG trade profiles, 0-news hotspots, & dead external reel links
"""
from datetime import datetime, timedelta, timezone as dt_tz
import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Tuple

import requests
from django.conf import settings
from django.db.models import Avg, Count, Max
from django.utils import timezone

from apps.platform_core.models import (
    CitizenGroundReport,
    CommunityPriceReport,
    NewsSourceConfig,
    TrackRecordEntry,
    UserFeedback,
)
from apps.realtime.models import CommodityLivePrice, NewsHeadline
from apps.warehouse.models import Country, DataQualityAudit, MacroObservation

HTTP_HEADERS = {
    "User-Agent": "ATLAS-SiteCoordinator/2.0 (+https://atlas-econ.org; read-only institutional monitor)"
}

# Verified institutional & global economic RSS feeds that SourceHealth-Scout can propose adding
CANDIDATE_TRUSTED_FEEDS: List[Dict[str, str]] = [
    {
        "name": "World Bank Global News",
        "rss_url": "https://feeds.feedburner.com/worldbank/news",
        "trust_tier": "confirmed",
        "region_focus": "Global Development & Macro",
    },
    {
        "name": "FAO Global Food & Agriculture News",
        "rss_url": "https://www.fao.org/feeds/fao-newsroom-rss",
        "trust_tier": "confirmed",
        "region_focus": "Global Food & Grain Security",
    },
    {
        "name": "ReliefWeb Global Crisis Reports",
        "rss_url": "https://reliefweb.int/updates/rss.xml",
        "trust_tier": "confirmed",
        "region_focus": "Global Humanitarian & Conflict",
    },
    {
        "name": "BBC World Business & Economy",
        "rss_url": "https://feeds.bbci.co.uk/news/business/rss.xml",
        "trust_tier": "confirmed",
        "region_focus": "Global Economy & Markets",
    },
    {
        "name": "Al Jazeera Economy & MENA",
        "rss_url": "https://www.aljazeera.com/xml/rss/all.xml",
        "trust_tier": "standard",
        "region_focus": "MENA & Global Geopolitics",
    },
    {
        "name": "CNBC World Economy",
        "rss_url": "https://www.cnbc.com/id/100727362/device/rss/rss.html",
        "trust_tier": "confirmed",
        "region_focus": "Global Markets & FX",
    },
]

PRIORITY_FLASHPOINTS = ["EGY", "ARE", "IND", "PAK", "SDN", "LBN", "IRN", "UKR", "ISR", "PSE", "YEM", "TUR", "SAU", "NGA"]


def _timed(fn, *args, **kwargs) -> Tuple[Any, int]:
    t0 = time.perf_counter()
    res = fn(*args, **kwargs)
    return res, int(round((time.perf_counter() - t0) * 1000))


def _norm_tokens(text: str) -> set:
    words = re.findall(r"[a-z0-9]{4,}", (text or "").lower())
    stop = {"with", "from", "that", "this", "have", "will", "about", "after", "over", "into", "says", "said", "amid", "more"}
    return {w for w in words if w not in stop}


def _http_probe_rss(url: str, timeout: int = 5) -> Tuple[bool, int, List[Dict[str, str]]]:
    """Safely probes a public RSS/Atom URL and returns (ok, status_code, sample_items)."""
    try:
        r = requests.get(url, headers=HTTP_HEADERS, timeout=timeout, allow_redirects=True)
        if r.status_code != 200:
            return False, r.status_code, []
        body = r.text[:120000]
        if "<rss" not in body.lower() and "<feed" not in body.lower() and "<channel" not in body.lower():
            return False, r.status_code, []
        items: List[Dict[str, str]] = []
        try:
            root = ET.fromstring(r.content[:120000])
            for node in root.findall(".//item")[:8]:
                title = (node.findtext("title") or "").strip()
                link = (node.findtext("link") or "").strip()
                if title:
                    items.append({"title": title, "link": link})
            if not items:
                for node in root.findall(".//{http://www.w3.org/2005/Atom}entry")[:8]:
                    title = (node.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
                    link_el = node.find("{http://www.w3.org/2005/Atom}link")
                    link = (link_el.attrib.get("href") if link_el is not None else "") or ""
                    if title:
                        items.append({"title": title, "link": link})
        except Exception:
            pass
        return True, 200, items
    except Exception:
        return False, 0, []


# ──────────────────────────────────────────────────────────────────────────────
# TIER 2 #1: CountryWatch-Agent (Sub-Sub: Anomaly-Scout + SourceHealth-Scout)
# ──────────────────────────────────────────────────────────────────────────────
def _sub_anomaly_scout(mode: str, allow_auto_fix: bool) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    auto_actions: List[Dict[str, Any]] = []
    sources_checked = ["ATLAS 222-Country Globe Risk Engine", "SQLite NewsHeadline Freshness"]

    from apps.api.services.v2_engines import get_globe_risk_dataset, invalidate_globe_cache

    globe = get_globe_risk_dataset()
    countries = globe.get("countries") or []
    high_risk = sorted(
        [c for c in countries if float(c.get("effective_realtime_risk_pct") or 0) >= 72.0],
        key=lambda x: float(x.get("effective_realtime_risk_pct") or 0),
        reverse=True,
    )

    cutoff_36h = timezone.now() - timedelta(hours=36)
    recent_locs = list(
        NewsHeadline.objects.filter(is_relevant=True, published_at__gte=cutoff_36h)
        .values_list("location", "title")[:400]
    )
    recent_blob = " ".join(f"{loc} {tit}" for loc, tit in recent_locs).upper()

    stale_priority: List[str] = []
    for iso in PRIORITY_FLASHPOINTS:
        if iso not in recent_blob:
            stale_priority.append(iso)

    # Hybrid Safe Auto-Fix: gently refresh up to 4 stale priority flashpoints
    if allow_auto_fix and stale_priority and mode in ("light", "deep"):
        batch = stale_priority[:4]
        try:
            from apps.realtime.services.rss_ingest import ingest_global_country_news
            before_max_hid = NewsHeadline.objects.aggregate(mx=Max("id"))["mx"] or 0
            stats = ingest_global_country_news(iso_subset=batch, max_per_country=2, max_workers=3)
            created_hids = list(
                NewsHeadline.objects.filter(id__gt=before_max_hid).values_list("id", flat=True)[:200]
            )
            invalidate_globe_cache()
            created = int(stats.get("headlines_created") or 0)
            auto_actions.append({
                "dedup_key": f"auto:refresh_priority:{','.join(batch)}:{timezone.now().date().isoformat()}",
                "agent_name": "CountryWatch-Agent",
                "sub_agent_name": "Anomaly-Scout",
                "category": "country_alert",
                "severity": "low",
                "title_en": f"Auto-refreshed live news for {len(batch)} stale priority economies ({', '.join(batch)})",
                "title_ar": f"تم تحديث الأخبار اللحظية تلقائياً لـ {len(batch)} دول ذات أولوية ({', '.join(batch)})",
                "rationale_en": f"No fresh headlines appeared in the last 36 hours for {', '.join(batch)}. Ran lightweight refresh and added {created} new verified headlines.",
                "rationale_ar": f"لم تظهر أخبار جديدة خلال آخر ٣٦ ساعة لكل من {', '.join(batch)}. تم تشغيل تحديث خفيف وإضافة {created} خبر جديد.",
                "suggested_action_en": "Completed automatically under 24/7 autonomous rules; 3D Globe cache refreshed. Click Revert to undo.",
                "suggested_action_ar": "نُفذ تلقائياً وفق قواعد التشغيل الذاتي، وتم تحديث ذاكرة الكرة ثلاثية الأبعاد. يمكنك التراجع بضغطة واحدة.",
                "action_type": "refresh_country_news",
                "action_payload": {"iso3_list": batch},
                "evidence_urls": [],
                "execution_result": f"Auto-fetched {created} headlines across {batch}",
                "rollback_snapshot": {"kind": "refresh_country_news", "created_headline_ids": created_hids},
            })
        except Exception:
            pass

    # Escalate top critical surge countries with fresh headline pressure
    surge_countries = [
        c for c in high_risk
        if float(c.get("geopolitical_news_boost_pct") or 0) >= 8.0
    ][:3]
    if surge_countries:
        iso_list = [c["iso3"] for c in surge_countries]
        desc_bits = [
            f"{c.get('name', c['iso3'])} ({c['iso3']}): {c.get('effective_realtime_risk_pct')}% threat (+{c.get('geopolitical_news_boost_pct')}% live shock)"
            for c in surge_countries
        ]
        findings.append({
            "dedup_key": f"country_surge:{'-'.join(iso_list)}:{timezone.now().date().isoformat()}",
            "agent_name": "CountryWatch-Agent",
            "sub_agent_name": "Anomaly-Scout",
            "category": "country_alert",
            "severity": "high",
            "title_en": f"Elevated live shock surge across {', '.join(iso_list)}",
            "title_ar": f"ارتفاع ملحوظ في صدمات الأخبار اللحظية لدى {', '.join(iso_list)}",
            "rationale_en": "Live geopolitical and economic news density pushed risk sharply higher: " + " | ".join(desc_bits) + ".",
            "rationale_ar": "دفعت كثافة الأخبار الاقتصادية والجيوسياسية المخاطر للارتفاع في: " + " | ".join(desc_bits) + ".",
            "suggested_action_en": f"Run a targeted deep news & globe sync for {', '.join(iso_list)} and verify their country briefs are up to date.",
            "suggested_action_ar": f"تشغيل تحديث مركّز للأخبار والكرة الأرضية لدول {', '.join(iso_list)} ومراجعة ملخصاتها.",
            "action_type": "refresh_country_news",
            "action_payload": {"iso3_list": iso_list},
            "evidence_urls": [],
        })

    return {
        "name": "Anomaly-Scout",
        "tier": 3,
        "status": "ok",
        "sources_checked": sources_checked,
        "metrics": {
            "countries_monitored": len(countries),
            "high_risk_count": len(high_risk),
            "stale_priority_detected": len(stale_priority),
        },
        "findings": findings,
        "auto_actions": auto_actions,
    }


def _sub_source_health_scout(mode: str) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    sources_checked: List[str] = []
    active_sources = list(NewsSourceConfig.objects.filter(is_active=True))
    existing_urls = {s.rss_url.strip().rstrip("/").lower() for s in NewsSourceConfig.objects.all()}
    existing_names = {s.name.strip().lower() for s in NewsSourceConfig.objects.all()}

    checked_live = 0
    dead_found = 0
    if mode == "deep":
        # 1. Check active configured RSS feeds for broken/dead URLs
        for src in active_sources[:8]:
            ok, code, _ = _http_probe_rss(src.rss_url, timeout=5)
            sources_checked.append(src.rss_url)
            checked_live += 1
            if not ok:
                dead_found += 1
                findings.append({
                    "dedup_key": f"dead_source:{src.id}",
                    "agent_name": "CountryWatch-Agent",
                    "sub_agent_name": "SourceHealth-Scout",
                    "category": "news_source",
                    "severity": "medium",
                    "title_en": f"Configured RSS feed appears unreachable: {src.name}",
                    "title_ar": f"مصدر الأخبار يبدو غير متاح حالياً: {src.name}",
                    "rationale_en": f"Live HTTP probe of {src.rss_url} returned status {code or 'timeout/unreachable'} or non-RSS content.",
                    "rationale_ar": f"فحص الرابط المباشر {src.rss_url} أعاد رمز حالة {code or 'تعذر الاتصال'} أو محتوى غير صالح كخلاصة أخبار.",
                    "suggested_action_en": f"Disable '{src.name}' until its RSS endpoint recovers so ingestion stays fast.",
                    "suggested_action_ar": f"تعطيل المصدر '{src.name}' مؤقتاً حتى يعود للعمل لضمان سرعة التحديث.",
                    "action_type": "deactivate_news_source",
                    "action_payload": {"source_id": src.id, "source_name": src.name},
                    "evidence_urls": [src.rss_url],
                })

        # 2. Discover verified missing institutional feeds from the live internet
        added_suggestions = 0
        for cand in CANDIDATE_TRUSTED_FEEDS:
            if added_suggestions >= 2:
                break
            if cand["rss_url"].rstrip("/").lower() in existing_urls or cand["name"].lower() in existing_names:
                continue
            ok, code, items = _http_probe_rss(cand["rss_url"], timeout=5)
            sources_checked.append(cand["rss_url"])
            checked_live += 1
            if ok:
                added_suggestions += 1
                sample_title = items[0]["title"][:100] if items else "Verified live XML feed"
                findings.append({
                    "dedup_key": f"suggest_source:{cand['name'].lower()}",
                    "agent_name": "CountryWatch-Agent",
                    "sub_agent_name": "SourceHealth-Scout",
                    "category": "news_source",
                    "severity": "low",
                    "title_en": f"Add verified institutional feed: {cand['name']}",
                    "title_ar": f"إضافة مصدر أخبار رسمي موثق: {cand['name']}",
                    "rationale_en": f"Live internet check confirmed HTTP 200 RSS feed at {cand['rss_url']} ({cand['region_focus']}). Latest headline seen: \"{sample_title}\".",
                    "rationale_ar": f"تم التحقق المباشر عبر الإنترنت من صلاحية الرابط {cand['rss_url']} ({cand['region_focus']}). أحدث عنوان: \"{sample_title}\".",
                    "suggested_action_en": f"Approve to add '{cand['name']}' ({cand['trust_tier']}) to ATLAS live news ingestion.",
                    "suggested_action_ar": f"وافق لإضافة '{cand['name']}' ({cand['trust_tier']}) إلى منظومة جمع الأخبار الحية في أطلس.",
                    "action_type": "add_news_source",
                    "action_payload": cand,
                    "evidence_urls": [cand["rss_url"]],
                })
    else:
        sources_checked.append(f"SQLite NewsSourceConfig ({len(active_sources)} active)")

    return {
        "name": "SourceHealth-Scout",
        "tier": 3,
        "status": "ok",
        "sources_checked": sources_checked,
        "metrics": {
            "active_sources": len(active_sources),
            "live_urls_probed": checked_live,
            "unreachable_feeds": dead_found,
        },
        "findings": findings,
        "auto_actions": [],
    }


def run_country_watch_agent(mode: str, allow_auto_fix: bool) -> Dict[str, Any]:
    s1, ms1 = _timed(_sub_anomaly_scout, mode, allow_auto_fix)
    s1["duration_ms"] = ms1
    s2, ms2 = _timed(_sub_source_health_scout, mode)
    s2["duration_ms"] = ms2
    return {
        "name": "CountryWatch-Agent",
        "role": "Global 222-Country Risk & Feed Watchdog",
        "tier": 2,
        "status": "ok",
        "duration_ms": ms1 + ms2,
        "sub_sub_agents": [s1, s2],
        "findings": s1["findings"] + s2["findings"],
        "auto_actions": s1["auto_actions"] + s2["auto_actions"],
    }


# ──────────────────────────────────────────────────────────────────────────────
# TIER 2 #2: StatsAudit-Agent (Sub-Sub: Freshness-Auditor + UserPulse-Analyst)
# ──────────────────────────────────────────────────────────────────────────────
def _sub_freshness_auditor(mode: str, allow_auto_fix: bool) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    auto_actions: List[Dict[str, Any]] = []
    sources_checked = ["CommodityLivePrice", "mlops_status.json", "TrackRecordEntry", "DataQualityAudit"]
    now = timezone.now()

    latest_mkt = CommodityLivePrice.objects.aggregate(latest=Max("timestamp"))["latest"]
    mkt_age_hours = round((now - latest_mkt).total_seconds() / 3600.0, 2) if latest_mkt else 999.0

    # Hybrid Safe Auto-Fix: refresh live FX, Gold, Oil, Wheat if > 4 hours old
    if mkt_age_hours > 4.0:
        if allow_auto_fix:
            try:
                from apps.realtime.services.market_ingest import ingest_commodity_prices
                ingest_commodity_prices(include_history=False)
                auto_actions.append({
                    "dedup_key": f"auto:refresh_markets:{now.strftime('%Y-%m-%d-%H')}",
                    "agent_name": "StatsAudit-Agent",
                    "sub_agent_name": "Freshness-Auditor",
                    "category": "data_freshness",
                    "severity": "low",
                    "title_en": f"Auto-refreshed stale live FX, Gold, and Oil prices (were {mkt_age_hours:.1f}h old)",
                    "title_ar": f"تم تحديث أسعار الصرف والذهب والنفط تلقائياً (كانت قديمة بـ {mkt_age_hours:.1f} ساعة)",
                    "rationale_en": "Live market timestamps exceeded the 4-hour freshness threshold. Automatically pulled fresh quotes.",
                    "rationale_ar": "تجاوز عمر أسعار السوق المباشرة حد ٤ ساعات، فتم جلب أحدث الأسعار تلقائياً.",
                    "suggested_action_en": "Completed automatically under Hybrid 24/7 mode.",
                    "suggested_action_ar": "نُفذ تلقائياً ضمن وضع التشغيل الهجين على مدار ٢٤ ساعة.",
                    "action_type": "refresh_markets",
                    "action_payload": {},
                    "evidence_urls": [],
                    "execution_result": "Refreshed live FX, Gold, Brent Oil, and Wheat quotes.",
                })
                mkt_age_hours = 0.0
            except Exception as exc:
                findings.append({
                    "dedup_key": f"stale_markets:{now.date().isoformat()}",
                    "agent_name": "StatsAudit-Agent",
                    "sub_agent_name": "Freshness-Auditor",
                    "category": "data_freshness",
                    "severity": "high",
                    "title_en": f"Live market quotes are stale ({mkt_age_hours:.1f} hours old)",
                    "title_ar": f"أسعار السوق المباشرة متأخرة ({mkt_age_hours:.1f} ساعة)",
                    "rationale_en": f"Auto-refresh attempt failed ({str(exc)[:120]}). USD/EGP, Gold, and Brent Oil quotes need manual retry.",
                    "rationale_ar": f"تعذر التحديث التلقائي ({str(exc)[:120]}). أسعار الصرف والذهب والنفط بحاجة لإعادة تحديث.",
                    "suggested_action_en": "Click Approve to retry live market price ingestion now.",
                    "suggested_action_ar": "اضغط موافقة لإعادة جلب أسعار السوق الحية الآن.",
                    "action_type": "refresh_markets",
                    "action_payload": {},
                    "evidence_urls": [],
                })
        else:
            findings.append({
                "dedup_key": f"stale_markets:{now.date().isoformat()}",
                "agent_name": "StatsAudit-Agent",
                "sub_agent_name": "Freshness-Auditor",
                "category": "data_freshness",
                "severity": "medium",
                "title_en": f"Live market quotes are {mkt_age_hours:.1f} hours old",
                "title_ar": f"أسعار السوق المباشرة أقدم من {mkt_age_hours:.1f} ساعة",
                "rationale_en": "FX, 21K Gold, and Brent Crude quotes are older than the 4-hour SLA.",
                "rationale_ar": "أسعار الصرف والذهب عيار ٢١ وخام برنت تجاوزت حد التحديث البالغ ٤ ساعات.",
                "suggested_action_en": "Approve to refresh live commodity and FX prices immediately.",
                "suggested_action_ar": "وافق لتحديث أسعار السلع والصرف فوراً.",
                "action_type": "refresh_markets",
                "action_payload": {},
                "evidence_urls": [],
            })

    # Check MLOps daily recalibration freshness
    mlops_path = Path(settings.BASE_DIR) / "results" / "early_warning" / "mlops_status.json"
    ml_stale_hours = None
    if mlops_path.exists():
        try:
            st = json.loads(mlops_path.read_text(encoding="utf-8"))
            last_ml = st.get("last_daily_ml_utc")
            if last_ml:
                dt = datetime.fromisoformat(last_ml.replace("Z", "+00:00"))
                ml_stale_hours = round((datetime.now(dt_tz.utc) - dt).total_seconds() / 3600.0, 1)
                if ml_stale_hours > 30.0:
                    findings.append({
                        "dedup_key": f"stale_ml_model:{now.date().isoformat()}",
                        "agent_name": "StatsAudit-Agent",
                        "sub_agent_name": "Freshness-Auditor",
                        "category": "data_freshness",
                        "severity": "medium",
                        "title_en": f"Daily ML risk recalibration overdue ({ml_stale_hours:.0f}h since last fit)",
                        "title_ar": f"إعادة معايرة نموذج المخاطر اليومية متأخرة ({ml_stale_hours:.0f} ساعة)",
                        "rationale_en": f"Stage-B geopolitical/news Ridge model was last recalibrated {ml_stale_hours:.0f} hours ago (target: every 24h).",
                        "rationale_ar": f"آخر معايرة لنموذج المخاطر كانت قبل {ml_stale_hours:.0f} ساعة (الهدف: كل ٢٤ ساعة).",
                        "suggested_action_en": "Approve to trigger a fresh Stage-B ML recalibration now.",
                        "suggested_action_ar": "وافق لتشغيل معايرة جديدة لنموذج المخاطر الآن.",
                        "action_type": "run_ml_recalibration",
                        "action_payload": {},
                        "evidence_urls": [],
                    })
        except Exception:
            pass

    # Check Track Record pending predictions needing verification
    pending_tr = TrackRecordEntry.objects.filter(
        outcome_status="pending",
        prediction_date__lte=(now - timedelta(days=30)).date(),
    ).count()
    if pending_tr > 0:
        findings.append({
            "dedup_key": f"track_record_pending:{pending_tr}",
            "agent_name": "StatsAudit-Agent",
            "sub_agent_name": "Freshness-Auditor",
            "category": "data_freshness",
            "severity": "low",
            "title_en": f"{pending_tr} Track Record predictions are past 30 days and awaiting verification",
            "title_ar": f"{pending_tr} توقعات في سجل الدقة تجاوزت ٣٠ يوماً وبانتظار التحقق",
            "rationale_en": "Updating actual outcomes in the public Track Record builds credibility and recalibrates forecast intervals.",
            "rationale_ar": "تحديث النتائج الفعلية في سجل الدقة يعزز مصداقية المنصة ويحسّن نطاقات التوقعات.",
            "suggested_action_en": "Review pending entries on /trust/ and log actual observed values.",
            "suggested_action_ar": "راجع التوقعات المعلقة في صفحة سجل الدقة وسجّل القيم الفعلية.",
            "action_type": "advisory_feature",
            "action_payload": {"area": "track_record", "pending_count": pending_tr},
            "evidence_urls": [],
        })

    dq_anomalies = DataQualityAudit.objects.filter(is_anomaly_detected=True).count()
    return {
        "name": "Freshness-Auditor",
        "tier": 3,
        "status": "ok",
        "sources_checked": sources_checked,
        "metrics": {
            "market_age_hours": mkt_age_hours,
            "ml_age_hours": ml_stale_hours,
            "dq_anomalies": dq_anomalies,
            "pending_track_record": pending_tr,
        },
        "findings": findings,
        "auto_actions": auto_actions,
    }


def _sub_user_pulse_analyst(mode: str, allow_auto_fix: bool = False) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    auto_actions: List[Dict[str, Any]] = []
    sources_checked = ["UserFeedback (Shared Reel Votes)", "CommunityPriceReport", "CitizenGroundReport", "UserActivityEvent Behavioral Anomaly Detector"]

    # 1. Detect heavily disliked News Reels from shared user votes
    fb_rows = (
        UserFeedback.objects.filter(target_type="headline")
        .values("target_id")
        .annotate(
            up=Count("id", filter=None),
        )
    )
    # Count manually cleanly across Django versions
    vote_map: Dict[int, Dict[str, int]] = {}
    for row in UserFeedback.objects.filter(target_type="headline").values("target_id", "is_useful"):
        try:
            hid = int(row["target_id"])
        except (TypeError, ValueError):
            continue
        bucket = vote_map.setdefault(hid, {"up": 0, "down": 0})
        if row["is_useful"]:
            bucket["up"] += 1
        else:
            bucket["down"] += 1

    disliked_ids = [hid for hid, c in vote_map.items() if c["down"] >= 2 and c["down"] > c["up"]]
    if disliked_ids:
        for h in NewsHeadline.objects.filter(id__in=disliked_ids, is_relevant=True)[:3]:
            c = vote_map[h.id]
            findings.append({
                "dedup_key": f"disliked_reel:{h.id}",
                "agent_name": "StatsAudit-Agent",
                "sub_agent_name": "UserPulse-Analyst",
                "category": "content_quality",
                "severity": "medium",
                "title_en": f"Readers flagged reel as unhelpful ({c['down']} dislikes vs {c['up']} likes)",
                "title_ar": f"أشار المستخدمون أن هذا الخبر غير مفيد ({c['down']} عدم إعجاب مقابل {c['up']} إعجاب)",
                "rationale_en": f"Headline \"{h.title[:130]}\" ({h.source}) received negative shared community feedback.",
                "rationale_ar": f"العنوان \"{h.title[:130]}\" ({h.source}) تلقى تقييماً سلبياً متكرراً من المستخدمين.",
                "suggested_action_en": "Approve to demote this reel from the live News Reels feed.",
                "suggested_action_ar": "وافق لاستبعاد هذا الخبر من قائمة الأخبار الظاهرة للمستخدمين.",
                "action_type": "demote_headline",
                "action_payload": {"headline_id": h.id, "title": h.title[:140]},
                "evidence_urls": [h.url] if h.url else [],
            })

    # 2. Check flagged community staple price outliers waiting for Admin moderation
    flagged_qs = CommunityPriceReport.objects.filter(moderation_status="flagged").order_by("-reported_at")
    flagged_cnt = flagged_qs.count()
    if flagged_cnt > 0:
        sample = list(flagged_qs[:3])
        sample_str = "; ".join(f"{p.item_name_en} {p.reported_price} {p.currency} ({p.area})" for p in sample)
        findings.append({
            "dedup_key": f"flagged_prices:{flagged_cnt}:{sample[0].id}",
            "agent_name": "StatsAudit-Agent",
            "sub_agent_name": "UserPulse-Analyst",
            "category": "content_quality",
            "severity": "medium" if flagged_cnt < 5 else "high",
            "title_en": f"{flagged_cnt} flagged community price report{'s' if flagged_cnt != 1 else ''} awaiting review",
            "title_ar": f"{flagged_cnt} بلاغات أسعار مجتمعية مشبوهة بانتظار المراجعة",
            "rationale_en": f"Outlier filter flagged unusual local staple reports: {sample_str}.",
            "rationale_ar": f"رصد مرشح القيم الشاذة بلاغات غير معتادة للأسعار: {sample_str}.",
            "suggested_action_en": "Review in the Flagged Prices panel below or approve cleanup of confirmed outliers.",
            "suggested_action_ar": "راجعها في قسم الأسعار المشبوهة أدناه أو وافق على تنظيف القيم الشاذة.",
            "action_type": "moderate_flagged_prices",
            "action_payload": {"report_ids": [p.id for p in sample], "action": "removed"},
            "evidence_urls": [],
        })

    # 3. Check live Resident Ground Reports stress spikes
    week_ago = timezone.now() - timedelta(days=7)
    hot_stress = (
        CitizenGroundReport.objects.filter(source_type="resident_live", created_at__gte=week_ago)
        .values("country_iso3")
        .annotate(avg_stress=Avg("stress_level"), cnt=Count("id"))
        .filter(avg_stress__gte=4.0, cnt__gte=2)
    )
    for hs in hot_stress[:2]:
        iso = hs["country_iso3"]
        findings.append({
            "dedup_key": f"ground_stress:{iso}:{timezone.now().date().isoformat()}",
            "agent_name": "StatsAudit-Agent",
            "sub_agent_name": "UserPulse-Analyst",
            "category": "country_alert",
            "severity": "high",
            "title_en": f"Residents in {iso} reporting severe daily stress ({hs['avg_stress']:.1f}/5)",
            "title_ar": f"السكان في {iso} يبلغون عن ضغط معيشي مرتفع ({hs['avg_stress']:.1f}/٥)",
            "rationale_en": f"{hs['cnt']} live resident reports from {iso} in the past 7 days averaged {hs['avg_stress']:.1f}/5 stress.",
            "rationale_ar": f"{hs['cnt']} تقارير حية من سكان {iso} خلال ٧ أيام بمتوسط ضغط {hs['avg_stress']:.1f}/٥.",
            "suggested_action_en": f"Trigger a fresh live news sweep for {iso} to capture emerging on-the-ground developments.",
            "suggested_action_ar": f"شغّل مسح أخبار فوري لـ {iso} لرصد التطورات الميدانية.",
            "action_type": "refresh_country_news",
            "action_payload": {"iso3_list": [iso]},
            "evidence_urls": [],
        })

    # 4. Closed-Loop Behavioral Anomaly Detector (User Interest Surges & High Page Drop-Offs)
    anomalies_detected = 0
    try:
        from src.analytics.user_behavior_ds import detect_behavioral_anomalies
        anom_res = detect_behavioral_anomalies(days_baseline=14)
        anoms = anom_res.get("anomalies") or []
        anomalies_detected = len(anoms)
        surging_isos = anom_res.get("surging_countries") or []

        for an in anoms[:3]:
            if an["type"] == "country_interest_surge":
                iso_s = an["target"]
                findings.append({
                    "dedup_key": f"behavior_surge:{iso_s}:{timezone.now().date().isoformat()}",
                    "agent_name": "StatsAudit-Agent",
                    "sub_agent_name": "UserPulse-Analyst",
                    "category": "country_alert",
                    "severity": an.get("severity", "medium"),
                    "title_en": an["title_en"],
                    "title_ar": an["title_ar"],
                    "rationale_en": f"Users showed a {an['surge_ratio']}x surge in exploring {an['country_name']} ({an['count_24h']} interactions in 24h vs {an['baseline_daily_avg']}/day baseline, Z={an['z_score']}).",
                    "rationale_ar": f"سجل المستخدمون ارتفاعاً بـ {an['surge_ratio']} ضعف في استكشاف {an['country_name']} خلال ٢٤ ساعة.",
                    "suggested_action_en": an["action_en"],
                    "suggested_action_ar": an["action_ar"],
                    "action_type": "refresh_country_news",
                    "action_payload": {"iso3_list": [iso_s]},
                    "evidence_urls": [],
                })
            elif an["type"] == "high_page_dropoff":
                findings.append({
                    "dedup_key": f"behavior_dropoff:{an['target']}:{timezone.now().date().isoformat()}",
                    "agent_name": "StatsAudit-Agent",
                    "sub_agent_name": "UserPulse-Analyst",
                    "category": "feature_idea",
                    "severity": "medium",
                    "title_en": an["title_en"],
                    "title_ar": an["title_ar"],
                    "rationale_en": f"Markov session analysis flagged a {an['drop_off_rate_pct']}% exit rate on {an['target']} across {an['departures']} sessions.",
                    "rationale_ar": f"رصد تحليل مسارات التنقل معدل خروج {an['drop_off_rate_pct']}% في صفحة {an['target']}.",
                    "suggested_action_en": an["action_en"],
                    "suggested_action_ar": an["action_ar"],
                    "action_type": "advisory_feature",
                    "action_payload": {"page_key": an["target"], "drop_off_rate_pct": an["drop_off_rate_pct"]},
                    "evidence_urls": [],
                })

        # Safe Hybrid Auto-Fix: auto-prioritize fresh news ingestion for top 2 surging countries
        if allow_auto_fix and surging_isos:
            top_surge = surging_isos[:2]
            try:
                from apps.realtime.services.rss_ingest import ingest_global_country_news
                from apps.api.services.v2_engines import invalidate_globe_cache
                st = ingest_global_country_news(iso_subset=top_surge, max_per_country=2, max_workers=2)
                invalidate_globe_cache()
                created = int(st.get("headlines_created") or 0)
                auto_actions.append({
                    "dedup_key": f"auto:behavior_surge_news:{','.join(top_surge)}:{timezone.now().date().isoformat()}",
                    "agent_name": "StatsAudit-Agent",
                    "sub_agent_name": "UserPulse-Analyst",
                    "category": "country_alert",
                    "severity": "low",
                    "title_en": f"Auto-prioritized live news for user-surging countries ({', '.join(top_surge)})",
                    "title_ar": f"تحديث تلقائي لأخبار الدول الأكثر بحثاً من المستخدمين ({', '.join(top_surge)})",
                    "rationale_en": f"Behavioral anomaly detector spotted sudden user interest in {', '.join(top_surge)}; automatically pulled {created} fresh headlines.",
                    "rationale_ar": f"رصد كاشف السلوك زيادة مفاجئة في اهتمام المستخدمين بـ {', '.join(top_surge)} فتم جلب {created} خبراً جديداً تلقائياً.",
                    "suggested_action_en": "Completed automatically under closed-loop behavioral MLOps.",
                    "suggested_action_ar": "تم التنفيذ تلقائياً ضمن حلقة التغذية السلوكية الذكية.",
                    "action_type": "refresh_country_news",
                    "action_payload": {"iso3_list": top_surge},
                    "evidence_urls": [],
                    "execution_result": f"Auto-fetched {created} headlines for surging countries {top_surge}",
                })
            except Exception:
                pass
    except Exception:
        pass

    return {
        "name": "UserPulse-Analyst",
        "tier": 3,
        "status": "ok",
        "sources_checked": sources_checked,
        "metrics": {
            "reels_with_votes": len(vote_map),
            "disliked_reels_flagged": len(disliked_ids),
            "flagged_community_prices": flagged_cnt,
            "behavioral_anomalies_detected": anomalies_detected,
        },
        "findings": findings,
        "auto_actions": auto_actions,
    }


def run_stats_audit_agent(mode: str, allow_auto_fix: bool) -> Dict[str, Any]:
    s1, ms1 = _timed(_sub_freshness_auditor, mode, allow_auto_fix)
    s1["duration_ms"] = ms1
    s2, ms2 = _timed(_sub_user_pulse_analyst, mode, allow_auto_fix)
    s2["duration_ms"] = ms2
    return {
        "name": "StatsAudit-Agent",
        "role": "Website Statistics, Freshness & User Feedback Auditor",
        "tier": 2,
        "status": "ok",
        "duration_ms": ms1 + ms2,
        "sub_sub_agents": [s1, s2],
        "findings": s1["findings"] + s2["findings"],
        "auto_actions": s1["auto_actions"] + s2["auto_actions"],
    }


# ──────────────────────────────────────────────────────────────────────────────
# TIER 2 #3: WebScout-Agent (Sub-Sub: WebRelease-Scout + CoverageGap-Scout)
# ──────────────────────────────────────────────────────────────────────────────
def _sub_web_release_scout(mode: str) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    sources_checked: List[str] = []
    external_headlines_seen = 0
    wb_newer_detected = False

    if mode != "deep":
        return {
            "name": "WebRelease-Scout",
            "tier": 3,
            "status": "standby",
            "sources_checked": ["Deferred to 6-hour Deep Internet Sweep to keep server CPU low"],
            "metrics": {"external_headlines_scanned": 0, "wb_newer_year": False},
            "findings": [],
            "auto_actions": [],
        }

    # 1. Check live World Bank API v2 for any newer official CPI year than ATLAS Warehouse
    wb_url = "https://api.worldbank.org/v2/country/EGY;IND;PAK;ARE/indicator/FP.CPI.TOTL.ZG?format=json&mrv=1"
    sources_checked.append(wb_url)
    try:
        r = requests.get(wb_url, headers=HTTP_HEADERS, timeout=6)
        if r.status_code == 200:
            payload = r.json()
            rows = payload[1] if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list) else []
            local_max = (
                MacroObservation.objects.filter(indicator_id="FP.CPI.TOTL.ZG")
                .aggregate(mx=Max("year"))["mx"]
                or 0
            )
            newer_hits = []
            newer_observations = []
            for row in rows:
                try:
                    yr = int(row.get("date") or 0)
                    val = row.get("value")
                    iso = (row.get("countryiso3code") or "").strip().upper()
                    if yr > local_max and val is not None and iso:
                        fval = round(float(val), 4)
                        newer_hits.append(f"{iso} ({yr}: {fval:.1f}%)")
                        newer_observations.append({
                            "iso3": iso,
                            "indicator_code": "FP.CPI.TOTL.ZG",
                            "year": yr,
                            "value": fval,
                        })
                except Exception:
                    continue
            if newer_hits:
                wb_newer_detected = True
                findings.append({
                    "dedup_key": f"wb_new_cpi_year:{local_max}",
                    "agent_name": "WebScout-Agent",
                    "sub_agent_name": "WebRelease-Scout",
                    "category": "web_intel",
                    "severity": "high",
                    "title_en": f"Newer World Bank official inflation release detected online (beyond {local_max})",
                    "title_ar": f"صدور بيانات تضخم رسمية أحدث من البنك الدولي (أحدث من {local_max})",
                    "rationale_en": f"Live World Bank API returned newer official CPI observations not yet in ATLAS warehouse (local max year {local_max}): {', '.join(newer_hits)}.",
                    "rationale_ar": f"كشف فحص واجهة البنك الدولي عن بيانات تضخم رسمية أحدث من المخزنة حالياً ({local_max}): {', '.join(newer_hits)}.",
                    "suggested_action_en": "Sync official World Bank observations into the ATLAS MacroObservation warehouse, recompute 2000–2026 mathematical hardship equations, and refresh the 3D Globe cache.",
                    "suggested_action_ar": "مزامنة بيانات البنك الدولي الرسمية إلى مستودع بيانات أطلس، وإعادة حساب معادلات المخاطر والضغط المعيشي وتحديث الكرة ثلاثية الأبعاد.",
                    "action_type": "sync_world_bank_release",
                    "action_payload": {
                        "source": "world_bank_api",
                        "min_year": local_max + 1,
                        "hits": newer_hits,
                        "observations": newer_observations,
                    },
                    "evidence_urls": [wb_url],
                })
    except Exception:
        pass

    # 2. Check live external economic/crisis websites (BBC Business + ReliefWeb) for breaking shocks missing in ATLAS
    recent_titles = list(
        NewsHeadline.objects.filter(published_at__gte=timezone.now() - timedelta(days=3))
        .values_list("title", flat=True)[:250]
    )
    local_token_sets = [_norm_tokens(t) for t in recent_titles]
    shock_kw = ("oil", "inflation", "tariff", "central bank", "interest rate", "wheat", "food", "suez", "red sea", "crisis", "war", "strike", "currency", "imf", "debt", "sanction", "energy")

    external_feeds = [
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
        ("ReliefWeb Crisis Updates", "https://reliefweb.int/updates/rss.xml"),
    ]
    missing_breaking: List[Dict[str, str]] = []
    for label, url in external_feeds:
        sources_checked.append(url)
        ok, _, items = _http_probe_rss(url, timeout=6)
        if not ok:
            continue
        external_headlines_seen += len(items)
        for it in items:
            title = it["title"]
            low = title.lower()
            if not any(k in low for k in shock_kw):
                continue
            toks = _norm_tokens(title)
            if not toks:
                continue
            already_covered = any(
                len(toks & lt) >= max(2, min(4, int(len(toks) * 0.45)))
                for lt in local_token_sets
            )
            if not already_covered:
                missing_breaking.append({"source": label, "title": title, "link": it.get("link") or url})
                if len(missing_breaking) >= 3:
                    break

    if missing_breaking:
        all_titles = " | ".join(f"[{m['source']}] {m['title']}" for m in missing_breaking[:3])
        findings.append({
            "dedup_key": f"web_missing_stories:{timezone.now().date().isoformat()}",
            "agent_name": "WebScout-Agent",
            "sub_agent_name": "WebRelease-Scout",
            "category": "web_intel",
            "severity": "medium",
            "title_en": f"{len(missing_breaking)} breaking macro/crisis web stories not yet in ATLAS feed",
            "title_ar": f"{len(missing_breaking)} أخبار اقتصادية وأزمات عاجلة على الإنترنت غير مضافة بعد في أطلس",
            "rationale_en": f"Live scan of external institutional feeds spotted high-signal stories absent from recent ATLAS reels: {all_titles}.",
            "rationale_ar": f"رصد الفحص الحي للمواقع الرسمية أخباراً مهمة لم تدخل بعد في شريط أخبار أطلس: {all_titles}.",
            "suggested_action_en": "Approve to trigger an immediate live news & RSS ingestion pass across priority economies.",
            "suggested_action_ar": "وافق لتشغيل سحب فوري للأخبار والخلاصات الحية عبر الدول ذات الأولوية.",
            "action_type": "refresh_country_news",
            "action_payload": {"iso3_list": ["EGY", "ARE", "IND", "PAK", "UKR", "SDN"], "include_rss": True},
            "evidence_urls": [m["link"] for m in missing_breaking[:3] if m.get("link")],
        })

    return {
        "name": "WebRelease-Scout",
        "tier": 3,
        "status": "ok",
        "sources_checked": sources_checked,
        "metrics": {
            "external_headlines_scanned": external_headlines_seen,
            "missing_breaking_found": len(missing_breaking),
            "wb_newer_year": wb_newer_detected,
        },
        "findings": findings,
        "auto_actions": [],
    }


def _sub_coverage_gap_scout(mode: str) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    sources_checked = ["src/llm/atlas_rag.py Trade-Link Profiles", "ATLAS 222-Country Coverage"]

    from apps.api.services.v2_engines import get_globe_risk_dataset
    from src.llm.atlas_rag import REGIONAL_CORRIDOR_TERMS

    globe = get_globe_risk_dataset()
    countries = globe.get("countries") or []

    # 1. Suggest adding bilateral trade-link RAG profiles for high-risk economies missing them
    missing_rag_profiles = [
        c for c in sorted(countries, key=lambda x: float(x.get("effective_realtime_risk_pct") or 0), reverse=True)
        if float(c.get("effective_realtime_risk_pct") or 0) >= 65.0
        and c.get("iso3") not in REGIONAL_CORRIDOR_TERMS
    ][:5]
    if missing_rag_profiles:
        names = ", ".join(f"{c.get('name', c['iso3'])} ({c['iso3']})" for c in missing_rag_profiles)
        findings.append({
            "dedup_key": "rag_trade_gap:global",
            "agent_name": "WebScout-Agent",
            "sub_agent_name": "CoverageGap-Scout",
            "category": "feature_idea",
            "severity": "low",
            "title_en": f"Expand Hybrid RAG trade-corridor profiles for {len(missing_rag_profiles)} high-risk countries",
            "title_ar": f"توسيع خرائط التجارة في ذكاء أطلس لـ {len(missing_rag_profiles)} دول مرتفعة المخاطر",
            "rationale_en": f"High-risk economies currently using generic trade fallback in Explain Why: {names}. Adding their exact fuel, grain, and shipping corridors will sharpen household impact storytelling.",
            "rationale_ar": f"تعتمد هذه الدول حالياً على وصف تجاري عام في تفسير الأخبار: {names}. إضافة مسارات الطاقة والغذاء الخاصة بها سترفع دقة الشرح.",
            "suggested_action_en": "Add dedicated regional corridor & import-dependency entries in src/llm/atlas_rag.py for these economies.",
            "suggested_action_ar": "أضف ملفات مسارات التجارة والاعتماد على الواردات لهذه الدول في محرك البحث المعزز.",
            "action_type": "advisory_feature",
            "action_payload": {"suggested_isos": [c["iso3"] for c in missing_rag_profiles]},
            "evidence_urls": [],
        })

    # 2. In deep mode, check a small sample of recent News Reels external links for 404/broken URLs
    broken_links = 0
    if mode == "deep":
        recent_reels = list(
            NewsHeadline.objects.filter(is_relevant=True)
            .exclude(url="")
            .order_by("-published_at")[:5]
        )
        for h in recent_reels:
            sources_checked.append(h.url)
            try:
                resp = requests.head(h.url, headers=HTTP_HEADERS, timeout=4, allow_redirects=True)
                if resp.status_code in (404, 410):
                    broken_links += 1
                    findings.append({
                        "dedup_key": f"broken_reel_url:{h.id}",
                        "agent_name": "WebScout-Agent",
                        "sub_agent_name": "CoverageGap-Scout",
                        "category": "content_quality",
                        "severity": "medium",
                        "title_en": f"Broken source link (HTTP {resp.status_code}) on News Reel #{h.id}",
                        "title_ar": f"رابط مصدر معطل (HTTP {resp.status_code}) في بطاقة الخبر #{h.id}",
                        "rationale_en": f"External link for \"{h.title[:110]}\" returned HTTP {resp.status_code}. Readers clicking Source will hit a dead page.",
                        "rationale_ar": f"الرابط الخارجي للخبر \"{h.title[:110]}\" يعيد خطأ HTTP {resp.status_code}.",
                        "suggested_action_en": "Approve to demote this broken-link reel from the active feed.",
                        "suggested_action_ar": "وافق لإخفاء هذا الخبر ذي الرابط المعطل من شريط الأخبار.",
                        "action_type": "demote_headline",
                        "action_payload": {"headline_id": h.id, "title": h.title[:140]},
                        "evidence_urls": [h.url],
                    })
            except Exception:
                continue

    return {
        "name": "CoverageGap-Scout",
        "tier": 3,
        "status": "ok",
        "sources_checked": sources_checked,
        "metrics": {
            "missing_rag_trade_profiles": len(missing_rag_profiles),
            "broken_reel_links": broken_links,
        },
        "findings": findings,
        "auto_actions": [],
    }


def run_web_scout_agent(mode: str) -> Dict[str, Any]:
    s1, ms1 = _timed(_sub_web_release_scout, mode)
    s1["duration_ms"] = ms1
    s2, ms2 = _timed(_sub_coverage_gap_scout, mode)
    s2["duration_ms"] = ms2
    return {
        "name": "WebScout-Agent",
        "role": "Live Internet Releases & Site Expansion Scout",
        "tier": 2,
        "status": "ok",
        "duration_ms": ms1 + ms2,
        "sub_sub_agents": [s1, s2],
        "findings": s1["findings"] + s2["findings"],
        "auto_actions": [],
    }
