from django.core.management.base import BaseCommand
from apps.realtime.services.rss_ingest import ingest_rss_feeds, ingest_global_country_news


class Command(BaseCommand):
    help = "Collects live global news across all world regions and individual countries (USA, UAE, Oman, Yemen, etc.) and optionally rescores all 217 countries."

    def add_arguments(self, parser):
        parser.add_argument(
            "--all-countries",
            action="store_true",
            help="Sweep all 217 World Bank countries via Google News RSS instead of the 55 priority economies.",
        )
        parser.add_argument(
            "--countries",
            type=str,
            default="",
            help="Comma-separated ISO3 codes to query specifically (e.g. USA,ARE,OMN,YEM).",
        )
        parser.add_argument(
            "--max-per-country",
            type=int,
            default=3,
            help="Maximum live articles to save per country query (default: 3).",
        )
        parser.add_argument(
            "--skip-rss",
            action="store_true",
            help="Skip regional BBC/CNBC RSS feeds and only run country queries.",
        )

    def handle(self, *args, **options):
        if not options["skip_rss"]:
            self.stdout.write("[1/2] Polling global & regional RSS feeds (BBC World/ME/US/EU/Asia/Africa/LatAm, CNBC, Al Jazeera)...")
            rss_stats = ingest_rss_feeds()
            self.stdout.write(f"      RSS stats: {rss_stats}")

        iso_subset = [c.strip().upper() for c in options["countries"].split(",") if c.strip()] or None
        self.stdout.write("[2/2] Collecting country-specific live economic & geopolitical news...")
        c_stats = ingest_global_country_news(
            all_countries=options["all_countries"],
            iso_subset=iso_subset,
            max_per_country=options["max_per_country"],
        )
        self.stdout.write(self.style.SUCCESS(f"Global country news sync complete: {c_stats}"))
