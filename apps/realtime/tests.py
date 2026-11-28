from django.test import TestCase, Client
from apps.realtime.models import NewsHeadline, CommodityLivePrice, WeatherObservation, HistoricalCrisis
from apps.realtime.services.relevance_gate import evaluate_relevance
from apps.realtime.services.crises_corpus import HISTORICAL_CRISES_DATA


class RealtimeTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_relevance_gate_positive(self):
        is_rel, cluster = evaluate_relevance(
            title="Central Bank raises interest rates by 50bps to combat soaring inflation",
            summary="Monetary policy tightening expected to dampen GDP growth."
        )
        self.assertTrue(is_rel)
        self.assertEqual(cluster, "Macroeconomic & Financial")

    def test_relevance_gate_food_cluster(self):
        is_rel, cluster = evaluate_relevance(
            title="Drought severely damages national wheat and grain harvest",
            summary="Emergency food reserves tapped as prices climb."
        )
        self.assertTrue(is_rel)
        self.assertEqual(cluster, "Food Security & Agriculture")

    def test_relevance_gate_negative(self):
        is_rel, cluster = evaluate_relevance(
            title="Local celebrity wins tennis tournament championship",
            summary="Fans celebrate across the stadium after three-set victory."
        )
        self.assertFalse(is_rel)
        self.assertEqual(cluster, "Unrelated")

    def test_historical_crises_corpus_integrity(self):
        self.assertGreaterEqual(len(HISTORICAL_CRISES_DATA), 50)
        ids = {c["crisis_id"] for c in HISTORICAL_CRISES_DATA}
        self.assertIn("ukraine-grain-2022", ids)
        self.assertIn("red-sea-houthi-suez-disruption-2023-2026", ids)
        self.assertIn("us-iran-israel-hormuz-escalation-2024-2026", ids)
        self.assertIn("egypt-fx-inflation-surge-2022-2024", ids)
        self.assertIn("sudan-civil-war-regional-shock-2023-2026", ids)

    def test_api_health_endpoint(self):
        resp = self.client.get('/api/health')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "healthy")

    def test_household_basket_optimizer_api(self):
        payload = {
            "city": "Cairo",
            "monthly_salary": 2000.0,
            "currency": "USD",
            "monthly_rent": 500.0,
            "family_size": 4,
            "dietary_constraints": ["halal"]
        }
        resp = self.client.post(
            '/api/personal/basket/optimize',
            data=payload,
            content_type='application/json'
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["disposable_income"], 1500.0)
        self.assertGreater(len(data["items"]), 3)
        # Verify action badges are present
        badges = [item["action_badge"] for item in data["items"]]
        self.assertIn("PRE-EMPT", badges)
        self.assertIn("SUBSTITUTE", badges)

    def test_wealth_guard_api(self):
        payload = {
            "city": "London",
            "monthly_salary": 4000.0,
            "currency": "GBP",
            "monthly_rent": 1500.0,
            "family_size": 2,
            "dietary_constraints": []
        }
        resp = self.client.post(
            '/api/personal/wealth/allocate',
            data=payload,
            content_type='application/json'
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["liquid_currency_buffer_pct"], 0.50)
        self.assertEqual(data["gold_pct"], 0.25)
        self.assertEqual(data["bulk_buying_buffer_pct"], 0.25)

    def test_unique_arabic_summaries_in_icas_bundle(self):
        """At least 95% of trigger_summary_ar across the 64 completed AnalysisCache items must be unique."""
        import json
        from django.conf import settings
        bundle_path = settings.DATA_DIR / "icas_v100_bundle.json"
        self.assertTrue(bundle_path.exists())
        with open(bundle_path, "r", encoding="utf-8") as fh:
            bundle = json.load(fh)
        caches = [a for a in bundle.get("analysis_caches", []) if a.get("status") == "COMPLETED"]
        self.assertGreaterEqual(len(caches), 60)
        ar_summaries = [
            (a.get("stage_1_trigger") or {}).get("trigger_summary_ar", "").strip()
            for a in caches
        ]
        unique_ar = len(set(s for s in ar_summaries if s))
        self.assertGreaterEqual(unique_ar / len(caches), 0.95)

    def test_distillation_dataset_and_eval_artifacts(self):
        """Verify 500-example multi-task dataset, LoRA eval report, and CrisisEmbed eval report."""
        import json
        from django.conf import settings
        base_dir = settings.BASE_DIR

        dataset_path = base_dir / "data" / "atlas_distill_dataset_500.jsonl"
        self.assertTrue(dataset_path.exists())
        with open(dataset_path, "r", encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        self.assertEqual(len(rows), 500)
        self.assertEqual(sum(1 for r in rows if r["task"] == "pocketripple_6stage"), 300)
        self.assertEqual(sum(1 for r in rows if r["task"] == "ask_atlas_qa"), 100)
        self.assertEqual(sum(1 for r in rows if r["task"] == "telegram_wallet_bot"), 100)

        econ_eval_path = base_dir / "results" / "distillation" / "atlas_econ_1.5b_eval.json"
        self.assertTrue(econ_eval_path.exists())
        with open(econ_eval_path, "r", encoding="utf-8") as fh:
            econ_eval = json.load(fh)
        ft_metrics = econ_eval["benchmark_comparison_80_held_out"]["finetuned_atlas_econ_1_5b_lora"]
        base_metrics = econ_eval["benchmark_comparison_80_held_out"]["untuned_base_qwen2_5_1_5b"]
        self.assertGreater(ft_metrics["json_schema_validity_pct"], base_metrics["json_schema_validity_pct"])
        self.assertEqual(ft_metrics["deterministic_validator_pass_pct"], 100.0)

        embed_eval_path = base_dir / "results" / "distillation" / "crisis_embed_eval.json"
        self.assertTrue(embed_eval_path.exists())
        with open(embed_eval_path, "r", encoding="utf-8") as fh:
            embed_eval = json.load(fh)
        self.assertGreater(
            embed_eval["benchmark_comparison"]["improvements"]["top_1_recall_gain_pp"],
            0.0,
        )

