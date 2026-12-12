"""
Teaching & Simulation Lab (FR-24), Track Record & Feedback (FR-25), and Admin Control Panel (FR-26).
Strictly enforces RBAC roles:
  • FR-24 Create Challenge: Teacher / Admin only (HTTP 403 for others)
  • FR-26 Admin Panel: Admin only (HTTP 403 for Citizen/Analyst/Teacher/Student)
"""
from typing import List, Optional, Dict, Any
import csv
import io
import json
import re
from datetime import datetime, timedelta, timezone
from django.conf import settings as dj_settings
from django.core.mail import send_mail
from django.core.management import call_command
from django.contrib.auth import get_user_model, login as django_login
from django.db import transaction
from django.db.models import Count, Avg, Q
from django.http import HttpResponse, JsonResponse
from django.utils import timezone as dj_tz
from django.utils.text import slugify
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.warehouse.models import DataQualityAudit
from apps.realtime.models import AnalysisCache, NewsHeadline, UserHousehold
from apps.platform_core.models import (
    UserProfile, CommunityPriceReport, TeachingChallenge, StudentSimulationSubmission,
    TrackRecordEntry, UserFeedback, NewsSourceConfig, AgentCycleRun, AdminAgentProposal,
    Organization, OrganizationMembership, Classroom, ClassroomEnrollment, AuthToken,
    UserActivityEvent, BugReport,
)
from apps.platform_core.auth import (
    get_authenticated_user, require_auth, require_roles, get_or_create_profile,
)
from apps.api.milestones import require_feature
from apps.api.services.v2_engines import evaluate_teaching_step, COUNTRY_CURRENCY_MAP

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
    """RBAC: Strictly Student (enrolled classrooms), Teacher, Org Admin, or Platform Admin. Citizens/Analysts blocked (403)."""
    require_feature("FR-24")
    user, profile = require_roles(request, ["student", "teacher", "org_admin"])
    qs = TeachingChallenge.objects.filter(is_active=True).select_related("created_by", "organization", "classroom")

    if not user.is_superuser and profile.role != "admin":
        if profile.role == "student":
            enrolled_ids = list(
                ClassroomEnrollment.objects.filter(student=user, classroom__is_active=True)
                .values_list("classroom_id", flat=True)
            )
            enrolled_codes = list(
                Classroom.objects.filter(id__in=enrolled_ids).values_list("code", flat=True)
            )
            if profile.classroom_code and profile.classroom_code not in enrolled_codes:
                enrolled_codes.append(profile.classroom_code)
            qs = qs.filter(Q(classroom_id__in=enrolled_ids) | Q(classroom_code__in=enrolled_codes))
        else:
            org_ids = list(
                OrganizationMembership.objects.filter(user=user, is_active=True)
                .values_list("organization_id", flat=True)
            )
            qs = qs.filter(Q(organization_id__in=org_ids) | Q(created_by=user) | Q(organization__isnull=True))

    return {
        "challenges": [
            {
                "id": ch.id,
                "title": ch.title,
                "title_ar": ch.title_ar or ch.title,
                "description": ch.description,
                "description_ar": ch.description_ar or ch.description,
                "organization_name": ch.organization.name if ch.organization else "ATLAS Global Lab",
                "classroom_code": ch.classroom.code if ch.classroom else ch.classroom_code,
                "country_iso3": ch.country_iso3,
                "is_synthetic": ch.is_synthetic,
                "crisis_reference_id": ch.crisis_reference_id,
                "initial_state": ch.initial_state,
                "goal_description": ch.goal_description,
                "created_by": ch.created_by.get_full_name() if ch.created_by else "Professor",
                "submissions_count": ch.submissions.count(),
            }
            for ch in qs
        ]
    }


@lab_admin_router.post("/teaching/challenges")
def create_challenge(request, payload: CreateChallengeIn):
    """RBAC: strictly Teacher, Org Admin, or Platform Admin."""
    require_feature("FR-24")
    user, profile = require_roles(request, ["teacher", "org_admin"])
    code = payload.classroom_code.strip().upper() or "ECON-401"
    classroom = Classroom.objects.filter(code__iexact=code).select_related("organization").first()
    org = classroom.organization if classroom else None
    if not org:
        mem = OrganizationMembership.objects.filter(user=user, is_active=True).select_related("organization").first()
        org = mem.organization if mem else None
    ch = TeachingChallenge.objects.create(
        title=payload.title.strip(),
        title_ar=payload.title_ar.strip() or payload.title.strip(),
        description=payload.description.strip(),
        description_ar=payload.description_ar.strip() or payload.description.strip(),
        created_by=user,
        organization=org,
        classroom=classroom,
        classroom_code=classroom.code if classroom else code,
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
    return {
        "id": ch.id,
        "title": ch.title,
        "classroom_code": ch.classroom_code,
        "organization_name": org.name if org else None,
    }


@lab_admin_router.post("/teaching/challenges/{challenge_id}/step")
def submit_simulation_step(request, challenge_id: int, payload: SimulationStepIn):
    """RBAC: Student (enrolled), Teacher, Org Admin, or Admin plays a deterministic economic policy move."""
    require_feature("FR-24")
    user, profile = require_roles(request, ["student", "teacher", "org_admin"])
    ch = TeachingChallenge.objects.filter(id=challenge_id).select_related("classroom").first()
    if not ch:
        raise HttpError(404, "Challenge not found.")
    if profile.role == "student" and ch.classroom_id:
        is_enr = ClassroomEnrollment.objects.filter(classroom_id=ch.classroom_id, student=user).exists()
        if not is_enr and (profile.classroom_code or "").upper() != ch.classroom.code.upper():
            raise HttpError(403, f"You are not enrolled in classroom {ch.classroom.code}.")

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
    require_roles(request, ["student", "teacher", "org_admin"])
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
    import json
    from pathlib import Path
    from django.conf import settings as dj_settings
    from apps.realtime.models import CommodityLivePrice

    entries = list(TrackRecordEntry.objects.all())
    accurate_cnt = sum(1 for e in entries if e.outcome_status == "accurate")
    verified_cnt = sum(1 for e in entries if e.outcome_status in ("accurate", "missed"))
    fb_total = UserFeedback.objects.count()
    fb_useful = UserFeedback.objects.filter(is_useful=True).count()

    # Collect real system & data freshness timestamps from DB + MLOps artifacts
    base_dir = Path(dj_settings.BASE_DIR)
    latest_mkt_dt = CommodityLivePrice.objects.order_by("-timestamp").values_list("timestamp", flat=True).first()
    latest_news_sync_dt = NewsHeadline.objects.order_by("-created_at").values_list("created_at", flat=True).first()
    latest_news_pub_dt = NewsHeadline.objects.order_by("-published_at").values_list("published_at", flat=True).first()
    mlops_status_path = base_dir / "results" / "mlops_status.json"
    mlops_data = {}
    if mlops_status_path.exists():
        try:
            mlops_data = json.loads(mlops_status_path.read_text(encoding="utf-8"))
        except Exception:
            mlops_data = {}

    model_mtimes = []
    for rel in (
        "results/nowcasting/gdp_predictions_2026.json",
        "results/nowcasting/cpi_predictions_2026.json",
        "results/early_warning/crisis_risk_latest.json",
        "data/imf_weo_2000_2026.json",
    ):
        p = base_dir / rel
        if p.exists():
            model_mtimes.append(datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc))

    models_cal_utc = mlops_data.get("last_daily_ml_utc") or (max(model_mtimes).isoformat() if model_mtimes else None)
    news_sync_utc = mlops_data.get("last_realtime_sync_utc") or (latest_news_sync_dt.isoformat() if latest_news_sync_dt else None)
    markets_sync_utc = latest_mkt_dt.isoformat() if latest_mkt_dt else news_sync_utc

    verif_dates = [e.verification_date or e.prediction_date for e in entries if (e.verification_date or e.prediction_date)]
    last_verified_date = max(verif_dates).isoformat() if verif_dates else None

    all_iso_ts = [t for t in (markets_sync_utc, news_sync_utc, models_cal_utc) if t]
    website_last_updated_utc = max(all_iso_ts) if all_iso_ts else datetime.now(timezone.utc).isoformat()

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
        "freshness": {
            "website_last_updated_utc": website_last_updated_utc,
            "markets_last_synced_utc": markets_sync_utc,
            "news_last_synced_utc": news_sync_utc,
            "latest_news_article_utc": latest_news_pub_dt.isoformat() if latest_news_pub_dt else None,
            "models_last_calibrated_utc": models_cal_utc,
            "track_record_last_verified_date": last_verified_date,
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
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
            "open_bug_reports": BugReport.objects.filter(status="open").count(),
            "total_bug_reports": BugReport.objects.count(),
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
    if payload.role not in ("citizen", "analyst", "teacher", "student", "org_admin", "admin"):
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


# ── Autonomous 24/7 Multi-Agent Site Coordinator (STRICTLY Admin RBAC) ────────
class AgentRunIn(Schema):
    mode: str = "light"   # light | deep
    use_llm: Optional[bool] = None


class ProposalDecisionIn(Schema):
    decision: str         # approve | dismiss


class AdminTelegramConfigIn(Schema):
    chat_id: str
    send_test: bool = True


def _serialize_proposal(p: AdminAgentProposal) -> Dict[str, Any]:
    from src.agents.coordinator import proposal_can_revert
    return {
        "id": p.id,
        "run_id": p.run_id,
        "agent_name": p.agent_name,
        "sub_agent_name": p.sub_agent_name,
        "category": p.category,
        "severity": p.severity,
        "title_en": p.title_en,
        "title_ar": p.title_ar or p.title_en,
        "rationale_en": p.rationale_en,
        "rationale_ar": p.rationale_ar or p.rationale_en,
        "suggested_action_en": p.suggested_action_en,
        "suggested_action_ar": p.suggested_action_ar or p.suggested_action_en,
        "action_type": p.action_type,
        "action_payload": p.action_payload or {},
        "evidence_urls": p.evidence_urls or [],
        "status": p.status,
        "auto_executed": p.auto_executed,
        "execution_result": p.execution_result,
        "can_revert": proposal_can_revert(p),
        "reverted_by": p.reverted_by.username if p.reverted_by else None,
        "reverted_at": p.reverted_at.isoformat() if p.reverted_at else None,
        "revert_result": p.revert_result,
        "telegram_notified": p.telegram_notified,
        "reviewed_by": p.reviewed_by.username if p.reviewed_by else None,
        "reviewed_at": p.reviewed_at.isoformat() if p.reviewed_at else None,
        "created_at": p.created_at.isoformat(),
    }


def _serialize_run(r: AgentCycleRun, include_tree: bool = False) -> Dict[str, Any]:
    data = {
        "id": r.id,
        "mode": r.mode,
        "status": r.status,
        "started_at": r.started_at.isoformat(),
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "duration_sec": r.duration_sec,
        "agents_invoked": r.agents_invoked,
        "subagents_invoked": r.subagents_invoked,
        "auto_actions_taken": r.auto_actions_taken,
        "proposals_created": r.proposals_created,
        "alerts_sent": r.alerts_sent,
        "summary_en": r.summary_en,
        "summary_ar": r.summary_ar or r.summary_en,
    }
    if include_tree:
        data["agent_tree"] = r.agent_tree or {}
    return data


@lab_admin_router.get("/admin/agents/status")
def admin_agents_status(request):
    """Returns 24/7 Multi-Agent Coordinator status, 3-tier hierarchy tree, and Admin proposal queue."""
    require_feature("FR-26")
    require_roles(request, ["admin"])
    from src.agents.telegram_alerts import get_admin_telegram_config

    latest = AgentCycleRun.objects.first()
    recent = list(AgentCycleRun.objects.all()[:6])

    sev_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    pending_list = sorted(
        list(AdminAgentProposal.objects.filter(status="pending").select_related("reviewed_by")[:30]),
        key=lambda p: (sev_rank.get(p.severity, 9), -p.created_at.timestamp()),
    )
    auto_list = list(AdminAgentProposal.objects.filter(status="auto_applied").select_related("reviewed_by", "reverted_by")[:25])
    history_list = list(
        AdminAgentProposal.objects.filter(status__in=["approved", "dismissed", "reverted"])
        .select_related("reviewed_by", "reverted_by")[:25]
    )

    return {
        "schedule": {
            "autonomy_mode": "auto_with_revert",
            "autonomy_label_en": "Autonomous 24/7 with 1-Click Revert: Fixable warehouse, Globe, news & source updates apply automatically with rollback snapshots.",
            "autonomy_label_ar": "تشغيل ذاتي ٢٤/٧ مع زر تراجع بضغطة واحدة: التحديثات القابلة للتنفيذ تُطبّق تلقائياً مع حفظ نسخة تراجع فورية.",
            "light_cadence": "Every 1 hour (lightweight stats, prices & user-pulse watchdog)",
            "deep_cadence": "Every 6 hours (full 3-tier internet, World Bank/RSS & 222-country sweep)",
            "resource_guard": "Server-friendly Nice=15 · CPU cap 40% · Zero web slowdown",
        },
        "telegram": get_admin_telegram_config(),
        "counts": {
            "pending": AdminAgentProposal.objects.filter(status="pending").count(),
            "auto_applied": AdminAgentProposal.objects.filter(status="auto_applied").count(),
            "approved": AdminAgentProposal.objects.filter(status="approved").count(),
            "dismissed": AdminAgentProposal.objects.filter(status="dismissed").count(),
            "reverted": AdminAgentProposal.objects.filter(status="reverted").count(),
            "total_runs": AgentCycleRun.objects.count(),
        },
        "latest_run": _serialize_run(latest, include_tree=True) if latest else None,
        "recent_runs": [_serialize_run(r, include_tree=False) for r in recent],
        "proposals": {
            "pending": [_serialize_proposal(p) for p in pending_list],
            "auto_applied": [_serialize_proposal(p) for p in auto_list],
            "history": [_serialize_proposal(p) for p in history_list],
        },
    }


@lab_admin_router.post("/admin/agents/run")
def admin_agents_run(request, payload: AgentRunIn):
    """Manually triggers an immediate 3-tier ATLAS-Director sweep (light or deep)."""
    require_feature("FR-26")
    require_roles(request, ["admin"])
    from src.agents.coordinator import run_coordinator_cycle

    eff_mode = "deep" if payload.mode == "deep" else "light"
    use_llm = payload.use_llm if payload.use_llm is not None else (eff_mode == "deep")
    run = run_coordinator_cycle(mode=eff_mode, allow_auto_fix=True, use_llm=use_llm, send_telegram=True)
    return {
        "status": run.status,
        "run": _serialize_run(run, include_tree=True),
    }


@lab_admin_router.post("/admin/agents/proposals/{proposal_id}/decide")
def admin_decide_proposal(request, proposal_id: int, payload: ProposalDecisionIn):
    """Admin approves (executing the proposed site action immediately) or dismisses a Coordinator proposal."""
    require_feature("FR-26")
    user, _ = require_roles(request, ["admin"])
    prop = AdminAgentProposal.objects.filter(id=proposal_id).first()
    if not prop:
        raise HttpError(404, "Agent proposal not found.")

    decision = (payload.decision or "").strip().lower()
    if decision not in ("approve", "dismiss"):
        raise HttpError(400, "Decision must be 'approve' or 'dismiss'.")

    if decision == "dismiss":
        prop.status = "dismissed"
        prop.reviewed_by = user
        prop.reviewed_at = dj_tz.now()
        prop.execution_result = "Dismissed by administrator."
        prop.save(update_fields=["status", "reviewed_by", "reviewed_at", "execution_result", "updated_at"])
        return {"id": prop.id, "status": prop.status, "execution_result": prop.execution_result}

    from src.agents.coordinator import execute_proposal_action
    exec_msg = execute_proposal_action(prop, admin_user=user)
    return {"id": prop.id, "status": prop.status, "execution_result": exec_msg, "can_revert": bool((prop.rollback_snapshot or {}).get("kind"))}


@lab_admin_router.post("/admin/agents/proposals/{proposal_id}/revert")
def admin_revert_proposal(request, proposal_id: int):
    """Reverts an auto-applied or admin-approved Agent fix back to its pre-fix snapshot."""
    require_feature("FR-26")
    user, _ = require_roles(request, ["admin"])
    prop = AdminAgentProposal.objects.filter(id=proposal_id).first()
    if not prop:
        raise HttpError(404, "Agent proposal not found.")
    from src.agents.coordinator import revert_proposal_action
    try:
        revert_msg = revert_proposal_action(prop, admin_user=user)
    except ValueError as exc:
        raise HttpError(400, str(exc))
    return {
        "id": prop.id,
        "status": prop.status,
        "revert_result": revert_msg,
        "reverted_by": user.username,
        "reverted_at": prop.reverted_at.isoformat() if prop.reverted_at else None,
    }


@lab_admin_router.post("/admin/agents/telegram-alert-config")
def admin_configure_telegram_alerts(request, payload: AdminTelegramConfigIn):
    """Links an Admin Telegram Chat ID for Critical/High 24/7 Coordinator alerts and optionally sends a test ping."""
    require_feature("FR-26")
    user, profile = require_roles(request, ["admin"])
    chat_id = (payload.chat_id or "").strip()
    if not chat_id:
        raise HttpError(400, "Please provide a valid Telegram Chat ID.")

    profile.telegram_chat_id = chat_id[:64]
    profile.save(update_fields=["telegram_chat_id"])

    test_sent = 0
    test_msg = "Saved Admin Telegram Chat ID."
    if payload.send_test:
        from src.agents.telegram_alerts import send_admin_telegram_message
        test_sent, status_txt = send_admin_telegram_message(
            f"ATLAS 24/7 Site Coordinator connected for admin '{user.username}'. Critical and High findings will be delivered here.",
            chat_ids=[chat_id],
        )
        test_msg = (
            "Saved and delivered test Telegram alert!"
            if test_sent > 0
            else f"Saved Chat ID, but test delivery reported: {status_txt}"
        )
    return {"status": "saved", "chat_id": chat_id, "test_sent": test_sent > 0, "message": test_msg}


# ── Multi-Tenant 3NF Organization, Classroom & Provisioning APIs ──────────────
class CreateOrganizationIn(Schema):
    name: str
    org_type: str = "university"
    country_iso3: str = "EGY"
    contact_email: str = ""
    org_admin_username: str = ""
    org_admin_email: str = ""
    org_admin_password: str = ""
    org_admin_full_name: str = ""


class ProvisionUserIn(Schema):
    organization_id: int
    role: str                     # teacher | student | analyst | org_admin (admin only)
    username: str
    email: str
    password: str
    full_name: str = ""
    country_iso3: str = "EGY"
    classroom_id: Optional[int] = None


class CreateClassroomIn(Schema):
    organization_id: int
    code: str
    title: str
    teacher_user_id: Optional[int] = None


class EnrollStudentIn(Schema):
    student_user_id: int


class ImpersonateRoleIn(Schema):
    role: str


def _actor_manages_org(user, profile: UserProfile, org_id: int) -> bool:
    if user.is_superuser or profile.role == "admin":
        return True
    return OrganizationMembership.objects.filter(
        organization_id=org_id,
        user=user,
        org_role="org_admin",
        is_active=True,
        organization__is_active=True,
    ).exists()


def _serialize_org(org: Organization) -> Dict[str, Any]:
    mems = list(org.memberships.filter(is_active=True).select_related("user"))
    counts = {"org_admin": 0, "teacher": 0, "student": 0, "analyst": 0}
    for m in mems:
        if m.org_role in counts:
            counts[m.org_role] += 1
    return {
        "id": org.id,
        "name": org.name,
        "slug": org.slug,
        "org_type": org.org_type,
        "country_iso3": org.country_iso3,
        "contact_email": org.contact_email,
        "is_active": org.is_active,
        "counts": {
            **counts,
            "total_members": len(mems),
            "classrooms": org.classrooms.filter(is_active=True).count(),
        },
        "created_at": org.created_at.isoformat(),
    }


@lab_admin_router.get("/admin/organizations")
def admin_list_organizations(request):
    """Platform Admin lists all Organizations with member and classroom counts."""
    require_feature("FR-26")
    require_roles(request, ["admin"])
    orgs = Organization.objects.all().prefetch_related("memberships", "classrooms")
    return {"organizations": [_serialize_org(o) for o in orgs]}


@lab_admin_router.post("/admin/organizations")
def admin_create_organization(request, payload: CreateOrganizationIn):
    """Platform Admin creates an Organization and optionally provisions its initial Org Admin."""
    require_feature("FR-26")
    admin_user, _ = require_roles(request, ["admin"])
    name = payload.name.strip()
    if len(name) < 2:
        raise HttpError(400, "Organization name must be at least 2 characters.")
    if Organization.objects.filter(name__iexact=name).exists():
        raise HttpError(400, f"Organization '{name}' already exists.")

    base_slug = slugify(name)[:70] or f"org-{int(dj_tz.now().timestamp())}"
    slug = base_slug
    idx = 2
    while Organization.objects.filter(slug=slug).exists():
        slug = f"{base_slug[:64]}-{idx}"
        idx += 1

    org_type = payload.org_type if payload.org_type in ("university", "school", "research", "government", "enterprise") else "university"
    iso = (payload.country_iso3 or "EGY").upper()[:3]

    with transaction.atomic():
        org = Organization.objects.create(
            name=name,
            slug=slug,
            org_type=org_type,
            country_iso3=iso,
            contact_email=payload.contact_email.strip().lower(),
            created_by=admin_user,
            is_active=True,
        )
        created_admin_uname = None
        if payload.org_admin_username.strip() and payload.org_admin_email.strip() and len(payload.org_admin_password) >= 6:
            oa_uname = payload.org_admin_username.strip()
            oa_email = payload.org_admin_email.strip().lower()
            if User.objects.filter(username__iexact=oa_uname).exists():
                raise HttpError(400, f"Username '{oa_uname}' already exists.")
            if User.objects.filter(email__iexact=oa_email).exists():
                raise HttpError(400, f"Email '{oa_email}' already exists.")
            fn, *rest = (payload.org_admin_full_name.strip() or oa_uname).split(" ", 1)
            oa_u = User.objects.create_user(
                username=oa_uname,
                email=oa_email,
                password=payload.org_admin_password,
                first_name=fn,
                last_name=rest[0] if rest else "",
            )
            cur = COUNTRY_CURRENCY_MAP.get(iso, ("USD", 1.0, "Cairo"))[0]
            prof = UserProfile.objects.create(
                user=oa_u,
                role="org_admin",
                country_iso3=iso,
                currency=cur,
                email_verified=True,
                auth_provider="admin_provisioned",
                provisioned_by=admin_user,
            )
            UserHousehold.objects.get_or_create(
                user=oa_u,
                defaults={"city": prof.city, "monthly_salary": prof.income_midpoint(), "currency": cur, "monthly_rent": prof.monthly_rent, "family_size": prof.family_size},
            )
            OrganizationMembership.objects.create(
                organization=org,
                user=oa_u,
                org_role="org_admin",
                added_by=admin_user,
                is_active=True,
            )
            created_admin_uname = oa_u.username

    return {"organization": _serialize_org(org), "org_admin_created": created_admin_uname}


@lab_admin_router.get("/org/overview")
def org_portal_overview(request, organization_id: Optional[int] = None):
    """
    Scoped multi-tenant Organization Portal data:
      - Platform Admin sees all Organizations (or filtered organization_id).
      - Org Admin sees strictly their own Organizations, members (teachers/students/analysts), and classrooms.
      - Teacher sees strictly their own Classrooms & enrolled students.
    """
    require_feature("FR-24")
    user, profile = require_roles(request, ["org_admin", "teacher"])
    is_platform_admin = user.is_superuser or profile.role == "admin"

    if is_platform_admin:
        orgs_qs = Organization.objects.filter(is_active=True)
    else:
        org_ids = list(
            OrganizationMembership.objects.filter(user=user, is_active=True)
            .values_list("organization_id", flat=True)
        )
        orgs_qs = Organization.objects.filter(id__in=org_ids, is_active=True)

    orgs = list(orgs_qs)
    selected_org = None
    if organization_id:
        selected_org = next((o for o in orgs if o.id == organization_id), None)
        if not selected_org:
            raise HttpError(403, "You do not have access to the requested organization.")
    elif orgs:
        selected_org = orgs[0]

    members_out = []
    classrooms_out = []
    if selected_org:
        can_manage = _actor_manages_org(user, profile, selected_org.id)
        if can_manage:
            mems = OrganizationMembership.objects.filter(organization=selected_org, is_active=True).select_related("user", "added_by")
            for m in mems:
                m_prof = get_or_create_profile(m.user)
                members_out.append({
                    "membership_id": m.id,
                    "user_id": m.user_id,
                    "username": m.user.username,
                    "full_name": (m.user.get_full_name() or m.user.username).strip(),
                    "email": m.user.email,
                    "org_role": m.org_role,
                    "email_verified": m_prof.email_verified,
                    "added_by": m.added_by.username if m.added_by else "system",
                    "joined_at": m.joined_at.isoformat(),
                })
        cls_qs = Classroom.objects.filter(organization=selected_org, is_active=True).select_related("teacher").prefetch_related("enrollments__student")
        if not can_manage:
            cls_qs = cls_qs.filter(teacher=user)
        for cl in cls_qs:
            classrooms_out.append({
                "id": cl.id,
                "code": cl.code,
                "title": cl.title,
                "organization_id": cl.organization_id,
                "teacher_id": cl.teacher_id,
                "teacher_name": (cl.teacher.get_full_name() or cl.teacher.username).strip() if cl.teacher else "Unassigned",
                "students": [
                    {
                        "user_id": enr.student_id,
                        "username": enr.student.username,
                        "full_name": (enr.student.get_full_name() or enr.student.username).strip(),
                        "email": enr.student.email,
                        "enrolled_at": enr.enrolled_at.isoformat(),
                    }
                    for enr in cl.enrollments.all()
                ],
            })

    return {
        "actor_role": "admin" if is_platform_admin else profile.role,
        "can_manage_selected": bool(selected_org and _actor_manages_org(user, profile, selected_org.id)),
        "organizations": [_serialize_org(o) for o in orgs],
        "selected_organization": _serialize_org(selected_org) if selected_org else None,
        "members": members_out,
        "classrooms": classrooms_out,
    }


@lab_admin_router.post("/org/provision-user")
def org_provision_user(request, payload: ProvisionUserIn):
    """
    Strictly authorized user provisioning:
      - Platform Admin can add org_admin, teacher, student, or analyst into any Organization.
      - Organization Admin can add teacher, student, or analyst strictly within their own Organization.
      - Students & Teachers can NEVER self-register; they enter ATLAS exclusively through this endpoint.
    """
    require_feature("FR-24")
    actor, actor_prof = require_roles(request, ["org_admin"])
    is_platform_admin = actor.is_superuser or actor_prof.role == "admin"

    org = Organization.objects.filter(id=payload.organization_id, is_active=True).first()
    if not org:
        raise HttpError(404, "Organization not found.")
    if not _actor_manages_org(actor, actor_prof, org.id):
        raise HttpError(403, "You can only provision members inside your own Organization.")

    target_role = (payload.role or "").strip().lower()
    allowed_roles = ("org_admin", "teacher", "student", "analyst") if is_platform_admin else ("teacher", "student", "analyst")
    if target_role not in allowed_roles:
        raise HttpError(403, f"Your role cannot provision '{target_role}'. Allowed: {', '.join(allowed_roles)}.")

    uname = payload.username.strip()
    email = payload.email.strip().lower()
    if len(uname) < 3:
        raise HttpError(400, "Username must be at least 3 characters.")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HttpError(400, "Valid email address is required.")
    if len(payload.password) < 6:
        raise HttpError(400, "Temporary password must be at least 6 characters.")
    if User.objects.filter(username__iexact=uname).exists():
        raise HttpError(400, f"Username '{uname}' is already in use.")
    if User.objects.filter(email__iexact=email).exists():
        raise HttpError(400, f"Email '{email}' is already registered.")

    classroom = None
    if payload.classroom_id:
        classroom = Classroom.objects.filter(id=payload.classroom_id, organization=org, is_active=True).first()
        if not classroom:
            raise HttpError(404, "Selected classroom does not belong to this Organization.")

    iso = (payload.country_iso3 or org.country_iso3 or "EGY").upper()[:3]
    cur = COUNTRY_CURRENCY_MAP.get(iso, ("USD", 1.0, "Cairo"))[0]
    fn, *rest = (payload.full_name.strip() or uname).split(" ", 1)

    with transaction.atomic():
        new_user = User.objects.create_user(
            username=uname,
            email=email,
            password=payload.password,
            first_name=fn,
            last_name=rest[0] if rest else "",
        )
        prof = UserProfile.objects.create(
            user=new_user,
            role=target_role,
            country_iso3=iso,
            currency=cur,
            is_guest=False,
            email_verified=True,
            auth_provider="admin_provisioned",
            provisioned_by=actor,
            classroom_code=classroom.code if classroom else "",
        )
        UserHousehold.objects.get_or_create(
            user=new_user,
            defaults={"city": prof.city, "monthly_salary": prof.income_midpoint(), "currency": cur, "monthly_rent": prof.monthly_rent, "family_size": prof.family_size},
        )
        OrganizationMembership.objects.create(
            organization=org,
            user=new_user,
            org_role=target_role,
            added_by=actor,
            is_active=True,
        )
        if classroom and target_role == "student":
            ClassroomEnrollment.objects.get_or_create(
                classroom=classroom,
                student=new_user,
                defaults={"enrolled_by": actor},
            )
        elif classroom and target_role == "teacher" and not classroom.teacher_id:
            classroom.teacher = new_user
            classroom.save(update_fields=["teacher"])

    return {
        "status": "provisioned",
        "user_id": new_user.id,
        "username": new_user.username,
        "email": new_user.email,
        "role": target_role,
        "organization": org.name,
        "classroom_code": classroom.code if classroom else "",
    }


@lab_admin_router.post("/org/classrooms")
def org_create_classroom(request, payload: CreateClassroomIn):
    """Creates a normalized Classroom under an Organization and optionally assigns a Teacher."""
    require_feature("FR-24")
    actor, actor_prof = require_roles(request, ["org_admin"])
    org = Organization.objects.filter(id=payload.organization_id, is_active=True).first()
    if not org:
        raise HttpError(404, "Organization not found.")
    if not _actor_manages_org(actor, actor_prof, org.id):
        raise HttpError(403, "You can only create classrooms inside your own Organization.")

    code = re.sub(r"[^A-Z0-9_-]", "", payload.code.strip().upper())[:32]
    title = payload.title.strip()
    if len(code) < 3 or len(title) < 3:
        raise HttpError(400, "Classroom code and title must be at least 3 characters.")
    if Classroom.objects.filter(code__iexact=code).exists():
        raise HttpError(400, f"Classroom code '{code}' already exists.")

    teacher_u = None
    if payload.teacher_user_id:
        mem = OrganizationMembership.objects.filter(
            organization=org, user_id=payload.teacher_user_id, org_role__in=["teacher", "org_admin"], is_active=True
        ).select_related("user").first()
        if not mem:
            raise HttpError(400, "Selected teacher is not an active teacher in this Organization.")
        teacher_u = mem.user

    cl = Classroom.objects.create(
        organization=org,
        teacher=teacher_u,
        code=code,
        title=title,
        created_by=actor,
        is_active=True,
    )
    return {"id": cl.id, "code": cl.code, "title": cl.title, "organization": org.name}


@lab_admin_router.post("/org/classrooms/{classroom_id}/enroll")
def org_enroll_student(request, classroom_id: int, payload: EnrollStudentIn):
    """Enrolls an existing provisioned Student into a Classroom inside the same Organization."""
    require_feature("FR-24")
    actor, actor_prof = require_roles(request, ["org_admin"])
    cl = Classroom.objects.filter(id=classroom_id, is_active=True).select_related("organization").first()
    if not cl:
        raise HttpError(404, "Classroom not found.")
    if not _actor_manages_org(actor, actor_prof, cl.organization_id):
        raise HttpError(403, "You can only enroll students in your own Organization's classrooms.")

    mem = OrganizationMembership.objects.filter(
        organization=cl.organization, user_id=payload.student_user_id, org_role="student", is_active=True
    ).select_related("user").first()
    if not mem:
        raise HttpError(400, "User must be a provisioned Student in this Organization before enrolling.")

    enr, created = ClassroomEnrollment.objects.get_or_create(
        classroom=cl,
        student=mem.user,
        defaults={"enrolled_by": actor},
    )
    UserProfile.objects.filter(user=mem.user).update(classroom_code=cl.code)
    return {"status": "enrolled" if created else "already_enrolled", "classroom_code": cl.code, "student": mem.user.username}


@lab_admin_router.post("/admin/impersonate")
def admin_impersonate_role(request, payload: ImpersonateRoleIn):
    """
    Strictly Admin-Only Presentation Role Preview:
      Allows a logged-in Platform Admin to preview Citizen/Student/Teacher/OrgAdmin/Analyst
      for graduation walkthroughs and return to Admin with a signed HttpOnly cookie.
    """
    from apps.api.routers_auth import IMPERSONATION_COOKIE, _IMP_SIGNER, _serialize_session

    actor = get_authenticated_user(request)
    actor_prof = get_or_create_profile(actor) if actor else None
    is_admin = bool(actor and (actor.is_superuser or (actor_prof and actor_prof.role == "admin")))
    real_admin_id = actor.id if is_admin else None

    if not real_admin_id:
        sig = request.COOKIES.get(IMPERSONATION_COOKIE)
        if sig:
            try:
                real_admin_id = int(_IMP_SIGNER.unsign(sig, max_age=7200))
            except Exception:
                real_admin_id = None
    if not real_admin_id:
        raise HttpError(403, "Only Platform Administrators can preview other roles.")

    role_map = {
        "citizen": "citizen_demo",
        "analyst": "analyst_demo",
        "teacher": "teacher_demo",
        "student": "student_demo",
        "org_admin": "org_admin_demo",
        "admin": "admin_demo",
    }
    uname = role_map.get((payload.role or "").lower())
    if not uname:
        raise HttpError(400, "Invalid preview role.")
    target = User.objects.filter(username=uname).first()
    if not target:
        raise HttpError(404, f"Preview account '{uname}' not seeded.")

    prof = get_or_create_profile(target)
    tok = AuthToken.issue_for(target)
    django_login(request, target)
    request.session.pop("atlas_guest_expires_at", None)
    request.session["atlas_last_activity_ts"] = dj_tz.now().timestamp()
    data = _serialize_session(target, prof, token=tok.key, request=request)
    data["admin_preview_active"] = (target.id != real_admin_id)
    resp = JsonResponse(data)
    if target.id == real_admin_id:
        resp.delete_cookie(IMPERSONATION_COOKIE)
    else:
        resp.set_cookie(
            IMPERSONATION_COOKIE,
            _IMP_SIGNER.sign(str(real_admin_id)),
            max_age=7200,
            httponly=True,
            samesite="Lax",
        )
    return resp


@lab_admin_router.post("/admin/impersonate/return")
def admin_return_from_impersonation(request):
    """Restores the original Platform Admin session after previewing another role."""
    from apps.api.routers_auth import IMPERSONATION_COOKIE, _IMP_SIGNER, _serialize_session

    sig = request.COOKIES.get(IMPERSONATION_COOKIE)
    if not sig:
        raise HttpError(403, "No active administrator preview session.")
    try:
        admin_uid = int(_IMP_SIGNER.unsign(sig, max_age=7200))
    except Exception:
        raise HttpError(403, "Administrator preview session expired. Please sign in as Admin.")

    admin_user = User.objects.filter(id=admin_uid, is_active=True).first()
    if not admin_user:
        raise HttpError(404, "Administrator account not found.")
    prof = get_or_create_profile(admin_user)
    tok = AuthToken.issue_for(admin_user)
    django_login(request, admin_user)
    request.session.pop("atlas_guest_expires_at", None)
    request.session["atlas_last_activity_ts"] = dj_tz.now().timestamp()
    data = _serialize_session(admin_user, prof, token=tok.key, request=request)
    data["admin_preview_active"] = False
    resp = JsonResponse(data)
    resp.delete_cookie(IMPERSONATION_COOKIE)
    return resp


# ── Behavioral Telemetry Collector & Admin Data Science Studio ────────────────
def _record_activity_event_safe(
    request,
    event_type: str,
    page_key: str,
    page_path: str = "",
    duration_sec: float = 0.0,
    target_id: str = "",
    lang: str = "en",
    device_type: str = "desktop",
    metadata: Optional[Dict[str, Any]] = None,
) -> Optional[UserActivityEvent]:
    """Server-verified behavioral event logger (resolves role securely from DB, never trusts client role)."""
    from src.analytics.user_behavior_ds import normalize_page_key, VALID_EVENTS, VALID_ROLES

    try:
        user = get_authenticated_user(request)
        if user:
            prof = get_or_create_profile(user)
            role = "guest" if prof.is_guest else (prof.role if prof.role in VALID_ROLES else "citizen")
            sess_key = f"u:{user.id}"
        else:
            role = "guest"
            hdr = (request.headers.get("X-Atlas-Voter") or request.META.get("HTTP_X_ATLAS_VOTER") or "").strip()
            sess_key = re.sub(r"[^a-zA-Z0-9_\-:.]", "", hdr)[:60] or (
                f"s:{request.session.session_key[:32]}" if getattr(request, "session", None) and request.session.session_key else "anon"
            )

        ev_t = event_type if event_type in VALID_EVENTS else "page_view"
        pk = normalize_page_key(page_path, page_key)
        dur = max(0.0, min(1800.0, float(duration_sec or 0.0)))
        dev = "mobile" if str(device_type or "").lower() == "mobile" else "desktop"
        lng = "ar" if str(lang or "").lower().startswith("ar") else "en"

        return UserActivityEvent.objects.create(
            user=user,
            session_key=sess_key,
            role=role,
            event_type=ev_t,
            page_key=pk,
            page_path=(page_path or "")[:200],
            duration_sec=round(dur, 2),
            target_id=(str(target_id or "")).strip()[:80],
            lang=lng,
            device_type=dev,
            metadata=metadata if isinstance(metadata, dict) else {},
        )
    except Exception:
        return None


@lab_admin_router.post("/telemetry/event")
def collect_telemetry_event(request):
    """
    Lightweight privacy-safe behavioral telemetry collector.
    Accepts JSON or navigator.sendBeacon payloads and records real page views,
    active foreground dwell time, and feature interactions tagged with server-verified user role.
    """
    raw = {}
    try:
        if request.body:
            raw = json.loads(request.body.decode("utf-8", errors="ignore"))
    except Exception:
        raw = {}
    if not isinstance(raw, dict):
        return {"ok": False}

    # Support optional auth token inside beacon payload (sendBeacon cannot attach Authorization headers)
    if not get_authenticated_user(request) and raw.get("token"):
        tok = AuthToken.objects.select_related("user").filter(key=str(raw["token"]).strip()).first()
        if tok and tok.user and tok.user.is_active:
            request.user = tok.user

    sess_override = str(raw.get("session_key") or "").strip()
    if sess_override and not request.META.get("HTTP_X_ATLAS_VOTER"):
        request.META["HTTP_X_ATLAS_VOTER"] = sess_override

    ev = _record_activity_event_safe(
        request=request,
        event_type=str(raw.get("event_type") or "page_view"),
        page_key=str(raw.get("page_key") or ""),
        page_path=str(raw.get("page_path") or ""),
        duration_sec=float(raw.get("duration_sec") or 0.0),
        target_id=str(raw.get("target_id") or ""),
        lang=str(raw.get("lang") or "en"),
        device_type=str(raw.get("device_type") or "desktop"),
        metadata=raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {},
    )
    return {"ok": bool(ev), "id": ev.id if ev else None, "role": ev.role if ev else "guest"}


@lab_admin_router.get("/admin/behavior-analytics")
def admin_behavior_analytics(request, days: int = 30, role: str = "all"):
    """Admin-only Data Science & User Behavior Analytics (dwell time, role comparison, top liked posts, K-Means)."""
    require_feature("FR-26")
    require_roles(request, ["admin"])
    from src.analytics.user_behavior_ds import compute_admin_behavior_analytics
    safe_days = max(0, min(365, int(days or 30)))
    return compute_admin_behavior_analytics(days=safe_days, role_filter=role)


@lab_admin_router.get("/admin/behavior-analytics/export.csv")
def admin_behavior_analytics_csv(request, days: int = 30, role: str = "all"):
    """Admin-only anonymized CSV export of raw UserActivityEvent records for external notebook analysis."""
    require_feature("FR-26")
    require_roles(request, ["admin"])
    from src.analytics.user_behavior_ds import VALID_ROLES

    qs = UserActivityEvent.objects.all()
    if days and int(days) > 0:
        qs = qs.filter(created_at__gte=dj_tz.now() - timedelta(days=min(365, int(days))))
    rf = (role or "all").strip().lower()
    if rf != "all" and rf in VALID_ROLES:
        qs = qs.filter(role=rf)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "session_key", "role", "event_type", "page_key", "duration_sec", "target_id", "lang", "device_type", "created_at"])
    for r in qs.values_list("id", "session_key", "role", "event_type", "page_key", "duration_sec", "target_id", "lang", "device_type", "created_at")[:20000]:
        writer.writerow([r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9].isoformat()])

    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="atlas_user_behavior_events.csv"'
    return resp


# ── User Bug Reporting, Support Email Alerts & Admin Resolution Log ──────────
BUG_PAGE_LABELS = {
    "/": "Landing & Sign-In Page",
    "/app/": "Overview Dashboard",
    "/globe/": "3D World Globe",
    "/analytics/": "Country Analytics",
    "/indexes/": "Market Indexes",
    "/news/": "News & Bill Impact",
    "/market/": "Grocery Market",
    "/wallet/": "Inflation & Savings",
    "/wallet/inflation/": "Inflation & Savings",
    "/wallet/telegram/": "Telegram Wallet Bot",
    "/wallet/ask/": "Ask ATLAS AI",
    "/wallet/seasonal/": "Seasonal Planner",
    "/trust/": "Track Record",
    "/lab/": "Teaching Lab",
    "/org/": "Organization Portal",
    "/admin-panel/": "Admin Control Panel",
}


def _resolve_bug_page_name(page_path: str, supplied_name: str = "") -> str:
    clean_supplied = (supplied_name or "").strip()[:120]
    if clean_supplied:
        return clean_supplied
    base_path = (page_path or "/").split("?", 1)[0].strip() or "/"
    if not base_path.endswith("/") and base_path != "/":
        base_path += "/"
    if base_path in BUG_PAGE_LABELS:
        return BUG_PAGE_LABELS[base_path]
    if base_path.startswith("/brief/"):
        return f"Country Brief ({base_path.strip('/').split('/')[-1].upper()})"
    return base_path


class BugReportIn(Schema):
    title: str
    description: str
    severity: str = "medium"
    page_path: str = "/"
    page_name: str = ""
    viewport: str = ""


class BugSolveIn(Schema):
    admin_note: str = ""
    reopen: bool = False


def _serialize_bug(b: BugReport) -> Dict[str, Any]:
    return {
        "id": b.id,
        "bug_id": b.bug_id,
        "title": b.title,
        "description": b.description,
        "severity": b.severity,
        "status": b.status,
        "page_path": b.page_path,
        "page_name": b.page_name,
        "reporter_username": b.reporter_username,
        "reporter_email": b.reporter_email,
        "reporter_role": b.reporter_role,
        "viewport": b.viewport,
        "email_sent": b.email_sent,
        "email_recipient": b.email_recipient,
        "solved_by": b.solved_by.username if b.solved_by else None,
        "solved_at": b.solved_at.isoformat() if b.solved_at else None,
        "admin_note": b.admin_note,
        "created_at": b.created_at.isoformat(),
    }


@lab_admin_router.post("/bugs/report")
def submit_bug_report(request, payload: BugReportIn):
    """Logs a user-reported bug with unique Bug ID & exact page attribution, and emails ATLAS Support."""
    title = " ".join((payload.title or "").strip().split())[:200]
    desc = (payload.description or "").strip()[:4000]
    if len(title) < 3:
        raise HttpError(400, "Please enter a brief bug title (at least 3 characters).")
    if len(desc) < 5:
        raise HttpError(400, "Please describe what went wrong (at least 5 characters).")

    sev = (payload.severity or "medium").strip().lower()
    if sev not in ("low", "medium", "high", "critical"):
        sev = "medium"

    page_path = (payload.page_path or "/").strip()[:240] or "/"
    page_name = _resolve_bug_page_name(page_path, payload.page_name)

    user = get_authenticated_user(request)
    if user:
        prof = get_or_create_profile(user)
        rep_name = user.username
        rep_email = user.email or ""
        rep_role = "guest" if prof.is_guest else ("admin" if user.is_superuser else prof.role)
    else:
        rep_name = "Anonymous Visitor"
        rep_email = ""
        rep_role = "visitor"

    support_email = (
        getattr(dj_settings, "ATLAS_SUPPORT_EMAIL", "")
        or getattr(dj_settings, "EMAIL_HOST_USER", "")
        or "atlassupportmail@gmail.com"
    ).strip()

    bug_id = BugReport.generate_next_bug_id()
    ua = (request.META.get("HTTP_USER_AGENT") or "")[:240]
    viewport = (payload.viewport or "").strip()[:40]

    bug = BugReport.objects.create(
        bug_id=bug_id,
        reporter=user,
        reporter_username=rep_name,
        reporter_email=rep_email,
        reporter_role=rep_role,
        page_path=page_path,
        page_name=page_name,
        title=title,
        description=desc,
        severity=sev,
        status="open",
        viewport=viewport,
        user_agent=ua,
        email_recipient=support_email,
    )

    email_sent = False
    try:
        subject = f"[ATLAS Bug {bug.bug_id}] [{sev.upper()}] {page_name} - {title}"
        body = (
            f"New Bug Report Submitted on ATLAS\n"
            f"=================================\n"
            f"Bug ID:       {bug.bug_id}\n"
            f"Severity:     {sev.upper()}\n"
            f"Page Name:    {page_name}\n"
            f"Page URL:     {page_path}\n"
            f"Reported By:  {rep_name} ({rep_role}){f' <{rep_email}>' if rep_email else ''}\n"
            f"Viewport:     {viewport or 'Unknown'}\n"
            f"Submitted At: {bug.created_at.strftime('%Y-%m-%d %H:%M:%S UTC')}\n\n"
            f"Title:\n{title}\n\n"
            f"Description:\n{desc}\n\n"
            f"Review and mark as solved in the ATLAS Admin Control Panel (/admin-panel/).\n"
        )
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(dj_settings, "DEFAULT_FROM_EMAIL", "no-reply@atlas-econ.org"),
            recipient_list=[support_email],
            fail_silently=False,
        )
        email_sent = True
    except Exception:
        email_sent = False

    if email_sent:
        bug.email_sent = True
        bug.save(update_fields=["email_sent"])

    return {
        "status": "reported",
        "bug_id": bug.bug_id,
        "page_name": bug.page_name,
        "page_path": bug.page_path,
        "severity": bug.severity,
        "email_sent": email_sent,
        "support_email": support_email,
        "created_at": bug.created_at.isoformat(),
    }


@lab_admin_router.get("/admin/bugs")
def admin_list_bug_reports(request, status: str = "all"):
    """Admin-only list of all reported bugs with Bug ID, affected page summary, and status counts."""
    require_feature("FR-26")
    require_roles(request, ["admin"])

    qs = BugReport.objects.select_related("reporter", "solved_by").all()
    st = (status or "all").strip().lower()
    if st in ("open", "solved"):
        qs = qs.filter(status=st)

    page_rows = (
        BugReport.objects.values("page_name", "page_path")
        .annotate(
            total=Count("id"),
            open_count=Count("id", filter=Q(status="open")),
        )
        .order_by("-open_count", "-total")[:15]
    )

    return {
        "counts": {
            "open": BugReport.objects.filter(status="open").count(),
            "solved": BugReport.objects.filter(status="solved").count(),
            "total": BugReport.objects.count(),
        },
        "support_email": (
            getattr(dj_settings, "ATLAS_SUPPORT_EMAIL", "")
            or getattr(dj_settings, "EMAIL_HOST_USER", "")
            or "atlassupportmail@gmail.com"
        ),
        "page_breakdown": list(page_rows),
        "bugs": [_serialize_bug(b) for b in qs[:100]],
    }


@lab_admin_router.post("/admin/bugs/{bug_id}/solve")
def admin_solve_bug_report(request, bug_id: str, payload: BugSolveIn):
    """Admin marks a BugReport as Solved (or reopens it), recording resolver & timestamp."""
    require_feature("FR-26")
    user, _ = require_roles(request, ["admin"])

    bug = BugReport.objects.filter(bug_id__iexact=(bug_id or "").strip()).first()
    if not bug:
        raise HttpError(404, f"Bug report '{bug_id}' not found.")

    if payload.reopen:
        bug.status = "open"
        bug.solved_by = None
        bug.solved_at = None
    else:
        bug.status = "solved"
        bug.solved_by = user
        bug.solved_at = dj_tz.now()

    if payload.admin_note is not None:
        bug.admin_note = payload.admin_note.strip()[:500]
    bug.save(update_fields=["status", "solved_by", "solved_at", "admin_note", "updated_at"])
    return _serialize_bug(bug)
