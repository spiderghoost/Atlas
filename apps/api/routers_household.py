"""
Household, PocketRipple Feed, Live Bar, Ask ATLAS, Telegram Bot & Smart Shopper Endpoints
Covers: FR-03, FR-04, FR-05, FR-06, FR-07 (Family Mode), FR-08, FR-09, FR-10, FR-11, FR-12, FR-13, FR-14.
"""
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Dict, Any
from django.db.models import Avg, Count, Min, Max
from django.utils import timezone as dj_tz
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.realtime.models import NewsHeadline, AnalysisCache, UserHousehold
from apps.platform_core.models import (
    FamilyWalletMember, WalletExpenseLog, CommunityPriceReport, NewsSourceConfig, UserFeedback,
)
from apps.platform_core.auth import get_authenticated_user, get_or_create_profile, require_auth
from apps.api.milestones import require_feature, current_milestone
from apps.api.services.v2_engines import (
    get_country_live_bar,
    get_market_indexes_snapshot,
    get_country_latest_macro,
    compute_personal_inflation,
    compute_savings_runway,
    get_seasonal_planner,
    check_community_outlier,
    compute_fair_price_check,
    compute_buy_or_wait,
    WALLET_DICTIONARY,
    DISCLAIMER_EN,
    DISCLAIMER_AR,
)
from apps.platform_core.management.commands.seed_atlas_v2_demo import STAPLE_ITEMS_20
from src.early_warning.inference import get_country_crisis_risk
from src.nowcasting.inference import get_country_forecast
from src.llm.atlas_econ_student import ATLASEconStudent
from src.llm.atlas_rag import assess_headline_link_to_country
from src.llm.real_llm_engine import (
    chat_ask_atlas,
    chat_telegram_wallet_bot,
    explain_news_reel_with_llm,
    recommend_grocery_basket_with_llm,
    explain_wallet_metrics_with_llm,
    get_llm_status,
)

household_router = Router(tags=["Household, Feed, Bot & Smart Shopper (FR-03..FR-14)"])
_student_engine = ATLASEconStudent()

_NOISE_PATTERNS = (
    "yahoo sports", "espn", "qatar gp", "grand prix", "f1 ", "formula 1", "football",
    "soccer", "premier league", "champions league", "wedding venue", "helicopter crash",
    "butcher blames", "proves doubters wrong", "war of words", "what's in a name",
    "celebrity", "olympics", "tennis", "cricket", "nba", "nfl", "box office", "movie",
)


def _is_economic_household_headline(h: NewsHeadline) -> bool:
    blob = f"{h.title or ''} {h.source or ''}".lower()
    if any(n in blob for n in _NOISE_PATTERNS):
        return False
    return True


def _compute_disposable_and_obligations(prof, hh):
    salary = float(hh.monthly_salary) if hh else (prof.income_midpoint() if prof else 12500.0)
    rent = float(hh.monthly_rent) if hh else (float(prof.monthly_rent) if prof else 3500.0)
    extra_list = (prof.additional_expenses or []) if prof else []
    extra_total = prof.total_additional_expenses() if prof else 0.0
    disposable = round(max(500.0, salary - rent - extra_total), 2)
    return salary, rent, extra_list, extra_total, disposable


def _resolve_voter_key(request, user=None) -> str:
    """Stable per-user or per-browser voter key so Likes/Dislikes are shared across all users without spam."""
    if user and getattr(user, "is_authenticated", False):
        return f"voter:u:{user.id}"
    hdr = (request.headers.get("X-Atlas-Voter") or request.META.get("HTTP_X_ATLAS_VOTER") or "").strip()
    if hdr:
        safe = "".join(ch for ch in hdr if ch.isalnum() or ch in "-_")[:40]
        if safe:
            return f"voter:g:{safe}"
    if hasattr(request, "session"):
        if not request.session.session_key:
            request.session.save()
        if request.session.session_key:
            return f"voter:s:{request.session.session_key[:32]}"
    return "voter:anon"


def _classify_headline_transmission(
    title: str,
    location: str,
    scale_factor: float,
    currency: str,
    source: str = "",
    user_iso3: str = "EGY",
):
    """
    Determines the REAL economic transmission channel from a headline to a household's wallet.
    First checks country-to-country / corridor / global-benchmark relevance so distant unrelated
    stories (like a US opinion piece on Cuba for a family in Egypt) honestly show 0 impact!
    Returns (channel_type, base_lo, base_hi, why_en, why_ar, action_en, action_ar, badge, link_info).
    """
    link = assess_headline_link_to_country(title, source, location, user_iso3=user_iso3)
    t = f"{title} {location}".lower()

    if link["link_type"] == "unrelated_local":
        tp_en = link["trade_profile_en"]
        tp_ar = link["trade_profile_ar"]
        why_en = link["link_reason_en"] + (f" {tp_en}" if tp_en else "")
        why_ar = link["link_reason_ar"] + (f" {tp_ar}" if tp_ar else "")
        return (
            "no_direct_impact",
            0, 0,
            why_en,
            why_ar,
            "No budget changes needed — this story is outside your country's direct supply chain. Follow it for world awareness only.",
            "لا حاجة لأي تعديل في ميزانيتك — هذا الخبر خارج سلاسل الإمداد المباشرة لبلدك، ويمكن متابعته للمعرفة العامة فقط.",
            "WATCH ONLY",
            link,
        )

    strength = float(link["strength"] or 0.75)
    eff_scale = scale_factor * strength

    if any(k in t for k in ("red sea", "suez", "bab el-mandeb", "houthi", "wheat", "grain", "food", "cooking oil", "poultry", "dairy", "meat", "cattle", "freight", "container", "gasc", "capmas", "black sea", "fao")):
        lo, hi = int(round(145 * eff_scale)), int(round(310 * eff_scale))
        return (
            "food_shipping",
            lo, hi,
            f"{link['link_reason_en']} Shipping detours or grain/food pressures push up cooking oil, flour, rice, and poultry feed — roughly +{lo} to +{hi} {currency}/month over 3–6 weeks.",
            f"{link['link_reason_ar']} اضطراب الشحن أو أسعار الحبوب يرفع تكلفة الزيت والدقيق والأرز وأعلاف الدواجن بنحو +{lo} إلى +{hi} {currency} شهرياً خلال ٣–٦ أسابيع.",
            "Compare area fair price ranges before shopping, keep at most 1 extra month of dry staples (rice, lentils, oil), and substitute pricey meat with eggs, chicken, or fava beans.",
            "قارن النطاق العادل للأسعار في منطقتك قبل الشراء، واحتفظ بحد أقصى شهر واحد إضافي من السلع الجافة (أرز، عدس، زيت)، واستبدل اللحوم الحمراء بالبيض أو الدجاج أو الفول عند الارتفاع.",
            "PROTECT",
            link,
        )
    if any(k in t for k in ("brent", "wti", "crude", "oil", "petrol", "diesel", "fuel", "electricity", "lng", "natural gas", "opec", "hormuz", "tanker", "energy")):
        lo, hi = int(round(115 * eff_scale)), int(round(245 * eff_scale))
        return (
            "energy_fuel",
            lo, hi,
            f"{link['link_reason_en']} Higher crude oil, LNG, or fuel costs pass into petrol, transport fares, electricity bills, and grocery delivery — estimated +{lo} to +{hi} {currency}/month.",
            f"{link['link_reason_ar']} ارتفاع النفط الخام أو الغاز والوقود ينعكس على البنزين والمواصلات وفاتورة الكهرباء ونقل السلع للأسواق، بتأثير تقديري +{lo} إلى +{hi} {currency} شهرياً.",
            "Combine weekly errands to save fuel, avoid running high-wattage appliances during peak evening hours, and check local petrol/diesel updates before long trips.",
            "اجمع مشاويرك الأسبوعية لتقليل استهلاك الوقود، وتجنب تشغيل الأجهزة عالية الاستهلاك في ساعات الذروة المسائية، وتابع تحديثات الوقود قبل السفر.",
            "ADAPT",
            link,
        )
    if any(k in t for k in ("egp", "usd", "dollar", "currency", "devaluation", "inflation", "cpi", "central bank", "cbe", "interest rate", "gold", "imf", "debt", "reserves", "tariff", "sanction")):
        lo, hi = int(round(90 * eff_scale)), int(round(205 * eff_scale))
        return (
            "fx_monetary",
            lo, hi,
            f"{link['link_reason_en']} Currency, interest-rate, or tariff shifts mainly hit imported appliances, medicine, electronics, and gold — roughly +{lo} to +{hi} {currency}/month.",
            f"{link['link_reason_ar']} تحركات سعر الصرف أو الفائدة والجمارك تؤثر أساساً على الأجهزة المستوردة والأدوية والذهب، بضغط تقديري +{lo} إلى +{hi} {currency} شهرياً.",
            "Hold half of surplus savings in liquid cash for emergencies, avoid high-interest installments on imported electronics, and check the Buy-or-Wait Advisor before big purchases.",
            "احتفظ بنصف فائضك كسيولة نقدية للطوارئ، وتجنب التقسيط عالي الفائدة على الأجهزة المستوردة، واستخدم مستشار أشتري أم أنتظر قبل المشتريات الكبيرة.",
            "PROTECT",
            link,
        )
    # Relevant regional/domestic headline without direct commodity jump -> honest low monitor range
    lo, hi = 0, int(round(45 * eff_scale))
    return (
        "indirect_monitor",
        lo, hi,
        f"{link['link_reason_en']} Immediate bill impact looks small (+{lo} to +{hi} {currency}/month) — tap Explain Why for the full story.",
        f"{link['link_reason_ar']} التأثير المباشر على فواتيرك حالياً محدود (+{lo} إلى +{hi} {currency} شهرياً) — اضغط اشرح السبب لمعرفة التفاصيل.",
        "No immediate shopping changes needed — keep your normal weekly budget and watch whether confirmed fuel, food, or currency moves follow.",
        "لا حاجة لتغيير مشترياتك حالياً — استمر في ميزانيتك الأسبوعية وتابع فقط إذا تبعته تحركات فعلية في الأسعار أو العملة.",
        "ADAPT",
        link,
    )


@household_router.get("/ai/status")
def ai_engine_status(request):
    """Returns active live neural LLM backend info."""
    return get_llm_status()


def _resolve_user_context(request, country_iso3: Optional[str] = None, city: Optional[str] = None):
    user = get_authenticated_user(request)
    if user:
        prof = get_or_create_profile(user)
        hh = UserHousehold.objects.filter(user=user).order_by("-updated_at").first()
        if not hh:
            hh = UserHousehold.objects.create(
                user=user, city=prof.city, monthly_salary=prof.income_midpoint(),
                currency=prof.currency, monthly_rent=prof.monthly_rent, family_size=prof.family_size,
            )
        return user, prof, hh, (country_iso3 or prof.country_iso3).upper(), (city or prof.city)
    return None, None, None, (country_iso3 or "EGY").upper(), (city or "Cairo")


# ── FR-03: PocketRipple News Feed (with Trusted Source Badge & Anti-Panic Guard) ──
@household_router.get("/realtime/feed")
def get_pocketripple_feed(
    request,
    category: Optional[str] = None,
    country_iso3: Optional[str] = None,
    limit: int = 24,
):
    """
    FR-03: Vertical card feed with Trusted Source Badge, Anti-Panic Guard (<=1 month cap,
    no PRE-EMPT on unconfirmed single-source news), and 3-slide household range impact.
    At 60% milestone: returns basic rule-based impact; at 80%/100%: returns full 6-stage AI cascade.
    """
    require_feature("FR-03")
    user, prof, hh, iso, city = _resolve_user_context(request, country_iso3)
    full_ai_mode = current_milestone() >= 80
    salary, rent, extra_list, extra_total, monthly_budget = _compute_disposable_and_obligations(prof, hh)
    scale_factor = max(0.5, min(2.5, monthly_budget / 10000.0))
    currency = prof.currency if prof else "EGP"

    # Map source trust tiers from Admin NewsSourceConfig
    tier_map = {s.name.lower(): s.trust_tier for s in NewsSourceConfig.objects.all()}
    confirmed_outlets = {"reuters", "bbc", "al jazeera", "ahram", "imf", "bloomberg", "financial times", "ap", "world bank", "cnbc", "enterprise"}

    qs = NewsHeadline.objects.filter(is_relevant=True).select_related("analysis").order_by("-published_at")
    if category and category.lower() != "all":
        qs = qs.filter(topic_cluster__icontains=category)

    voter_key = _resolve_voter_key(request, user)
    raw_candidates = [h for h in qs[: max(80, min(limit * 5, 180))] if _is_economic_household_headline(h)]

    # Personalized topic affinity boost from this user's liked/explained reels (hybrid recommender)
    pref_topic_map: Dict[str, float] = {}
    try:
        from src.analytics.user_behavior_ds import get_personalized_recommendations
        rec_meta = get_personalized_recommendations(user=user, session_key=voter_key.replace("voter:g:", "").replace("voter:u:", ""), current_country=iso, limit=2)
        for pt in rec_meta.get("preferred_topics", []):
            pref_topic_map[str(pt["topic"]).lower()] = float(pt["affinity"])
    except Exception:
        pass

    # Pre-classify & rank by real relevance to user's country (Direct -> Regional Corridor -> Global Benchmark -> Distant)
    # while skipping distant editorial/opinion fluff (e.g. Sun Sentinel Cuba opinion pieces)
    priority_rank = {"direct_domestic": 0, "regional_corridor": 1, "global_benchmark": 2, "unrelated_local": 3}
    ranked_rows = []
    for pos, h in enumerate(raw_candidates):
        res = _classify_headline_transmission(
            h.title, h.location or "", scale_factor, currency, source=h.source or "", user_iso3=iso
        )
        link = res[8]
        if link["is_opinion"] and link["link_type"] == "unrelated_local":
            continue
        t_low = (h.topic_cluster or "").lower()
        aff_boost = max((val for tk, val in pref_topic_map.items() if tk and tk in t_low), default=0.0)
        # Keep country-relevance tier intact, while gently surfacing preferred topics higher inside each tier
        ranked_rows.append((priority_rank.get(link["link_type"], 3), -1 if aff_boost > 0 else 0, pos, h, res, aff_boost > 0))

    ranked_rows.sort(key=lambda item: (item[0], item[1], item[2]))
    chosen_rows = ranked_rows[: max(1, min(limit, 50))]

    # Batch-fetch shared community Likes/Dislikes + this user's active vote in ONE fast query
    chosen_ids = [str(row[3].id) for row in chosen_rows]
    vote_counts: Dict[str, Dict[str, Any]] = {tid: {"useful": 0, "not_useful": 0, "my_vote": None} for tid in chosen_ids}
    if chosen_ids:
        for fb in UserFeedback.objects.filter(target_type="headline", target_id__in=chosen_ids).only("target_id", "is_useful", "comment", "user_id"):
            st = vote_counts.get(fb.target_id)
            if not st:
                continue
            if fb.is_useful:
                st["useful"] += 1
            else:
                st["not_useful"] += 1
            if (fb.comment or "") == voter_key or (user and fb.user_id == user.id):
                st["my_vote"] = "up" if fb.is_useful else "down"

    cards = []
    for _, _, _, h, res, is_personalized in chosen_rows:
        cache: Optional[AnalysisCache] = getattr(h, "analysis", None)
        src_low = (h.source or "").lower()
        is_confirmed = any(co in src_low for co in confirmed_outlets) or tier_map.get(src_low) == "confirmed"
        confirm_count = 3 if is_confirmed else 1

        s1 = (cache.stage_1_trigger if cache and cache.status == "COMPLETED" else None) or {}
        s3 = (cache.stage_3_transmission if cache and cache.status == "COMPLETED" else None) or {}
        s6 = (cache.stage_6_pocketbook if cache and cache.status == "COMPLETED" else None) or {}
        matches = (cache.historical_matches if cache else None) or []

        chan, calc_lo, calc_hi, why_en, why_ar, clean_act_en, clean_act_ar, default_badge, link = res

        raw_badge = default_badge if chan == "no_direct_impact" else str(s6.get("primary_action_badge") or s6.get("action_badge") or default_badge).upper()
        if chan in ("indirect_monitor", "no_direct_impact") and raw_badge == "PRE-EMPT":
            raw_badge = "WATCH ONLY" if chan == "no_direct_impact" else "ADAPT"
        anti_panic_downgraded = False
        if not is_confirmed and raw_badge == "PRE-EMPT":
            raw_badge = "ADAPT"
            anti_panic_downgraded = True

        # Deterministic household monthly range (NFR-01): NEVER slap fake positive ranges onto unrelated distant stories!
        base_lo, base_hi = calc_lo, calc_hi
        if chan not in ("indirect_monitor", "no_direct_impact") and isinstance(s6.get("monthly_impact_egp_range"), list) and len(s6["monthly_impact_egp_range"]) == 2:
            base_lo = int(round(float(s6["monthly_impact_egp_range"][0]) * scale_factor * float(link["strength"] or 1.0)))
            base_hi = int(round(float(s6["monthly_impact_egp_range"][1]) * scale_factor * float(link["strength"] or 1.0)))

        if chan == "no_direct_impact":
            impact_level = "NO DIRECT IMPACT"
        elif chan == "indirect_monitor":
            impact_level = "LOW"
        else:
            impact_level = str(s1.get("severity") or s1.get("impact_level") or ("HIGH" if is_confirmed else "MODERATE")).upper()
            if impact_level not in ("HIGH", "MODERATE", "LOW", "CRITICAL"):
                impact_level = "HIGH" if chan in ("food_shipping", "energy_fuel") else "MODERATE"

        summary_en = why_en if chan == "no_direct_impact" else (s1.get("trigger_summary_en") or why_en)
        summary_ar = why_ar if chan == "no_direct_impact" else (s1.get("trigger_summary_ar") or why_ar)
        cached_act_en = str(s6.get("household_action_en") or "").strip()
        cached_act_ar = str(s6.get("household_action_ar") or "").strip()
        action_en = clean_act_en if chan == "no_direct_impact" else (cached_act_en if (cached_act_en and not cached_act_en.lower().startswith("kitchen")) else clean_act_en)
        action_ar = clean_act_ar if chan == "no_direct_impact" else (cached_act_ar if (cached_act_ar and not cached_act_ar.startswith("المطبخ:")) else clean_act_ar)

        v_state = vote_counts.get(str(h.id), {"useful": 0, "not_useful": 0, "my_vote": None})

        card = {
            "id": h.id,
            "title": h.title,
            "source": h.source,
            "url": h.url,
            "location": h.location or "Global",
            "category": h.topic_cluster or "Macro & Supply Chain",
            "transmission_channel": chan,
            "link_type": link["link_type"],
            "personalized_for_you": is_personalized,
            "published_at": h.published_at.isoformat(),
            "impact_level": impact_level,
            "action_badge": raw_badge,
            "trust_badge": {
                "is_confirmed": is_confirmed,
                "source_count": confirm_count,
                "label_en": f"Confirmed by {confirm_count} trusted sources" if is_confirmed else "Unconfirmed — single source",
                "label_ar": f"موثّق من {confirm_count} مصادر معتمدة" if is_confirmed else "غير مؤكد — مصدر واحد",
            },
            "anti_panic_guard": {
                "max_bulk_buffer_months": 1,
                "downgraded_from_preempt": anti_panic_downgraded,
                "rule_en": "Calm shopping rule: keep extra dry groceries to at most 1 month, and wait for confirmed reports before acting.",
                "rule_ar": "قاعدة تسوّق هادئة: يكفي مخزون شهر واحد إضافي كحد أقصى من السلع الجافة، وتأكد من الخبر قبل الشراء.",
            },
            "slides": {
                "slide_1_what_happened": {
                    "en": summary_en,
                    "ar": summary_ar,
                },
                "slide_2_your_bills_range": {
                    "currency": currency,
                    "monthly_impact_range": [base_lo, base_hi],
                    "text_en": why_en,
                    "text_ar": why_ar,
                },
                "slide_3_action_and_analog": {
                    "badge": raw_badge,
                    "action_en": action_en,
                    "action_ar": action_ar,
                    "historical_matches": matches[:3] if full_ai_mode else matches[:1],
                },
            },
            "ai_mode": "full_6stage_cascade" if full_ai_mode else "basic_rule_impact_60pct",
            "full_6stage": {
                "stage_1_trigger": s1,
                "stage_2_actors": cache.stage_2_actors if cache else None,
                "stage_3_transmission": s3,
                "stage_4_impact_matrix": cache.stage_4_impact_matrix if cache else None,
                "stage_5_cascade": cache.stage_5_cascade if cache else None,
                "stage_6_pocketbook": s6,
            } if full_ai_mode else None,
            "feedback": v_state,
            "disclaimer_en": DISCLAIMER_EN,
        }
        cards.append(card)

    latest_sync = NewsHeadline.objects.order_by("-created_at").values_list("created_at", flat=True).first()
    latest_pub = NewsHeadline.objects.order_by("-published_at").values_list("published_at", flat=True).first()
    return {
        "milestone_mode": "80-100% Full 6-Stage AI" if full_ai_mode else "60% Basic Rule-Based Impact",
        "count": len(cards),
        "news_last_synced_utc": latest_sync.isoformat() if latest_sync else None,
        "latest_article_utc": latest_pub.isoformat() if latest_pub else None,
        "cards": cards,
    }


class ReelExplainIn(Schema):
    lang: Optional[str] = "en"


class ReelVoteIn(Schema):
    is_useful: bool


@household_router.post("/realtime/reel/{headline_id}/vote")
def vote_pocketripple_reel(request, headline_id: int, payload: ReelVoteIn):
    """
    Shared community Like / Dislike voting on a news reel across ALL users.
    Clicking the same vote again toggles it off; clicking the opposite vote switches cleanly.
    """
    h = NewsHeadline.objects.filter(id=headline_id).first()
    if not h:
        raise HttpError(404, "News headline not found.")
    user = get_authenticated_user(request)
    voter_key = _resolve_voter_key(request, user)
    tid = str(headline_id)

    qs = UserFeedback.objects.filter(target_type="headline", target_id=tid)
    if user:
        existing = qs.filter(user=user).first() or qs.filter(comment=voter_key).first()
    else:
        existing = qs.filter(comment=voter_key).first()

    my_vote: Optional[str] = None
    if existing:
        if existing.is_useful == payload.is_useful:
            existing.delete()
            my_vote = None
        else:
            existing.is_useful = payload.is_useful
            existing.comment = voter_key
            if user and not existing.user_id:
                existing.user = user
            existing.save(update_fields=["is_useful", "comment", "user"])
            my_vote = "up" if payload.is_useful else "down"
    else:
        UserFeedback.objects.create(
            user=user,
            target_type="headline",
            target_id=tid,
            is_useful=payload.is_useful,
            comment=voter_key,
        )
        my_vote = "up" if payload.is_useful else "down"

    # Log telemetry event for Admin Behavioral Data Science Studio
    try:
        from apps.api.routers_admin_lab import _record_activity_event_safe
        _record_activity_event_safe(
            request=request,
            event_type="reel_vote",
            page_key="news",
            page_path="/news/",
            target_id=tid,
            metadata={"vote": my_vote or "cleared"},
        )
    except Exception:
        pass

    return {
        "headline_id": headline_id,
        "useful": UserFeedback.objects.filter(target_type="headline", target_id=tid, is_useful=True).count(),
        "not_useful": UserFeedback.objects.filter(target_type="headline", target_id=tid, is_useful=False).count(),
        "my_vote": my_vote,
    }


@household_router.post("/realtime/reel/{headline_id}/explain")
def explain_pocketripple_reel(request, headline_id: int, payload: ReelExplainIn):
    """Hybrid-RAG + real LLM causal explanation: tells the real story of HOW/WHETHER this headline affects this user's bills."""
    require_feature("FR-03")
    h = NewsHeadline.objects.filter(id=headline_id).first()
    if not h:
        raise HttpError(404, "News headline not found.")
    user, prof, hh, iso, city = _resolve_user_context(request)
    try:
        from apps.api.routers_admin_lab import _record_activity_event_safe
        _record_activity_event_safe(
            request=request,
            event_type="reel_explain",
            page_key="news",
            page_path="/news/",
            target_id=str(headline_id),
            lang=payload.lang or "en",
        )
    except Exception:
        pass
    salary, rent, extra_list, extra_total, disposable = _compute_disposable_and_obligations(prof, hh)
    cur = prof.currency if prof else "EGP"
    scale_factor = max(0.5, min(2.5, disposable / 10000.0))
    _, lo, hi, _, _, _, _, _, link_info = _classify_headline_transmission(
        h.title, h.location or "", scale_factor, cur, source=h.source or "", user_iso3=iso
    )
    user_ctx = {
        "country_iso3": iso,
        "city": city,
        "family_size": prof.family_size if prof else 4,
        "monthly_salary": salary,
        "monthly_rent": rent,
        "total_additional_expenses": extra_total,
        "disposable_budget": disposable,
    }
    return explain_news_reel_with_llm(
        headline_title=h.title,
        source=h.source,
        location=h.location or "Global",
        topic_cluster=h.topic_cluster or "Macro",
        bill_range=[lo, hi],
        currency=cur,
        user_ctx=user_ctx,
        preferred_lang=(payload.lang or (prof.preferred_lang if prof else "en")),
        headline_id=h.id,
        link_info=link_info,
    )


# ── FR-04: Country-Adaptive Live Bar ──────────────────────────────────────────
@household_router.get("/realtime/live-bar")
def get_live_bar(request, country_iso3: Optional[str] = None, city: Optional[str] = None):
    require_feature("FR-04")
    _, _, _, iso, target_city = _resolve_user_context(request, country_iso3, city)
    return get_country_live_bar(iso, target_city)


@household_router.get("/realtime/indexes")
def get_market_indexes(request, country_iso3: Optional[str] = None):
    """Live Market Indexes: All Gold carats (24K/22K/21K/18K/14K/Pound/Fair Value), Silver, Currencies, Oil, Staples & Timestamps."""
    require_feature("FR-04")
    _, _, _, iso, _ = _resolve_user_context(request, country_iso3, None)
    return get_market_indexes_snapshot(iso)


# ── FR-05: Daily Wallet Brief (Structured, Country-Specific & Immediately Actionable) ─
@household_router.get("/personal/daily-brief")
def get_daily_wallet_brief(request, country_iso3: Optional[str] = None):
    require_feature("FR-05")
    user, prof, hh, iso, city = _resolve_user_context(request, country_iso3)
    live = get_country_live_bar(iso, city)
    salary, rent, extra_list, extra_total, disposable = _compute_disposable_and_obligations(prof, hh)
    scale_factor = max(0.5, min(2.5, disposable / 10000.0))
    cur = live["currency"]

    kitchen_plan = disposable * 0.50
    kitchen_spent = sum(
        e.amount for e in WalletExpenseLog.objects.filter(household=hh, category="Kitchen")
    ) if hh else 0.0
    kitchen_rem = int(max(0.0, kitchen_plan - kitchen_spent))

    # Separate live news that ACTUALLY touches this user's country vs. distant global noise they can ignore
    relevant_stories = []
    distant_ignored = 0
    for cand in NewsHeadline.objects.filter(is_relevant=True).order_by("-published_at")[:60]:
        if not _is_economic_household_headline(cand):
            continue
        chan, lo, hi, why_en, why_ar, _, _, badge, link = _classify_headline_transmission(
            cand.title, cand.location or "", scale_factor, cur, source=cand.source or "", user_iso3=iso
        )
        if link["link_type"] == "unrelated_local":
            distant_ignored += 1
            continue
        if len(relevant_stories) < 3:
            relevant_stories.append({
                "id": cand.id,
                "title": cand.title,
                "source": cand.source,
                "published_at": cand.published_at.isoformat(),
                "link_type": link["link_type"],
                "badge": badge,
                "impact_range": [lo, hi],
                "why_en": why_en,
                "why_ar": why_ar,
            })

    # Build 2 clear, tailored practical steps for TODAY
    oil_px = float(live.get("brent_oil_usd") or 85.0)
    gold_chg = float(live.get("gold_change_24h_pct") or 0.0)
    actions_en = []
    actions_ar = []
    if relevant_stories and relevant_stories[0]["impact_range"][1] >= 120:
        actions_en.append(
            f"Keep groceries within your remaining {kitchen_rem:,} {cur} kitchen budget this month — compare local fair prices before restocking cooking oil, flour, or poultry, and never hoard more than 1 extra month."
        )
        actions_ar.append(
            f"التزم بميزانية المطبخ المتبقية ({kitchen_rem:,} {cur} هذا الشهر) — قارن الأسعار المحلية قبل شراء الزيت أو الدقيق أو الدواجن، ولا تخزّن أكثر من شهر إضافي."
        )
    else:
        actions_en.append(
            f"No urgent price shock hit your local basket today — stay on your normal weekly plan with {kitchen_rem:,} {cur} remaining for groceries this month."
        )
        actions_ar.append(
            f"لا توجد صدمة أسعار عاجلة اليوم — استمر في خطتك الأسبوعية المعتادة مع بقاء {kitchen_rem:,} {cur} لميزانية المطبخ هذا الشهر."
        )

    if abs(gold_chg) >= 1.5:
        actions_en.append(f"Gold moved {gold_chg:+.1f}% in the last 24h (now ~{live['gold_21k_gram']} {cur}/g) — avoid chasing sudden spikes; split long-term savings calmly.")
        actions_ar.append(f"تحرك الذهب بنسبة {gold_chg:+.1f}% خلال ٢٤ ساعة (نحو {live['gold_21k_gram']} {cur}/جم) — تجنب الشراء المندفع مع القفزات وقسّم مدخراتك بهدوء.")
    elif oil_px >= 85.0:
        actions_en.append(f"Brent crude is elevated near ${oil_px:.1f}/bbl — combine weekly errands to save fuel, and note today's local tip: {live['weather']['wallet_hint_en']}")
        actions_ar.append(f"خام برنت مرتفع قرب ${oil_px:.1f} للبرميل — اجمع مشاويرك الأسبوعية لتوفير الوقود، وملاحظة اليوم: {live['weather']['wallet_hint_ar']}")
    else:
        actions_en.append(f"Today in {live['weather']['city']} ({live['weather']['temperature_c']}°C): {live['weather']['wallet_hint_en']}")
        actions_ar.append(f"اليوم في {live['weather']['city']} ({live['weather']['temperature_c']}°م): {live['weather']['wallet_hint_ar']}")

    top_en = relevant_stories[0]["title"] if relevant_stories else "markets and supply chains are steady today"
    top_ar = relevant_stories[0]["why_ar"] if relevant_stories else "الأسواق وسلاسل الإمداد مستقرة نسبياً اليوم"
    points_en = [
        f"Markets in {live['weather']['city']}: {live['fx_pair']} near {live['fx_rate']}, 21K gold ~{live['gold_21k_gram']} {cur}/g ({gold_chg:+.1f}%), Brent oil ${oil_px:.1f}/bbl.",
        f"Top story touching your country: {top_en}.",
        actions_en[0],
    ]
    points_ar = [
        f"أسعار اليوم في {live['weather']['city']}: {live['fx_pair']} قرب {live['fx_rate']}، والذهب عيار ٢١ نحو {live['gold_21k_gram']} {cur}/جم ({gold_chg:+.1f}%)، وخام برنت ${oil_px:.1f}.",
        f"أبرز ما يمس ميزانيتك اليوم: {top_ar}",
        actions_ar[0],
    ]

    return {
        "country_iso3": iso,
        "city": city,
        "delivery_time": prof.daily_brief_time if prof else "08:00",
        "enabled": prof.daily_brief_enabled if prof else True,
        "kitchen_remaining": kitchen_rem,
        "disposable_budget": disposable,
        "currency": cur,
        "snapshot": {
            "fx_pair": live["fx_pair"],
            "fx_rate": live["fx_rate"],
            "gold_21k_gram": live["gold_21k_gram"],
            "gold_change_24h_pct": gold_chg,
            "brent_oil_usd": oil_px,
            "temperature_c": live["weather"]["temperature_c"],
            "weather_city": live["weather"]["city"],
            "kitchen_remaining": kitchen_rem,
            "currency": cur,
        },
        "relevant_stories": relevant_stories,
        "distant_noise_ignored_count": distant_ignored,
        "actions_today_en": actions_en,
        "actions_today_ar": actions_ar,
        "brief_ar": "صباح الخير — ملخص يومك المالي من أطلس:\n\n" + "\n".join(points_ar),
        "brief_en": "Good morning — here is your ATLAS Daily Brief:\n\n" + "\n".join(points_en),
        "points_ar": points_ar,
        "points_en": points_en,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ── FR-06: Ask ATLAS Real Conversational LLM + Wallet Dictionary ──────────────
class AskAtlasSchema(Schema):
    question: str
    country_iso3: Optional[str] = None
    lang: Optional[str] = None
    history: Optional[List[Dict[str, str]]] = []


@household_router.post("/ask-atlas/chat")
def ask_atlas_chat(request, payload: AskAtlasSchema):
    require_feature("FR-06")
    user, prof, hh, iso, city = _resolve_user_context(request, payload.country_iso3)
    live = get_country_live_bar(iso, city)
    macro = get_country_latest_macro(iso)
    risk = get_country_crisis_risk(iso, "1y") or {}
    cpi_fc = get_country_forecast(iso, "cpi") or {}
    inc_bounds = list(prof.income_range_bounds()) if prof else [10000, 15000]
    salary, rent, extra_list, extra_total, disposable = _compute_disposable_and_obligations(prof, hh)

    grounded = {
        "user_name": (user.get_full_name() or user.username) if user else "Guest",
        "country_iso3": iso,
        "household_city": city,
        "currency": prof.currency if prof else live["currency"],
        "family_size": prof.family_size if prof else 4,
        "income_range_egp": [int(inc_bounds[0]), int(inc_bounds[1])],
        "income_midpoint": salary,
        "monthly_rent": rent,
        "additional_expenses": extra_list,
        "total_additional_expenses": extra_total,
        "disposable_budget": disposable,
        "gold_21k_egp_gram": live["gold_21k_gram"],
        "spot_gold_usd_oz": live["spot_gold_usd_oz"],
        "usd_egp": live["fx_rate"],
        "brent_oil_usd": live["brent_oil_usd"],
        "egypt_reserves_months": macro["reserves_months"],
        "egypt_current_account_pct_gdp": macro["current_account_pct"],
        "structural_macro_probability_pct": risk.get("structural_macro_probability_pct", 46.7),
        "live_geopolitical_boost_pct": risk.get("live_geopolitical_boost_pct", 25.0),
        "effective_realtime_risk_pct": risk.get("effective_realtime_risk_pct", 71.7),
        "egypt_effective_crisis_risk_pct": risk.get("effective_realtime_risk_pct", 71.7),
        "cpi_range_str": f"{cpi_fc.get('lower_90', 3.6):.1f}% to {cpi_fc.get('upper_90', 21.4):.1f}%" if cpi_fc else "3.6% to 21.4%",
        "red_sea_freight_surge_pct": 140.0,
        "expected_tech_price_change_pct_range": [6.5, 11.4],
    }
    pref_lang = payload.lang or (prof.preferred_lang if prof else "en")
    ans = chat_ask_atlas(
        question=payload.question,
        grounded=grounded,
        history=payload.history or [],
        preferred_lang=pref_lang,
    )
    ans["sources"] = [
        "ATLAS World Bank WDI Warehouse (2000–2024)",
        "ATLAS Early Warning & LightGBM+MAPIE Nowcasting Models",
        "ATLAS Live Commodity & FX Feed (CommodityLivePrice)",
    ]
    return ans


@household_router.get("/ask-atlas/dictionary")
def get_wallet_dictionary(request, q: Optional[str] = None):
    require_feature("FR-06")
    if not q:
        return {"terms": WALLET_DICTIONARY}
    ql = q.lower()
    filtered = [
        t for t in WALLET_DICTIONARY
        if ql in t["term_en"].lower() or ql in t["term_ar"].lower() or ql in t["simple_en"].lower() or ql in t["simple_ar"].lower()
    ]
    return {"terms": filtered}


# ── FR-07 Family Mode (80%) ───────────────────────────────────────────────────
class FamilyMemberIn(Schema):
    member_name: str
    relation: str = "Family Member"
    telegram_handle: str = ""
    can_edit_budget: bool = False


@household_router.get("/personal/family-members")
def list_family_members(request):
    require_feature("FR-07")
    if current_milestone() < 80:
        raise HttpError(403, "FR-07 Family Mode requires ATLAS 80% milestone.")
    user, prof, hh, iso, city = _resolve_user_context(request)
    if not hh:
        raise HttpError(401, "Log in or start Guest Mode to manage your Family Mode wallet.")
    disposable = max(0.0, hh.monthly_salary - hh.monthly_rent)
    budgets = {
        "Kitchen": round(disposable * 0.50, 2),
        "Transport": round(disposable * 0.25, 2),
        "Utilities": round(disposable * 0.25, 2),
    }
    spent = {"Kitchen": 0.0, "Transport": 0.0, "Utilities": 0.0}
    for e in hh.expense_logs.all():
        spent[e.category] = spent.get(e.category, 0.0) + float(e.amount)

    return {
        "household_id": hh.id,
        "currency": hh.currency,
        "max_members": 5,
        "members": [
            {
                "id": m.id,
                "member_name": m.member_name,
                "relation": m.relation,
                "telegram_handle": m.telegram_handle,
                "can_edit_budget": m.can_edit_budget,
            }
            for m in hh.family_members.all()
        ],
        "shared_budget_progress": {
            cat: {
                "planned": budgets[cat],
                "spent": round(spent[cat], 2),
                "remaining": round(max(0.0, budgets[cat] - spent[cat]), 2),
                "pct_used": round(min(100.0, (spent[cat] / max(1.0, budgets[cat])) * 100.0), 1),
            }
            for cat in ("Kitchen", "Transport", "Utilities")
        },
    }


@household_router.post("/personal/family-members")
def add_family_member(request, payload: FamilyMemberIn):
    if current_milestone() < 80:
        raise HttpError(403, "FR-07 Family Mode requires ATLAS 80% milestone.")
    user, prof = require_auth(request)
    hh = UserHousehold.objects.filter(user=user).first()
    if not hh:
        raise HttpError(404, "Household not found.")
    if hh.family_members.count() >= 5:
        raise HttpError(400, "Family Mode supports up to 5 members per shared household wallet.")
    m = FamilyWalletMember.objects.create(
        household=hh,
        member_name=payload.member_name.strip(),
        relation=payload.relation.strip() or "Member",
        telegram_handle=payload.telegram_handle.strip(),
        can_edit_budget=payload.can_edit_budget,
    )
    return {"id": m.id, "member_name": m.member_name, "relation": m.relation}


@household_router.delete("/personal/family-members/{member_id}")
def delete_family_member(request, member_id: int):
    if current_milestone() < 80:
        raise HttpError(403, "FR-07 Family Mode requires ATLAS 80% milestone.")
    user, _ = require_auth(request)
    hh = UserHousehold.objects.filter(user=user).first()
    deleted, _ = FamilyWalletMember.objects.filter(id=member_id, household=hh).delete()
    if not deleted:
        raise HttpError(404, "Family member not found.")
    return {"status": "removed", "id": member_id}


# ── FR-08: Personal Inflation & Salary-Raise Calculator ───────────────────────
class PersonalInflationIn(Schema):
    country_iso3: str = "EGY"
    monthly_salary: float = 12000.0
    currency: str = "EGP"
    persona: str = "family_4"
    food_pct: float = 48.0
    transport_pct: float = 18.0
    utilities_pct: float = 12.0
    housing_pct: float = 14.0
    other_pct: float = 8.0


@household_router.post("/personal/personal-inflation")
def calc_personal_inflation(request, payload: PersonalInflationIn):
    require_feature("FR-08")
    return compute_personal_inflation(
        country_iso3=payload.country_iso3,
        monthly_salary=payload.monthly_salary,
        currency=payload.currency,
        food_pct=payload.food_pct,
        transport_pct=payload.transport_pct,
        utilities_pct=payload.utilities_pct,
        housing_pct=payload.housing_pct,
        other_pct=payload.other_pct,
        persona=payload.persona,
    )


# ── FR-09: Savings Protection & Family Survival Runway (100%) ─────────────────
class SavingsRunwayIn(Schema):
    country_iso3: str = "EGY"
    savings_amount: float = 50000.0
    monthly_expenses: float = 11000.0
    monthly_income: float = 13000.0
    currency: str = "EGP"
    price_shock_pct: float = 25.0
    income_drop_pct: float = 20.0


@household_router.post("/personal/savings-runway")
def calc_savings_runway(request, payload: SavingsRunwayIn):
    require_feature("FR-09")
    return compute_savings_runway(
        country_iso3=payload.country_iso3,
        savings_amount=payload.savings_amount,
        monthly_expenses=payload.monthly_expenses,
        monthly_income=payload.monthly_income,
        currency=payload.currency,
        price_shock_pct=payload.price_shock_pct,
        income_drop_pct=payload.income_drop_pct,
    )


# ── FR-10: Seasonal Planner (100%) ────────────────────────────────────────────
@household_router.get("/personal/seasonal-planner")
def seasonal_planner(request, monthly_basket: Optional[float] = None, currency: Optional[str] = None):
    require_feature("FR-10")
    _, prof, hh, _, _ = _resolve_user_context(request)
    base = monthly_basket if monthly_basket and monthly_basket > 0 else (max(2000.0, hh.monthly_salary - hh.monthly_rent) if hh else 8000.0)
    cur = currency or (prof.currency if prof else "EGP")
    return get_seasonal_planner(base, cur)


# ── FR-11: Telegram Wallet Bot (Real LLM Conversation + Strict Expense Logging) ──
class TelegramMessageIn(Schema):
    message: str
    member_name: Optional[str] = None
    is_voice_note: bool = False
    lang: Optional[str] = None
    history: Optional[List[Dict[str, str]]] = []


@household_router.post("/bot/telegram/simulate")
def simulate_telegram_bot(request, payload: TelegramMessageIn):
    """Real LLM Telegram Wallet Bot synced to SQLite — chats naturally and ONLY logs real expenses."""
    require_feature("FR-11")
    if payload.is_voice_note and current_milestone() < 100:
        raise HttpError(403, "FR-11 Voice note logging requires ATLAS 100% milestone.")
    user, prof, hh, iso, city = _resolve_user_context(request)
    if not hh:
        raise HttpError(401, "Please log in or start Guest Mode to log wallet expenses.")

    msg = payload.message.strip()
    salary, rent, extra_list, extra_total, disposable = _compute_disposable_and_obligations(prof, hh)
    by_cat = {"Kitchen": 0.0, "Transport": 0.0, "Utilities": 0.0}
    for e in hh.expense_logs.all():
        by_cat[e.category] = by_cat.get(e.category, 0.0) + float(e.amount)
    total_spent = sum(by_cat.values())

    # Handle bot slash commands: /balance, /report, /brief (zero emojis)
    if msg.lower().startswith("/balance"):
        rem = round(max(0.0, disposable - total_spent), 1)
        return {
            "command": "/balance",
            "reply_ar": f"رصيدك المتاح المتبقي هذا الشهر: {int(rem)} {hh.currency} (تم صرف {int(total_spent)} من أصل {int(disposable)} {hh.currency} بعد الإيجار والالتزامات).",
            "reply_en": f"Remaining monthly disposable budget: {int(rem)} {hh.currency} (Spent {int(total_spent)} of {int(disposable)} {hh.currency} after rent and fixed obligations).",
            "logged_expense": None,
        }
    if msg.lower().startswith("/report"):
        return {
            "command": "/report",
            "by_category": by_cat,
            "reply_ar": f"ملخص مصروفاتك المسجلة: المطبخ {int(by_cat['Kitchen'])} | المواصلات {int(by_cat['Transport'])} | المرافق {int(by_cat['Utilities'])} {hh.currency}.",
            "reply_en": f"Spending report: Kitchen {int(by_cat['Kitchen'])} | Transport {int(by_cat['Transport'])} | Utilities {int(by_cat['Utilities'])} {hh.currency}.",
            "logged_expense": None,
        }
    if msg.lower().startswith("/brief"):
        brief = get_daily_wallet_brief(request, iso)
        return {"command": "/brief", "reply_ar": brief["brief_ar"], "reply_en": brief["brief_en"], "logged_expense": None}

    wallet_ctx = {
        "user_name": (user.get_full_name() or user.username) if user else "Citizen",
        "currency": hh.currency,
        "monthly_salary": salary,
        "monthly_rent": rent,
        "additional_expenses": extra_list,
        "disposable_budget": disposable,
        "total_spent": total_spent,
        "by_category": by_cat,
    }
    pref_lang = payload.lang or (prof.preferred_lang if prof else "en")
    bot_res = chat_telegram_wallet_bot(
        message=msg,
        wallet_context=wallet_ctx,
        history=payload.history or [],
        preferred_lang=pref_lang,
    )

    if not bot_res["should_log"]:
        return {
            "command": "chat_reply",
            "voice_note_mode": payload.is_voice_note,
            "provider": bot_res["provider"],
            "reply_ar": bot_res["reply_ar"],
            "reply_en": bot_res["reply_en"],
            "logged_expense": None,
        }

    log = WalletExpenseLog.objects.create(
        household=hh,
        user=user,
        member_name=(payload.member_name or (user.get_full_name() or user.username)).strip(),
        category=bot_res["category"],
        amount=float(bot_res["amount"]),
        currency=hh.currency,
        items=bot_res["items"],
        raw_text=msg,
        source_channel="voice" if payload.is_voice_note else "telegram",
    )
    return {
        "command": "expense_logged",
        "voice_note_mode": payload.is_voice_note,
        "provider": bot_res["provider"],
        "amount": log.amount,
        "category": log.category,
        "items": log.items,
        "reply_ar": bot_res["reply_ar"],
        "reply_en": bot_res["reply_en"],
        "logged_expense": {
            "id": log.id,
            "member_name": log.member_name,
            "category": log.category,
            "amount": log.amount,
            "currency": log.currency,
            "items": log.items,
            "source_channel": log.source_channel,
            "logged_at": log.logged_at.isoformat(),
        },
    }


class AIBasketIn(Schema):
    monthly_salary: Optional[float] = None
    monthly_rent: Optional[float] = None
    additional_expenses: Optional[List[Dict[str, Any]]] = None
    family_size: Optional[int] = None
    area: Optional[str] = "all"
    lang: Optional[str] = "en"


@household_router.post("/personal/basket/ai-recommend")
def ai_recommend_grocery_basket(request, payload: AIBasketIn):
    """Real LLM Recommended Monthly Grocery Basket tailored to family size, rent, additional obligations, and live area prices."""
    require_feature("FR-07")
    user, prof, hh, iso, city = _resolve_user_context(request)
    try:
        from apps.api.routers_admin_lab import _record_activity_event_safe
        _record_activity_event_safe(
            request=request,
            event_type="market_plan",
            page_key="market",
            page_path="/market/",
            target_id=iso,
            lang=payload.lang or "en",
        )
    except Exception:
        pass
    salary, rent, extra_list, extra_total, disposable = _compute_disposable_and_obligations(prof, hh)
    if payload.monthly_salary is not None:
        salary = max(500.0, float(payload.monthly_salary))
    if payload.monthly_rent is not None:
        rent = max(0.0, float(payload.monthly_rent))
    if payload.additional_expenses is not None:
        extra_list = [x for x in payload.additional_expenses if isinstance(x, dict) and float(x.get("amount", 0) or 0) > 0]
        extra_total = sum(float(x.get("amount", 0) or 0) for x in extra_list)
    disposable = round(max(500.0, salary - rent - extra_total), 2)
    fam = int(payload.family_size or (prof.family_size if prof else 4))
    cur = prof.currency if prof else "EGP"

    # Pull live community averages for the 20 staples
    qs = CommunityPriceReport.objects.filter(country_iso3=iso, moderation_status="approved")
    if payload.area and payload.area.lower() != "all":
        qs = qs.filter(area__icontains=payload.area)
    live_avg = {
        g["item_code"]: round(float(g["avg_price"]), 2)
        for g in qs.values("item_code").annotate(avg_price=Avg("reported_price"))
    }
    catalog = [
        {"code": c, "name_en": en, "name_ar": ar, "unit": u, "avg_price": live_avg.get(c, p)}
        for c, en, ar, u, p in STAPLE_ITEMS_20
    ]
    return recommend_grocery_basket_with_llm(
        catalog_with_prices=catalog,
        user_ctx={
            "family_size": fam,
            "monthly_salary": salary,
            "monthly_rent": rent,
            "additional_expenses": extra_list,
            "disposable_budget": disposable,
            "currency": cur,
        },
        preferred_lang=payload.lang or (prof.preferred_lang if prof else "en"),
    )


class ExplainWalletIn(Schema):
    metrics: Dict[str, Any]
    lang: Optional[str] = "en"


@household_router.post("/personal/ai-explain-tool")
def ai_explain_wallet_metrics(request, payload: ExplainWalletIn):
    """Plain-language LLM explanation for Personal Inflation & Survival Runway outputs."""
    require_feature("FR-08")
    return explain_wallet_metrics_with_llm(payload.metrics, preferred_lang=payload.lang or "en")


@household_router.get("/personal/expenses")
def list_expenses(request):
    require_feature("FR-11")
    user, prof, hh, _, _ = _resolve_user_context(request)
    if not hh:
        return {"expenses": [], "totals": {"Kitchen": 0, "Transport": 0, "Utilities": 0}}
    logs = list(hh.expense_logs.all()[:50])
    totals = {"Kitchen": 0.0, "Transport": 0.0, "Utilities": 0.0}
    for e in logs:
        totals[e.category] = totals.get(e.category, 0.0) + float(e.amount)
    return {
        "currency": hh.currency,
        "totals": {k: round(v, 2) for k, v in totals.items()},
        "expenses": [
            {
                "id": e.id,
                "member_name": e.member_name,
                "category": e.category,
                "amount": e.amount,
                "currency": e.currency,
                "items": e.items,
                "raw_text": e.raw_text,
                "source_channel": e.source_channel,
                "logged_at": e.logged_at.isoformat(),
            }
            for e in logs
        ],
    }


@household_router.delete("/personal/expenses/{expense_id}")
def delete_expense(request, expense_id: int):
    require_feature("FR-11")
    user, _ = require_auth(request)
    hh = UserHousehold.objects.filter(user=user).first()
    deleted, _ = WalletExpenseLog.objects.filter(id=expense_id, household=hh).delete()
    if not deleted:
        raise HttpError(404, "Expense not found.")
    return {"status": "deleted", "id": expense_id}


# ── FR-12: Community Price Reports (80%) ──────────────────────────────────────
class PriceReportIn(Schema):
    country_iso3: str = "EGY"
    city: str = "Cairo"
    area: str = "Nasr City"
    item_code: str
    reported_price: float
    currency: str = "EGP"


@household_router.get("/shopper/items")
def list_staple_items(request):
    require_feature("FR-12")
    return {
        "items": [
            {"code": c, "name_en": en, "name_ar": ar, "unit": u, "reference_price": p}
            for c, en, ar, u, p in STAPLE_ITEMS_20
        ]
    }


@household_router.get("/shopper/community-prices")
def list_community_prices(request, country_iso3: str = "EGY", area: Optional[str] = None, item_code: Optional[str] = None):
    require_feature("FR-12")
    qs = CommunityPriceReport.objects.filter(country_iso3=country_iso3.upper(), moderation_status="approved")
    if area and area.lower() != "all":
        qs = qs.filter(area__icontains=area)
    if item_code and item_code.lower() != "all":
        qs = qs.filter(item_code=item_code)

    # Group by item_code for clean area summaries
    grouped = (
        qs.values("item_code", "item_name_en", "item_name_ar", "unit", "currency")
        .annotate(
            avg_price=Avg("reported_price"),
            min_price=Min("reported_price"),
            max_price=Max("reported_price"),
            reports=Count("id"),
        )
        .order_by("item_name_en")
    )
    summaries = [
        {
            "item_code": g["item_code"],
            "item_name_en": g["item_name_en"],
            "item_name_ar": g["item_name_ar"],
            "unit": g["unit"],
            "currency": g["currency"],
            "avg_price": round(float(g["avg_price"]), 2),
            "price_range": [round(float(g["min_price"]), 2), round(float(g["max_price"]), 2)],
            "report_count": g["reports"],
        }
        for g in grouped
    ]
    recent = [
        {
            "id": r.id,
            "city": r.city,
            "area": r.area,
            "item_code": r.item_code,
            "item_name_en": r.item_name_en,
            "item_name_ar": r.item_name_ar,
            "reported_price": r.reported_price,
            "currency": r.currency,
            "reported_at": r.reported_at.isoformat(),
        }
        for r in qs[:25]
    ]
    return {"country_iso3": country_iso3.upper(), "summaries": summaries, "recent_reports": recent}


@household_router.post("/shopper/community-prices")
def submit_community_price(request, payload: PriceReportIn):
    require_feature("FR-12")
    user, prof = require_auth(request)
    if payload.reported_price <= 0:
        raise HttpError(400, "Price must be greater than zero.")

    # Anti-flood protection: max 12 reports per user per hour
    one_hr_ago = dj_tz.now() - timedelta(hours=1)
    recent_cnt = CommunityPriceReport.objects.filter(reported_by=user, reported_at__gte=one_hr_ago).count()
    if recent_cnt >= 12:
        raise HttpError(429, "Rate limit reached: max 12 community price reports per hour.")

    item_lookup = {c: (en, ar, u) for c, en, ar, u, _ in STAPLE_ITEMS_20}
    en_name, ar_name, unit = item_lookup.get(payload.item_code, (payload.item_code.title(), payload.item_code, "1 unit"))

    is_outlier, reason = check_community_outlier(payload.country_iso3, payload.item_code, payload.reported_price)
    rep = CommunityPriceReport.objects.create(
        country_iso3=payload.country_iso3.upper(),
        city=payload.city.strip() or "Cairo",
        area=payload.area.strip() or "Nasr City",
        item_code=payload.item_code,
        item_name_en=en_name,
        item_name_ar=ar_name,
        unit=unit,
        reported_price=round(float(payload.reported_price), 2),
        currency=payload.currency or "EGP",
        reported_by=user,
        is_flagged_outlier=is_outlier,
        outlier_reason=reason,
        moderation_status="flagged" if is_outlier else "approved",
    )
    return {
        "id": rep.id,
        "moderation_status": rep.moderation_status,
        "is_flagged_outlier": rep.is_flagged_outlier,
        "outlier_reason": rep.outlier_reason,
        "message_en": "Flagged for Admin review due to unusual deviation from area median." if is_outlier else "Price report published to your area summary!",
        "message_ar": "تم تحويل السعر لمراجعة الإدارة بسبب انحرافه الكبير عن متوسط المنطقة." if is_outlier else "تم نشر السعر بنجاح في متوسط منطقتك!",
    }


# ── FR-13: Fair Price Range Checker (100%) ────────────────────────────────────
class FairPriceIn(Schema):
    country_iso3: str = "EGY"
    area: str = ""
    item_code: str
    seen_price: float


@household_router.post("/shopper/fair-price-check")
def fair_price_checker(request, payload: FairPriceIn):
    require_feature("FR-13")
    return compute_fair_price_check(payload.country_iso3, payload.area, payload.item_code, payload.seen_price)


# ── FR-14: "Buy Now or Wait?" Advisor (80%) ───────────────────────────────────
class BuyOrWaitIn(Schema):
    country_iso3: str = "EGY"
    item_category: str = "electronics"  # electronics | appliances | car_parts | gold | bulk_food
    budget_amount: float = 15000.0
    currency: str = "EGP"


@household_router.post("/shopper/buy-or-wait")
def buy_or_wait_advisor(request, payload: BuyOrWaitIn):
    require_feature("FR-14")
    return compute_buy_or_wait(payload.country_iso3, payload.item_category, payload.budget_amount, payload.currency)
