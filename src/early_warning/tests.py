"""
ATLAS Crisis Early Warning Unit Tests
======================================
Tests ground-truth labeling, feature engineering, and inference engine.
"""

import os
import sys
import django
import pandas as pd
from pathlib import Path
from unittest.mock import patch

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "atlas.settings")
django.setup()

from django.test import TestCase
from src.early_warning.crisis_labels import label_crises, IMF_HISTORICAL_CRISES
from src.early_warning.inference import get_early_warning_model_card, get_country_crisis_risk


class CrisisLabelTests(TestCase):
    def test_imf_crises_corpus_presence(self):
        """IMF crises database must contain documented sovereign distress episodes."""
        self.assertIn(("LKA", 2022), IMF_HISTORICAL_CRISES)
        self.assertIn(("ARG", 2001), IMF_HISTORICAL_CRISES)
        self.assertIn(("GRC", 2011), IMF_HISTORICAL_CRISES)
        self.assertIn(("EGY", 2016), IMF_HISTORICAL_CRISES)
        self.assertIn(("UKR", 2014), IMF_HISTORICAL_CRISES)

    def test_label_crises_identifies_imf_episode(self):
        """label_crises() must assign is_crisis_now=1 to documented IMF episodes."""
        dummy_df = pd.DataFrame([
            {"country_id": "LKA", "year": 2021, "inflation": 7.0, "ext_debt_pct": 80.0, "reserves_months": 3.0, "gdp_growth": 3.5},
            {"country_id": "LKA", "year": 2022, "inflation": 45.0, "ext_debt_pct": 110.0, "reserves_months": 1.2, "gdp_growth": -7.8},
            {"country_id": "LKA", "year": 2023, "inflation": 20.0, "ext_debt_pct": 105.0, "reserves_months": 2.0, "gdp_growth": -2.3},
        ])
        labeled = label_crises(dummy_df)
        self.assertEqual(labeled.loc[labeled["year"] == 2022, "is_crisis_now"].values[0], 1)
        # 2021 should have target_crisis_t1 = 1 (leads the 2022 crisis!)
        self.assertEqual(labeled.loc[labeled["year"] == 2021, "target_crisis_t1"].values[0], 1)

    def test_quantitative_distress_trigger(self):
        """Hyperinflation and extreme debt distress must trigger crisis flags."""
        dummy_df = pd.DataFrame([
            {"country_id": "XYZ", "year": 2018, "inflation": 65.0, "ext_debt_pct": 95.0, "reserves_months": 1.5, "gdp_growth": -8.0},
            {"country_id": "XYZ", "year": 2019, "inflation": 10.0, "ext_debt_pct": 40.0, "reserves_months": 5.0, "gdp_growth": 4.0},
        ])
        labeled = label_crises(dummy_df)
        self.assertEqual(labeled.loc[labeled["year"] == 2018, "is_crisis_now"].values[0], 1)
        self.assertEqual(labeled.loc[labeled["year"] == 2019, "is_crisis_now"].values[0], 0)


class EWSInferenceTests(TestCase):
    def test_model_card_graceful(self):
        """get_early_warning_model_card() returns None or valid dict."""
        card = get_early_warning_model_card("1y")
        self.assertIn(card.__class__.__name__, ["NoneType", "dict"])

    def test_country_risk_graceful(self):
        """get_country_crisis_risk() handles non-existent countries cleanly."""
        risk = get_country_crisis_risk("NON_EXISTENT_ISO", "1y")
        self.assertIsNone(risk)

    def test_egypt_2024_conflict_overlay_and_level_distress_fix(self):
        """Egypt 2024 must reflect elevated/high risk from persistent inflation + Red Sea/Suez conflict overlay."""
        from src.early_warning.geopolitical_overlay import compute_geopolitical_conflict_overlay
        egy_2024_row = {
            "inflation": 28.3,
            "inflation_lag1": 33.9,
            "ext_debt_pct": 42.0,
            "current_account_pct": -5.7,
            "reserves_months": 4.2,
            "gdp_growth": 2.4,
        }
        overlay = compute_geopolitical_conflict_overlay(
            country_iso3="EGY",
            base_year=2024,
            raw_model_prob=0.044,
            macro_row=egy_2024_row,
            cached_headlines=[{"title": "Red Sea Suez Canal disruption", "location": "Egypt"}],
        )
        self.assertGreaterEqual(overlay["structural_macro_probability"], 0.40)
        self.assertGreater(overlay["live_geopolitical_boost"], 0.15)
        self.assertGreaterEqual(overlay["effective_realtime_risk_pct"], 60.0)

    def test_learned_geopolitical_model_audit_json(self):
        """Verify results/early_warning/geopolitical_model_audit.json stores learned Stage A and Stage B weights."""
        import json
        from src.early_warning.geopolitical_overlay import AUDIT_JSON_PATH
        self.assertTrue(AUDIT_JSON_PATH.exists())
        with open(AUDIT_JSON_PATH, "r", encoding="utf-8") as fh:
            audit = json.load(fh)
        self.assertIn("stage_a_level_distress_logistic", audit)
        self.assertIn("stage_b_geopolitical_corridor_ridge", audit)
        self.assertGreater(audit["stage_a_level_distress_logistic"]["panel_roc_auc"], 0.70)
        self.assertIn("maritime_chokepoint_trade_share", audit["stage_b_geopolitical_corridor_ridge"]["coefficients"])


