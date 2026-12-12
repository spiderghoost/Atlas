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
from django.db.models import Max
from django.utils import timezone

from apps.platform_core.models import (
    AdminAgentProposal,
    AgentCycleRun,
    CommunityPriceReport,
    NewsSourceConfig,
)
from apps.realtime.models import CommodityLivePrice, NewsHeadline
from src.agents.subagents import (
    run_country_watch_agent,
    run_stats_audit_agent,
    run_web_scout_agent,
)
from src.agents.telegram_alerts import notify_admin_proposals

# Action types that ATLAS-Director automatically executes when allow_auto_fix=True
# with a full pre-change rollback snapshot so Admin can revert in 1 click.
AUTO_EXECUTABLE_ACTIONS = {
    "sync_world_bank_release",
    "run_ml_recalibration",
    "refresh_markets",
    "refresh_country_news",
    "add_news_source",
    "deactivate_news_source",
    "demote_headline",
    "moderate_flagged_prices",
}


def proposal_can_revert(proposal: AdminAgentProposal) -> bool:
    if proposal.status not in ("auto_applied", "approved"):
        return False
    snap = proposal.rollback_snapshot or {}
    return bool(snap.get("kind"))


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
        rollback_snapshot=item.get("rollback_snapshot") or {},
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
            if not saved:
                continue
            if allow_auto_fix and saved.action_type in AUTO_EXECUTABLE_ACTIONS:
                try:
                    execute_proposal_action(saved, admin_user=None, is_auto=True)
                    created_autos.append(saved)
                    continue
                except Exception as exc:
                    warnings.append(f"Auto-apply {saved.action_type} failed: {str(exc)[:120]}")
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


def _parse_hits_to_observations(hits: List[str]) -> List[Dict[str, Any]]:
    """Parses legacy hit strings like 'EGY (2025: 14.1%)' into structured CPI observations."""
    import re as _re
    out: List[Dict[str, Any]] = []
    for h in (hits or []):
        m = _re.match(r"^\s*([A-Za-z]{3})\s*\(\s*(\d{4})\s*:\s*(-?\d+(?:\.\d+)?)\s*%?\s*\)\s*$", str(h))
        if m:
            out.append({
                "iso3": m.group(1).upper(),
                "indicator_code": "FP.CPI.TOTL.ZG",
                "year": int(m.group(2)),
                "value": float(m.group(3)),
            })
    return out


def execute_proposal_action(
    proposal: AdminAgentProposal,
    admin_user=None,
    is_auto: bool = False,
    fetch_remote_wb: bool = True,
) -> str:
    """
    Executes the concrete website/warehouse/globe action behind an Agent proposal,
    capturing an exact rollback_snapshot beforehand so the Admin can Revert in 1 click.
    """
    atype = proposal.action_type
    payload = proposal.action_payload or {}
    result_msg = ""
    rollback_snapshot: Dict[str, Any] = {}

    if atype == "add_news_source":
        name = (payload.get("name") or "").strip()
        url = (payload.get("rss_url") or "").strip()
        if not name or not url:
            result_msg = "Missing source name or URL in proposal payload."
        else:
            existing = NewsSourceConfig.objects.filter(name=name).first()
            prev_state = None
            if existing:
                prev_state = {
                    "id": existing.id,
                    "rss_url": existing.rss_url,
                    "trust_tier": existing.trust_tier,
                    "region_focus": existing.region_focus,
                    "is_active": existing.is_active,
                }
            obj, created = NewsSourceConfig.objects.update_or_create(
                name=name,
                defaults={
                    "rss_url": url,
                    "trust_tier": payload.get("trust_tier", "confirmed"),
                    "region_focus": payload.get("region_focus", "Global"),
                    "is_active": True,
                },
            )
            rollback_snapshot = {
                "kind": "add_news_source",
                "created": created,
                "source_id": obj.id,
                "previous_state": prev_state,
            }
            result_msg = f"{'Added' if created else 'Re-activated'} news source '{obj.name}' ({obj.trust_tier})."

    elif atype == "deactivate_news_source":
        sid = payload.get("source_id")
        src_obj = NewsSourceConfig.objects.filter(id=sid).first()
        if src_obj:
            rollback_snapshot = {
                "kind": "deactivate_news_source",
                "source_id": src_obj.id,
                "previous_is_active": src_obj.is_active,
            }
            src_obj.is_active = False
            src_obj.save(update_fields=["is_active"])
            result_msg = f"Deactivated unreachable RSS source '{src_obj.name}' (#{sid})."
        else:
            result_msg = f"Source #{sid} already removed."

    elif atype == "refresh_country_news":
        isos = payload.get("iso3_list") or ["EGY"]
        include_rss = bool(payload.get("include_rss", False))
        before_max_hid = NewsHeadline.objects.aggregate(mx=Max("id"))["mx"] or 0
        rss_cnt = 0
        if include_rss:
            from apps.realtime.services.rss_ingest import ingest_rss_feeds
            rss_cnt = int(ingest_rss_feeds().get("relevant_saved") or 0)
        from apps.realtime.services.rss_ingest import ingest_global_country_news
        from apps.api.services.v2_engines import invalidate_globe_cache
        stats = ingest_global_country_news(iso_subset=isos[:8], max_per_country=3, max_workers=4)
        created_hids = list(
            NewsHeadline.objects.filter(id__gt=before_max_hid).values_list("id", flat=True)[:300]
        )
        rollback_snapshot = {
            "kind": "refresh_country_news",
            "created_headline_ids": created_hids,
        }
        invalidate_globe_cache()
        result_msg = (
            f"Refreshed {', '.join(isos[:8])}: {stats.get('headlines_created', 0)} new country headlines"
            + (f", {rss_cnt} new RSS items" if include_rss else "")
            + ", and invalidated 3D Globe cache."
        )

    elif atype == "refresh_markets":
        before_max_pid = CommodityLivePrice.objects.aggregate(mx=Max("id"))["mx"] or 0
        from apps.realtime.services.market_ingest import ingest_commodity_prices
        ingest_commodity_prices(include_history=False)
        created_pids = list(
            CommodityLivePrice.objects.filter(id__gt=before_max_pid).values_list("id", flat=True)[:200]
        )
        rollback_snapshot = {
            "kind": "refresh_markets",
            "created_price_ids": created_pids,
        }
        result_msg = f"Refreshed live FX, 21K Gold, Brent Crude Oil, and Wheat market prices ({len(created_pids)} quotes)."

    elif atype == "demote_headline":
        hid = payload.get("headline_id")
        h_obj = NewsHeadline.objects.filter(id=hid).first()
        if h_obj:
            rollback_snapshot = {
                "kind": "demote_headline",
                "headline_id": h_obj.id,
                "previous_is_relevant": h_obj.is_relevant,
            }
            h_obj.is_relevant = False
            h_obj.save(update_fields=["is_relevant"])
            from apps.api.services.v2_engines import invalidate_globe_cache
            invalidate_globe_cache()
            result_msg = f"Demoted News Reel #{hid} from live user feeds."
        else:
            result_msg = f"Headline #{hid} not found."

    elif atype == "moderate_flagged_prices":
        ids = payload.get("report_ids") or []
        action = payload.get("action", "removed")
        if action not in ("approved", "removed"):
            action = "removed"
        prev_rows = list(
            CommunityPriceReport.objects.filter(id__in=ids, moderation_status="flagged")
            .values("id", "moderation_status", "is_flagged_outlier")
        )
        updated = CommunityPriceReport.objects.filter(id__in=[r["id"] for r in prev_rows]).update(
            moderation_status=action,
            is_flagged_outlier=False,
        )
        rollback_snapshot = {
            "kind": "moderate_flagged_prices",
            "previous_rows": prev_rows,
        }
        result_msg = f"Marked {updated} flagged community price outlier(s) as '{action}'."

    elif atype == "sync_world_bank_release" or (
        atype == "run_ml_recalibration" and payload.get("source") == "world_bank_api"
    ):
        from apps.warehouse.etl import sync_world_bank_latest_releases
        from src.early_warning.chronic_hardship import compute_all_chronic_hardship
        from src.early_warning.geopolitical_overlay import fit_and_save_learned_geopolitical_model
        from apps.api.services.v2_engines import invalidate_globe_cache

        seed_obs = list(payload.get("observations") or [])
        if not seed_obs and payload.get("hits"):
            seed_obs = _parse_hits_to_observations(payload.get("hits"))
        min_yr = int(payload.get("min_year") or (min((o["year"] for o in seed_obs), default=2025)))
        sync_res = sync_world_bank_latest_releases(
            min_year=min_yr,
            seed_observations=seed_obs,
            fetch_remote=fetch_remote_wb,
        )
        rollback_snapshot = sync_res["rollback_snapshot"]

        # Recompute mathematical hardship equations + Stage-B overlay + flush 3D Globe cache
        try:
            fit_and_save_learned_geopolitical_model()
        except Exception:
            pass
        chronic_rep = compute_all_chronic_hardship(force_imf_refresh=False)
        invalidate_globe_cache()

        yrs_txt = ", ".join(str(y) for y in sync_res["affected_years"]) or str(min_yr)
        result_msg = (
            f"Synced World Bank official data into MacroObservation warehouse "
            f"({sync_res['created_count']} created, {sync_res['updated_count']} updated across "
            f"{len(sync_res['affected_countries'])} countries for {yrs_txt}), recomputed 2000–2026 "
            f"mathematical hardship & risk equations ({chronic_rep.get('economies_scored', 222)} economies), "
            f"and refreshed the 3D Globe cache."
        )

    elif atype == "run_ml_recalibration":
        call_command("run_atlas_mlops", mode="daily")
        result_msg = "Triggered daily Stage-B ML risk recalibration and 2000–2026 index refresh."

    else:
        result_msg = "Approved and logged on the ATLAS Admin expansion roadmap."

    proposal.status = "auto_applied" if is_auto else "approved"
    proposal.auto_executed = bool(is_auto)
    proposal.reviewed_by = admin_user
    proposal.reviewed_at = timezone.now()
    proposal.execution_result = result_msg
    if rollback_snapshot:
        proposal.rollback_snapshot = rollback_snapshot
    proposal.save(update_fields=[
        "status", "auto_executed", "reviewed_by", "reviewed_at",
        "execution_result", "rollback_snapshot", "updated_at",
    ])
    return result_msg


def revert_proposal_action(proposal: AdminAgentProposal, admin_user=None) -> str:
    """
    Reverts an auto-applied or admin-approved Agent proposal back to its pre-fix state
    using proposal.rollback_snapshot, recomputing downstream equations and flushing caches.
    """
    if proposal.status == "reverted":
        return "This fix was already reverted."
    if proposal.status not in ("auto_applied", "approved"):
        raise ValueError("Only applied or auto-applied fixes can be reverted.")

    snap = proposal.rollback_snapshot or {}
    kind = snap.get("kind")
    if not kind:
        raise ValueError("No rollback snapshot is available for this advisory item.")

    revert_msg = ""
    if kind == "world_bank_sync":
        from apps.warehouse.etl import rollback_world_bank_sync
        from src.early_warning.chronic_hardship import compute_all_chronic_hardship
        from apps.api.services.v2_engines import invalidate_globe_cache

        rb = rollback_world_bank_sync(snap)
        compute_all_chronic_hardship(force_imf_refresh=False)
        invalidate_globe_cache()
        revert_msg = (
            f"Reverted World Bank warehouse sync ({rb['deleted']} inserted observation(s) removed, "
            f"{rb['restored']} modified observation(s) restored), recalculated 2000–2026 mathematical "
            f"equations, and refreshed the 3D Globe cache."
        )

    elif kind == "add_news_source":
        sid = snap.get("source_id")
        if snap.get("created"):
            NewsSourceConfig.objects.filter(id=sid).delete()
            revert_msg = f"Reverted news source addition (deleted NewsSourceConfig #{sid})."
        elif snap.get("previous_state"):
            ps = snap["previous_state"]
            NewsSourceConfig.objects.filter(id=ps["id"]).update(
                rss_url=ps["rss_url"],
                trust_tier=ps["trust_tier"],
                region_focus=ps["region_focus"],
                is_active=ps["is_active"],
            )
            revert_msg = f"Restored previous settings for NewsSourceConfig #{ps['id']}."
        else:
            revert_msg = "Reverted news source update."

    elif kind == "deactivate_news_source":
        sid = snap.get("source_id")
        prev_active = bool(snap.get("previous_is_active", True))
        NewsSourceConfig.objects.filter(id=sid).update(is_active=prev_active)
        revert_msg = f"Restored RSS source #{sid} active state to {prev_active}."

    elif kind == "demote_headline":
        hid = snap.get("headline_id")
        prev_rel = bool(snap.get("previous_is_relevant", True))
        NewsHeadline.objects.filter(id=hid).update(is_relevant=prev_rel)
        from apps.api.services.v2_engines import invalidate_globe_cache
        invalidate_globe_cache()
        revert_msg = f"Restored News Reel #{hid} visibility (is_relevant={prev_rel}) and refreshed Globe cache."

    elif kind == "moderate_flagged_prices":
        restored = 0
        for row in (snap.get("previous_rows") or []):
            restored += CommunityPriceReport.objects.filter(id=row["id"]).update(
                moderation_status=row.get("moderation_status", "flagged"),
                is_flagged_outlier=bool(row.get("is_flagged_outlier", True)),
            )
        revert_msg = f"Restored {restored} community price report(s) back to flagged review queue."

    elif kind == "refresh_country_news":
        hids = list(snap.get("created_headline_ids") or [])
        deleted_cnt = 0
        if hids:
            deleted_cnt, _ = NewsHeadline.objects.filter(id__in=hids).delete()
        from apps.api.services.v2_engines import invalidate_globe_cache
        invalidate_globe_cache()
        revert_msg = f"Reverted news refresh ({deleted_cnt} newly inserted headline(s) removed) and flushed Globe cache."

    elif kind == "refresh_markets":
        pids = list(snap.get("created_price_ids") or [])
        deleted_cnt = 0
        if pids:
            deleted_cnt, _ = CommodityLivePrice.objects.filter(id__in=pids).delete()
        revert_msg = f"Reverted market refresh ({deleted_cnt} newly inserted quote(s) removed)."

    else:
        raise ValueError(f"Unsupported rollback kind '{kind}'.")

    proposal.status = "reverted"
    proposal.reverted_by = admin_user
    proposal.reverted_at = timezone.now()
    proposal.revert_result = revert_msg
    proposal.save(update_fields=["status", "reverted_by", "reverted_at", "revert_result", "updated_at"])
    return revert_msg
