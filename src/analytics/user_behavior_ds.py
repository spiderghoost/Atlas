"""
ATLAS Behavioral Analytics & Product Data Science Engine
========================================================
Computes real, zero-synthetic behavioral intelligence for Platform Administrators:
  1. Page engagement & active foreground dwell time (total mins, mean & median dwell, stickiness).
  2. Role-segmented behavior matrix (Student vs. Teacher vs. Analyst vs. Citizen vs. Org Admin vs. Guest).
  3. Community Posts / News Reels leaderboard using Wilson 95% lower-bound quality ranking.
  4. Most explored economies, hourly rhythm, 14-day trend, device/language splits, bounce & return rates.
  5. Unsupervised K-Means behavioral user segmentation with StandardScaler & Silhouette Score selection.
"""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from django.db.models import Count, Q
from django.utils import timezone as dj_tz

from apps.platform_core.models import UserActivityEvent, UserFeedback
from apps.realtime.models import NewsHeadline
from apps.warehouse.models import Country

PAGE_LABELS: Dict[str, Tuple[str, str]] = {
    "overview": ("Home Overview", "الصفحة الرئيسية"),
    "globe": ("3D World Globe", "الكرة الأرضية ثلاثية الأبعاد"),
    "analytics": ("Country Analytics", "تحليلات الدول والتوقعات"),
    "news": ("News & Bill Impact", "الأخبار وأثرها على الفواتير"),
    "market": ("Grocery Market", "سوق السلع والميزانية"),
    "wallet_inflation": ("Inflation & Savings", "التضخم وحماية المدخرات"),
    "wallet_telegram": ("Telegram Wallet Bot", "بوت تليجرام للمحفظة"),
    "wallet_ask": ("Ask ATLAS AI", "اسأل أطلس الذكي"),
    "wallet_seasonal": ("Seasonal Planner", "مخطط المواسم"),
    "lab": ("Teaching Lab", "معمل التدريس والمحاكاة"),
    "org": ("Organization Portal", "بوابة المؤسسة"),
    "trust": ("Track Record", "سجل الشفافية والدقة"),
    "admin": ("Admin Control", "لوحة الإدارة"),
    "country_brief": ("Country Brief", "ملخص الدولة"),
    "landing": ("Landing / Sign In", "صفحة الدخول"),
}

ROLE_LABELS: Dict[str, Tuple[str, str]] = {
    "citizen": ("Citizen", "مواطن"),
    "student": ("Student", "طالب"),
    "teacher": ("Teacher", "أستاذ / معلم"),
    "analyst": ("Analyst", "محلل اقتصادي"),
    "org_admin": ("Org Admin", "مدير مؤسسة"),
    "admin": ("Admin", "مدير النظام"),
    "guest": ("Guest", "زائر"),
}

VALID_ROLES = set(ROLE_LABELS.keys())
VALID_EVENTS = {c[0] for c in UserActivityEvent.EVENT_CHOICES}


def normalize_page_key(path: str, explicit_key: str = "") -> str:
    k = (explicit_key or "").strip().lower()
    if k in PAGE_LABELS:
        return k
    p = (path or "").split("?")[0].strip().lower()
    if p in ("", "/"):
        return "landing"
    if p.startswith("/app"):
        return "overview"
    if p.startswith("/globe"):
        return "globe"
    if p.startswith("/analytics"):
        return "analytics"
    if p.startswith("/news"):
        return "news"
    if p.startswith("/market"):
        return "market"
    if p.startswith("/wallet/inflation"):
        return "wallet_inflation"
    if p.startswith("/wallet/telegram"):
        return "wallet_telegram"
    if p.startswith("/wallet/ask"):
        return "wallet_ask"
    if p.startswith("/wallet/seasonal"):
        return "wallet_seasonal"
    if p.startswith("/lab"):
        return "lab"
    if p.startswith("/org"):
        return "org"
    if p.startswith("/trust"):
        return "trust"
    if p.startswith("/admin-panel"):
        return "admin"
    if p.startswith("/brief"):
        return "country_brief"
    return "overview"


def wilson_lower_bound(likes: int, total: int, z: float = 1.96) -> float:
    """95% Wilson score lower bound so high-volume liked posts rank cleanly above single-vote ties."""
    if total <= 0:
        return 0.0
    phat = likes / total
    denom = 1.0 + (z * z) / total
    center = phat + (z * z) / (2.0 * total)
    margin = z * math.sqrt((phat * (1.0 - phat) + (z * z) / (4.0 * total)) / total)
    return max(0.0, round(((center - margin) / denom) * 100.0, 1))


def _label_cluster(avg_dwell: float, avg_pages: float, macro_s: float, wallet_s: float, lab_s: float, avg_ai: float) -> Tuple[str, str]:
    if lab_s >= 0.30:
        return ("Academic Lab Learners", "متعلمو معمل المحاكاة")
    if avg_dwell < 25.0 and avg_pages <= 1.6:
        return ("Quick Browsers", "متصفحون سريعون")
    if macro_s >= 0.45 and (avg_dwell >= 45.0 or avg_ai >= 0.5):
        return ("Deep Macro Researchers", "باحثو الاقتصاد الكلي")
    if wallet_s >= 0.45:
        return ("Daily Wallet & News Planners", "مخططو الميزانية والأخبار")
    return ("Balanced Multi-Page Explorers", "مستكشفون متوازنون")


def _run_kmeans_segmentation(actor_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Standardized K-Means behavioral clustering selecting optimal k via Silhouette Score
    (adheres strictly to ML best practices; never fabricates clusters with < 6 sessions).
    """
    if len(actor_rows) < 6:
        return {
            "status": "collecting",
            "sessions_analyzed": len(actor_rows),
            "min_sessions_needed": 6,
            "silhouette_score": None,
            "clusters": [],
            "note_en": f"Collecting behavioral sessions ({len(actor_rows)}/6 minimum needed before running K-Means segmentation).",
            "note_ar": f"جاري جمع جلسات الاستخدام ({len(actor_rows)}/6 كحد أدنى لتشغيل تصنيف K-Means).",
        }

    try:
        import numpy as np
        from sklearn.cluster import KMeans
        from sklearn.metrics import silhouette_score
        from sklearn.preprocessing import StandardScaler

        X = np.array(
            [
                [
                    math.log1p(max(0.0, r["dwell_sec"])),
                    float(r["distinct_pages"]),
                    math.log1p(max(0.0, r["events"])),
                    float(r["macro_share"]),
                    float(r["wallet_share"]),
                    float(r["lab_share"]),
                    float(r["ai_actions"]),
                ]
                for r in actor_rows
            ],
            dtype=float,
        )
        # Need enough distinct feature vectors for valid silhouette
        unique_rows = np.unique(np.round(X, 4), axis=0)
        if len(unique_rows) < 3:
            return {
                "status": "collecting",
                "sessions_analyzed": len(actor_rows),
                "min_sessions_needed": 6,
                "silhouette_score": None,
                "clusters": [],
                "note_en": "Need more diverse multi-page sessions before distinct behavioral personas emerge.",
                "note_ar": "نحتاج إلى مزيد من الجلسات المتنوعة لظهور أنماط استخدام متمايزة.",
            }

        X_scaled = StandardScaler().fit_transform(X)
        max_k = min(4, len(unique_rows) - 1)
        best_k = 2
        best_score = -1.0
        best_labels = None

        for k in range(2, max_k + 1):
            km = KMeans(n_clusters=k, n_init=10, random_state=42)
            lbls = km.fit_predict(X_scaled)
            if len(set(lbls)) < 2:
                continue
            sc = float(silhouette_score(X_scaled, lbls))
            if sc > best_score:
                best_score = sc
                best_k = k
                best_labels = lbls

        if best_labels is None:
            return {
                "status": "collecting",
                "sessions_analyzed": len(actor_rows),
                "min_sessions_needed": 6,
                "silhouette_score": None,
                "clusters": [],
                "note_en": "Behavioral sessions are currently too uniform to split into separate clusters.",
                "note_ar": "جلسات الاستخدام متقاربة جداً حالياً لتقسيمها إلى مجموعات منفصلة.",
            }

        grouped: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
        for row, cid in zip(actor_rows, best_labels):
            grouped[int(cid)].append(row)

        clusters = []
        used_names = set()
        for cid, members in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
            n_m = len(members)
            avg_dwell = round(sum(m["dwell_sec"] for m in members) / n_m, 1)
            avg_pages = round(sum(m["distinct_pages"] for m in members) / n_m, 1)
            macro_s = sum(m["macro_share"] for m in members) / n_m
            wallet_s = sum(m["wallet_share"] for m in members) / n_m
            lab_s = sum(m["lab_share"] for m in members) / n_m
            avg_ai = round(sum(m["ai_actions"] for m in members) / n_m, 2)
            role_counts: Dict[str, int] = defaultdict(int)
            for m in members:
                role_counts[m["role"]] += 1
            dom_role = max(role_counts.items(), key=lambda kv: kv[1])[0]
            nm_en, nm_ar = _label_cluster(avg_dwell, avg_pages, macro_s, wallet_s, lab_s, avg_ai)
            if nm_en in used_names:
                nm_en = f"{nm_en} ({ROLE_LABELS.get(dom_role, (dom_role, dom_role))[0]})"
                nm_ar = f"{nm_ar} ({ROLE_LABELS.get(dom_role, (dom_role, dom_role))[1]})"
            used_names.add(nm_en)
            clusters.append(
                {
                    "cluster_id": cid,
                    "name_en": nm_en,
                    "name_ar": nm_ar,
                    "sessions": n_m,
                    "share_pct": round((n_m / len(actor_rows)) * 100.0, 1),
                    "avg_dwell_sec": avg_dwell,
                    "avg_pages": avg_pages,
                    "avg_ai_actions": avg_ai,
                    "dominant_role": dom_role,
                    "dominant_role_label": ROLE_LABELS.get(dom_role, (dom_role, dom_role))[0],
                }
            )

        return {
            "status": "ready",
            "k": best_k,
            "sessions_analyzed": len(actor_rows),
            "silhouette_score": round(best_score, 3),
            "clusters": clusters,
            "note_en": f"K-Means segmented {len(actor_rows)} active sessions into {best_k} behavioral personas (Silhouette = {best_score:.2f}).",
            "note_ar": f"قسّم نموذج K-Means عدد {len(actor_rows)} جلسة نشطة إلى {best_k} شرائح سلوكية (معامل التمايز = {best_score:.2f}).",
        }
    except Exception as exc:
        return {
            "status": "error",
            "sessions_analyzed": len(actor_rows),
            "silhouette_score": None,
            "clusters": [],
            "note_en": f"Clustering skipped: {exc}",
            "note_ar": "تعذر تشغيل التجميع السلوكي حالياً.",
        }


def compute_admin_behavior_analytics(days: int = 30, role_filter: str = "all") -> Dict[str, Any]:
    """Computes the full Admin Data Science & User Behavior dashboard payload."""
    now = dj_tz.now()
    qs = UserActivityEvent.objects.all()
    if days and days > 0:
        cutoff = now - timedelta(days=days)
        qs = qs.filter(created_at__gte=cutoff)

    rf = (role_filter or "all").strip().lower()
    if rf != "all" and rf in VALID_ROLES:
        qs = qs.filter(role=rf)

    events = list(
        qs.values(
            "id",
            "user_id",
            "session_key",
            "role",
            "event_type",
            "page_key",
            "duration_sec",
            "target_id",
            "lang",
            "device_type",
            "created_at",
        )[:25000]
    )

    total_events = len(events)
    page_views_by_page: Dict[str, int] = defaultdict(int)
    dwell_by_page: Dict[str, float] = defaultdict(float)
    sess_page_dwell: Dict[Tuple[str, str], float] = defaultdict(float)
    page_sessions: Dict[str, set] = defaultdict(set)

    role_events: Dict[str, int] = defaultdict(int)
    role_visits: Dict[str, int] = defaultdict(int)
    role_dwell: Dict[str, float] = defaultdict(float)
    role_sessions: Dict[str, set] = defaultdict(set)
    role_ai: Dict[str, int] = defaultdict(int)
    role_page_dwell: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    role_page_visits: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

    actor_dwell: Dict[str, float] = defaultdict(float)
    actor_pages: Dict[str, set] = defaultdict(set)
    actor_events: Dict[str, int] = defaultdict(int)
    actor_role: Dict[str, str] = {}
    actor_days: Dict[str, set] = defaultdict(set)
    actor_page_hits: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    actor_ai: Dict[str, int] = defaultdict(int)
    actor_voted: set = set()
    actor_country_explored: set = set()

    country_hits: Dict[str, int] = defaultdict(int)
    hourly_counts: Dict[int, int] = defaultdict(int)
    daily_events: Dict[str, int] = defaultdict(int)
    daily_dwell_min: Dict[str, float] = defaultdict(float)
    device_counts: Dict[str, int] = defaultdict(int)
    lang_counts: Dict[str, int] = defaultdict(int)
    feature_counts: Dict[str, int] = defaultdict(int)

    AI_EVENTS = {"ai_chart_explain", "reel_explain", "ask_ai", "whatif_sim", "shock_sim"}

    for ev in events:
        actor = f"u:{ev['user_id']}" if ev["user_id"] else f"s:{ev['session_key']}"
        role = ev["role"] if ev["role"] in VALID_ROLES else "guest"
        pk = ev["page_key"] if ev["page_key"] in PAGE_LABELS else "overview"
        etype = ev["event_type"]
        dur = max(0.0, min(1800.0, float(ev["duration_sec"] or 0.0)))
        dt = ev["created_at"]
        day_str = dt.strftime("%Y-%m-%d")

        actor_role[actor] = role
        actor_events[actor] += 1
        actor_pages[actor].add(pk)
        actor_days[actor].add(day_str)
        actor_page_hits[actor][pk] += 1
        role_events[role] += 1
        role_sessions[role].add(actor)
        feature_counts[etype] += 1

        hourly_counts[dt.hour] += 1
        daily_events[day_str] += 1
        if etype == "page_view":
            page_views_by_page[pk] += 1
            page_sessions[pk].add(actor)
            role_visits[role] += 1
            role_page_visits[role][pk] += 1
            device_counts[ev["device_type"] or "desktop"] += 1
            lang_counts[ev["lang"] or "en"] += 1
        if dur > 0:
            dwell_by_page[pk] += dur
            sess_page_dwell[(actor, pk)] += dur
            page_sessions[pk].add(actor)
            role_dwell[role] += dur
            role_page_dwell[role][pk] += dur
            actor_dwell[actor] += dur
            daily_dwell_min[day_str] += dur / 60.0

        if etype in AI_EVENTS:
            role_ai[role] += 1
            actor_ai[actor] += 1
        if etype == "reel_vote":
            actor_voted.add(actor)
        if etype in ("country_view", "ai_chart_explain", "whatif_sim", "shock_sim"):
            tid = (ev["target_id"] or "").strip().upper()
            if len(tid) == 3 and tid.isalpha():
                country_hits[tid] += 1
                actor_country_explored.add(actor)

    # 1. Page Engagement Ranking (sorted by total active time, then visits)
    all_pages_seen = set(page_views_by_page.keys()) | set(dwell_by_page.keys())
    page_rows = []
    for pk in all_pages_seen:
        visits = page_views_by_page[pk]
        tot_sec = round(dwell_by_page[pk], 1)
        per_sess_vals = [v for (a, p), v in sess_page_dwell.items() if p == pk and v > 0]
        denom = max(visits, len(per_sess_vals), 1)
        avg_sec = round(tot_sec / denom, 1) if tot_sec > 0 else 0.0
        med_sec = round(statistics.median(per_sess_vals), 1) if per_sess_vals else 0.0
        en_lbl, ar_lbl = PAGE_LABELS.get(pk, (pk, pk))
        eng_score = round(visits * math.log1p(avg_sec) + (tot_sec / 60.0) * 2.0, 1)
        page_rows.append(
            {
                "page_key": pk,
                "label_en": en_lbl,
                "label_ar": ar_lbl,
                "visits": visits,
                "unique_visitors": len(page_sessions[pk]),
                "total_dwell_sec": tot_sec,
                "total_dwell_min": round(tot_sec / 60.0, 1),
                "avg_dwell_sec": avg_sec,
                "median_dwell_sec": med_sec,
                "engagement_score": eng_score,
            }
        )
    page_rows.sort(key=lambda r: (r["total_dwell_sec"], r["visits"]), reverse=True)

    # 2. Role Segmentation & Role x Page Dwell Matrix
    role_summary = []
    top_page_keys = [p["page_key"] for p in page_rows[:6]]
    if not top_page_keys:
        top_page_keys = ["overview", "globe", "analytics", "news", "market", "lab"]

    for r_code in ["student", "teacher", "analyst", "citizen", "org_admin", "admin", "guest"]:
        sess_n = len(role_sessions[r_code])
        ev_n = role_events[r_code]
        vis_n = role_visits[r_code]
        tot_sec = round(role_dwell[r_code], 1)
        if ev_n == 0 and sess_n == 0:
            continue
        # Favorite page by dwell time (fallback to visits)
        p_d = role_page_dwell[r_code]
        p_v = role_page_visits[r_code]
        if p_d:
            fav_pk = max(p_d.items(), key=lambda kv: kv[1])[0]
        elif p_v:
            fav_pk = max(p_v.items(), key=lambda kv: kv[1])[0]
        else:
            fav_pk = "overview"
        r_en, r_ar = ROLE_LABELS[r_code]
        fp_en, fp_ar = PAGE_LABELS.get(fav_pk, (fav_pk, fav_pk))
        role_summary.append(
            {
                "role": r_code,
                "label_en": r_en,
                "label_ar": r_ar,
                "events": ev_n,
                "visits": vis_n,
                "unique_sessions": sess_n,
                "total_dwell_min": round(tot_sec / 60.0, 1),
                "avg_dwell_per_session_sec": round(tot_sec / max(sess_n, 1), 1),
                "ai_actions": role_ai[r_code],
                "top_page_key": fav_pk,
                "top_page_en": fp_en,
                "top_page_ar": fp_ar,
                "page_dwell_min": {pk: round(p_d.get(pk, 0.0) / 60.0, 2) for pk in top_page_keys},
                "page_visits": {pk: int(p_v.get(pk, 0)) for pk in top_page_keys},
            }
        )
    role_summary.sort(key=lambda r: (r["total_dwell_min"], r["events"]), reverse=True)

    # 3. Top Liked Posts (Shared News Reels Votes with Wilson 95% Ranking)
    fb_qs = UserFeedback.objects.filter(target_type__in=["headline", "news_reel"])
    if days and days > 0:
        fb_qs = fb_qs.filter(created_at__gte=now - timedelta(days=days))
    reel_votes = list(fb_qs.values("target_id", "is_useful"))
    votes_by_hid: Dict[int, Dict[str, int]] = defaultdict(lambda: {"likes": 0, "dislikes": 0})
    total_likes = 0
    total_dislikes = 0
    for rv in reel_votes:
        try:
            hid = int(rv["target_id"])
        except (TypeError, ValueError):
            continue
        if rv["is_useful"]:
            votes_by_hid[hid]["likes"] += 1
            total_likes += 1
        else:
            votes_by_hid[hid]["dislikes"] += 1
            total_dislikes += 1

    hl_map = {
        h.id: h
        for h in NewsHeadline.objects.filter(id__in=list(votes_by_hid.keys()))
    }
    topic_likes: Dict[str, int] = defaultdict(int)
    top_posts = []
    for hid, vc in votes_by_hid.items():
        h = hl_map.get(hid)
        likes = vc["likes"]
        dislikes = vc["dislikes"]
        tot = likes + dislikes
        topic = (h.topic_cluster if h else "General") or "General"
        topic_likes[topic] += likes
        top_posts.append(
            {
                "headline_id": hid,
                "title": h.title if h else f"News Reel #{hid}",
                "source": h.source if h else "ATLAS Feed",
                "topic_cluster": topic,
                "country_iso3": (h.location if h else "") or "",
                "likes": likes,
                "dislikes": dislikes,
                "total_votes": tot,
                "net_score": likes - dislikes,
                "wilson_score_pct": wilson_lower_bound(likes, tot),
                "approval_pct": round((likes / tot) * 100.0, 1) if tot > 0 else 0.0,
            }
        )
    top_posts.sort(key=lambda r: (r["likes"], r["wilson_score_pct"], r["net_score"]), reverse=True)
    topic_engagement = [
        {"topic": t, "likes": cnt}
        for t, cnt in sorted(topic_likes.items(), key=lambda kv: -kv[1])[:8]
    ]

    # 4. Most Explored Countries
    c_names = {c.iso3: c.name for c in Country.objects.filter(iso3__in=list(country_hits.keys()))}
    top_countries = [
        {"iso3": iso, "name": c_names.get(iso, iso), "interactions": cnt}
        for iso, cnt in sorted(country_hits.items(), key=lambda kv: -kv[1])[:10]
    ]

    # 5. Daily Trend (last min(days, 14) days) & 24h Peak Rhythm
    trend_days = min(days if days and days > 0 else 14, 14)
    daily_series = []
    for offset in range(trend_days - 1, -1, -1):
        ds = (now - timedelta(days=offset)).strftime("%Y-%m-%d")
        daily_series.append(
            {
                "date": ds,
                "label": ds[5:],
                "events": daily_events.get(ds, 0),
                "dwell_min": round(daily_dwell_min.get(ds, 0.0), 1),
            }
        )
    hourly_series = [{"hour": f"{h:02d}:00", "events": hourly_counts.get(h, 0)} for h in range(24)]

    # 6. Engagement Quality + K-Means Behavioral Segmentation
    total_sessions = len(actor_events)
    bounced = sum(
        1
        for a in actor_events
        if len(actor_pages[a]) <= 1 and actor_dwell[a] < 10.0
    )
    returning = sum(1 for a in actor_days if len(actor_days[a]) >= 2)
    bounce_rate = round((bounced / total_sessions) * 100.0, 1) if total_sessions > 0 else 0.0
    return_rate = round((returning / total_sessions) * 100.0, 1) if total_sessions > 0 else 0.0
    total_dwell_sec = round(sum(dwell_by_page.values()), 1)
    all_sess_dwells = [v for v in actor_dwell.values() if v > 0]
    avg_sess_dwell = round(total_dwell_sec / max(total_sessions, 1), 1) if total_sessions > 0 else 0.0
    med_sess_dwell = round(statistics.median(all_sess_dwells), 1) if all_sess_dwells else 0.0

    MACRO_PAGES = {"globe", "analytics", "country_brief"}
    WALLET_PAGES = {"overview", "news", "market", "wallet_inflation", "wallet_telegram", "wallet_ask", "wallet_seasonal"}
    LAB_PAGES = {"lab", "org"}

    actor_rows = []
    for a, ev_cnt in actor_events.items():
        hits = actor_page_hits[a]
        tot_h = max(1, sum(hits.values()))
        actor_rows.append(
            {
                "actor": a,
                "role": actor_role.get(a, "guest"),
                "dwell_sec": actor_dwell[a],
                "distinct_pages": len(actor_pages[a]),
                "events": ev_cnt,
                "macro_share": sum(hits.get(p, 0) for p in MACRO_PAGES) / tot_h,
                "wallet_share": sum(hits.get(p, 0) for p in WALLET_PAGES) / tot_h,
                "lab_share": sum(hits.get(p, 0) for p in LAB_PAGES) / tot_h,
                "ai_actions": actor_ai[a],
            }
        )
    clustering = _run_kmeans_segmentation(actor_rows)

    # Feature Adoption Funnel
    funnel = [
        {"stage_en": "Active Visitors", "stage_ar": "الزوار النشطون", "count": total_sessions},
        {"stage_en": "Multi-Page Explorers", "stage_ar": "متصفحو أكثر من صفحة", "count": sum(1 for a in actor_pages if len(actor_pages[a]) >= 2)},
        {"stage_en": "Country Deep-Dive", "stage_ar": "مستكشفو الدول", "count": len(actor_country_explored)},
        {"stage_en": "AI & Simulator Users", "stage_ar": "مستخدمو الذكاء والمحاكاة", "count": sum(1 for a in actor_ai if actor_ai[a] > 0)},
        {"stage_en": "Community Voters", "stage_ar": "المشاركون بالتقييم", "count": len(actor_voted)},
    ]

    # 7. Automated Data Science Findings (Plain English + Arabic)
    markov_flow = compute_markov_navigation_flow(events)
    anomalies_bundle = detect_behavioral_anomalies(days_baseline=14)

    insights_en: List[str] = []
    insights_ar: List[str] = []
    if page_rows:
        tp = page_rows[0]
        insights_en.append(
            f"Highest stickiness page is {tp['label_en']} with {tp['total_dwell_min']} active minutes across {tp['visits']} visits (avg {tp['avg_dwell_sec']}s, median {tp['median_dwell_sec']}s)."
        )
        insights_ar.append(
            f"أكثر صفحة يقضي فيها المستخدمون وقتاً هي «{tp['label_ar']}» بإجمالي {tp['total_dwell_min']} دقيقة نشطة عبر {tp['visits']} زيارة (متوسط {tp['avg_dwell_sec']} ثانية)."
        )
    if role_summary:
        top_r = role_summary[0]
        insights_en.append(
            f"Most engaged role is {top_r['label_en']} ({top_r['total_dwell_min']} min, {top_r['unique_sessions']} active sessions), spending the most time on {top_r['top_page_en']}."
        )
        insights_ar.append(
            f"أكثر فئة تفاعلاً هي «{top_r['label_ar']}» ({top_r['total_dwell_min']} دقيقة عبر {top_r['unique_sessions']} جلسة)، وتركّز وقتها على «{top_r['top_page_ar']}»."
        )
    if markov_flow.get("top_transitions"):
        mt = markov_flow["top_transitions"][0]
        insights_en.append(
            f"Strongest navigation path: {mt['from_label_en']} -> {mt['to_label_en']} ({mt['probability_pct']}% transition probability across {mt['count']} moves)."
        )
        insights_ar.append(
            f"أقوى مسار تنقل للمستخدمين: {mt['from_label_ar']} ← {mt['to_label_ar']} (احتمال انتقال {mt['probability_pct']}%)."
        )
    if top_posts:
        best_p = top_posts[0]
        insights_en.append(
            f"Most liked post is \"{best_p['title'][:75]}\" ({best_p['likes']} likes, {best_p['dislikes']} dislikes, Wilson quality {best_p['wilson_score_pct']}%)."
        )
        insights_ar.append(
            f"المنشور الأكثر إعجاباً هو «{best_p['title'][:65]}» ({best_p['likes']} إعجاب، درجة جودة ويلسون {best_p['wilson_score_pct']}%)."
        )
    if anomalies_bundle.get("anomalies"):
        an0 = anomalies_bundle["anomalies"][0]
        insights_en.append(f"Behavioral anomaly detected: {an0['title_en']}")
        insights_ar.append(f"تم رصد نمط غير معتاد: {an0['title_ar']}")
    if clustering.get("status") == "ready":
        insights_en.append(clustering["note_en"])
        insights_ar.append(clustering["note_ar"])
    if not insights_en:
        insights_en.append("Telemetry collector is active. As citizens, students, teachers, and analysts browse ATLAS, live dwell times, role comparisons, Markov flows, and K-Means personas populate automatically.")
        insights_ar.append("نظام تتبع السلوك يعمل الآن. فور تصفح المواطنين والطلاب والأساتذة والمحللين ستظهر الإحصائيات ومسارات التنقل وشرائح الاستخدام تلقائياً.")

    peak_hour = max(hourly_series, key=lambda x: x["events"])["hour"] if total_events > 0 else "--"

    return {
        "window_days": days,
        "role_filter": rf,
        "kpis": {
            "total_events": total_events,
            "total_page_views": sum(page_views_by_page.values()),
            "total_active_minutes": round(total_dwell_sec / 60.0, 1),
            "avg_session_dwell_sec": avg_sess_dwell,
            "median_session_dwell_sec": med_sess_dwell,
            "active_sessions": total_sessions,
            "bounce_rate_pct": bounce_rate,
            "return_rate_pct": return_rate,
            "total_reel_likes": total_likes,
            "total_reel_dislikes": total_dislikes,
            "peak_hour_utc": peak_hour,
            "top_page_en": page_rows[0]["label_en"] if page_rows else "Collecting...",
            "top_page_ar": page_rows[0]["label_ar"] if page_rows else "جاري الجمع...",
            "top_post_title": top_posts[0]["title"][:68] if top_posts else "No reel likes yet",
            "top_post_likes": top_posts[0]["likes"] if top_posts else 0,
            "anomalies_count": len(anomalies_bundle.get("anomalies", [])),
        },
        "pages": page_rows,
        "role_summary": role_summary,
        "role_matrix_pages": [
            {"page_key": pk, "label_en": PAGE_LABELS[pk][0], "label_ar": PAGE_LABELS[pk][1]}
            for pk in top_page_keys
        ],
        "top_posts": top_posts[:12],
        "topic_engagement": topic_engagement,
        "top_countries": top_countries,
        "daily_trend": daily_series,
        "hourly_rhythm": hourly_series,
        "funnel": funnel,
        "markov_flow": markov_flow,
        "anomalies": anomalies_bundle,
        "device_split": dict(device_counts),
        "lang_split": dict(lang_counts),
        "feature_counts": dict(feature_counts),
        "clustering": clustering,
        "insights_en": insights_en,
        "insights_ar": insights_ar,
    }


def compute_markov_navigation_flow(events: List[Dict[str, Any]], session_gap_min: int = 30) -> Dict[str, Any]:
    """
    First-Order Markov Transition Matrix & Page Drop-Off Rate Analyzer.
    Splits each actor's chronological page_view stream into 30-minute sessions to compute:
      - P(next_page | current_page) transition probabilities
      - Entry page counts and per-page Exit / Drop-Off rates (%)
    """
    views_by_actor: Dict[str, List[Tuple[datetime, str]]] = defaultdict(list)
    for ev in events:
        if ev.get("event_type") != "page_view":
            continue
        actor = f"u:{ev['user_id']}" if ev.get("user_id") else f"s:{ev.get('session_key') or 'anon'}"
        pk = ev.get("page_key") if ev.get("page_key") in PAGE_LABELS else "overview"
        views_by_actor[actor].append((ev["created_at"], pk))

    trans_counts: Dict[Tuple[str, str], int] = defaultdict(int)
    outgoing_moves: Dict[str, int] = defaultdict(int)
    entry_counts: Dict[str, int] = defaultdict(int)
    exit_counts: Dict[str, int] = defaultdict(int)
    session_count = 0

    gap_delta = timedelta(minutes=session_gap_min)
    for actor, seq in views_by_actor.items():
        seq.sort(key=lambda x: x[0])
        sessions: List[List[str]] = []
        cur_sess: List[str] = []
        last_dt: Optional[datetime] = None
        for dt, pk in seq:
            if last_dt is not None and (dt - last_dt) > gap_delta:
                if cur_sess:
                    sessions.append(cur_sess)
                cur_sess = [pk]
            else:
                cur_sess.append(pk)
            last_dt = dt
        if cur_sess:
            sessions.append(cur_sess)

        for sess in sessions:
            session_count += 1
            entry_counts[sess[0]] += 1
            exit_counts[sess[-1]] += 1
            for i in range(len(sess) - 1):
                p_from, p_to = sess[i], sess[i + 1]
                if p_from != p_to:
                    trans_counts[(p_from, p_to)] += 1
                    outgoing_moves[p_from] += 1

    # Transition probabilities include exit probability so P(all next) + P(exit) = 100%
    top_transitions = []
    for (pf, pt), cnt in sorted(trans_counts.items(), key=lambda kv: -kv[1])[:12]:
        denom = max(1, outgoing_moves[pf] + exit_counts[pf])
        prob_pct = round((cnt / denom) * 100.0, 1)
        f_en, f_ar = PAGE_LABELS.get(pf, (pf, pf))
        t_en, t_ar = PAGE_LABELS.get(pt, (pt, pt))
        top_transitions.append(
            {
                "from_page": pf,
                "from_label_en": f_en,
                "from_label_ar": f_ar,
                "to_page": pt,
                "to_label_en": t_en,
                "to_label_ar": t_ar,
                "count": cnt,
                "probability_pct": prob_pct,
            }
        )

    # Drop-Off Rate per page = exits / (exits + forward moves)
    all_seen = set(entry_counts.keys()) | set(exit_counts.keys()) | set(outgoing_moves.keys())
    page_dropoff = []
    for pk in all_seen:
        exits = exit_counts[pk]
        moves = outgoing_moves[pk]
        tot = exits + moves
        if tot <= 0:
            continue
        drop_pct = round((exits / tot) * 100.0, 1)
        en_lbl, ar_lbl = PAGE_LABELS.get(pk, (pk, pk))
        tier = "high" if drop_pct >= 65.0 else ("moderate" if drop_pct >= 40.0 else "healthy")
        page_dropoff.append(
            {
                "page_key": pk,
                "label_en": en_lbl,
                "label_ar": ar_lbl,
                "entries": entry_counts[pk],
                "exits": exits,
                "continuations": moves,
                "total_departures": tot,
                "drop_off_rate_pct": drop_pct,
                "tier": tier,
            }
        )
    page_dropoff.sort(key=lambda r: (r["drop_off_rate_pct"], r["exits"]), reverse=True)

    return {
        "sessions_modeled": session_count,
        "total_transitions": sum(trans_counts.values()),
        "top_transitions": top_transitions,
        "page_dropoff": page_dropoff[:10],
    }


def get_personalized_recommendations(
    user=None,
    session_key: str = "",
    current_country: str = "EGY",
    limit: int = 4,
) -> Dict[str, Any]:
    """
    Hybrid Item-Based Collaborative Filtering + Macro Structural Peer Recommender.
    1. Recommended Next Countries: blends cosine similarity from real UserActivityEvent
       co-exploration vectors with structural macro peer similarity (cold-start safe!).
    2. Preferred News Topics: computes user/voter topic affinity from liked/disliked
       and AI-explained news reels to personalize the PocketRipple feed.
    """
    cur_iso = (current_country or "EGY").strip().upper()[:3] or "EGY"
    actor_key = f"u:{user.id}" if user else (f"s:{session_key}" if session_key else "")

    # 1. Build Actor -> Explored Countries co-occurrence matrix from last 90 days
    cutoff = dj_tz.now() - timedelta(days=90)
    c_events = list(
        UserActivityEvent.objects.filter(
            created_at__gte=cutoff,
            event_type__in=["country_view", "ai_chart_explain", "whatif_sim", "shock_sim"],
        )
        .exclude(target_id="")
        .values("user_id", "session_key", "target_id")[:15000]
    )

    actor_countries: Dict[str, set] = defaultdict(set)
    country_freq: Dict[str, int] = defaultdict(int)
    for ev in c_events:
        iso = (ev["target_id"] or "").strip().upper()
        if len(iso) != 3 or not iso.isalpha():
            continue
        act = f"u:{ev['user_id']}" if ev["user_id"] else f"s:{ev['session_key']}"
        actor_countries[act].add(iso)
        country_freq[iso] += 1

    user_seed = set(actor_countries.get(actor_key, set()))
    user_seed.add(cur_iso)

    # Item-based cosine similarity across real co-explored country sets
    co_counts: Dict[str, int] = defaultdict(int)
    item_actor_counts: Dict[str, int] = defaultdict(int)
    for act, isos in actor_countries.items():
        for x in isos:
            item_actor_counts[x] += 1
        overlap = isos & user_seed
        if overlap:
            for cand in isos - {cur_iso}:
                co_counts[cand] += len(overlap)

    collab_scores: Dict[str, float] = {}
    seed_norm = sum(max(1, item_actor_counts.get(s, 1)) for s in user_seed)
    for cand, co in co_counts.items():
        denom = math.sqrt(max(1, seed_norm) * max(1, item_actor_counts.get(cand, 1)))
        collab_scores[cand] = min(1.0, co / denom)

    # Macro structural similarity peers (cold-start backbone across all 222 economies)
    macro_peers: Dict[str, float] = {}
    try:
        from apps.api.services.v2_engines import find_similar_economies
        sim_res = find_similar_economies(cur_iso, top_k=8)
        for p in sim_res.get("peers", []):
            p_iso = (p.get("iso3") or "").upper()
            if p_iso and p_iso != cur_iso:
                macro_peers[p_iso] = min(1.0, max(0.0, float(p.get("similarity_pct") or 70.0) / 100.0))
    except Exception:
        pass

    candidate_isos = (set(collab_scores.keys()) | set(macro_peers.keys())) - {cur_iso}
    c_meta = {c.iso3: c.name for c in Country.objects.filter(iso3__in=list(candidate_isos) + [cur_iso])}
    cur_name = c_meta.get(cur_iso, cur_iso)

    scored_countries = []
    for cand in candidate_isos:
        c_sc = collab_scores.get(cand, 0.0)
        m_sc = macro_peers.get(cand, 0.0)
        if c_sc > 0 and m_sc > 0:
            final = min(0.99, 0.58 * c_sc + 0.42 * m_sc + 0.12)
            method = "collaborative_hybrid"
            r_en = f"Co-explored with {cur_name} & similar economic structure"
            r_ar = f"يستكشفه المستخدمون مع {cur_name} ويتشابه معه اقتصادياً"
        elif c_sc > 0:
            final = min(0.97, 0.78 * c_sc + 0.18)
            method = "collaborative"
            r_en = f"Frequently explored by users who viewed {cur_name}"
            r_ar = f"يتابعه المستخدمون الذين استكشفوا {cur_name}"
        else:
            final = min(0.92, 0.94 * m_sc)
            method = "macro_similarity"
            r_en = f"Similar economic & inflation profile to {cur_name}"
            r_ar = f"ملف اقتصادي وتضخمي مشابه لـ {cur_name}"

        scored_countries.append(
            {
                "iso3": cand,
                "name": c_meta.get(cand, cand),
                "match_pct": round(min(99.0, max(35.0, final * 100.0)), 0),
                "method": method,
                "co_explorers": int(co_counts.get(cand, 0)),
                "reason_en": r_en,
                "reason_ar": r_ar,
            }
        )
    scored_countries.sort(key=lambda r: (r["co_explorers"] > 0, r["match_pct"]), reverse=True)

    # 2. Topic Affinity from User's Shared Votes + Reel Explains
    topic_scores: Dict[str, float] = defaultdict(float)
    fb_q = Q()
    if user:
        fb_q |= Q(user=user)
    if session_key:
        fb_q |= Q(comment__contains=session_key)

    voted_rows = []
    if user or session_key:
        voted_rows = list(
            UserFeedback.objects.filter(target_type__in=["headline", "news_reel"])
            .filter(fb_q)
            .values("target_id", "is_useful")[:200]
        )
    explain_ids = []
    if user or session_key:
        ev_q = Q(user=user) if user else Q(session_key=session_key)
        explain_ids = list(
            UserActivityEvent.objects.filter(ev_q, event_type="reel_explain")
            .exclude(target_id="")
            .values_list("target_id", flat=True)[:100]
        )

    hids = set()
    for vr in voted_rows:
        try:
            hids.add(int(vr["target_id"]))
        except (TypeError, ValueError):
            pass
    for eid in explain_ids:
        try:
            hids.add(int(eid))
        except (TypeError, ValueError):
            pass

    if hids:
        hl_topics = {h.id: (h.topic_cluster or "").strip() for h in NewsHeadline.objects.filter(id__in=list(hids))}
        for vr in voted_rows:
            try:
                t = hl_topics.get(int(vr["target_id"]), "")
            except (TypeError, ValueError):
                t = ""
            if t:
                topic_scores[t] += 2.0 if vr["is_useful"] else -1.5
        for eid in explain_ids:
            try:
                t = hl_topics.get(int(eid), "")
            except (TypeError, ValueError):
                t = ""
            if t:
                topic_scores[t] += 1.0

    preferred_topics = [
        {"topic": t, "affinity": round(sc, 2)}
        for t, sc in sorted(topic_scores.items(), key=lambda kv: -kv[1])
        if sc > 0
    ][:5]

    return {
        "anchor_country": cur_iso,
        "recommended_countries": scored_countries[: max(1, min(limit, 8))],
        "preferred_topics": preferred_topics,
        "collaborative_signals_used": sum(co_counts.values()),
    }


def detect_behavioral_anomalies(days_baseline: int = 14) -> Dict[str, Any]:
    """
    Closed-Loop Behavioral Anomaly Detector (feeds BOTH Admin DS Studio & 24/7 ATLAS-Director).
    Detects:
      1. Country Interest Surges (24h views/AI clicks vs 14-day baseline using Poisson/Z-score >= 2.0).
      2. High Page Drop-Off Alerts (>= 70% exit rate on core feature pages with >= 5 departures).
    """
    now = dj_tz.now()
    last_24h = now - timedelta(hours=24)
    base_start = now - timedelta(days=days_baseline + 1)

    c_qs = list(
        UserActivityEvent.objects.filter(
            created_at__gte=base_start,
            event_type__in=["country_view", "ai_chart_explain", "whatif_sim", "shock_sim"],
        )
        .exclude(target_id="")
        .values("target_id", "created_at")[:20000]
    )

    recent_24h: Dict[str, int] = defaultdict(int)
    baseline_daily: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for ev in c_qs:
        iso = (ev["target_id"] or "").strip().upper()
        if len(iso) != 3 or not iso.isalpha():
            continue
        dt = ev["created_at"]
        if dt >= last_24h:
            recent_24h[iso] += 1
        else:
            baseline_daily[iso][dt.strftime("%Y-%m-%d")] += 1

    anomalies: List[Dict[str, Any]] = []
    surging_isos: List[str] = []
    c_names = {c.iso3: c.name for c in Country.objects.filter(iso3__in=list(recent_24h.keys()))}

    for iso, cnt_24h in sorted(recent_24h.items(), key=lambda kv: -kv[1]):
        if cnt_24h < 4:
            continue
        daily_vals = [baseline_daily[iso].get((last_24h - timedelta(days=d)).strftime("%Y-%m-%d"), 0) for d in range(1, days_baseline + 1)]
        mu = sum(daily_vals) / max(1, len(daily_vals))
        var = sum((x - mu) ** 2 for x in daily_vals) / max(1, len(daily_vals))
        sigma = max(math.sqrt(var), math.sqrt(max(mu, 0.5)), 0.75)
        z_score = round((cnt_24h - mu) / sigma, 2)
        ratio = round(cnt_24h / max(mu, 0.5), 1)
        if z_score >= 2.0 or ratio >= 2.5:
            surging_isos.append(iso)
            cname = c_names.get(iso, iso)
            sev = "high" if (z_score >= 3.5 or cnt_24h >= 12) else "medium"
            anomalies.append(
                {
                    "type": "country_interest_surge",
                    "severity": sev,
                    "target": iso,
                    "country_name": cname,
                    "count_24h": cnt_24h,
                    "baseline_daily_avg": round(mu, 2),
                    "z_score": z_score,
                    "surge_ratio": ratio,
                    "title_en": f"User interest surge on {cname} ({iso}): {cnt_24h} views in 24h (Z={z_score}, {ratio}x baseline)",
                    "title_ar": f"قفزة اهتمام المستخدمين بـ {cname} ({iso}): {cnt_24h} تفاعل خلال ٢٤ ساعة ({ratio} ضعف المعدل)",
                    "action_en": f"Auto-prioritize live news & macro refresh for {cname} ({iso}) via ATLAS-Director.",
                    "action_ar": f"إعطاء أولوية تلقائية لتحديث أخبار ومؤشرات {cname} ({iso}) عبر منسق أطلس الذكي.",
                }
            )

    # Check 7-day drop-off anomalies on core interactive pages
    week_views = list(
        UserActivityEvent.objects.filter(
            created_at__gte=now - timedelta(days=7),
            event_type="page_view",
        ).values("user_id", "session_key", "event_type", "page_key", "created_at")[:15000]
    )
    mk = compute_markov_navigation_flow(week_views)
    IGNORE_EXIT_PAGES = {"landing", "country_brief", "admin"}
    for row in mk.get("page_dropoff", []):
        if row["page_key"] in IGNORE_EXIT_PAGES:
            continue
        if row["total_departures"] >= 5 and row["drop_off_rate_pct"] >= 70.0:
            anomalies.append(
                {
                    "type": "high_page_dropoff",
                    "severity": "medium",
                    "target": row["page_key"],
                    "drop_off_rate_pct": row["drop_off_rate_pct"],
                    "departures": row["total_departures"],
                    "z_score": None,
                    "title_en": f"High exit rate on {row['label_en']} ({row['drop_off_rate_pct']}% across {row['total_departures']} visits)",
                    "title_ar": f"معدل خروج مرتفع من صفحة «{row['label_ar']}» ({row['drop_off_rate_pct']}% عبر {row['total_departures']} زيارة)",
                    "action_en": f"Review UX and add guided next-step links on {row['label_en']} to keep users exploring.",
                    "action_ar": f"مراجعة تجربة المستخدم وإضافة روابط خطوات تالية أوضح في صفحة «{row['label_ar']}».",
                }
            )

    return {
        "checked_at": now.isoformat(),
        "baseline_days": days_baseline,
        "surging_countries": surging_isos[:5],
        "anomalies": anomalies[:8],
    }
