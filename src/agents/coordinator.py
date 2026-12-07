"""
ATLAS Tier-1 Chief Site Coordinator (`ATLAS-Director`)
====================================================
Orchestrates Tier-2 Sub-Agents and Tier-3 Sub-Sub-Agents in a server-friendly
24/7 Hybrid Autonomy loop:
  - Auto-applies safe, reversible data refreshes (stale markets, stale priority country news)
  - Deduplicates and files concrete Admin proposals with 1-click execution handlers
  - Synthesizes an executive briefing (optional single-pass LLM call in deep mode)
  - Sends Critical/High Telegram alerts to linked Admin chats
"""
from datetime import timedelta
import time
from typing import Any, Dict, List, Optional

from django.core.management import call_command
from django.utils import timezone

from apps.platform_core.models import (
    AdminAgentProposal,
    AgentCycleRun,
    CommunityPriceReport,
    NewsSourceConfig,
)
from apps.realtime.models import NewsHeadline
from src.agents.subagents import (
    run_country_watch_agent,
    run_stats_audit_agent,
    run_web_scout_agent,
)
from src.agents.telegram_alerts import notify_admin_proposals


def _save_dedup_proposal(run: AgentCycleRun, item: Dict[str, Any], auto_applied: bool = False) -> Optional[AdminAgentProposal]:
    """Creates a proposal only if an equivalent pending or recent (24h) entry does not already exist."""
    key = (item.get("dedup_key") or "")[:140]
    if key:
        if AdminAgentProposal.objects.filter(dedup_key=key, status="pending").exists():
            return None
        cutoff = timezone.now() - timedelta(hours=24)
        if AdminAgentProposal.objects.filter(dedup_key=key, created_at__gte=cutoff).exists():
            return None

    return AdminAgentProposal.objects.create(
        run=run,
        dedup_key=key or f"prop:{timezone.now().timestamp()}",
        agent_name=item.get("agent_name", "ATLAS-Director"),
        sub_agent_name=item.get("sub_agent_name", ""),
        category=item.get("category", "web_intel"),
        severity=item.get("severity", "medium"),
        title_en=item.get("title_en", "")[:240],
        title_ar=(item.get("title_ar") or item.get("title_en", ""))[:240],
        rationale_en=item.get("rationale_en", ""),
        rationale_ar=item.get("rationale_ar") or item.get("rationale_en", ""),
        suggested_action_en=item.get("suggested_action_en", ""),
        suggested_action_ar=item.get("suggested_action_ar") or item.get("suggested_action_en", ""),
        action_type=item.get("action_type", "advisory_feature"),
        action_payload=item.get("action_payload") or {},
        evidence_urls=item.get("evidence_urls") or [],
        status="auto_applied" if auto_applied else "pending",
        auto_executed=auto_applied,
        execution_result=item.get("execution_result", "") if auto_applied else "",
    )


def _synthesize_director_brief(
    mode: str,
    created_proposals: List[AdminAgentProposal],
    created_autos: List[AdminAgentProposal],
    tier2_nodes: List[Dict[str, Any]],
    use_llm: bool,
) -> Dict[str, str]:
    """Creates a concise bilingual summary of the cycle, optionally enriched by a single LLM pass."""
    p_cnt = len(created_proposals)
    a_cnt = len(created_autos)
    total_pending = AdminAgentProposal.objects.filter(status="pending").count()

    fallback_en = (
        f"Completed {mode} multi-agent sweep across 3 sub-agents and 6 scouts. "
        f"Auto-applied {a_cnt} safe refresh{'es' if a_cnt != 1 else ''}, logged {p_cnt} new admin proposal{'s' if p_cnt != 1 else ''} "
        f"({total_pending} pending review)."
    )
    fallback_ar = (
        f"اكتمل فحص المنسق الذكي ({'شامل عبر الإنترنت' if mode == 'deep' else 'خفيف'}) عبر ٣ وكلاء فرعيين و٦ كشافين. "
        f"تم تنفيذ {a_cnt} تحديث تلقائي آمن، وتسجيل {p_cnt} مقترح جديد للإدارة ({total_pending} بانتظار المراجعة)."
    )

    if not use_llm or (p_cnt == 0 and a_cnt == 0):
        return {"en": fallback_en, "ar": fallback_ar}

    try:
        from src.llm.real_llm_engine import _clean_plain_prose, generate_llm_reply

        bullets = []
        for p in created_autos[:3]:
            bullets.append(f"[AUTO-FIXED] {p.title_en}")
        for p in created_proposals[:5]:
            bullets.append(f"[{p.severity.upper()} PROPOSAL by {p.agent_name}->{p.sub_agent_name}] {p.title_en}: {p.suggested_action_en}")

        sys_p = (
            "You are ATLAS-Director, the 24/7 Chief Site Coordinator for the ATLAS economic platform. "
            "Write a crisp 2-sentence plain-text operational briefing for the site administrator summarizing the most important finding and next recommended step. "
            "No emojis, no markdown asterisks (**), no headings."
        )
        usr_p = f"Mode: {mode} | Pending queue total: {total_pending}\nFindings this cycle:\n" + "\n".join(bullets)
        txt, _ = generate_llm_reply(sys_p, [{"role": "user", "content": usr_p}], max_tokens=130, temperature=0.25)
        if txt:
            cleaned = _clean_plain_prose(txt)
            if len(cleaned) > 25:
                return {"en": cleaned, "ar": fallback_ar}
    except Exception:
        pass

    return {"en": fallback_en, "ar": fallback_ar}


def run_coordinator_cycle(
    mode: str = "light",
    allow_auto_fix: bool = True,
    use_llm: Optional[bool] = None,
    send_telegram: bool = True,
) -> AgentCycleRun:
    """
    Executes one complete 3-tier ATLAS-Director cycle:
      ATLAS-Director (Tier 1)
        -> CountryWatch-Agent (Anomaly-Scout, SourceHealth-Scout)
        -> StatsAudit-Agent   (Freshness-Auditor, UserPulse-Analyst)
        -> WebScout-Agent     (WebRelease-Scout, CoverageGap-Scout)
    """
    eff_mode = mode if mode in ("light", "deep", "manual") else "light"
    scan_depth = "deep" if eff_mode in ("deep", "manual") else "light"
    if use_llm is None:
        use_llm = scan_depth == "deep"

    t0 = time.perf_counter()
    run = AgentCycleRun.objects.create(mode=eff_mode, status="running")

    tier2_nodes: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for runner, kwargs in (
        (run_country_watch_agent, {"mode": scan_depth, "allow_auto_fix": allow_auto_fix}),
        (run_stats_audit_agent, {"mode": scan_depth, "allow_auto_fix": allow_auto_fix}),
        (run_web_scout_agent, {"mode": scan_depth}),
    ):
        try:
            node = runner(**kwargs)
            tier2_nodes.append(node)
        except Exception as exc:
            warnings.append(f"{runner.__name__}: {str(exc)[:140]}")
            tier2_nodes.append({
                "name": runner.__name__,
                "tier": 2,
                "status": "error",
                "error": str(exc)[:180],
                "duration_ms": 0,
                "sub_sub_agents": [],
                "findings": [],
                "auto_actions": [],
            })

    created_proposals: List[AdminAgentProposal] = []
    created_autos: List[AdminAgentProposal] = []

    for t2 in tier2_nodes:
        for a in t2.get("auto_actions", []):
            saved = _save_dedup_proposal(run, a, auto_applied=True)
            if saved:
                created_autos.append(saved)
        for f in t2.get("findings", []):
            saved = _save_dedup_proposal(run, f, auto_applied=False)
            if saved:
                created_proposals.append(saved)

    # Compact tree snapshot for Admin UI visualization (strip raw findings payload to keep JSON slim)
    tree_children = []
    sub_count = 0
    for t2 in tier2_nodes:
        sub_nodes = []
        for s3 in t2.get("sub_sub_agents", []):
            sub_count += 1
            sub_nodes.append({
                "name": s3.get("name"),
                "tier": 3,
                "status": s3.get("status", "ok"),
                "duration_ms": s3.get("duration_ms", 0),
                "findings_count": len(s3.get("findings", [])),
                "auto_actions_count": len(s3.get("auto_actions", [])),
                "sources_checked": (s3.get("sources_checked") or [])[:6],
                "metrics": s3.get("metrics") or {},
            })
        tree_children.append({
            "name": t2.get("name"),
            "role": t2.get("role", ""),
            "tier": 2,
            "status": t2.get("status", "ok"),
            "duration_ms": t2.get("duration_ms", 0),
            "findings_count": len(t2.get("findings", [])),
            "auto_actions_count": len(t2.get("auto_actions", [])),
            "sub_sub_agents": sub_nodes,
        })

    alerts_sent = 0
    if send_telegram and created_proposals:
        alerts_sent = notify_admin_proposals(created_proposals)

    brief = _synthesize_director_brief(scan_depth, created_proposals, created_autos, tier2_nodes, use_llm=use_llm)
    duration = round(time.perf_counter() - t0, 2)

    run.status = "partial" if warnings else "completed"
    run.completed_at = timezone.now()
    run.duration_sec = duration
    run.agents_invoked = len(tier2_nodes)
    run.subagents_invoked = sub_count
    run.auto_actions_taken = len(created_autos)
    run.proposals_created = len(created_proposals)
    run.alerts_sent = alerts_sent
    run.summary_en = brief["en"]
    run.summary_ar = brief["ar"]
    run.agent_tree = {
        "name": "ATLAS-Director",
        "role": "Chief 24/7 Site Operations & Intelligence Coordinator",
        "tier": 1,
        "mode": eff_mode,
        "scan_depth": scan_depth,
        "duration_sec": duration,
        "warnings": warnings,
        "sub_agents": tree_children,
    }
    run.save()
    return run


def execute_proposal_action(proposal: AdminAgentProposal, admin_user=None) -> str:
    """
    Executes the concrete website action behind an Admin-approved proposal.
    Returns a transparent human-readable result message.
    """
    atype = proposal.action_type
    payload = proposal.action_payload or {}
    result_msg = ""

    if atype == "add_news_source":
        name = (payload.get("name") or "").strip()
        url = (payload.get("rss_url") or "").strip()
        if not name or not url:
            result_msg = "Missing source name or URL in proposal payload."
        else:
            obj, created = NewsSourceConfig.objects.update_or_create(
                name=name,
                defaults={
                    "rss_url": url,
                    "trust_tier": payload.get("trust_tier", "confirmed"),
                    "region_focus": payload.get("region_focus", "Global"),
                    "is_active": True,
                },
            )
            result_msg = f"{'Added' if created else 'Re-activated'} news source '{obj.name}' ({obj.trust_tier})."

    elif atype == "deactivate_news_source":
        sid = payload.get("source_id")
        updated = NewsSourceConfig.objects.filter(id=sid).update(is_active=False)
        result_msg = f"Deactivated unreachable RSS source #{sid}." if updated else f"Source #{sid} already removed."

    elif atype == "refresh_country_news":
        isos = payload.get("iso3_list") or ["EGY"]
        include_rss = bool(payload.get("include_rss", False))
        rss_cnt = 0
        if include_rss:
            from apps.realtime.services.rss_ingest import ingest_rss_feeds
            rss_cnt = int(ingest_rss_feeds().get("relevant_saved") or 0)
        from apps.realtime.services.rss_ingest import ingest_global_country_news
        from apps.api.services.v2_engines import invalidate_globe_cache
        stats = ingest_global_country_news(iso_subset=isos[:8], max_per_country=3, max_workers=4)
        invalidate_globe_cache()
        result_msg = (
            f"Refreshed {', '.join(isos[:8])}: {stats.get('headlines_created', 0)} new country headlines"
            + (f", {rss_cnt} new RSS items" if include_rss else "")
            + ", and invalidated 3D Globe cache."
        )

    elif atype == "refresh_markets":
        from apps.realtime.services.market_ingest import ingest_commodity_prices
        ingest_commodity_prices(include_history=False)
        result_msg = "Refreshed live FX, 21K Gold, Brent Crude Oil, and Wheat market prices."

    elif atype == "demote_headline":
        hid = payload.get("headline_id")
        updated = NewsHeadline.objects.filter(id=hid).update(is_relevant=False)
        result_msg = f"Demoted News Reel #{hid} from live user feeds." if updated else f"Headline #{hid} not found."

    elif atype == "moderate_flagged_prices":
        ids = payload.get("report_ids") or []
        action = payload.get("action", "removed")
        if action not in ("approved", "removed"):
            action = "removed"
        updated = CommunityPriceReport.objects.filter(id__in=ids, moderation_status="flagged").update(
            moderation_status=action,
            is_flagged_outlier=False,
        )
        result_msg = f"Marked {updated} flagged community price outlier(s) as '{action}'."

    elif atype == "run_ml_recalibration":
        call_command("run_atlas_mlops", mode="daily")
        result_msg = "Triggered daily Stage-B ML risk recalibration and 2000–2026 index refresh."

    else:
        result_msg = "Approved and logged on the ATLAS Admin expansion roadmap."

    proposal.status = "approved"
    proposal.reviewed_by = admin_user
    proposal.reviewed_at = timezone.now()
    proposal.execution_result = result_msg
    proposal.save(update_fields=["status", "reviewed_by", "reviewed_at", "execution_result", "updated_at"])
    return result_msg
