"""
ATLAS 24/7 Autonomous Multi-Agent Site Coordinator
==================================================
3-Tier Hierarchy:
  Tier 1: ATLAS-Director (CoordinatorAgent)
  Tier 2: CountryWatch-Agent, StatsAudit-Agent, WebScout-Agent
  Tier 3: Anomaly-Scout, SourceHealth-Scout, Freshness-Auditor,
          UserPulse-Analyst, WebRelease-Scout, CoverageGap-Scout
"""
from src.agents.coordinator import run_coordinator_cycle, execute_proposal_action

__all__ = ["run_coordinator_cycle", "execute_proposal_action"]
