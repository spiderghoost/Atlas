from pathlib import Path
from django.core.management.base import BaseCommand
from apps.realtime.services.bundle_sync import (
    import_icas_v100_bundle,
    export_icas_v100_bundle,
    DEFAULT_BUNDLE_PATH,
)


class Command(BaseCommand):
    help = (
        "Loads data/icas_v100_bundle.json (50+ HistoricalCrisis embeddings, NewsHeadline + 6-stage "
        "AnalysisCache, CommodityLivePrice history, and WeatherObservation) into atlas.sqlite3 in one command."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            type=str,
            default=str(DEFAULT_BUNDLE_PATH),
            help="Path to the ICAS V100 bundle JSON file (default: data/icas_v100_bundle.json)",
        )
        parser.add_argument(
            "--export",
            action="store_true",
            help="Export the current database state into data/icas_v100_bundle.json instead of importing",
        )

    def handle(self, *args, **options):
        bundle_path = Path(options["path"])
        if options.get("export"):
            self.stdout.write(f"Exporting ICAS V100 bundle to {bundle_path}...")
            counts = export_icas_v100_bundle(bundle_path)
            self.stdout.write(
                self.style.SUCCESS(
                    f"ICAS V100 Bundle Exported: {counts['historical_crises']} crises, "
                    f"{counts['news_headlines_total']} headlines ({counts['news_headlines_relevant']} relevant), "
                    f"{counts['analysis_caches_completed']} completed 6-stage AnalysisCaches, "
                    f"{counts['commodity_live_prices']} commodity price snapshots."
                )
            )
            return

        self.stdout.write(f"Importing ICAS V100 bundle from {bundle_path} into database...")
        stats = import_icas_v100_bundle(bundle_path)
        self.stdout.write(
            self.style.SUCCESS(
                f"ICAS V100 Bundle Import Complete: "
                f"{stats['crises_upserted']} historical crises, "
                f"{stats['headlines_upserted']} headlines, "
                f"{stats['analyses_upserted']} 6-stage AnalysisCache records, "
                f"{stats['commodity_prices_added']} new commodity price bars, "
                f"{stats['weather_added']} weather observations loaded."
            )
        )
