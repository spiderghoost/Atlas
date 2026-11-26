from django.core.management.base import BaseCommand
from apps.realtime.models import HistoricalCrisis
from apps.realtime.services.crises_corpus import HISTORICAL_CRISES_DATA
from apps.realtime.services.embeddings import compute_384d_embedding


class Command(BaseCommand):
    help = "Seeds curated 50+ historical crisis corpus and computes 384-d embeddings for RAG analog grounding (§16)."

    def handle(self, *args, **options):
        self.stdout.write(f"Seeding {len(HISTORICAL_CRISES_DATA)} curated historical crises and computing 384-d embeddings...")
        created_count = 0
        updated_count = 0

        for idx, item in enumerate(HISTORICAL_CRISES_DATA, start=1):
            text_for_embedding = (
                f"{item['name']} ({item['year']}) - {item['region']}. "
                f"Categories: {', '.join(item['crisis_types'])}. "
                f"{item['summary']} {item['what_happened']} "
                f"Channels: {'; '.join(item['transmission_channels'])}."
            )
            emb = compute_384d_embedding(text_for_embedding)

            obj, created = HistoricalCrisis.objects.update_or_create(
                crisis_id=item["crisis_id"],
                defaults={
                    "name": item["name"],
                    "year": item["year"],
                    "region": item["region"],
                    "crisis_types": item["crisis_types"],
                    "summary": item["summary"],
                    "what_happened": item["what_happened"],
                    "transmission_channels": item["transmission_channels"],
                    "real_world_outcomes": item["real_world_outcomes"],
                    "embedding": emb,
                }
            )
            if created:
                created_count += 1
            else:
                updated_count += 1

            if idx % 10 == 0 or idx == len(HISTORICAL_CRISES_DATA):
                self.stdout.write(f"  [Checkpoint {idx}/{len(HISTORICAL_CRISES_DATA)}] Embedded {obj.crisis_id} (dim={len(emb)})")

        self.stdout.write(self.style.SUCCESS(
            f"Historical Crises Seed Finished: {created_count} added, {updated_count} updated. "
            f"Total active with 384-d embeddings: {HistoricalCrisis.objects.count()}"
        ))
