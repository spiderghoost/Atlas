"""
Seeds realistic v2 demo accounts (all 5 RBAC roles), households, Family Mode members,
expense logs, crowdsourced community staple prices (20 items + flagged outliers),
watchlists/alerts, teaching lab challenges, public track record entries, and news sources.
"""
from datetime import date, timedelta
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.warehouse.models import Country, IndicatorMetadata, Watchlist, AlertRule, AlertHistory
from apps.realtime.models import UserHousehold
from apps.platform_core.models import (
    UserProfile, FamilyWalletMember, WalletExpenseLog, CommunityPriceReport,
    TeachingChallenge, StudentSimulationSubmission, TrackRecordEntry, NewsSourceConfig,
    CitizenGroundReport, Organization, OrganizationMembership, Classroom, ClassroomEnrollment,
)

User = get_user_model()

STAPLE_ITEMS_20 = [
    ("bread", "Baladi / Flat Bread (Pack)", "خبز بلدي / عيش (عبوة)", "1 pack", 22.0),
    ("rice", "Egyptian White Rice", "أرز مصري أبيض", "1 kg", 36.0),
    ("cooking_oil", "Sunflower Cooking Oil", "زيت طعام عباد شمس", "1 L", 72.0),
    ("sugar", "White Granulated Sugar", "سكر أبيض", "1 kg", 35.0),
    ("eggs", "Farm Eggs Carton (30)", "كرتونة بيض (30 بيضة)", "30 pcs", 158.0),
    ("chicken", "Fresh Whole Chicken", "دجاج أبيض طازج", "1 kg", 94.0),
    ("beef", "Local Red Beef", "لحم بقري بلدي", "1 kg", 390.0),
    ("milk", "Full-Cream Milk Carton", "لبن كامل الدسم", "1 L", 44.0),
    ("lentils", "Yellow / Brown Lentils", "عدس أصفر / بجبة", "1 kg", 66.0),
    ("pasta", "Durum Wheat Pasta", "مكرونة", "1 kg", 31.0),
    ("flour", "All-Purpose White Flour", "دقيق أبيض فاخر", "1 kg", 29.0),
    ("potatoes", "Fresh Potatoes", "بطاطس طازجة", "1 kg", 24.0),
    ("tomatoes", "Fresh Tomatoes", "طماطم طازجة", "1 kg", 18.0),
    ("onions", "Red / Yellow Onions", "بصل أحمر / أصفر", "1 kg", 21.0),
    ("fava_beans", "Dry Fava Beans (Ful)", "فول تدميس بلدي", "1 kg", 58.0),
    ("white_cheese", "Packaged White Cheese", "جبنة بيضاء (500 جم)", "500 g", 48.0),
    ("tea", "Black Tea Pack", "شاي أسود (250 جم)", "250 g", 64.0),
    ("petrol_92", "Petrol 92 Octane", "بنزين 92", "1 L", 15.25),
    ("diesel", "Solar / Diesel Fuel", "سولار", "1 L", 13.50),
    ("cooking_gas", "LPG Cooking Cylinder", "أنبوبة بوتاجاز منزلية", "1 cylinder", 155.0),
]


class Command(BaseCommand):
    help = "Seed ATLAS v2 RBAC demo users, community prices, watchlists, teaching lab, and track record."

    def handle(self, *args, **options):
        self.stdout.write("Seeding ATLAS v2 demo ecosystem...")

        demo_accounts = [
            ("citizen_demo", "AtlasCitizen2026!", "citizen", "Mona", "Hassan", "EGY", "Cairo", "10000-15000", 4, 3500.0, False),
            ("analyst_demo", "AtlasAnalyst2026!", "analyst", "Karim", "El-Sayed", "EGY", "Cairo", "25000-45000", 2, 7000.0, False),
            ("org_admin_demo", "AtlasOrgAdmin2026!", "org_admin", "Dr. Hany", "Nabil", "EGY", "Cairo", "25000-45000", 3, 7000.0, False),
            ("teacher_demo", "AtlasTeacher2026!", "teacher", "Dr. Sara", "Saad", "EGY", "Cairo", "25000-45000", 3, 6000.0, False),
            ("student_demo", "AtlasStudent2026!", "student", "Omar", "Mohamed", "EGY", "Cairo", "5000-10000", 1, 2000.0, False),
            ("admin_demo", "AtlasAdmin2026!", "admin", "ATLAS", "Administrator", "EGY", "Cairo", "25000-45000", 3, 6000.0, True),
        ]

        users_by_role = {}
        for uname, pwd, role, fn, ln, iso3, city, bracket, fsize, rent, is_super in demo_accounts:
            u, created = User.objects.get_or_create(
                username=uname,
                defaults={
                    "first_name": fn,
                    "last_name": ln,
                    "email": f"{uname}@atlas-econ.edu.eg",
                    "is_staff": is_super,
                    "is_superuser": is_super,
                },
            )
            u.set_password(pwd)
            u.first_name = fn
            u.last_name = ln
            u.is_staff = is_super
            u.is_superuser = is_super
            u.save()

            prof, _ = UserProfile.objects.update_or_create(
                user=u,
                defaults={
                    "role": role,
                    "preferred_lang": "ar" if role == "citizen" else "en",
                    "country_iso3": iso3,
                    "city": city,
                    "currency": "EGP",
                    "income_bracket": bracket,
                    "family_size": fsize,
                    "monthly_rent": rent,
                    "savings_amount": 55000.0 if role == "citizen" else 120000.0,
                    "is_guest": False,
                    "email_verified": True,
                    "auth_provider": "admin_provisioned" if role != "citizen" else "password",
                    "classroom_code": "ECON-401" if role in ("teacher", "student") else "",
                },
            )
            users_by_role[role] = u

            # Ensure a UserHousehold exists
            hh, _ = UserHousehold.objects.get_or_create(
                user=u,
                defaults={
                    "city": city,
                    "monthly_salary": prof.income_midpoint(),
                    "currency": "EGP",
                    "monthly_rent": rent,
                    "family_size": fsize,
                    "dietary_constraints": ["halal"],
                },
            )
            if role == "citizen":
                # Seed Family Mode members (FR-07)
                if not hh.family_members.exists():
                    FamilyWalletMember.objects.bulk_create([
                        FamilyWalletMember(household=hh, member_name="Mona Hassan", relation="Parent", telegram_handle="@mona_cairo", can_edit_budget=True),
                        FamilyWalletMember(household=hh, member_name="Tarek Hassan", relation="Spouse", telegram_handle="@tarek_h", can_edit_budget=True),
                        FamilyWalletMember(household=hh, member_name="Youssef Tarek", relation="University Son", telegram_handle="@youssef_t", can_edit_budget=False),
                    ])
                # Seed Wallet Expense Logs (FR-11)
                if not hh.expense_logs.exists():
                    WalletExpenseLog.objects.bulk_create([
                        WalletExpenseLog(household=hh, user=u, member_name="Mona Hassan", category="Kitchen", amount=550.0, currency="EGP", items=["rice", "cooking oil", "sugar"], raw_text="دفعت ٥٥٠ سوبر ماركت رز وزيت وسكر", source_channel="telegram"),
                        WalletExpenseLog(household=hh, user=u, member_name="Tarek Hassan", category="Transport", amount=320.0, currency="EGP", items=["petrol 92"], raw_text="صبيت بنزين 92 ب 320 جنيه", source_channel="telegram"),
                        WalletExpenseLog(household=hh, user=u, member_name="Mona Hassan", category="Utilities", amount=480.0, currency="EGP", items=["electricity bill"], raw_text="شحنت كارت الكهرباء ب 480 جنيه", source_channel="web"),
                        WalletExpenseLog(household=hh, user=u, member_name="Youssef Tarek", category="Kitchen", amount=240.0, currency="EGP", items=["eggs", "milk", "bread"], raw_text="Bought eggs, milk and bread 240 EGP", source_channel="telegram"),
                    ])

        # Seed Community Price Reports (FR-12 / FR-13) across Cairo/Giza/Alexandria + 2 flagged outliers for FR-26
        if CommunityPriceReport.objects.count() < 25:
            citizen = users_by_role["citizen"]
            student = users_by_role["student"]
            areas = [
                ("Cairo", "Nasr City", 1.00),
                ("Cairo", "Maadi", 1.05),
                ("Giza", "Dokki", 1.02),
                ("Alexandria", "Smouha", 0.98),
            ]
            reports = []
            for code, en, ar, unit, base in STAPLE_ITEMS_20:
                for city, area, mult in areas:
                    price = round(base * mult, 2)
                    reports.append(
                        CommunityPriceReport(
                            country_iso3="EGY",
                            city=city,
                            area=area,
                            item_code=code,
                            item_name_en=en,
                            item_name_ar=ar,
                            unit=unit,
                            reported_price=price,
                            currency="EGP",
                            reported_by=citizen if area in ("Nasr City", "Maadi") else student,
                            is_flagged_outlier=False,
                            moderation_status="approved",
                        )
                    )
            # Add 2 realistic flagged outliers for Admin FR-26 moderation queue
            reports.append(
                CommunityPriceReport(
                    country_iso3="EGY", city="Cairo", area="Nasr City",
                    item_code="cooking_oil", item_name_en="Sunflower Cooking Oil", item_name_ar="زيت طعام عباد شمس",
                    unit="1 L", reported_price=250.0, currency="EGP", reported_by=student,
                    is_flagged_outlier=True, outlier_reason="Exceeds area median (72.0 EGP) by +247% (IQR outlier guard).",
                    moderation_status="flagged",
                )
            )
            reports.append(
                CommunityPriceReport(
                    country_iso3="EGY", city="Giza", area="Dokki",
                    item_code="rice", item_name_en="Egyptian White Rice", item_name_ar="أرز مصري أبيض",
                    unit="1 kg", reported_price=145.0, currency="EGP", reported_by=student,
                    is_flagged_outlier=True, outlier_reason="Exceeds area median (36.5 EGP) by +297% (IQR outlier guard).",
                    moderation_status="flagged",
                )
            )
            CommunityPriceReport.objects.bulk_create(reports)
            # Backdate seeded baseline reports by 2 days so demo users have a fresh 1-hour rate-limit window
            CommunityPriceReport.objects.all().update(reported_at=timezone.now() - timedelta(days=2))

        # Seed Watchlist & AlertRule (FR-20)
        analyst = users_by_role["analyst"]
        wl, created_wl = Watchlist.objects.get_or_create(
            user=analyst,
            name="MENA & Red Sea Corridor Watch",
            defaults={"description": "Core emerging economies exposed to Suez/Red Sea shipping & grain imports."},
        )
        if created_wl or wl.countries.count() == 0:
            for iso in ["EGY", "TUR", "MAR", "TUN", "JOR", "KEN", "PAK"]:
                c = Country.objects.filter(iso3=iso).first()
                if c:
                    wl.countries.add(c)

        res_ind = IndicatorMetadata.objects.filter(indicator_code="FI.RES.TOTL.MO").first()
        cpi_ind = IndicatorMetadata.objects.filter(indicator_code="FP.CPI.TOTL.ZG").first()
        egy = Country.objects.filter(iso3="EGY").first()
        if res_ind and not AlertRule.objects.filter(watchlist=wl, indicator=res_ind).exists():
            rule1 = AlertRule.objects.create(
                watchlist=wl, country=None, indicator=res_ind, operator="LT", threshold_value=3.5,
                channel="in_app", frequency="realtime", is_active=True, last_triggered=timezone.now(),
            )
            if egy:
                AlertHistory.objects.create(
                    rule=rule1, country=egy, indicator_value=3.2,
                    shap_summary="Foreign reserve coverage dipped near IMF 3-month vulnerability threshold while Red Sea canal receipts fell.",
                )
        if cpi_ind and egy and not AlertRule.objects.filter(country=egy, indicator=cpi_ind).exists():
            rule2 = AlertRule.objects.create(
                watchlist=wl, country=egy, indicator=cpi_ind, operator="GT", threshold_value=20.0,
                channel="in_app", frequency="daily", is_active=True, last_triggered=timezone.now(),
            )
            AlertHistory.objects.create(
                rule=rule2, country=egy, indicator_value=28.3,
                shap_summary="Persistent high-inflation regime (>=20% CPI) remains top structural SHAP vulnerability driver.",
            )

        # Seed Normalized 3NF Organization -> Memberships -> Classroom -> Enrollment
        admin_u = users_by_role["admin"]
        org_admin_u = users_by_role["org_admin"]
        teacher = users_by_role["teacher"]
        student = users_by_role["student"]
        analyst = users_by_role["analyst"]
        miu_org, _ = Organization.objects.get_or_create(
            slug="miu-university",
            defaults={
                "name": "Misr International University (MIU)",
                "org_type": "university",
                "country_iso3": "EGY",
                "contact_email": "admin@miuegypt.edu.eg",
                "created_by": admin_u,
                "is_active": True,
            },
        )
        for member_u, m_role in (
            (org_admin_u, "org_admin"),
            (teacher, "teacher"),
            (student, "student"),
            (analyst, "analyst"),
        ):
            OrganizationMembership.objects.update_or_create(
                organization=miu_org,
                user=member_u,
                defaults={"org_role": m_role, "added_by": admin_u, "is_active": True},
            )
            UserProfile.objects.filter(user=member_u, provisioned_by__isnull=True).update(provisioned_by=admin_u)

        econ401, _ = Classroom.objects.get_or_create(
            code="ECON-401",
            defaults={
                "organization": miu_org,
                "teacher": teacher,
                "title": "Macroeconomic Crisis Simulation Lab (GP27)",
                "created_by": org_admin_u,
                "is_active": True,
            },
        )
        ClassroomEnrollment.objects.get_or_create(
            classroom=econ401,
            student=student,
            defaults={"enrolled_by": org_admin_u},
        )

        # Seed Teaching & Simulation Lab Challenges (FR-24) scoped to MIU / ECON-401
        challenges_seed = [
            {
                "title": "Sri Lanka 2022: Reserves Exhaustion & Food Affordability",
                "title_ar": "سريلانكا ٢٠٢٢: نفاد الاحتياطي وأزمة الغذاء",
                "description": "Foreign reserves have dropped to 1.4 months of imports, inflation is 46%, and fuel queues are forming. Stabilize reserves and keep staples affordable without triggering black-market shortages.",
                "description_ar": "تراجع الاحتياطي الأجنبي إلى ١.٤ شهر من الواردات وارتفع التضخم إلى ٤٦٪. قم بتثبيت الاحتياطي وحماية الغذاء دون التسبب في نقص السلع.",
                "country_iso3": "LKA",
                "crisis_reference_id": "sri-lanka-sovereign-default-2022",
                "initial_state": {"reserves_months": 1.4, "inflation_pct": 46.0, "ext_debt_pct": 89.0, "fiscal_budget_pct": 42.0, "food_price_index": 152.0, "subsidy_pct": 15, "price_cap_below_market": False, "import_buffer_months": 0.5},
                "goal_description": "Reach score >= 75 by keeping food affordability >= 60%, reserves >= 3.0 months, and shortage risk <= 20%.",
            },
            {
                "title": "Egypt Red Sea Shipping Shock (2024–2026)",
                "title_ar": "مصر: صدمة شحن البحر الأحمر وقناة السويس",
                "description": "Suez Canal FX receipts dropped 60% while container freight jumped 140%. Balance targeted bread/oil subsidies, FX reserve buffer, and strategic wheat imports.",
                "description_ar": "تراجعت عائدات قناة السويس ٦٠٪ وقفزت أسعار الشحن ١٤٠٪. وازن بين الدعم الموجه والاحتياطي الأجنبي وواردات القمح الاستراتيجية.",
                "country_iso3": "EGY",
                "crisis_reference_id": "red-sea-shipping-crisis-2023-2026",
                "initial_state": {"reserves_months": 4.2, "inflation_pct": 28.3, "ext_debt_pct": 42.0, "fiscal_budget_pct": 55.0, "food_price_index": 134.0, "subsidy_pct": 20, "price_cap_below_market": False, "import_buffer_months": 1.0},
                "goal_description": "Maintain reserve cover >= 4.0 months while preventing kitchen basket inflation above 30%.",
            },
            {
                "title": "Ukraine Grain Corridor Disruption (2022)",
                "title_ar": "أزمة ممر الحبوب الأوكراني ٢٠٢٢",
                "description": "Global wheat jumped 45% in 6 weeks. Your import-dependent economy must secure grain supplies without blowing the fiscal deficit.",
                "description_ar": "قفز القمح العالمي ٤٥٪ خلال ٦ أسابيع. احمِ الإمدادات الغذائية دون تفجير عجز الموازنة.",
                "country_iso3": "TUN",
                "crisis_reference_id": "ukraine-grain-shock-2022",
                "initial_state": {"reserves_months": 3.1, "inflation_pct": 11.5, "ext_debt_pct": 78.0, "fiscal_budget_pct": 50.0, "food_price_index": 138.0, "subsidy_pct": 25, "price_cap_below_market": False, "import_buffer_months": 1.0},
                "goal_description": "Avoid bread shortages (<20% shortage risk) while keeping fiscal budget health >= 55%.",
            },
            {
                "title": "Practice Country: Atlantia (Synthetic 2008 Food Shock)",
                "title_ar": "دولة افتراضية: أطلانتيا (صدمة الغذاء ٢٠٠٨)",
                "description": "A clean synthetic economy created for introductory macroeconomics labs facing a simultaneous +35% oil and +40% grain spike.",
                "description_ar": "اقتصاد افتراضي مخصص لمعامل الاقتصاد الكلي لمحاكاة صدمة مزدوجة في النفط والقمح.",
                "country_iso3": "EGY",
                "is_synthetic": True,
                "crisis_reference_id": "global-food-crisis-2008",
                "initial_state": {"reserves_months": 3.8, "inflation_pct": 14.0, "ext_debt_pct": 52.0, "fiscal_budget_pct": 65.0, "food_price_index": 122.0, "subsidy_pct": 10, "price_cap_below_market": False, "import_buffer_months": 1.0},
                "goal_description": "Test how price caps vs. targeted cash subsidies affect shortages and budget health.",
            },
        ]
        for ch_data in challenges_seed:
            ch, _ = TeachingChallenge.objects.get_or_create(
                title=ch_data["title"],
                defaults={
                    "title_ar": ch_data["title_ar"],
                    "description": ch_data["description"],
                    "description_ar": ch_data["description_ar"],
                    "created_by": teacher,
                    "organization": miu_org,
                    "classroom": econ401,
                    "classroom_code": "ECON-401",
                    "country_iso3": ch_data["country_iso3"],
                    "is_synthetic": ch_data.get("is_synthetic", False),
                    "crisis_reference_id": ch_data["crisis_reference_id"],
                    "initial_state": ch_data["initial_state"],
                    "goal_description": ch_data["goal_description"],
                },
            )
            if ch.title.startswith("Egypt Red Sea") and not StudentSimulationSubmission.objects.filter(challenge=ch, student=student).exists():
                StudentSimulationSubmission.objects.create(
                    challenge=ch,
                    student=student,
                    steps_log=[
                        {"step": 1, "action": "Added +1.0 month reserve support & targeted bread subsidy (25%)", "score_delta": +18, "feedback": "Reserve cover rose to 5.2 months and food affordability stabilized without shortages."},
                    ],
                    current_state={**ch.initial_state, "reserves_months": 5.2, "subsidy_pct": 25},
                    score=78,
                    shortage_risk_pct=14.0,
                    budget_health_pct=68.0,
                    food_affordability_pct=74.0,
                    completed=True,
                )

        # Seed Public Track Record (FR-25 — honest wins AND misses!)
        if TrackRecordEntry.objects.count() == 0:
            today = date.today()
            TrackRecordEntry.objects.bulk_create([
                TrackRecordEntry(
                    country_iso3="EGY", category="Fuel & Transport",
                    prediction_date=today - timedelta(days=45), verification_date=today - timedelta(days=12),
                    predicted_summary_en="Projected Egyptian diesel/petrol automatic pricing adjustment of +8% to +15%",
                    predicted_summary_ar="توقع تحريك أسعار البنزين والسولار بنسبة +٨٪ إلى +١٥٪",
                    predicted_low=8.0, predicted_high=15.0, actual_value=11.8, unit="%",
                    outcome_status="accurate",
                    lesson_learned_en="Brent crude + FX replacement cost formula accurately bounded the quarterly adjustment.",
                    lesson_learned_ar="معادلة خام برنت وسعر الصرف حصرت بدقة نطاق التعديل الربع سنوي.",
                ),
                TrackRecordEntry(
                    country_iso3="EGY", category="Kitchen — Cooking Oil",
                    prediction_date=today - timedelta(days=60), verification_date=today - timedelta(days=20),
                    predicted_summary_en="Expected 1L cooking oil range to move +5% to +10% after Black Sea freight uptick",
                    predicted_summary_ar="توقع ارتفاع سعر زيت الطعام بنسبة +٥٪ إلى +١٠٪ عقب صعود نولون البحر الأسود",
                    predicted_low=5.0, predicted_high=10.0, actual_value=7.2, unit="%",
                    outcome_status="accurate",
                    lesson_learned_en="Community price reports confirmed retail passthrough lagged global prices by ~3 weeks.",
                    lesson_learned_ar="أكدت تقارير أسعار المجتمع أن انتقال الزيادة للمتاجر يستغرق نحو ٣ أسابيع.",
                ),
                TrackRecordEntry(
                    country_iso3="EGY", category="Safe-Haven — 21K Gold",
                    prediction_date=today - timedelta(days=75), verification_date=today - timedelta(days=35),
                    predicted_summary_en="Forecasted local 21K gold to stay flat (-2% to +2%) during stable FX week",
                    predicted_summary_ar="توقع استقرار سعر جرام الذهب عيار ٢١ (-٢٪ إلى +٢٪) خلال أسبوع استقرار الصرف",
                    predicted_low=-2.0, predicted_high=2.0, actual_value=6.4, unit="%",
                    outcome_status="missed",
                    lesson_learned_en="Missed sudden global spot-gold rally above $3,000/oz driven by central bank purchases; updated FR-04 formula to weight global spot momentum more heavily.",
                    lesson_learned_ar="أخطأ النموذج القفزة العالمية المفاجئة للأوقية فوق ٣٠٠٠ دولار؛ تم تحديث المعادلة لزيادة وزن الزخم العالمي.",
                ),
                TrackRecordEntry(
                    country_iso3="EGY", category="Macro — Annual CPI Nowcast",
                    prediction_date=today - timedelta(days=120), verification_date=today - timedelta(days=30),
                    predicted_summary_en="LightGBM + MAPIE 90% conformal interval for Egypt headline CPI: 21.5% – 34.0%",
                    predicted_summary_ar="نطاق التنبؤ الإحصائي (٩٠٪) لتضخم مصر السنوي: ٢١.٥٪ – ٣٤.٠٪",
                    predicted_low=21.5, predicted_high=34.0, actual_value=28.3, unit="%",
                    outcome_status="accurate",
                    lesson_learned_en="Conformal range prevented false precision during FX unification volatility.",
                    lesson_learned_ar="النطاق الاحتمالي منع الدقة الزائفة أثناء تقلبات توحيد سعر الصرف.",
                ),
                TrackRecordEntry(
                    country_iso3="TUR", category="Macro — Crisis Early Warning",
                    prediction_date=today - timedelta(days=90), verification_date=today - timedelta(days=10),
                    predicted_summary_en="High-inflation persistence flagged Turkey in Elevated/High stress tier (55% – 72%)",
                    predicted_summary_ar="مؤشر استمرار التضخم وضع تركيا في نطاق المخاطر المرتفعة (٥٥٪ – ٧٢٪)",
                    predicted_low=55.0, predicted_high=72.0, actual_value=64.0, unit="%",
                    outcome_status="accurate",
                    lesson_learned_en="Stage A persistent-level distress floor prevented premature green signals.",
                    lesson_learned_ar="الطبقة الهيكلية للتضخم المستمر منعت الإشارات الخضراء المبكرة الخاطئة.",
                ),
            ])

        # Seed Admin News Sources (FR-26)
        sources_seed = [
            ("Reuters World Economy", "https://feeds.reuters.com/reuters/businessNews", "confirmed", "Global"),
            ("BBC Business & Middle East", "https://feeds.bbci.co.uk/news/business/rss.xml", "confirmed", "Global / MENA"),
            ("Al Jazeera Economy", "https://www.aljazeera.com/xml/rss/all.xml", "confirmed", "MENA"),
            ("Ahram Online Business", "https://english.ahram.org.eg/rss/business.aspx", "confirmed", "Egypt"),
            ("IMF Press Releases", "https://www.imf.org/en/News/rss", "confirmed", "Global Macro"),
            ("Regional Shipping Wire", "https://lloydslist.maritimeintelligence.informa.com/rss", "standard", "Red Sea / Suez"),
            ("Community Rumor Aggregator (Watch)", "https://example.org/unverified-market-feed.xml", "unverified", "Local"),
        ]
        for name, url, tier, reg in sources_seed:
            NewsSourceConfig.objects.get_or_create(
                name=name,
                defaults={"rss_url": url, "trust_tier": tier, "region_focus": reg, "is_active": True},
            )

        # Seed grounded "Voices From Inside" household survey benchmarks (Arab/Afro/Latinobarometer + World Bank/WFP)
        if not CitizenGroundReport.objects.exists():
            voices_seed = [
                ("EGY", "Cairo", "Arab Barometer / Cairo Household Pulse", "food_prices", 4,
                 "Staple groceries (cooking oil, poultry, dairy) take over half of typical family monthly pay after 2022–2024 currency adjustments; families are shifting to smaller, more frequent market trips.",
                 "تستهلك السلع الغذائية الأساسية (الزيت والدواجن والألبان) أكثر من نصف دخل الأسرة الشهري بعد تحركات سعر الصرف في ٢٠٢٢–٢٠٢٤، مما دفع الأسر للشراء بكميات أصغر وتكرار أكثر.",
                 "Arab Barometer & Cairo Market Survey"),
                ("EGY", "Alexandria", "Resident Household Panel", "rent_housing", 4,
                 "Renewed apartment leases and electricity tier adjustments have pushed fixed monthly household obligations noticeably higher alongside school tuition costs.",
                 "أدت تجديدات الإيجار وشرائح الكهرباء الجديدة إلى زيادة واضحة في الالتزامات الشهرية الثابتة إلى جانب مصاريف التعليم.",
                 "ATLAS Regional Survey Benchmark"),
                ("TUN", "Tunis", "Arab Barometer Tunisia Digest", "food_prices", 4,
                 "Residents report recurring shortages of subsidized sugar, flour, coffee, and vegetable oil alongside ~16% unemployment and stagnant youth wages since 2011.",
                 "يشكو المواطنون من نقص متكرر في السكر والدقيق والقهوة والزيت المدعم، بالتوازي مع بطالة تقارب ١٦٪ وركود أجور الشباب منذ ٢٠١١.",
                 "Arab Barometer Wave VIII Benchmark"),
                ("ZAF", "Johannesburg", "Afrobarometer South Africa Digest", "jobs_salaries", 4,
                 "Over 32% unemployment and recurring electricity grid stress remain the top daily anxieties for households, pushing transport and food costs higher.",
                 "تمثل البطالة التي تتجاوز ٣٢٪ وتحديات شبكة الكهرباء أكبر مصدر قلق يومي للأسر مع ارتفاع تكاليف النقل والغذاء.",
                 "Afrobarometer Round 9 Benchmark"),
                ("KEN", "Nairobi", "Afrobarometer Kenya Digest", "food_prices", 4,
                 "Households cite higher fuel levies, maize flour and cooking gas prices, and tighter payroll deductions following sovereign debt-service pressures since 2022.",
                 "تشير الأسر إلى ارتفاع رسوم الوقود وأسعار الدقيق وغاز الطهي وتزايد الاقتطاعات الضريبية نتيجة ضغوط خدمة الديون منذ ٢٠٢٢.",
                 "Afrobarometer Round 9 Benchmark"),
                ("LBN", "Beirut", "Arab Barometer Lebanon Digest", "electricity_fuel", 5,
                 "Following the 2019 banking freeze and currency collapse, families pay dual electricity bills (state + private generators) and buy basic goods largely in dollarized prices.",
                 "بعد تجميد الودائع وانهيار العملة منذ ٢٠١٩، تدفع الأسر فواتير كهرباء مزدوجة (الدولة والمولدات الخاصة) وتشتري الاحتياجات بأسعار مدولرة.",
                 "Arab Barometer & WFP Lebanon"),
                ("VEN", "Caracas", "Latinobarometer / ENCOVI Digest", "currency_fx", 5,
                 "Years of protracted contraction since 2013 left public-sector salaries far below the basic food basket; most households rely on remittances or informal USD earnings.",
                 "أدت سنوات الانكماش الممتدة منذ ٢٠١٣ إلى تراجع الرواتب الحكومية كثيراً عن سلة الغذاء الأساسية واعتماد الأسر على التحويلات.",
                 "ENCOVI / Latinobarometer Benchmark"),
                ("ZWE", "Harare", "Afrobarometer Zimbabwe Digest", "currency_fx", 5,
                 "Chronic currency instability since 2000 forces families to price groceries in USD while informal wages lag behind food and water costs.",
                 "عدم استقرار العملة المزمن منذ عام ٢٠٠٠ يضطر الأسر للتعامل بالدولار بينما تتأخر الأجور عن أسعار الغذاء والمياه.",
                 "Afrobarometer & FEWS NET"),
                ("ARG", "Buenos Aires", "Latinobarometer Argentina Digest", "food_prices", 4,
                 "After multi-year triple-digit inflation since 2018, rent indexation and utility subsidy cuts keep monthly household purchasing power under heavy pressure.",
                 "بعد سنوات من التضخم المرتفع منذ ٢٠١٨، يفرض تعديل الإيجارات وخفض دعم الطاقة ضغطاً كبيراً على القدرة الشرائية للأسر.",
                 "Latinobarometer & INDEC Digest"),
                ("TUR", "Istanbul", "Regional Household Cost Pulse", "rent_housing", 4,
                 "Urban renters and middle-income families report sharp cumulative increases in apartment rents and supermarket staples after years of lira depreciation since 2018.",
                 "يرصد المستأجرون والأسر متوسطة الدخل ارتفاعاً تراكمياً حاداً في الإيجارات وأسعار السوبرماركت بعد سنوات من تراجع الليرة منذ ٢٠١٨.",
                 "Regional Household Cost Survey"),
                ("NGA", "Lagos", "Afrobarometer Nigeria Digest", "electricity_fuel", 5,
                 "Petrol subsidy removal and naira devaluation since 2023 sharply raised commuter transport, generator fuel, and staple grain prices across urban households.",
                 "أدى رفع دعم الوقود وتراجع النايرا منذ ٢٠٢٣ إلى قفزة حادة في تكلفة المواصلات والوقود والحبوب الأساسية للأسر الحضرية.",
                 "Afrobarometer & NBS Digest"),
                ("PAK", "Karachi", "South Asia Household Pulse", "electricity_fuel", 4,
                 "Households highlight steep electricity and gas tariff hikes alongside high flour and cooking-oil costs following recurrent BOP crises since 2018.",
                 "تشكو الأسر من زيادات حادة في فواتير الكهرباء والغاز إلى جانب ارتفاع أسعار الدقيق وزيت الطهي بعد أزمات ميزان المدفوعات منذ ٢٠١٨.",
                 "South Asia Household Survey"),
                ("MAR", "Casablanca", "Arab Barometer Morocco Digest", "food_prices", 3,
                 "Multi-year drought since 2022 reduced rural agricultural incomes and lifted vegetable, olive oil, and meat prices in city markets.",
                 "أدى الجفاف الممتد منذ ٢٠٢٢ إلى تراجع دخول الريف وارتفاع أسعار الخضار وزيت الزيتون واللحوم في الأسواق.",
                 "Arab Barometer Wave VIII Benchmark"),
                ("JOR", "Amman", "Arab Barometer Jordan Digest", "jobs_salaries", 3,
                 "High youth unemployment (~22%) and elevated utility/fuel bills are the main everyday stresses reported by Jordanian families despite currency stability.",
                 "تُعد بطالة الشباب المرتفعة (~٢٢٪) وفواتير الطاقة والوقود أبرز الضغوط اليومية للأسر الأردنية رغم استقرار العملة.",
                 "Arab Barometer Wave VIII Benchmark"),
                ("UKR", "Kyiv", "WFP / Household Resilience Digest", "electricity_fuel", 5,
                 "Energy grid strikes since 2022 cause recurring winter heating and power disruptions alongside elevated logistics costs for essential goods.",
                 "تتسبب ضربات شبكة الطاقة منذ ٢٠٢٢ في انقطاعات متكررة للكهرباء والتدفئة مع ارتفاع تكاليف نقل السلع الأساسية.",
                 "WFP / UN OCHA Ukraine Digest"),
                ("USA", "Chicago", "US Consumer Affordability Pulse", "rent_housing", 3,
                 "Middle-income households report cumulative housing, rent, childcare, and grocery affordability pressure plus tariff uncertainty despite solid GDP growth.",
                 "تشير الأسر متوسطة الدخل إلى ضغط تراكمي في الإيجار والسكن وأسعار البقالة إلى جانب قلق الرسوم الجمركية رغم نمو الناتج.",
                 "Gallup / Consumer Pulse Benchmark"),
                ("OMN", "Muscat", "GCC Household Cost Pulse", "jobs_salaries", 2,
                 "Low domestic inflation keeps basic groceries stable, while young graduates watch private-sector job creation and regional Strait of Hormuz shipping rates.",
                 "يحافظ انخفاض التضخم على استقرار السلع الأساسية بينما يتابع الخريجون فرص العمل وتكاليف الشحن عبر مضيق هرمز.",
                 "GCC Regional Household Pulse"),
                ("ARE", "Dubai", "GCC Urban Living Pulse", "rent_housing", 3,
                 "Strong employment and stable dirham peg keep inflation moderate, though rising residential rents in major cities are the top household budget concern.",
                 "يحافظ استقرار الدرهم وقوة سوق العمل على اعتدال التضخم، بينما يمثل ارتفاع الإيجارات السكنية في المدن الكبرى أبرز هموم الأسر.",
                 "GCC Regional Household Pulse"),
            ]
            CitizenGroundReport.objects.bulk_create([
                CitizenGroundReport(
                    country_iso3=iso, city=city, reporter_name=rep, pain_category=cat,
                    stress_level=lvl, story=en, story_ar=ar,
                    source_type="survey_benchmark", source_label=src, status="approved",
                )
                for iso, city, rep, cat, lvl, en, ar, src in voices_seed
            ])

        self.stdout.write(self.style.SUCCESS(
            "ATLAS v2 demo data seeded! Demo accounts: citizen_demo, analyst_demo, teacher_demo, student_demo, admin_demo."
        ))
