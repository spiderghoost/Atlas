"""
ATLAS v2 Comprehensive Integration & Unit Test Suite
Tests Authentication, RBAC Authorization, 60%/80%/100% Milestone Gating,
all 26 Functional Requirements (FR-01..FR-26), NFR guardrails, and Web UI routes.
"""
import json
from datetime import datetime, timezone
from django.test import TestCase, Client, override_settings
from django.contrib.auth import get_user_model
from django.core.management import call_command

from apps.warehouse.models import Country, IndicatorMetadata, MacroObservation
from apps.realtime.models import NewsHeadline, CommodityLivePrice, WeatherObservation, HistoricalCrisis
from apps.platform_core.models import CommunityPriceReport, TeachingChallenge

User = get_user_model()


class AtlasV2FullPlatformTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Minimal reference macro & real-time fixtures for isolated test DB
        egy = Country.objects.create(iso3="EGY", iso2="EG", name="Egypt", region="MENA", income_group="Lower middle income", capital="Cairo", latitude=30.04, longitude=31.23)
        tur = Country.objects.create(iso3="TUR", iso2="TR", name="Turkiye", region="Europe & Central Asia", income_group="Upper middle income", capital="Ankara", latitude=39.93, longitude=32.85)
        mar = Country.objects.create(iso3="MAR", iso2="MA", name="Morocco", region="MENA", income_group="Lower middle income", capital="Rabat", latitude=34.02, longitude=-6.84)

        inds = [
            ("NY.GDP.MKTP.KD.ZG", "GDP growth (annual %)", "economy"),
            ("FP.CPI.TOTL.ZG", "Inflation, consumer prices (annual %)", "inflation"),
            ("DT.DOD.DECT.GN.ZS", "External debt stocks (% of GNI)", "debt"),
            ("BN.CAB.XOKA.GD.ZS", "Current account balance (% of GDP)", "trade"),
            ("FI.RES.TOTL.MO", "Total reserves in months of imports", "trade"),
            ("AG.PRD.FOOD.XD", "Food production index", "food_energy"),
            ("NY.GNP.PCAP.KD.ZG", "GNI per capita growth (annual %)", "economy"),
        ]
        ind_objs = {}
        for code, name, cat in inds:
            ind_objs[code] = IndicatorMetadata.objects.create(indicator_code=code, name=name, category=cat, source="WDI")

        sample_vals = {
            egy: {"NY.GDP.MKTP.KD.ZG": 2.4, "FP.CPI.TOTL.ZG": 28.3, "DT.DOD.DECT.GN.ZS": 42.0, "BN.CAB.XOKA.GD.ZS": -5.7, "FI.RES.TOTL.MO": 3.2, "AG.PRD.FOOD.XD": 110.5, "NY.GNP.PCAP.KD.ZG": 0.9},
            tur: {"NY.GDP.MKTP.KD.ZG": 3.1, "FP.CPI.TOTL.ZG": 48.0, "DT.DOD.DECT.GN.ZS": 44.0, "BN.CAB.XOKA.GD.ZS": -4.0, "FI.RES.TOTL.MO": 3.8, "AG.PRD.FOOD.XD": 114.0, "NY.GNP.PCAP.KD.ZG": 2.1},
            mar: {"NY.GDP.MKTP.KD.ZG": 3.4, "FP.CPI.TOTL.ZG": 5.2, "DT.DOD.DECT.GN.ZS": 48.0, "BN.CAB.XOKA.GD.ZS": -2.5, "FI.RES.TOTL.MO": 5.4, "AG.PRD.FOOD.XD": 106.0, "NY.GNP.PCAP.KD.ZG": 2.3},
        }
        for c, metrics in sample_vals.items():
            for code, val in metrics.items():
                MacroObservation.objects.create(country=c, indicator=ind_objs[code], year=2024, value=val, source="WDI")

        now = datetime.now(timezone.utc)
        NewsHeadline.objects.create(
            title="Red Sea shipping costs surge 40% amid Suez rerouting",
            source="Reuters", url="https://reuters.com/red-sea-test", location="Egypt / Red Sea",
            published_at=now, topic_cluster="Trade & Supply Chains", is_relevant=True,
        )
        NewsHeadline.objects.create(
            title="Unverified market rumor claims sudden import tariff hike",
            source="Unknown Blog", url="https://rumor.example.com/1", location="Cairo",
            published_at=now, topic_cluster="Trade", is_relevant=True,
        )
        CommodityLivePrice.objects.create(symbol="GC=F", name="Gold Spot", price=3045.0, currency="USD", change_24h_pct=1.2, timestamp=now)
        CommodityLivePrice.objects.create(symbol="BZ=F", name="Brent Crude", price=82.5, currency="USD", change_24h_pct=0.9, timestamp=now)
        CommodityLivePrice.objects.create(symbol="EGP=X", name="USD/EGP", price=50.85, currency="EGP", change_24h_pct=0.2, timestamp=now)
        WeatherObservation.objects.create(city="Cairo", country_code="EGY", latitude=30.04, longitude=31.23, temperature_c=38.5, precipitation_mm=0.0, wind_speed_kmh=16.0, weather_code=0, timestamp=now)
        HistoricalCrisis.objects.create(
            crisis_id="suez-2021", name="Suez Canal Blockage 2021", year=2021, region="MENA",
            crisis_types=["shipping", "trade"], summary="Ever Given blocked Suez Canal causing container freight spikes.",
            what_happened="Six-day canal stoppage.", transmission_channels=["shipping"], real_world_outcomes={"freight": "+45%"},
        )
        call_command("seed_atlas_v2_demo")

    def _auth_headers(self, role: str) -> dict:
        c = Client()
        r = c.post("/api/auth/demo-login", data=json.dumps({"role": role}), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        tok = r.json()["token"]
        return {"HTTP_AUTHORIZATION": f"Bearer {tok}"}

    def test_web_pages_and_pwa_endpoints(self):
        c = Client()
        for url in ["/", "/app/", "/globe/", "/news/", "/market/", "/analytics/", "/indexes/", "/wallet/", "/lab/", "/trust/", "/admin-panel/", "/brief/EGY/", "/manifest.json", "/sw.js"]:
            resp = c.get(url)
            self.assertEqual(resp.status_code, 200, f"Failed on {url}")
        self.assertContains(c.get("/"), "atlas_oil_sculpture.js")
        self.assertContains(c.get("/"), "atlas_logo.png")
        self.assertContains(c.get("/app/"), "ov-hero-grid")
        self.assertContains(c.get("/app/"), "mauth-pane-google-onboard")
        self.assertContains(c.get("/globe/"), "globe_vasturiano.js")
        self.assertContains(c.get("/market/"), "products/")

    def test_auth_guest_register_login_and_delete_my_data(self):
        c = Client()
        # FR-01 Guest Mode
        g = c.post("/api/auth/guest", data=json.dumps({
            "country_iso3": "EGY", "city": "Alexandria", "family_size": 3, "income_bracket": "5000-10000", "preferred_lang": "ar"
        }), content_type="application/json")
        self.assertEqual(g.status_code, 200)
        g_data = g.json()
        self.assertTrue(g_data["user"]["is_guest"])
        g_hdr = {"HTTP_AUTHORIZATION": f"Bearer {g_data['token']}"}

        # Update profile (FR-02)
        p = c.patch("/api/auth/profile", data=json.dumps({"preferred_lang": "en", "large_text_mode": True}), content_type="application/json", **g_hdr)
        self.assertEqual(p.status_code, 200)
        self.assertEqual(p.json()["profile"]["preferred_lang"], "en")

        # NFR-03 Delete My Data
        d = c.delete("/api/auth/delete-my-data", **g_hdr)
        self.assertEqual(d.status_code, 200)
        self.assertEqual(d.json()["status"], "deleted")

        # Register normal user: public self-signup ALWAYS forces 'citizen' & requires 6-digit email OTP
        from django.core import mail
        import re as _re
        mail.outbox.clear()
        reg = c.post("/api/auth/register", data=json.dumps({
            "username": "mona_test_2026",
            "email": "mona_test_2026@example.com",
            "password": "SecurePassword123!",
            "role": "analyst",
        }), content_type="application/json")
        self.assertEqual(reg.status_code, 200)
        self.assertEqual(reg.json()["status"], "verification_required")
        self.assertEqual(reg.json()["role_assigned"], "citizen")
        self.assertEqual(len(mail.outbox), 1)
        otp_match = _re.search(r"\b(\d{6})\b", mail.outbox[0].body)
        self.assertIsNotNone(otp_match)
        otp_code = otp_match.group(1)

        # Wrong OTP rejected cleanly
        bad_v = c.post("/api/auth/verify-email", data=json.dumps({
            "email": "mona_test_2026@example.com", "code": "000000" if otp_code != "000000" else "999999"
        }), content_type="application/json")
        self.assertEqual(bad_v.status_code, 400)

        # Correct 6-digit OTP verifies email & signs in strictly as citizen
        good_v = c.post("/api/auth/verify-email", data=json.dumps({
            "email": "mona_test_2026@example.com", "code": otp_code
        }), content_type="application/json")
        self.assertEqual(good_v.status_code, 200)
        self.assertEqual(good_v.json()["user"]["role"], "citizen")
        self.assertTrue(good_v.json()["user"]["email_verified"])

        # Attempting to self-register as admin or student ALWAYS downgrades to citizen
        reg_adm = c.post("/api/auth/register", data=json.dumps({
            "username": "sneaky_user",
            "email": "sneaky@example.com",
            "password": "SecurePassword123!",
            "role": "admin",
        }), content_type="application/json")
        self.assertEqual(reg_adm.status_code, 200)
        self.assertEqual(reg_adm.json()["role_assigned"], "citizen")

    def test_rbac_authorization_guards(self):
        c = Client()
        cit_hdr = self._auth_headers("citizen")
        tch_hdr = self._auth_headers("teacher")
        adm_hdr = self._auth_headers("admin")

        # Unauthenticated blocked from Admin (401)
        self.assertEqual(c.get("/api/admin/overview").status_code, 401)
        # Citizen blocked from Admin Panel (403) and Teacher Challenge Creation (403)
        self.assertEqual(c.get("/api/admin/overview", **cit_hdr).status_code, 403)
        self.assertEqual(c.post("/api/teaching/challenges", data=json.dumps({"title": "X", "description": "Y"}), content_type="application/json", **cit_hdr).status_code, 403)

        # Teacher CAN create challenge, CANNOT access Admin Panel
        self.assertEqual(c.get("/api/admin/overview", **tch_hdr).status_code, 403)
        r_ch = c.post("/api/teaching/challenges", data=json.dumps({"title": "Macro Lab 1", "description": "Solve reserves crunch"}), content_type="application/json", **tch_hdr)
        self.assertEqual(r_ch.status_code, 200)

        # Admin CAN access Admin Panel & moderate flagged price report
        r_adm = c.get("/api/admin/overview", **adm_hdr)
        self.assertEqual(r_adm.status_code, 200)
        self.assertGreaterEqual(r_adm.json()["kpis"]["flagged_price_reports"], 1)

    @override_settings(ATLAS_MILESTONE=60)
    def test_milestone_60_gating(self):
        c = Client()
        cfg = c.get("/api/config/milestone").json()
        self.assertEqual(cfg["active_milestone"], 60)
        self.assertEqual(cfg["enabled_count"], 8)
        # 60% endpoints work
        self.assertEqual(c.get("/api/globe/risk-data").status_code, 200)
        self.assertEqual(c.get("/api/realtime/live-bar?country_iso3=EGY").status_code, 200)
        feed = c.get("/api/realtime/feed").json()
        self.assertIn("60%", feed["milestone_mode"])
        # 80% & 100% endpoints blocked cleanly with 403
        self.assertEqual(c.get("/api/personal/daily-brief").status_code, 403)
        self.assertEqual(c.get("/api/personal/seasonal-planner").status_code, 403)

    @override_settings(ATLAS_MILESTONE=80)
    def test_milestone_80_gating(self):
        c = Client()
        cfg = c.get("/api/config/milestone").json()
        self.assertEqual(cfg["active_milestone"], 80)
        self.assertEqual(cfg["enabled_count"], 18)
        self.assertEqual(c.get("/api/personal/daily-brief").status_code, 200)
        self.assertEqual(c.get("/api/personal/seasonal-planner").status_code, 403)
        # Voice note in FR-11 requires 100%
        cit_hdr = self._auth_headers("citizen")
        r_voice = c.post("/api/bot/telegram/simulate", data=json.dumps({"message": "100 EGP food", "is_voice_note": True}), content_type="application/json", **cit_hdr)
        self.assertEqual(r_voice.status_code, 403)

    def test_all_household_shopper_bot_and_macro_endpoints(self):
        c = Client()
        cit_hdr = self._auth_headers("citizen")
        anl_hdr = self._auth_headers("analyst")
        stu_hdr = self._auth_headers("student")

        # FR-03 Feed + Anti-Panic Guard
        feed = c.get("/api/realtime/feed", **cit_hdr).json()
        self.assertGreaterEqual(feed["count"], 2)
        for card in feed["cards"]:
            self.assertEqual(card["anti_panic_guard"]["max_bulk_buffer_months"], 1)
            if not card["trust_badge"]["is_confirmed"]:
                self.assertNotEqual(card["action_badge"], "PRE-EMPT")

        # FR-04 Live Bar (21K & 24K gold per gram + heatwave warning)
        lb = c.get("/api/realtime/live-bar?country_iso3=EGY&city=Cairo").json()
        self.assertGreater(lb["gold_21k_gram"], 1000)
        self.assertEqual(lb["weather"]["alert_level"], "warning")

        # FR-06 Ask ATLAS (zero invented numbers) + Dictionary
        ask = c.post("/api/ask-atlas/chat", data=json.dumps({"question": "ليه الدهب بيغلى؟"}), content_type="application/json", **cit_hdr).json()
        self.assertFalse(ask["llm_invented_numbers"])
        self.assertEqual(c.get("/api/ask-atlas/dictionary?q=reserves").status_code, 200)

        # FR-08, FR-09, FR-10
        pi = c.post("/api/personal/personal-inflation", data=json.dumps({"country_iso3": "EGY", "monthly_salary": 12000, "food_pct": 60, "transport_pct": 15, "utilities_pct": 10, "housing_pct": 10, "other_pct": 5}), content_type="application/json").json()
        self.assertEqual(len(pi["personal_inflation_range_pct"]), 2)
        sr = c.post("/api/personal/savings-runway", data=json.dumps({"savings_amount": 50000, "monthly_expenses": 11000, "monthly_income": 13000}), content_type="application/json").json()
        self.assertGreater(sr["crisis_mode_runway_months_range"][0], sr["survival_runway_months_range"][0])
        self.assertEqual(len(c.get("/api/personal/seasonal-planner").json()["seasons"]), 5)

        # FR-11 Telegram Arabic Expense Parsing + /balance
        tg = c.post("/api/bot/telegram/simulate", data=json.dumps({"message": "دفعت ٥٥٠ سوبر ماركت رز وزيت"}), content_type="application/json", **cit_hdr).json()
        self.assertEqual(tg["amount"], 550.0)
        self.assertEqual(tg["category"], "Kitchen")
        bal = c.post("/api/bot/telegram/simulate", data=json.dumps({"message": "/balance"}), content_type="application/json", **cit_hdr).json()
        self.assertEqual(bal["command"], "/balance")

        # FR-12 Community Price Outlier Flagging + FR-13 Fair Price + FR-14 Buy-or-Wait
        out_r = c.post("/api/shopper/community-prices", data=json.dumps({"item_code": "cooking_oil", "reported_price": 280.0, "area": "Nasr City"}), content_type="application/json", **cit_hdr).json()
        self.assertTrue(out_r["is_flagged_outlier"])
        fp = c.post("/api/shopper/fair-price-check", data=json.dumps({"item_code": "cooking_oil", "area": "Nasr City", "seen_price": 85.0}), content_type="application/json").json()
        self.assertEqual(fp["status"], "above_usual_range")
        bw = c.post("/api/shopper/buy-or-wait", data=json.dumps({"country_iso3": "EGY", "item_category": "electronics", "budget_amount": 20000}), content_type="application/json").json()
        self.assertIn(bw["signal"], ("RED", "YELLOW", "GREEN"))

        # FR-15 Globe + FR-18 What-If Simulator (more reserves => lower risk!)
        globe = c.get("/api/globe/risk-data").json()
        self.assertGreater(globe["total_countries"], 150)
        wi_low_res = c.post("/api/what-if/simulate", data=json.dumps({"country_iso3": "EGY", "reserves_months": 2.0, "inflation": 30.0, "ext_debt_pct": 55.0, "gdp_growth": 2.0, "current_account_pct": -6.0}), content_type="application/json").json()
        wi_hi_res = c.post("/api/what-if/simulate", data=json.dumps({"country_iso3": "EGY", "reserves_months": 7.5, "inflation": 12.0, "ext_debt_pct": 30.0, "gdp_growth": 5.0, "current_account_pct": -1.0}), content_type="application/json").json()
        self.assertLess(wi_hi_res["simulated_effective_risk_pct"], wi_low_res["simulated_effective_risk_pct"])

        # FR-19, FR-20, FR-21, FR-22, FR-23
        self.assertGreaterEqual(len(c.get("/api/macro/peers/EGY").json()["peers"]), 1)
        self.assertEqual(c.get("/api/macro/compare?countries=EGY,TUR,MAR").status_code, 200)
        self.assertEqual(c.post("/api/alerts/evaluate", **anl_hdr).status_code, 200)
        self.assertEqual(c.get("/api/macro/food-energy/EGY").status_code, 200)
        debt = c.get("/api/macro/debt-health/EGY").json()
        self.assertGreater(debt["fx_depreciation_20pct_stress_test"]["stressed_debt_pct_gni"], debt["fx_depreciation_20pct_stress_test"]["baseline_debt_pct_gni"])
        shock = c.post("/api/macro/shock-studio", data=json.dumps({"country_iso3": "EGY", "shock_type": "port_blockade", "severity_pct": 35}), content_type="application/json").json()
        self.assertEqual(len(shock["projected_cpi_impact_pp_range"]), 2)
        self.assertEqual(c.get("/api/macro/country-brief/EGY/csv").status_code, 200)

        # FR-24 Teaching Lab (price cap below market lowers score & spikes shortage risk!)
        ch = TeachingChallenge.objects.first()
        r_good = c.post(f"/api/teaching/challenges/{ch.id}/step", data=json.dumps({"subsidy_pct": 25, "price_cap_below_market": False, "reserve_support_months": 1.5, "import_buffer_months": 1.0}), content_type="application/json", **stu_hdr).json()
        r_cap = c.post(f"/api/teaching/challenges/{ch.id}/step", data=json.dumps({"subsidy_pct": 25, "price_cap_below_market": True, "reserve_support_months": 1.5, "import_buffer_months": 1.0}), content_type="application/json", **stu_hdr).json()
        self.assertGreater(r_cap["shortage_risk_pct"], r_good["shortage_risk_pct"])
        self.assertLess(r_cap["score"], r_good["score"])

        # FR-25 Track Record & Feedback
        # Indexes endpoint (Gold carats, Silver, Currencies, Oil, Staples, Timestamps)
        idx = c.get("/api/realtime/indexes?country_iso3=EGY").json()
        carat_codes = {x["code"] for x in idx["gold_silver"]["carats"]}
        self.assertTrue({"24K", "22K", "21K", "18K", "14K", "POUND", "24K_FAIR"}.issubset(carat_codes))
        self.assertGreater(len(idx["currencies"]), 4)
        self.assertGreater(len(idx["energy"]), 2)
        self.assertGreater(len(idx["staples"]), 10)
        self.assertIn("generated_at_utc", idx["timestamps"])

        # Track record freshness timestamps & nowcast deep macro series
        tr = c.get("/api/trust/track-record").json()
        self.assertIn("website_last_updated_utc", tr["freshness"])
        self.assertIn("models_last_calibrated_utc", tr["freshness"])
        nh = c.get("/api/nowcast/history/EGY").json()
        self.assertIn("unemployment_history", nh)
        self.assertIn("gdp_pc_history", nh)
        self.assertIn("debt_gdp_history", nh)
        self.assertIn("ca_gdp_history", nh)
        self.assertIn("reserves_history", nh)
        self.assertIn("data_updated_at", nh)

        self.assertGreaterEqual(tr["summary"]["total_logged"], 4)
        fb = c.post("/api/trust/feedback", data=json.dumps({"target_type": "headline", "target_id": "1", "is_useful": True}), content_type="application/json").json()
        self.assertEqual(fb["status"], "recorded")

    def test_v3_llm_intent_obligations_telegram_link_and_split_pages(self):
        c = Client()
        cit_hdr = self._auth_headers("citizen")

        # 1. Additional monthly spending obligations saved & deducted from disposable budget
        patch = c.patch(
            "/api/auth/profile",
            data=json.dumps({
                "monthly_rent": 3500,
                "additional_expenses": [{"name": "School Tuition", "amount": 2000}, {"name": "Car Loan", "amount": 1500}],
            }),
            content_type="application/json",
            **cit_hdr,
        ).json()
        self.assertEqual(patch["profile"]["total_additional_expenses"], 3500.0)
        self.assertEqual(patch["profile"]["total_fixed_obligations"], 7000.0)

        # 2. Telegram bot greeting ("hi") must NOT log any fake expense
        hi_res = c.post("/api/bot/telegram/simulate", data=json.dumps({"message": "hi"}), content_type="application/json", **cit_hdr).json()
        self.assertEqual(hi_res["command"], "chat_reply")
        self.assertIsNone(hi_res["logged_expense"])

        # 3. Real Telegram account linking returns start code & only emits t.me link when a real bot token is configured
        tg_conn = c.post("/api/auth/telegram/connect", data=json.dumps({"telegram_username": "@mona_atlas"}), content_type="application/json", **cit_hdr).json()
        self.assertTrue(tg_conn["telegram_link_code"].startswith("ATLAS-"))
        if tg_conn["telegram_bot_configured"]:
            self.assertIn("https://t.me/", tg_conn["deep_link"])
        else:
            self.assertEqual(tg_conn["deep_link"], "")

        # 4. LLM-recommended grocery basket respects budget & returns rationale
        ai_b = c.post(
            "/api/personal/basket/ai-recommend",
            data=json.dumps({"monthly_salary": 15000, "monthly_rent": 3500, "additional_expenses": [{"name": "Tuition", "amount": 2000}], "family_size": 4}),
            content_type="application/json",
            **cit_hdr,
        ).json()
        self.assertGreaterEqual(len(ai_b["quantities"]), 5)
        self.assertTrue(bool(ai_b["rationale"]))

        # 5. All 4 dedicated Wallet routes return HTTP 200
        for route in ("/wallet/inflation/", "/wallet/telegram/", "/wallet/ask/", "/wallet/seasonal/", "/news/", "/market/", "/"):
            self.assertEqual(c.get(route).status_code, 200, f"Failed route {route}")

    def test_v4_chronic_hardship_2000_2026_timeline_and_citizen_voices(self):
        """Verifies 2000-2026 Chronic Hardship history API, 7/7 canonical validation & interactive Voices From Inside."""
        c = Client()
        # 1. History 2000-2026 endpoint powers 3D Globe Time Slider
        hist = c.get("/api/globe/history-2000-2026").json()
        self.assertIn(2000, hist["years"])
        self.assertIn(2026, hist["years"])
        self.assertEqual(hist["validation"].get("canonical_crises_detected"), "7/7")
        self.assertGreater(len(hist["by_year"].get("2008", {})), 150)

        # 2. Globe risk-data fuses chronic hardship so long-term stressed countries are not falsely green
        globe = c.get("/api/globe/risk-data").json()
        by_iso = {x["iso3"]: x for x in globe["countries"]}
        self.assertGreaterEqual(by_iso["TUN"]["chronic_hardship_pct"], 30.0)
        self.assertGreaterEqual(by_iso["ZAF"]["chronic_hardship_pct"], 40.0)
        self.assertGreaterEqual(by_iso["VEN"]["chronic_hardship_pct"], 80.0)
        self.assertTrue(len(by_iso["EGY"]["timeline_2000_2026"]) >= 3)

        # 3. Voices From Inside: fetch seeded survey + submit a new live resident report
        st0 = c.get("/api/macro/country/TUN/stories").json()
        self.assertGreaterEqual(st0["total_reports"], 1)

        post_res = c.post(
            "/api/macro/country/TUN/stories",
            data=json.dumps({
                "city": "Sfax",
                "reporter_name": "Youssef",
                "pain_category": "food_prices",
                "stress_level": 4,
                "story": "Sugar and cooking oil prices keep stretching our monthly family grocery budget.",
            }),
            content_type="application/json",
        )
        self.assertEqual(post_res.status_code, 200)
        st1 = post_res.json()
        self.assertEqual(st1["total_reports"], st0["total_reports"] + 1)
        self.assertGreaterEqual(st1["live_resident_reports"], 1)

    def test_v5_autonomous_site_coordinator_rbac_and_3tier_hierarchy(self):
        """Verifies Admin-only RBAC, 3-tier Coordinator -> Sub-Agent -> Sub-Sub-Agent run, dedup, and 1-click decision."""
        c = Client()
        # 1. Anonymous & Citizen strictly blocked from Agent Mission Control APIs
        self.assertIn(c.get("/api/admin/agents/status").status_code, (401, 403))
        cit_hdr = self._auth_headers("citizen")
        self.assertEqual(c.get("/api/admin/agents/status", **cit_hdr).status_code, 403)
        self.assertEqual(
            c.post("/api/admin/agents/run", data=json.dumps({"mode": "light"}), content_type="application/json", **cit_hdr).status_code,
            403,
        )

        # 2. Admin triggers fast offline-safe light sweep (no external network required in unit test)
        adm_hdr = self._auth_headers("admin")
        from src.agents.coordinator import run_coordinator_cycle
        run = run_coordinator_cycle(mode="light", allow_auto_fix=False, use_llm=False, send_telegram=False)
        self.assertEqual(run.agents_invoked, 3)
        self.assertEqual(run.subagents_invoked, 6)
        self.assertEqual(run.agent_tree.get("name"), "ATLAS-Director")
        self.assertEqual(len(run.agent_tree.get("sub_agents", [])), 3)

        # 3. Immediate second light sweep deduplicates cleanly (0 duplicate proposals)
        run2 = run_coordinator_cycle(mode="light", allow_auto_fix=False, use_llm=False, send_telegram=False)
        self.assertEqual(run2.proposals_created, 0)

        # 4. Admin status API returns tree + pending proposals, and 1-click dismiss works
        st = c.get("/api/admin/agents/status", **adm_hdr)
        self.assertEqual(st.status_code, 200)
        body = st.json()
        self.assertIn("latest_run", body)
        self.assertGreaterEqual(body["counts"]["total_runs"], 2)
        pending = body["proposals"]["pending"]
        if pending:
            pid = pending[0]["id"]
            dec = c.post(
                f"/api/admin/agents/proposals/{pid}/decide",
                data=json.dumps({"decision": "dismiss"}),
                content_type="application/json",
                **adm_hdr,
            )
            self.assertEqual(dec.status_code, 200)
            self.assertEqual(dec.json()["status"], "dismissed")

    @override_settings(GOOGLE_CLIENT_ID="test-google-client-id.apps.googleusercontent.com")
    def test_v6_3nf_organizations_provisioning_google_oauth_and_strict_rbac(self):
        """Verifies 3NF Organization -> Classroom -> Provisioned Teacher/Student, Google Sign-In, & Citizen blocks."""
        from unittest.mock import patch, MagicMock
        from apps.platform_core.models import Organization

        c = Client()
        cit_hdr = self._auth_headers("citizen")
        adm_hdr = self._auth_headers("admin")

        # 1. Citizen is strictly blocked from Teaching Lab, Organization Portal, Admin Org API, and Telegram Bot config
        self.assertEqual(c.get("/api/teaching/challenges", **cit_hdr).status_code, 403)
        self.assertEqual(c.get("/api/org/overview", **cit_hdr).status_code, 403)
        self.assertEqual(c.get("/api/admin/organizations", **cit_hdr).status_code, 403)
        self.assertEqual(
            c.post("/api/auth/telegram/config-bot", data=json.dumps({"bot_token": "123456:ABCDEFGHIJKLMNOPQRSTUVWX"}), content_type="application/json", **cit_hdr).status_code,
            403,
        )

        # 2. Platform Admin creates a new Organization + Org Admin
        org_r = c.post(
            "/api/admin/organizations",
            data=json.dumps({
                "name": "Cairo Tech University",
                "org_type": "university",
                "country_iso3": "EGY",
                "contact_email": "info@ctu.edu.eg",
                "org_admin_username": "dean_ctu",
                "org_admin_email": "dean@ctu.edu.eg",
                "org_admin_password": "OrgAdminPassword1!",
                "org_admin_full_name": "Dr. Adel Salem",
            }),
            content_type="application/json",
            **adm_hdr,
        )
        self.assertEqual(org_r.status_code, 200)
        ctu_id = org_r.json()["organization"]["id"]

        # 3. Org Admin logs in, creates a Classroom, provisions Teacher & Student inside CTU ONLY
        oa_login = c.post("/api/auth/login", data=json.dumps({"username": "dean@ctu.edu.eg", "password": "OrgAdminPassword1!"}), content_type="application/json")
        self.assertEqual(oa_login.status_code, 200)
        oa_hdr = {"HTTP_AUTHORIZATION": f"Bearer {oa_login.json()['token']}"}

        # Org Admin CANNOT touch MIU (another org) or provision org_admin
        miu = Organization.objects.get(slug="miu-university")
        self.assertEqual(c.get(f"/api/org/overview?organization_id={miu.id}", **oa_hdr).status_code, 403)
        self.assertEqual(
            c.post("/api/org/provision-user", data=json.dumps({
                "organization_id": ctu_id, "role": "org_admin", "username": "bad_oa",
                "email": "bad@ctu.edu.eg", "password": "Password123!"
            }), content_type="application/json", **oa_hdr).status_code,
            403,
        )

        cl_r = c.post("/api/org/classrooms", data=json.dumps({
            "organization_id": ctu_id, "code": "ECON-500", "title": "Monetary Economics"
        }), content_type="application/json", **oa_hdr)
        self.assertEqual(cl_r.status_code, 200)
        cl_id = cl_r.json()["id"]

        t_r = c.post("/api/org/provision-user", data=json.dumps({
            "organization_id": ctu_id, "role": "teacher", "username": "prof_ctu",
            "email": "prof@ctu.edu.eg", "password": "Password123!", "full_name": "Prof. Nadia", "classroom_id": cl_id
        }), content_type="application/json", **oa_hdr)
        self.assertEqual(t_r.status_code, 200)

        s_r = c.post("/api/org/provision-user", data=json.dumps({
            "organization_id": ctu_id, "role": "student", "username": "stud_ctu",
            "email": "stud@ctu.edu.eg", "password": "Password123!", "full_name": "Ali Student", "classroom_id": cl_id
        }), content_type="application/json", **oa_hdr)
        self.assertEqual(s_r.status_code, 200)

        # 4. Google Sign-In preserves pre-provisioned Teacher role, and assigns 'citizen' to new Google users
        fake_resp_teacher = MagicMock(status_code=200)
        fake_resp_teacher.json.return_value = {
            "aud": "test-google-client-id.apps.googleusercontent.com",
            "email_verified": "true",
            "sub": "google-sub-prof-001",
            "email": "prof@ctu.edu.eg",
            "given_name": "Nadia",
            "family_name": "Kamel",
        }
        with patch("apps.api.routers_auth.requests.get", return_value=fake_resp_teacher):
            g_t = c.post("/api/auth/google", data=json.dumps({"credential": "x" * 60}), content_type="application/json")
        self.assertEqual(g_t.status_code, 200)
        self.assertEqual(g_t.json()["user"]["role"], "teacher")
        self.assertFalse(g_t.json()["is_new_user"])

        fake_resp_cit = MagicMock(status_code=200)
        fake_resp_cit.json.return_value = {
            "aud": "test-google-client-id.apps.googleusercontent.com",
            "email_verified": "true",
            "sub": "google-sub-citizen-999",
            "email": "fresh.citizen@gmail.com",
            "given_name": "Salma",
            "family_name": "Nour",
        }
        with patch("apps.api.routers_auth.requests.get", return_value=fake_resp_cit):
            g_c = c.post("/api/auth/google", data=json.dumps({"credential": "y" * 60}), content_type="application/json")
        self.assertEqual(g_c.status_code, 200)
        self.assertEqual(g_c.json()["user"]["role"], "citizen")
        self.assertTrue(g_c.json()["user"]["email_verified"])
        self.assertTrue(g_c.json()["is_new_user"])

        # Returning Google user is NOT treated as new
        with patch("apps.api.routers_auth.requests.get", return_value=fake_resp_cit):
            g_c2 = c.post("/api/auth/google", data=json.dumps({"credential": "z" * 60}), content_type="application/json")
        self.assertEqual(g_c2.status_code, 200)
        self.assertFalse(g_c2.json()["is_new_user"])

        # 5. Pages render cleanly & fake @ATLAS_WalletBot link is gone
        self.assertEqual(c.get("/org/").status_code, 200)
        tg_html = c.get("/wallet/telegram/").content.decode("utf-8")
        self.assertNotIn("ATLAS_WalletBot", tg_html)
        land_html = c.get("/").content.decode("utf-8")
        self.assertNotIn("Quick Demo Accounts", land_html)
        self.assertIn("landing-google-signup-slot", land_html)
        self.assertIn("auth-pane-google-onboard", land_html)
        self.assertIn("mobile-quick-nav", land_html)

    def test_admin_behavioral_analytics_telemetry_wilson_and_kmeans(self):
        """Verifies user event telemetry, role dwell segmentation, Wilson-ranked reel likes, K-Means clustering, RBAC & CSV."""
        from apps.realtime.models import NewsHeadline
        from apps.platform_core.models import UserActivityEvent

        c = Client()
        admin_hdr = self._auth_headers("admin")
        stu_hdr = self._auth_headers("student")
        tch_hdr = self._auth_headers("teacher")
        ana_hdr = self._auth_headers("analyst")
        cit_hdr = self._auth_headers("citizen")

        # 1. RBAC: Non-admin roles strictly blocked from Behavioral Data Science endpoints
        self.assertEqual(c.get("/api/admin/behavior-analytics", **cit_hdr).status_code, 403)
        self.assertEqual(c.get("/api/admin/behavior-analytics", **stu_hdr).status_code, 403)
        self.assertEqual(c.get("/api/admin/behavior-analytics/export.csv", **ana_hdr).status_code, 403)

        # 2. Record realistic multi-role events via POST /api/telemetry/event (verifying server-resolved roles)
        ev_r = c.post(
            "/api/telemetry/event",
            data=json.dumps({"event_type": "page_view", "page_path": "/lab/", "lang": "en", "device_type": "desktop"}),
            content_type="application/json",
            **stu_hdr,
        )
        self.assertEqual(ev_r.status_code, 200)
        self.assertEqual(ev_r.json()["role"], "student")
        c.post(
            "/api/telemetry/event",
            data=json.dumps({"event_type": "page_dwell", "page_path": "/lab/", "duration_sec": 180.0}),
            content_type="application/json",
            **stu_hdr,
        )
        c.post(
            "/api/telemetry/event",
            data=json.dumps({"event_type": "page_view", "page_path": "/analytics/?country=EGY", "target_id": "EGY"}),
            content_type="application/json",
            **ana_hdr,
        )
        c.post(
            "/api/telemetry/event",
            data=json.dumps({"event_type": "page_dwell", "page_path": "/analytics/?country=EGY", "duration_sec": 240.0, "target_id": "EGY"}),
            content_type="application/json",
            **ana_hdr,
        )
        c.post(
            "/api/telemetry/event",
            data=json.dumps({"event_type": "ai_chart_explain", "page_path": "/analytics/", "target_id": "EGY"}),
            content_type="application/json",
            **ana_hdr,
        )
        c.post(
            "/api/telemetry/event",
            data=json.dumps({"event_type": "page_dwell", "page_path": "/lab/", "duration_sec": 95.0}),
            content_type="application/json",
            **tch_hdr,
        )
        c.post(
            "/api/telemetry/event",
            data=json.dumps({"event_type": "page_dwell", "page_path": "/news/", "duration_sec": 110.0, "lang": "ar", "device_type": "mobile"}),
            content_type="application/json",
            **cit_hdr,
        )
        # Add 3 distinct guest sessions so K-Means clustering runs on >= 6 diverse behavioral vectors
        for g_idx, (pk, dur) in enumerate([("/globe/", 15.0), ("/market/", 85.0), ("/app/", 5.0)]):
            c.post(
                "/api/telemetry/event",
                data=json.dumps({"event_type": "page_view", "page_path": pk, "session_key": f"guest_ds_{g_idx}"}),
                content_type="application/json",
            )
            c.post(
                "/api/telemetry/event",
                data=json.dumps({"event_type": "page_dwell", "page_path": pk, "duration_sec": dur, "session_key": f"guest_ds_{g_idx}"}),
                content_type="application/json",
            )

        # 3. Create 2 headlines and cast shared community likes/dislikes
        from django.utils import timezone as dj_tz
        h1 = NewsHeadline.objects.create(title="Red Sea Freight Rates Surge", source="Reuters", url="https://example.com/rs1", location="Egypt (EGY)", published_at=dj_tz.now(), topic_cluster="Shipping", is_relevant=True)
        h2 = NewsHeadline.objects.create(title="Global Wheat Harvest Update", source="BBC", url="https://example.com/wh2", location="Egypt (EGY)", published_at=dj_tz.now(), topic_cluster="Food & Grain", is_relevant=True)
        c.post(f"/api/realtime/reel/{h1.id}/vote", data=json.dumps({"is_useful": True}), content_type="application/json", **cit_hdr)
        c.post(f"/api/realtime/reel/{h1.id}/vote", data=json.dumps({"is_useful": True}), content_type="application/json", **stu_hdr)
        c.post(f"/api/realtime/reel/{h2.id}/vote", data=json.dumps({"is_useful": False}), content_type="application/json", **ana_hdr)

        # 4. Admin fetches full behavioral analytics payload
        res = c.get("/api/admin/behavior-analytics?days=30&role=all", **admin_hdr)
        self.assertEqual(res.status_code, 200)
        ds = res.json()
        self.assertGreaterEqual(ds["kpis"]["total_events"], 10)
        self.assertEqual(ds["kpis"]["total_reel_likes"], 2)
        self.assertEqual(ds["top_posts"][0]["headline_id"], h1.id)
        self.assertEqual(ds["top_posts"][0]["likes"], 2)
        self.assertGreater(ds["top_posts"][0]["wilson_score_pct"], 0)

        roles_map = {r["role"]: r for r in ds["role_summary"]}
        self.assertEqual(roles_map["student"]["top_page_key"], "lab")
        self.assertEqual(roles_map["analyst"]["top_page_key"], "analytics")
        self.assertEqual(roles_map["teacher"]["top_page_key"], "lab")

        # K-Means clustering activates cleanly with Silhouette Score
        self.assertEqual(ds["clustering"]["status"], "ready")
        self.assertIsNotNone(ds["clustering"]["silhouette_score"])
        self.assertGreaterEqual(len(ds["clustering"]["clusters"]), 2)

        # 5. CSV export works for Admin
        csv_res = c.get("/api/admin/behavior-analytics/export.csv?days=30", **admin_hdr)
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("text/csv", csv_res["Content-Type"])
        self.assertIn("event_type,page_key,duration_sec", csv_res.content.decode("utf-8"))
        self.assertGreater(UserActivityEvent.objects.count(), 0)

    def test_markov_flow_collaborative_recommender_and_anomaly_agent_loop(self):
        """Verifies Markov transition/drop-off matrix, hybrid recommender, and behavioral anomaly -> 24/7 Agent loop."""
        from django.utils import timezone as dj_tz
        from apps.realtime.models import NewsHeadline
        from apps.platform_core.models import UserActivityEvent
        from src.analytics.user_behavior_ds import detect_behavioral_anomalies
        from src.agents.coordinator import run_coordinator_cycle

        c = Client()
        admin_hdr = self._auth_headers("admin")
        cit_hdr = self._auth_headers("citizen")
        stu_hdr = self._auth_headers("student")

        # 1. Simulate chronological session paths: overview -> globe -> analytics (Markov transition & drop-off)
        for path in ["/app/", "/globe/", "/analytics/?country=EGY"]:
            c.post("/api/telemetry/event", data=json.dumps({"event_type": "page_view", "page_path": path}), content_type="application/json", **cit_hdr)
        for path in ["/app/", "/globe/"]:
            c.post("/api/telemetry/event", data=json.dumps({"event_type": "page_view", "page_path": path}), content_type="application/json", **stu_hdr)

        # 2. Simulate co-exploration (EGY + TUR) across multiple sessions + sudden 24h surge on TUR (>= 5 views)
        for idx in range(5):
            sk = f"surge_sess_{idx}"
            c.post("/api/telemetry/event", data=json.dumps({"event_type": "country_view", "page_path": "/analytics/", "target_id": "EGY", "session_key": sk}), content_type="application/json")
            c.post("/api/telemetry/event", data=json.dumps({"event_type": "country_view", "page_path": "/analytics/", "target_id": "TUR", "session_key": sk}), content_type="application/json")

        # 3. Verify Markov transitions + drop-off inside Admin Behavior Analytics
        ds = c.get("/api/admin/behavior-analytics?days=30&role=all", **admin_hdr).json()
        mk = ds["markov_flow"]
        self.assertGreaterEqual(mk["total_transitions"], 3)
        pairs = {(t["from_page"], t["to_page"]): t["probability_pct"] for t in mk["top_transitions"]}
        self.assertIn(("overview", "globe"), pairs)
        self.assertGreater(pairs[("overview", "globe")], 0)
        self.assertTrue(len(mk["page_dropoff"]) >= 2)

        # 4. Verify Hybrid Collaborative Recommender ranks TUR as recommended next after EGY
        rec_res = c.get("/api/recommendations/for-me?country=EGY&limit=4", **cit_hdr)
        self.assertEqual(rec_res.status_code, 200)
        rec_data = rec_res.json()
        rec_isos = [x["iso3"] for x in rec_data["recommended_countries"]]
        self.assertIn("TUR", rec_isos)
        self.assertGreater(rec_data["collaborative_signals_used"], 0)

        # 5. Verify liked reel topic sets preferred_topics and personalizes /api/realtime/feed
        h_ship = NewsHeadline.objects.create(title="Suez Shipping Insurance Jumps", source="Reuters", url="https://example.com/suez_for_you", location="Egypt (EGY)", published_at=dj_tz.now(), topic_cluster="Shipping", is_relevant=True)
        c.post(f"/api/realtime/reel/{h_ship.id}/vote", data=json.dumps({"is_useful": True}), content_type="application/json", **cit_hdr)
        feed = c.get("/api/realtime/feed?limit=10", **cit_hdr).json()
        matched_card = next((x for x in feed.get("cards", []) if x["id"] == h_ship.id), None)
        self.assertIsNotNone(matched_card)
        self.assertTrue(matched_card["personalized_for_you"])

        # 6. Verify Behavioral Anomaly Detector flags TUR surge & feeds straight into 24/7 ATLAS-Director
        anoms = detect_behavioral_anomalies(days_baseline=14)
        self.assertIn("TUR", anoms["surging_countries"])
        run = run_coordinator_cycle(mode="light", allow_auto_fix=False, use_llm=False, send_telegram=False)
        self.assertEqual(run.status, "completed")
        self.assertTrue(run.proposals.filter(dedup_key__startswith="behavior_surge:TUR").exists())
