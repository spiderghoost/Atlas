"""
Django Management Command: run_site_agents
==========================================
Runs the ATLAS 24/7 Hierarchical Multi-Agent Site Coordinator:
  python manage.py run_site_agents --mode light   # Hourly lightweight watchdog (easy on server)
  python manage.py run_site_agents --mode deep    # 6-hour full internet & 222-country sweep
"""
from django.core.management.base import BaseCommand
from src.agents.coordinator import run_coordinator_cycle


class Command(BaseCommand):
    help = "Runs the ATLAS 24/7 Hierarchical Multi-Agent Site Coordinator (light or deep sweep)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--mode",
            choices=["light", "deep"],
            default="light",
            help="light (hourly easy-on-server watch) or deep (6-hour full internet + 222-country sweep)",
        )
        parser.add_argument(
            "--no-auto-fix",
            action="store_true",
            help="Disable automatic safe data refreshes for this run (proposal-only).",
        )
        parser.add_argument(
            "--no-llm",
            action="store_true",
            help="Skip LLM executive summary synthesis and use fast deterministic summary.",
        )
        parser.add_argument(
            "--no-telegram",
            action="store_true",
            help="Skip outbound Admin Telegram alert delivery for this run.",
        )

    def handle(self, *args, **options):
        mode = options["mode"]
        self.stdout.write(f"[ATLAS-Director] Starting {mode} multi-agent cycle...")
        run = run_coordinator_cycle(
            mode=mode,
            allow_auto_fix=not options["no_auto_fix"],
            use_llm=False if options["no_llm"] else (mode == "deep"),
            send_telegram=not options["no_telegram"],
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"[ATLAS-Director] Run #{run.id} ({run.status}) finished in {run.duration_sec}s | "
                f"sub-agents={run.agents_invoked} scouts={run.subagents_invoked} | "
                f"auto_fixes={run.auto_actions_taken} proposals={run.proposals_created} alerts={run.alerts_sent}\n"
                f"Summary: {run.summary_en}"
            )
        )
