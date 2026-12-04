"""
Teaching & Simulation Lab (FR-24), Track Record & Feedback (FR-25), and Admin Control Panel (FR-26).
Strictly enforces RBAC roles:
  • FR-24 Create Challenge: Teacher / Admin only (HTTP 403 for others)
  • FR-26 Admin Panel: Admin only (HTTP 403 for Citizen/Analyst/Teacher/Student)
"""
from typing import List, Optional, Dict, Any
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.db.models import Count, Avg
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.warehouse.models import DataQualityAudit
from apps.realtime.models import AnalysisCache, NewsHeadline
from apps.platform_core.models import (
    UserProfile, CommunityPriceReport, TeachingChallenge, StudentSimulationSubmission,
    TrackRecordEntry, UserFeedback, NewsSourceConfig,
)
from apps.platform_core.auth import require_auth, require_roles, get_or_create_profile
from apps.api.milestones import require_feature
from apps.api.services.v2_engines import evaluate_teaching_step

User = get_user_model()
lab_admin_router = Router(tags=["Teaching Lab, Trust & Admin (FR-24..FR-26)"])


# ── FR-24: Teaching & Simulation Lab (100%) ───────────────────────────────────
class CreateChallengeIn(Schema):
    title: str
    title_ar: str = ""
    description: str
    description_ar: str = ""
    classroom_code: str = "ECON-401"
    country_iso3: str = "EGY"
    is_synthetic: bool = False
    crisis_reference_id: str = "sri-lanka-sovereign-default-2022"
    reserves_months: float = 2.0
    inflation_pct: float = 35.0
    ext_debt_pct: float = 75.0
    fiscal_budget_pct: float = 50.0
    goal_description: str = "Stabilize reserves >= 3.0m while keeping food affordable and shortage risk <= 20%."


class SimulationStepIn(Schema):
    subsidy_pct: int = 20
    price_cap_below_market: bool = False
    reserve_support_months: float = 0.8
    import_buffer_months: float = 1.0


@lab_admin_router.get("/teaching/challenges")
def list_challenges(request):
    require_feature("FR-24")
    challenges = TeachingChallenge.objects.filter(is_active=True).select_related("created_by")
    return {
        "challenges": [
            {
                "id": ch.id,
                "title": ch.title,
                "title_ar": ch.title_ar or ch.title,
                "description": ch.description,
                "description_ar": ch.description_ar or ch.description,
                "classroom_code": ch.classroom_code,
                "country_iso3": ch.country_iso3,
                "is_synthetic": ch.is_synthetic,
                "crisis_reference_id": ch.crisis_reference_id,
                "initial_state": ch.initial_state,
                "goal_description": ch.goal_description,
                "created_by": ch.created_by.get_full_name() if ch.created_by else "Professor",
                "submissions_count": ch.submissions.count(),
            }
            for ch in challenges
        ]
    }


@lab_admin_router.post("/teaching/challenges")
def create_challenge(request, payload: CreateChallengeIn):
    """RBAC: strictly Teacher or Admin."""
    require_feature("FR-24")
    user, _ = require_roles(request, ["teacher"])
    ch = TeachingChallenge.objects.create(
        title=payload.title.strip(),
        title_ar=payload.title_ar.strip() or payload.title.strip(),
        description=payload.description.strip(),
        description_ar=payload.description_ar.strip() or payload.description.strip(),
        created_by=user,
        classroom_code=payload.classroom_code.strip() or "ECON-401",
        country_iso3=payload.country_iso3.upper(),
        is_synthetic=payload.is_synthetic,
        crisis_reference_id=payload.crisis_reference_id,
        initial_state={
            "reserves_months": payload.reserves_months,
            "inflation_pct": payload.inflation_pct,
            "ext_debt_pct": payload.ext_debt_pct,
            "fiscal_budget_pct": payload.fiscal_budget_pct,
            "subsidy_pct": 15,
            "price_cap_below_market": False,
            "import_buffer_months": 0.5,
        },
        goal_description=payload.goal_description.strip(),
    )
    return {"id": ch.id, "title": ch.title, "classroom_code": ch.classroom_code}


@lab_admin_router.post("/teaching/challenges/{challenge_id}/step")
def submit_simulation_step(request, challenge_id: int, payload: SimulationStepIn):
    """RBAC: Student, Teacher, or Admin plays a deterministic economic policy move."""
    require_feature("FR-24")
    user, _ = require_roles(request, ["student", "teacher"])
    ch = TeachingChallenge.objects.filter(id=challenge_id).first()
    if not ch:
        raise HttpError(404, "Challenge not found.")

    sub, _ = StudentSimulationSubmission.objects.get_or_create(
        challenge=ch,
        student=user,
        defaults={"current_state": ch.initial_state, "steps_log": []},
    )
    res = evaluate_teaching_step(
        state=ch.initial_state,
        subsidy_pct=max(0, min(70, int(payload.subsidy_pct))),
        price_cap_below_market=bool(payload.price_cap_below_market),
        reserve_support_months=max(-1.0, min(3.0, float(payload.reserve_support_months))),
        import_buffer_months=max(0.0, min(3.0, float(payload.import_buffer_months))),
    )
    step_num = len(sub.steps_log) + 1
    log_entry = {
        "step": step_num,
        "action": (
            f"Subsidy {payload.subsidy_pct}%, Price Cap={'ON' if payload.price_cap_below_market else 'OFF'}, "
            f"Reserves {payload.reserve_support_months:+.1f}m, Import Buffer {payload.import_buffer_months:.1f}m"
        ),
        "score": res["score"],
        "feedback_en": res["feedback_en"],
        "feedback_ar": res["feedback_ar"],
    }
    sub.steps_log = (sub.steps_log + [log_entry])[-15:]
    sub.current_state = res["new_state"]
    sub.score = res["score"]
    sub.shortage_risk_pct = res["shortage_risk_pct"]
    sub.budget_health_pct = res["budget_health_pct"]
    sub.food_affordability_pct = res["food_affordability_pct"]
    sub.completed = res["score"] >= 75 and res["shortage_risk_pct"] <= 22.0
    sub.save()

    return {
        "challenge_id": ch.id,
        "student": user.get_full_name() or user.username,
        "step_number": step_num,
        "score": sub.score,
        "shortage_risk_pct": sub.shortage_risk_pct,
        "budget_health_pct": sub.budget_health_pct,
        "food_affordability_pct": sub.food_affordability_pct,
        "completed": sub.completed,
        "new_state": sub.current_state,
        "feedback_en": res["feedback_en"],
        "feedback_ar": res["feedback_ar"],
        "steps_log": sub.steps_log,
    }


@lab_admin_router.get("/teaching/challenges/{challenge_id}/leaderboard")
def challenge_leaderboard(request, challenge_id: int):
    require_feature("FR-24")
    subs = StudentSimulationSubmission.objects.filter(challenge_id=challenge_id).select_related("student").order_by("-score")
    return {
        "challenge_id": challenge_id,
        "submissions": [
            {
                "student_username": s.student.username,
                "student_name": s.student.get_full_name() or s.student.username,
                "score": s.score,
                "shortage_risk_pct": s.shortage_risk_pct,
                "budget_health_pct": s.budget_health_pct,
                "food_affordability_pct": s.food_affordability_pct,
                "steps_taken": len(s.steps_log),
                "completed": s.completed,
                "last_action": s.steps_log[-1]["action"] if s.steps_log else "",
            }
            for s in subs
        ],
    }


# ── FR-25: ATLAS Track Record & "Was This Useful?" (100%) ─────────────────────
class FeedbackIn(Schema):
    target_type: str = "headline"
    target_id: str
    is_useful: bool
    comment: str = ""


@lab_admin_router.get("/trust/track-record")
def get_track_record(request):
    require_feature("FR-25")
    entries = list(TrackRecordEntry.objects.all())
    accurate_cnt = sum(1 for e in entries if e.outcome_status == "accurate")
    verified_cnt = sum(1 for e in entries if e.outcome_status in ("accurate", "missed"))
    fb_total = UserFeedback.objects.count()
    fb_useful = UserFeedback.objects.filter(is_useful=True).count()
    return {
        "summary": {
            "total_logged": len(entries),
            "verified_count": verified_cnt,
            "accurate_count": accurate_cnt,
            "missed_count": verified_cnt - accurate_cnt,
            "hit_rate_pct": round((accurate_cnt / max(1, verified_cnt)) * 100.0, 1),
            "user_feedback_total": fb_total,
            "user_useful_pct": round((fb_useful / max(1, fb_total)) * 100.0, 1) if fb_total else 100.0,
        },
        "entries": [
            {
                "id": e.id,
                "country_iso3": e.country_iso3,
                "category": e.category,
                "prediction_date": e.prediction_date.isoformat(),
                "verification_date": e.verification_date.isoformat() if e.verification_date else None,
                "predicted_summary_en": e.predicted_summary_en,
                "predicted_summary_ar": e.predicted_summary_ar,
                "predicted_range": [e.predicted_low, e.predicted_high],
                "actual_value": e.actual_value,
                "unit": e.unit,
                "outcome_status": e.outcome_status,
                "lesson_learned_en": e.lesson_learned_en,
                "lesson_learned_ar": e.lesson_learned_ar,
            }
            for e in entries
        ],
    }


@lab_admin_router.post("/trust/feedback")
def submit_feedback(request, payload: FeedbackIn):
    require_feature("FR-25")
    user = request.user if (hasattr(request, "user") and request.user.is_authenticated) else None
    fb = UserFeedback.objects.create(
        user=user,
        target_type=payload.target_type,
        target_id=str(payload.target_id),
        is_useful=payload.is_useful,
        comment=payload.comment[:300],
    )
    return {
        "id": fb.id,
        "status": "recorded",
        "useful_count": UserFeedback.objects.filter(target_type=payload.target_type, target_id=str(payload.target_id), is_useful=True).count(),
        "not_useful_count": UserFeedback.objects.filter(target_type=payload.target_type, target_id=str(payload.target_id), is_useful=False).count(),
    }


# ── FR-26: Admin Control Panel (80%, STRICTLY Admin RBAC!) ────────────────────
class NewsSourceIn(Schema):
    name: str
    rss_url: str
    trust_tier: str = "confirmed"
    region_focus: str = "Global / MENA"
    is_active: bool = True


class ModeratePriceIn(Schema):
    moderation_status: str  # approved | removed | flagged


class UpdateUserRoleIn(Schema):
    role: str  # citizen | analyst | teacher | student | admin


@lab_admin_router.get("/admin/overview")
def admin_overview(request):
    require_feature("FR-26")
    require_roles(request, ["admin"])
    flagged_prices = CommunityPriceReport.objects.filter(moderation_status="flagged").select_related("reported_by")
    failed_ai = AnalysisCache.objects.filter(status__in=["REJECTED", "FAILED", "PENDING"]).select_related("headline")[:20]
    stale_audits = DataQualityAudit.objects.filter(missing_fraction__gt=0.25).select_related("country", "indicator").order_by("-missing_fraction")[:20]
    sources = NewsSourceConfig.objects.all()
    profiles = UserProfile.objects.select_related("user").order_by("-created_at")[:40]

    return {
        "kpis": {
            "total_users": User.objects.count(),
            "active_sources": sources.filter(is_active=True).count(),
            "flagged_price_reports": flagged_prices.count(),
            "completed_ai_analyses": AnalysisCache.objects.filter(status="COMPLETED").count(),
            "failed_or_pending_ai": AnalysisCache.objects.exclude(status="COMPLETED").count(),
            "total_quality_audits": DataQualityAudit.objects.count(),
            "anomaly_audits": DataQualityAudit.objects.filter(is_anomaly_detected=True).count(),
        },
        "sources": [
            {
                "id": s.id,
                "name": s.name,
                "rss_url": s.rss_url,
                "trust_tier": s.trust_tier,
                "region_focus": s.region_focus,
                "is_active": s.is_active,
            }
            for s in sources
        ],
        "flagged_prices": [
            {
                "id": p.id,
                "country_iso3": p.country_iso3,
                "city": p.city,
                "area": p.area,
                "item_name_en": p.item_name_en,
                "reported_price": p.reported_price,
                "currency": p.currency,
                "outlier_reason": p.outlier_reason,
                "reported_by": p.reported_by.username if p.reported_by else "guest",
                "reported_at": p.reported_at.isoformat(),
            }
            for p in flagged_prices[:30]
        ],
        "failed_analyses": [
            {
                "id": a.id,
                "headline_id": a.headline_id,
                "headline_title": a.headline.title,
                "status": a.status,
                "error_message": a.error_message,
            }
            for a in failed_ai
        ],
        "data_quality_alerts": [
            {
                "country_iso3": q.country_id,
                "indicator_code": q.indicator_id,
                "missing_fraction_pct": round(q.missing_fraction * 100.0, 1),
                "last_observed_year": q.last_observed_year,
                "staleness_score": q.staleness_score,
                "is_anomaly_detected": q.is_anomaly_detected,
            }
            for q in stale_audits
        ],
        "users": [
            {
                "id": p.user_id,
                "username": p.user.username,
                "full_name": p.user.get_full_name() or p.user.username,
                "role": p.role,
                "country_iso3": p.country_iso3,
                "is_guest": p.is_guest,
                "classroom_code": p.classroom_code,
            }
            for p in profiles
        ],
    }


@lab_admin_router.post("/admin/sources")
def admin_add_source(request, payload: NewsSourceIn):
    require_feature("FR-26")
    require_roles(request, ["admin"])
    s = NewsSourceConfig.objects.create(
        name=payload.name.strip(),
        rss_url=payload.rss_url.strip(),
        trust_tier=payload.trust_tier if payload.trust_tier in ("confirmed", "standard", "unverified") else "standard",
        region_focus=payload.region_focus.strip(),
        is_active=payload.is_active,
    )
    return {"id": s.id, "name": s.name, "trust_tier": s.trust_tier}


@lab_admin_router.delete("/admin/sources/{source_id}")
def admin_delete_source(request, source_id: int):
    require_feature("FR-26")
    require_roles(request, ["admin"])
    deleted, _ = NewsSourceConfig.objects.filter(id=source_id).delete()
    if not deleted:
        raise HttpError(404, "News source not found.")
    return {"status": "deleted", "id": source_id}


@lab_admin_router.patch("/admin/price-reports/{report_id}")
def admin_moderate_price(request, report_id: int, payload: ModeratePriceIn):
    require_feature("FR-26")
    require_roles(request, ["admin"])
    rep = CommunityPriceReport.objects.filter(id=report_id).first()
    if not rep:
        raise HttpError(404, "Price report not found.")
    if payload.moderation_status not in ("approved", "removed", "flagged"):
        raise HttpError(400, "Invalid moderation_status.")
    rep.moderation_status = payload.moderation_status
    rep.is_flagged_outlier = payload.moderation_status == "flagged"
    rep.save(update_fields=["moderation_status", "is_flagged_outlier"])
    return {"id": rep.id, "moderation_status": rep.moderation_status}


@lab_admin_router.patch("/admin/users/{user_id}/role")
def admin_update_user_role(request, user_id: int, payload: UpdateUserRoleIn):
    require_feature("FR-26")
    require_roles(request, ["admin"])
    if payload.role not in ("citizen", "analyst", "teacher", "student", "admin"):
        raise HttpError(400, "Invalid role.")
    target_u = User.objects.filter(id=user_id).first()
    if not target_u:
        raise HttpError(404, "User not found.")
    prof = get_or_create_profile(target_u)
    prof.role = payload.role
    prof.save(update_fields=["role"])
    return {"user_id": target_u.id, "username": target_u.username, "role": prof.role}


@lab_admin_router.post("/admin/sync-live")
def admin_sync_live_data(request):
    """Triggers local CPU-fast daily ingestion (Global RSS + 55-country news + Yahoo commodities + weather)."""
    require_feature("FR-26")
    require_roles(request, ["admin"])
    try:
        call_command("ingest_realtime")
        call_command("collect_global_country_news", skip_rss=True, max_per_country=2)
        from apps.api.services.v2_engines import get_globe_risk_dataset
        get_globe_risk_dataset(force_refresh=True)
        return {
            "status": "synced",
            "headlines_total": NewsHeadline.objects.count(),
            "relevant_headlines": NewsHeadline.objects.filter(is_relevant=True).count(),
            "message": "Global country news, commodities, FX, weather, and 3D Globe signals refreshed.",
        }
    except Exception as exc:
        return {"status": "partial", "message": f"Sync attempted (offline/network fallback): {exc}"}
