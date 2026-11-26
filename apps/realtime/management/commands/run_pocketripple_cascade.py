from django.core.management.base import BaseCommand
from apps.realtime.services.pocketripple_cascade import run_pocketripple_batch_cascade


class Command(BaseCommand):
    help = (
        "Runs the 6-stage PocketRipple multi-agent analysis cascade across all relevant NewsHeadlines "
        "with top-3 HistoricalCrisis cosine-similarity retrieval and per-headline checkpointing to "
        "AnalysisCache and data/icas_v100_bundle.json."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Force re-processing of headlines that already have a COMPLETED AnalysisCache",
        )

    def handle(self, *args, **options):
        force = bool(options.get("force"))
        self.stdout.write("Starting 6-Stage PocketRipple Cascade with Per-Headline Checkpointing...")
        stats = run_pocketripple_batch_cascade(force_reprocess=force, stdout=self.stdout)
        self.stdout.write(
            self.style.SUCCESS(
                f"PocketRipple 6-Stage Cascade Complete (Model: {stats['model_used']}): "
                f"{stats['processed_now']} processed, {stats['skipped_already_cached']} already cached, "
                f"{stats['failed']} failed (Total relevant: {stats['total_relevant']})."
            )
        )
