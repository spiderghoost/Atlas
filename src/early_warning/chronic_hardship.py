"""
ATLAS 2000–2026 Chronic Structural Hardship Engine & Historical Timeline Builder
================================================================================
Solves the "False Green" problem in classic crisis-onset models:
  • Layer A (Existing): 12-month probability of a NEW crisis starting (LightGBM/XGBoost)
  • Layer B (This module): Chronic / Ongoing Hardship Index (2000–2026) fusing:
      1. Official IMF World Economic Outlook (WEO) DataMapper API (2000–2026):
         PCPIPCH (CPI inflation), NGDP_RPCH (Real GDP growth), GGXWDG_NGDP (Public debt % GDP),
         LUR (Unemployment %), BCA_NGDPD (Current account % GDP), NGDPDPC (GDP per capita USD)
      2. World Bank WDI panel (2000–2024): Reserves (months), External Debt (% GNI), GNI/capita
      3. IMF Laeven & Valencia Systemic Crises + documented sovereign/conflict spells (2000–2026)

Outputs:
  • data/imf_weo_2000_2026.json                       (cached raw IMF WEO official series)
  • results/early_warning/country_chronic_2000_2026.json (per-country dossier, start year, bilingual timeline)
  • results/early_warning/globe_history_2000_2026.json   (fast [year -> {iso3: risk_pct}] map for Globe Time Slider)
  • results/early_warning/chronic_hardship_validation.json (backtest validation against 7 canonical crises)
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import requests

from src.early_warning.crisis_labels import IMF_HISTORICAL_CRISES

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
EW_DIR = BASE_DIR / "results" / "early_warning"
IMF_CACHE_PATH = DATA_DIR / "imf_weo_2000_2026.json"
WB_HUMAN_PATH = DATA_DIR / "wb_human_stability_indicators.json"
CHRONIC_OUT_PATH = EW_DIR / "country_chronic_2000_2026.json"
HISTORY_OUT_PATH = EW_DIR / "globe_history_2000_2026.json"
VALIDATION_OUT_PATH = EW_DIR / "chronic_hardship_validation.json"

AR_NAME_MAP: Dict[str, str] = {
    "EGY": "مصر", "ARE": "الإمارات", "SAU": "السعودية", "QAT": "قطر", "KWT": "الكويت",
    "BHR": "البحرين", "OMN": "عُمان", "YEM": "اليمن", "JOR": "الأردن", "LBN": "لبنان",
    "SYR": "سوريا", "IRQ": "العراق", "PSE": "فلسطين", "ISR": "إسرائيل", "IRN": "إيران",
    "SDN": "السودان", "SSD": "جنوب السودان", "LBY": "ليبيا", "TUN": "تونس", "DZA": "الجزائر",
    "MAR": "المغرب", "IND": "الهند", "PAK": "باكستان", "BGD": "بنغلاديش", "LKA": "سريلانكا",
    "AFG": "أفغانستان", "MMR": "ميانمار", "CHN": "الصين", "TWN": "تايوان", "JPN": "اليابان",
    "KOR": "كوريا الجنوبية", "PRK": "كوريا الشمالية", "PHL": "الفلبين", "IDN": "إندونيسيا",
    "TUR": "تركيا", "UKR": "أوكرانيا", "RUS": "روسيا", "POL": "بولندا", "DEU": "ألمانيا",
    "FRA": "فرنسا", "GBR": "المملكة المتحدة", "ITA": "إيطاليا", "ESP": "إسبانيا", "GRC": "اليونان",
    "NLD": "هولندا", "CHE": "سويسرا", "USA": "الولايات المتحدة", "CAN": "كندا", "MEX": "المكسيك",
    "BRA": "البرازيل", "ARG": "الأرجنتين", "COL": "كولومبيا", "ECU": "الإكوادور", "PER": "بيرو",
    "VEN": "فنزويلا", "CUB": "كوبا", "HTI": "هايتي", "NGA": "نيجيريا", "KEN": "كينيا",
    "ZAF": "جنوب أفريقيا", "ETH": "إثيوبيا", "GHA": "غانا", "COD": "الكونغو الديمقراطية",
    "SOM": "الصومال", "MLI": "مالي", "BFA": "بوركينا فاسو", "NER": "النيجر", "ZWE": "زيمبابوي",
    "MDA": "مولدوفا", "GEO": "جورجيا", "AUS": "أستراليا", "SGP": "سنغافورة",
}


def load_wb_human_indicators() -> Dict[str, Any]:
    if WB_HUMAN_PATH.exists():
        try:
            return json.loads(WB_HUMAN_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {"latest": {}, "series": {}}
    return {"latest": {}, "series": {}}

IMF_INDICATORS = {
    "cpi": "PCPIPCH",
    "gdp_growth": "NGDP_RPCH",
    "debt_gdp": "GGXWDG_NGDP",
    "unemp": "LUR",
    "ca_gdp": "BCA_NGDPD",
    "gdp_pc": "NGDPDPC",
}

# Documented multi-year armed conflict, state collapse, sanctions & protracted crisis windows (UCDP / UN / IMF)
# Used specifically to capture ground-truth hardship in economies with missing/blacked-out official stats
DOCUMENTED_PROTRACTED_SPELLS: Dict[str, List[Tuple[int, int, str, str, float]]] = {
    # iso3: [(start_yr, end_yr, label_en, label_ar, severity_pts)]
    "ZWE": [(2000, 2026, "Chronic currency collapse & hyperinflation cycles since 2000", "انهيار نقدي مزمن وموجات تضخم مفرط منذ ٢٠٠٠", 26.0)],
    "VEN": [(2013, 2026, "Protracted oil collapse, hyperinflation & emigration crisis since 2013", "انهيار نفطي وتضخم مفرط وموجة هجرة مستمرة منذ ٢٠١٣", 28.0)],
    "SYR": [(2011, 2026, "Civil war, infrastructure destruction & currency collapse since 2011", "حرب أهلية ودمار للبنية التحتية وانهيار للعملة منذ ٢٠١١", 34.0)],
    "YEM": [(2014, 2026, "Armed conflict, port blockades & humanitarian crisis since 2014", "صراع مسلح وحصار موانئ وأزمة إنسانية منذ ٢٠١٤", 34.0)],
    "LBY": [(2011, 2026, "Post-2011 political fragmentation & oil export disruptions", "انقسام سياسي واضطراب صادرات النفط منذ ٢٠١١", 22.0)],
    "LBN": [(2019, 2026, "Systemic banking collapse, deposit freeze & currency crash since 2019", "انهيار مصرفي شامل وتجميد ودائع وانهيار للعملة منذ ٢٠١٩", 30.0)],
    "SDN": [(2018, 2026, "Currency collapse followed by 2023 civil war & displacement", "انهيار للعملة تبعته حرب أهلية ونزوح واسع منذ ٢٠٢٣", 32.0)],
    "SSD": [(2013, 2026, "Conflict, oil shutdowns & severe food insecurity since 2013", "صراع مسلح وتوقف نفطي وانعدام حاد للأمن الغذائي منذ ٢٠١٣", 30.0)],
    "SOM": [(2000, 2026, "Protracted insecurity, drought & climate-driven food shocks", "انعدام أمن مزمن وجفاف وصدمات غذائية متكررة", 28.0)],
    "AFG": [(2001, 2026, "Decades of conflict, 2021 banking freeze & aid collapse", "عقود من الصراع وتجميد النظام المصرفي وتراجع المساعدات", 30.0)],
    "PSE": [(2000, 2026, "Blockade, movement restrictions & severe 2023–2026 war devastation", "حصار وقيود اقتصادية ودمار حرب حاد في ٢٠٢٣–٢٠٢٦", 34.0)],
    "UKR": [(2014, 2021, "Donbas conflict & macroeconomic adjustment (2014–2021)", "صراع دونباس وتعديل اقتصادي حاد (٢٠١٤–٢٠٢١)", 16.0),
            (2022, 2026, "Full-scale war, energy grid damage & fiscal strain since 2022", "حرب شاملة وأضرار بشبكة الطاقة وضغط مالي منذ ٢٠٢٢", 32.0)],
    "HTI": [(2018, 2026, "State breakdown, gang blockades & acute food inflation since 2018", "انهيار مؤسسي وحصار طرق وتضخم غذائي حاد منذ ٢٠١٨", 30.0)],
    "MMR": [(2021, 2026, "Post-2021 military conflict, kyat collapse & trade disruption", "صراع داخلي بعد ٢٠٢١ وانهيار للعملة وتعطل التجارة", 26.0)],
    "CUB": [(2019, 2026, "Severe power blackouts, FX shortage & food/fuel scarcity since 2019", "انقطاع حاد للكهرباء وشح في العملة والوقود والغذاء منذ ٢٠١٩", 24.0)],
    "IRN": [(2018, 2026, "Renewed sanctions, chronic 35%+ inflation & rial depreciation since 2018", "عقوبات مشددة وتضخم مزمن فوق ٣٥٪ وتراجع الريال منذ ٢٠١٨", 22.0)],
    "PRK": [(2000, 2026, "International sanctions, closed economy & chronic food vulnerability", "عقوبات دولية وعزلة اقتصادية وهشاشة غذائية مزمنة", 26.0)],
    "ERI": [(2000, 2026, "Closed command economy, regional tensions & statistical blackout", "اقتصاد مغلق وتوترات إقليمية وغياب للبيانات الرسمية", 22.0)],
    "TUN": [(2011, 2026, "Post-2011 stagnation, persistent ~16% unemployment & import shortages", "ركود مستمر منذ ٢٠١١ وبطالة تقارب ١٦٪ ونقص سلع مستوردة", 14.0)],
    "ZAF": [(2013, 2026, "Structural 30%+ unemployment & chronic electricity load-shedding strain", "بطالة هيكلية فوق ٣٠٪ وأزمة انقطاع كهرباء مزمنة", 13.0)],
    "EGY": [(2011, 2012, "January 25 Revolution, political transition, tourism drop & shrinking foreign reserves", "ثورة ٢٥ يناير وتحول سياسي وتراجع السياحة وانخفاض الاحتياطي الأجنبي", 16.0),
            (2013, 2015, "June 30 Revolution, political upheaval, tourism freeze, power cuts & job pressures", "ثورة ٣٠ يونيو واضطرابات سياسية وتوقف السياحة وضغوط على الوظائف والطاقة", 18.0),
            (2016, 2018, "2016 EGP float, IMF reform & high inflation wave", "تعويم الجنيه ٢٠١٦ وبرنامج إصلاح وموجة تضخم مرتفعة", 15.0),
            (2022, 2026, "FX squeeze, Red Sea/Suez revenue shock & cumulative food inflation", "ضغط عملة أجنبية وتراجع إيرادات قناة السويس وتضخم غذائي متراكم", 18.0)],
    "ARE": [(2009, 2010, "2009 Dubai debt & property downturn slowing construction and expat hiring", "أزمة ديون وعقارات دبي ٢٠٠٩ وتباطؤ البناء والتوظيف", 14.0),
            (2024, 2026, "Regional Iran–Houthi missile & drone threats and Strait of Hormuz shipping disruption pressuring aviation, tourism & expat jobs", "تهديدات إقليمية صاروخية ومسيّرات واضطرابات مضيق هرمز تضغط على الطيران والسياحة وسوق العمل", 22.0)],
    "SAU": [(2024, 2026, "Red Sea & Gulf regional security escalation, Strait of Hormuz shipping risk & energy-route pressures", "تصعيد أمني في البحر الأحمر والخليج ومخاطر شحن مضيق هرمز وضغوط مسارات الطاقة", 18.0)],
    "QAT": [(2024, 2026, "Strait of Hormuz LNG shipping vulnerability & regional Gulf missile/airspace escalation", "تعرض صادرات الغاز عبر مضيق هرمز ومخاطر التصعيد الإقليمي والأجواء في الخليج", 18.0)],
    "BHR": [(2011, 2012, "2011 regional unrest & fiscal pressure", "اضطرابات إقليمية عام ٢٠١١ وضغوط مالية", 14.0),
            (2024, 2026, "Persian Gulf security threats, high public debt & shipping/tourism spillover", "تهديدات أمنية في الخليج وارتفاع الدين العام وتداعيات على الشحن والسياحة", 18.0)],
    "KWT": [(2024, 2026, "Strait of Hormuz single-corridor oil reliance & Gulf regional security tensions", "اعتماد صادرات النفط على مضيق هرمز وتوترات أمنية إقليمية في الخليج", 16.0)],
    "OMN": [(2024, 2026, "Direct Strait of Hormuz & Gulf of Oman maritime/security exposure affecting shipping and trade", "تعرض مباشر لمخاطر الشحن والأمن في مضيق هرمز وخليج عُمان وتأثيرها على التجارة", 16.0)],
    "ISR": [(2023, 2026, "Multi-front regional war, Iran & Houthi missile attacks, flight suspensions & reserve-callup labor strain", "حرب إقليمية متعددة الجبهات وهجمات صاروخية وتوقف رحلات وضغط على سوق العمل", 28.0)],
    "IRQ": [(2003, 2010, "Post-2003 war, reconstruction strain & security instability", "حرب ٢٠٠٣ وتداعيات أمنية وإعادة إعمار صعبة", 26.0),
            (2014, 2018, "ISIS conflict, displacement & oil-price collapse", "صراع مسلح ونزوح واسع وتراجع أسعار النفط", 24.0),
            (2019, 2026, "Youth job protests, grid shortages & regional Gulf/militia spillover", "احتجاجات وظائف الشباب ونقص الكهرباء وتداعيات التوتر الإقليمي", 18.0)],
    "IND": [(2020, 2021, "Severe pandemic lockdowns hitting informal workers and small businesses", "إغلاقات الجائحة القاسية التي أثرت على العمالة غير الرسمية والمشروعات الصغيرة", 16.0),
            (2024, 2026, "Renewed India–Pakistan border & security tensions, surprise interest-rate hikes against food inflation & wide youth/informal job strain", "توترات أمنية وحدودية متجددة مع باكستان ورفع مفاجئ للفائدة أمام غلاء الغذاء وضغوط وظائف الشباب والعمالة غير الرسمية", 16.0)],
    "ARG": [(2001, 2003, "2001 sovereign default, peso collapse & banking freeze (Corralito)", "تعثر سيادي ٢٠٠١ وانهيار البيزو وتجميد الودائع", 28.0),
            (2018, 2026, "Recurring peso devaluations, 100%+ inflation & IMF bailouts since 2018", "تخفيضات متكررة للعملة وتضخم يفوق ١٠٠٪ منذ ٢٠١٨", 24.0)],
    "TUR": [(2018, 2026, "Lira depreciation & sustained high household inflation since 2018", "تراجع الليرة وتضخم معيشي مرتفع مستمر منذ ٢٠١٨", 16.0)],
    "PAK": [(2018, 2026, "Recurrent IMF bailouts, 2022 floods, high living costs & renewed India/Afghanistan border security tensions", "برامج إنقاذ متكررة وفيضانات ٢٠٢٢ وغلاء معيشي حاد وتوترات أمنية متجددة على الحدود مع الهند وأفغانستان", 22.0)],
    "NGA": [(2016, 2026, "Naira devaluation, fuel subsidy removal & 25–33% food inflation", "تراجع النايرا وإلغاء دعم الوقود وتضخم غذائي ٢٥–٣٣٪", 16.0)],
    "KEN": [(2022, 2026, "Eurobond debt-service squeeze, shilling slide & 2024 youth cost-of-living protests", "ضغط خدمة الديون الأجنبية وتراجع العملة واحتجاجات الشباب ضد غلاء المعيشة ٢٠٢٤", 16.0)],
    "GHA": [(2022, 2026, "2022 sovereign debt default, cedi crash & high food inflation", "تعثر ديون ٢٠٢٢ وانهيار السيدي وتضخم غذائي حاد", 20.0)],
    "LKA": [(2022, 2025, "2022 sovereign default, fuel queues & severe inflation shock", "تعثر سيادي ٢٠٢٢ وطوابير وقود وصدمة تضخم حادة", 22.0)],
    "ETH": [(2020, 2026, "Internal conflict, 2023 Eurobond default & chronic 25%+ inflation", "صراع داخلي وتعثر ديون ٢٠٢٣ وتضخم مزمن فوق ٢٥٪", 22.0)],
    "COD": [(2000, 2026, "Eastern conflict, displacement & acute livelihood fragility", "صراع في الشرق ونزوح وهشاشة معيشية حادة", 24.0)],
    "MLI": [(2012, 2026, "Sahel insurgency, sanctions & food-price vulnerability since 2012", "تمرد الساحل وعقوبات وهشاشة أسعار الغذاء منذ ٢٠١٢", 20.0)],
    "BFA": [(2015, 2026, "Sahel security crisis & rural displacement since 2015", "أزمة أمنية في الساحل ونزوح ريفي منذ ٢٠١٥", 20.0)],
    "NER": [(2023, 2026, "2023 coup, border closures & acute price/aid disruption", "انقلاب ٢٠٢٣ وإغلاق حدود واضطراب حاد في الأسعار والمساعدات", 18.0)],
    "GRC": [(2010, 2018, "Eurozone sovereign debt crisis, austerity & 25%+ unemployment (2010–2018)", "أزمة ديون اليورو وتقشف وبطالة فوق ٢٥٪ (٢٠١٠–٢٠١٨)", 24.0)],
    "RUS": [(2022, 2026, "Sanctions regime, war economy & elevated inflation since 2022", "نظام عقوبات واقتصاد حرب وتضخم مرتفع منذ ٢٠٢٢", 18.0)],
    "BLR": [(2020, 2026, "Sanctions, trade redirection & ruble volatility since 2020", "عقوبات وإعادة توجيه تجاري وتقلبات عملة منذ ٢٠٢٠", 14.0)],
    "MAR": [(2022, 2026, "Multi-year severe drought, rural job losses & food price pressure", "جفاف حاد متعدد السنوات وفقدان وظائف ريفية وضغط أسعار غذاء", 12.0)],
    "COL": [(2021, 2026, "Persistent post-COVID inflation, security friction & high borrowing costs", "تضخم مستمر وتوترات أمنية وارتفاع تكلفة الاقتراض", 12.0)],
    "MEX": [(2023, 2026, "Cartel security disruption & US tariff/trade-corridor uncertainty weighing on investment and jobs", "اضطرابات أمنية ومخاطر الرسوم الجمركية والتجارة التي تضغط على الاستثمار والوظائف", 14.0)],
    "ECU": [(2023, 2026, "Acute security emergency, gang violence & severe power blackouts", "طوارئ أمنية حادة وعنف عصابات وانقطاعات متكررة للكهرباء", 18.0)],
    "PHL": [(2022, 2026, "Rice & food-import inflation pressure & South China Sea maritime tensions", "تضخم أسعار الأرز والغذاء المستورد وتوترات بحر الصين الجنوبي", 12.0)],
    "CHN": [(2021, 2026, "Property-sector downturn, elevated youth unemployment & US–China tariff escalation", "تباطؤ قطاع العقارات وارتفاع بطالة الشباب وتصعيد الرسوم الجمركية", 14.0)],
    "TWN": [(2022, 2026, "Heightened Taiwan Strait military exercises & global supply-chain security risk", "تصاعد المناورات العسكرية في مضيق تايوان ومخاطر سلاسل الإمداد", 16.0)],
    "POL": [(2022, 2026, "Ukraine-war frontline spillover, energy-cost transition & defense spending surge", "تداعيات القرب من حرب أوكرانيا وتكاليف الطاقة وارتفاع الإنفاق الدفاعي", 10.0)],
    "BOL": [(2023, 2026, "USD reserve exhaustion, fuel shortages & parallel FX gap since 2023", "استنزاف احتياطي الدولار ونقص الوقود وفجوة سعر الصرف منذ ٢٠٢٣", 20.0)],
    "SUR": [(2020, 2025, "2020 debt default, 50%+ inflation & purchasing power erosion", "تعثر ديون ٢٠٢٠ وتضخم فوق ٥٠٪ وتآكل القدرة الشرائية", 22.0)],
    "MDA": [(2022, 2026, "Ukraine war spillover, gas-tariff surge & regional trade shock", "تداعيات حرب أوكرانيا وقفزة أسعار الغاز وصدمة التجارة الإقليمية", 14.0)],
    "JOR": [(2011, 2014, "Arab Spring spillover, energy-supply disruption & large regional refugee inflow", "تداعيات الربيع العربي واضطراب إمدادات الطاقة وموجة اللجوء الإقليمية", 12.0),
            (2015, 2026, "High ~21% unemployment (39% youth), regional conflict proximity & Red Sea tourism dip", "بطالة مرتفعة نحو ٢١٪ (٣٩٪ بين الشباب) وتداعيات الصراع الإقليمي وتراجع سياحة البحر الأحمر", 15.0)],
    "DZA": [(2015, 2026, "Oil-revenue dependence, import curbs & youth unemployment pressure", "اعتماد على إيرادات النفط وقيود استيراد وضغط بطالة الشباب", 12.0)],
    "MWI": [(2022, 2026, "Kwacha devaluations, 30%+ inflation & cyclone crop losses", "تخفيضات العملة وتضخم فوق ٣٠٪ وخسائر محاصيل بسبب الأعاصير", 20.0)],
    "ZMB": [(2020, 2025, "2020 sovereign default, debt restructuring & severe drought power cuts", "تعثر سيادي ٢٠٢٠ وإعادة هيكلة ديون وانقطاع كهرباء بسبب الجفاف", 18.0)],
    "BGD": [(2022, 2026, "FX reserve drop, 2024 political uprising, garment-sector disruptions & sustained ~10% food inflation", "تراجع الاحتياطي الأجنبي وانتفاضة ٢٠٢٤ السياسية واضطرابات قطاع الملابس وتضخم غذائي يقارب ١٠٪", 18.0)],
    "LAO": [(2022, 2026, "Kip collapse, 25%+ inflation & external debt distress since 2022", "انهيار العملة وتضخم فوق ٢٥٪ وضغط ديون خارجية منذ ٢٠٢٢", 20.0)],
}

# Advanced high-income economies & Gulf sovereign-wealth exporters where debt or oil-price nominal GDP/cap swings differ from household poverty crises
RESERVE_CURRENCY_ADVANCED = {"USA", "JPN", "GBR", "DEU", "FRA", "CAN", "CHE", "AUS", "NLD", "SWE", "NOR", "DNK", "AUT", "BEL", "FIN", "SGP", "NZL", "KOR", "LUX", "IRL"}
HIGH_INCOME_OIL_SWF = {"QAT", "KWT", "ARE", "SAU", "BRN", "OMN"}


def fetch_or_load_imf_weo(force_refresh: bool = False) -> Dict[str, Dict[str, Dict[str, float]]]:
    """
    Fetches official IMF WEO 2000–2026 series for all countries via IMF DataMapper REST API
    and caches cleanly to data/imf_weo_2000_2026.json.
    """
    if IMF_CACHE_PATH.exists() and not force_refresh:
        try:
            cached = json.loads(IMF_CACHE_PATH.read_text(encoding="utf-8"))
            if cached.get("indicators") and len(cached["indicators"].get("cpi", {})) > 100:
                return cached["indicators"]
        except Exception:
            pass

    data: Dict[str, Dict[str, Dict[str, float]]] = {}
    for key, code in IMF_INDICATORS.items():
        url = f"https://www.imf.org/external/datamapper/api/v1/{code}"
        try:
            r = requests.get(url, timeout=25)
            r.raise_for_status()
            raw_vals = r.json().get("values", {}).get(code, {})
            cleaned: Dict[str, Dict[str, float]] = {}
            for iso, yr_map in raw_vals.items():
                if not isinstance(iso, str) or len(iso) != 3 or not isinstance(yr_map, dict):
                    continue
                sub = {}
                for yr_s, val in yr_map.items():
                    try:
                        yr_i = int(yr_s)
                        if 2000 <= yr_i <= 2030 and val is not None:
                            sub[str(yr_i)] = round(float(val), 3)
                    except (TypeError, ValueError):
                        continue
                if sub:
                    cleaned[iso.upper()] = sub
            data[key] = cleaned
            print(f"[IMF WEO] Fetched {code} ({key}): {len(cleaned)} economies (2000-2030)")
        except Exception as exc:
            print(f"[IMF WEO] Warning: could not fetch {code}: {exc}")
            data[key] = {}

    if any(len(v) > 50 for v in data.values()):
        IMF_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        IMF_CACHE_PATH.write_text(
            json.dumps({"fetched_at": datetime.now(timezone.utc).isoformat(), "source": "IMF World Economic Outlook DataMapper API", "indicators": data}, indent=None),
            encoding="utf-8",
        )
    return data


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None


def _smooth_risk_pct(raw_points: float, scale: float = 54.0, cap: float = 95.0) -> float:
    """
    Smooth strictly monotonic asymptotic mapping from composite raw stress points to 0–95%.
    Avoids flat ceiling clipping so extreme crises retain distinct, honest rankings.
    """
    if raw_points <= 0.0:
        return 0.0
    return round(cap * (1.0 - math.exp(-raw_points / scale)), 1)


def _get_spell_bonus(iso: str, yr: int) -> Tuple[float, Optional[Tuple[int, int, str, str]]]:
    best_pts = 0.0
    best_meta = None
    for s_yr, e_yr, en, ar, pts in DOCUMENTED_PROTRACTED_SPELLS.get(iso, []):
        if s_yr <= yr <= e_yr and pts > best_pts:
            best_pts = pts
            best_meta = (s_yr, e_yr, en, ar)
    return best_pts, best_meta


def _load_warehouse_macro_overrides(min_year: int = 2000) -> Dict[str, Dict[int, Dict[str, float]]]:
    """
    Loads official observed World Bank WDI rows stored in the Django MacroObservation warehouse
    (e.g., freshly synced 2025/2026 official releases) so the Chronic Hardship equations and
    3D Globe risk engine immediately reflect warehouse DB updates without waiting for CSV exports.
    """
    out: Dict[str, Dict[int, Dict[str, float]]] = {}
    code_to_key = {
        "FP.CPI.TOTL.ZG": "cpi",
        "NY.GDP.MKTP.KD.ZG": "gdp_growth",
        "DT.DOD.DECT.GN.ZS": "ext_debt",
        "FI.RES.TOTL.MO": "reserves_mo",
        "BN.CAB.XOKA.GD.ZS": "ca_gdp",
        "NY.GNP.PCAP.KD.ZG": "gni_pc_growth",
    }
    try:
        from django.apps import apps as dj_apps
        if not dj_apps.ready:
            return out
        from apps.warehouse.models import MacroObservation
        qs = MacroObservation.objects.filter(
            indicator_id__in=list(code_to_key.keys()),
            year__gte=min_year,
            value__isnull=False,
            is_imputed=False,
        ).values("country_id", "indicator_id", "year", "value", "source")
        for row in qs:
            iso = str(row["country_id"]).upper().strip()
            key = code_to_key.get(row["indicator_id"])
            val = _safe_float(row["value"])
            if not iso or not key or val is None:
                continue
            yr = int(row["year"])
            bucket = out.setdefault(iso, {}).setdefault(yr, {})
            bucket[key] = val
            if str(row.get("source") or "").startswith("WDI"):
                bucket[f"{key}_official_wb"] = True
    except Exception:
        return out
    return out


def compute_all_chronic_hardship(force_imf_refresh: bool = False) -> Dict[str, Any]:
    """
    Computes 2000–2026 annual Chronic Structural Hardship scores, onset years,
    bilingual timelines, pain points, and canonical-crisis validation across all 222 economies.
    """
    imf = fetch_or_load_imf_weo(force_refresh=force_imf_refresh)
    wb_human = load_wb_human_indicators()
    wb_latest = wb_human.get("latest", {})
    wb_series = wb_human.get("series", {})
    db_wdi_overrides = _load_warehouse_macro_overrides(min_year=2020)

    # Load existing WDI 2000-2024 CSV
    wdi_path = DATA_DIR / "atlas_macroeconomic_database_2000_2024.csv"
    wdi_by_iso_yr: Dict[str, Dict[int, Dict[str, float]]] = {}
    meta_by_iso: Dict[str, Dict[str, str]] = {}
    if wdi_path.exists():
        wdf = pd.read_csv(wdi_path)
        for _, row in wdf.iterrows():
            iso = str(row.get("country_code", "")).upper().strip()
            if len(iso) != 3:
                continue
            yr = int(row["year"])
            meta_by_iso[iso] = {
                "name": str(row.get("country_name", iso)),
                "region": str(row.get("region", "Global")),
                "income_group": str(row.get("income_group", "")),
            }
            wdi_by_iso_yr.setdefault(iso, {})[yr] = {
                "cpi": _safe_float(row.get("inflation_rate_cpi_pct")),
                "gdp_growth": _safe_float(row.get("gdp_growth_pct")),
                "ext_debt": _safe_float(row.get("external_debt_pct_gni")),
                "reserves_mo": _safe_float(row.get("foreign_reserves_months_imports")),
                "ca_gdp": _safe_float(row.get("current_account_pct_gdp")),
                "gni_pc_growth": _safe_float(row.get("gni_per_capita_growth_pct")),
            }

    # Merge official observed MacroObservation DB rows (e.g., newly synced 2025 World Bank releases)
    for iso_db, yr_map_db in db_wdi_overrides.items():
        for yr_db, vals_db in yr_map_db.items():
            dest = wdi_by_iso_yr.setdefault(iso_db, {}).setdefault(yr_db, {})
            for k_db, v_db in vals_db.items():
                if v_db is not None:
                    dest[k_db] = v_db

    # Load existing early-warning 222-country predictions list so EVERY globe economy is covered
    ew_preds_path = EW_DIR / "early_warning_1y_predictions.json"
    ew_latest: Dict[str, Dict[str, Any]] = {}
    if ew_preds_path.exists():
        for r in json.loads(ew_preds_path.read_text(encoding="utf-8")):
            iso = str(r.get("country", "")).upper()
            yr = int(r.get("base_data_year", r.get("year", 0)))
            if iso and (iso not in ew_latest or yr > int(ew_latest[iso].get("base_data_year", ew_latest[iso].get("year", 0)))):
                ew_latest[iso] = r

    all_isos = sorted(set(ew_latest.keys()) | set(wdi_by_iso_yr.keys()))
    years = list(range(2000, 2027))

    dossiers: Dict[str, Dict[str, Any]] = {}
    history_by_year: Dict[str, Dict[str, float]] = {str(y): {} for y in years}

    for iso in all_isos:
        is_adv = iso in RESERVE_CURRENCY_ADVANCED
        ew_rec = ew_latest.get(iso, {})
        meta = meta_by_iso.get(iso, {"name": iso, "region": "Global", "income_group": ""})

        # Build unified annual series 2000..2026
        series: Dict[int, Dict[str, Optional[float]]] = {}
        last_reserves = None
        last_ext_debt = None
        last_pv = None
        last_yu = None
        peak_gdp_pc = None

        pv_iso_series = wb_series.get("political_stability", {}).get(iso, {})
        yu_iso_series = wb_series.get("youth_unemployment_pct", {}).get(iso, {})
        bd_iso_series = wb_series.get("battle_deaths", {}).get(iso, {})
        h_latest = {
            "political_stability": (wb_latest.get("political_stability", {}).get(iso) or {}).get("value"),
            "battle_deaths_latest": (wb_latest.get("battle_deaths", {}).get(iso) or {}).get("value"),
            "battle_deaths_latest_year": (wb_latest.get("battle_deaths", {}).get(iso) or {}).get("year"),
            "youth_unemployment_pct": (wb_latest.get("youth_unemployment_pct", {}).get(iso) or {}).get("value"),
            "vulnerable_employment_pct": (wb_latest.get("vulnerable_employment_pct", {}).get(iso) or {}).get("value"),
            "poverty_685_pct": (wb_latest.get("poverty_685_pct", {}).get(iso) or {}).get("value"),
            "poverty_365_pct": (wb_latest.get("poverty_365_pct", {}).get(iso) or {}).get("value"),
            "gini_index": (wb_latest.get("gini_index", {}).get(iso) or {}).get("value"),
            "undernourishment_pct": (wb_latest.get("undernourishment_pct", {}).get(iso) or {}).get("value"),
        }

        for y in years:
            ys = str(y)
            w = wdi_by_iso_yr.get(iso, {}).get(y, {})
            # Prioritize freshly synced official World Bank warehouse actuals (e.g., 2025 CPI/GDP) over IMF projections
            if w.get("cpi_official_wb") and w.get("cpi") is not None:
                cpi = w.get("cpi")
            else:
                cpi = _safe_float(imf.get("cpi", {}).get(iso, {}).get(ys))
                if cpi is None:
                    cpi = w.get("cpi")
            if w.get("gdp_growth_official_wb") and w.get("gdp_growth") is not None:
                gdp_g = w.get("gdp_growth")
            else:
                gdp_g = _safe_float(imf.get("gdp_growth", {}).get(iso, {}).get(ys))
                if gdp_g is None:
                    gdp_g = w.get("gdp_growth")
            debt_gdp = _safe_float(imf.get("debt_gdp", {}).get(iso, {}).get(ys))
            unemp = _safe_float(imf.get("unemp", {}).get(iso, {}).get(ys))
            if w.get("ca_gdp_official_wb") and w.get("ca_gdp") is not None:
                ca_gdp = w.get("ca_gdp")
            else:
                ca_gdp = _safe_float(imf.get("ca_gdp", {}).get(iso, {}).get(ys))
                if ca_gdp is None:
                    ca_gdp = w.get("ca_gdp")
            gdp_pc = _safe_float(imf.get("gdp_pc", {}).get(iso, {}).get(ys))
            reserves_mo = w.get("reserves_mo")
            if reserves_mo is not None:
                last_reserves = reserves_mo
            elif y >= 2024 and last_reserves is not None:
                reserves_mo = last_reserves
            ext_debt = w.get("ext_debt")
            if ext_debt is not None:
                last_ext_debt = ext_debt
            elif y >= 2024 and last_ext_debt is not None:
                ext_debt = last_ext_debt

            pv_val = _safe_float(pv_iso_series.get(ys))
            if pv_val is not None:
                last_pv = pv_val
            elif last_pv is not None:
                pv_val = last_pv
            yu_val = _safe_float(yu_iso_series.get(ys))
            if yu_val is not None:
                last_yu = yu_val
            elif last_yu is not None:
                yu_val = last_yu

            # Time-exact UCDP Battle-Related Deaths: only counts battles that ACTUALLY occurred in year y!
            # For 2025-2026 (before UCDP annual release), carry forward with decay ONLY if 2024 had active conflict
            bd_val = _safe_float(bd_iso_series.get(ys))
            if bd_val is None and y >= 2025:
                bd_2024 = _safe_float(bd_iso_series.get("2024"))
                if bd_2024 and bd_2024 >= 25.0:
                    bd_val = round(bd_2024 * (0.75 if y == 2025 else 0.55), 1)
                else:
                    bd_val = 0.0

            if gdp_pc is not None and gdp_pc > 0:
                peak_gdp_pc = gdp_pc if peak_gdp_pc is None else max(peak_gdp_pc, gdp_pc)
            drawdown_pct = 0.0
            if gdp_pc is not None and peak_gdp_pc and peak_gdp_pc > 0:
                drawdown_pct = max(0.0, (peak_gdp_pc - gdp_pc) / peak_gdp_pc * 100.0)

            series[y] = {
                "cpi": cpi,
                "gdp_growth": gdp_g,
                "debt_gdp": debt_gdp,
                "ext_debt": ext_debt,
                "unemp": unemp,
                "ca_gdp": ca_gdp,
                "gdp_pc": gdp_pc,
                "drawdown_pct": round(drawdown_pct, 1),
                "reserves_mo": reserves_mo,
                "pv_est": pv_val,
                "youth_unemp": yu_val,
                "battle_deaths": bd_val,
            }

        # Compute annual Chronic Hardship Index (0..98%) for each year 2000..2026
        yearly_scores: Dict[int, float] = {}
        yearly_components: Dict[int, Dict[str, float]] = {}
        consec_strain = 0

        for y in years:
            s = series[y]
            cpi = s["cpi"]
            gdp_g = s["gdp_growth"]
            debt = s["debt_gdp"]
            ext_d = s["ext_debt"]
            unemp = s["unemp"]
            ca = s["ca_gdp"]
            dd = s["drawdown_pct"] or 0.0
            res = s["reserves_mo"]

            # 1. Trailing 5-year cumulative inflation + current inflation (0..32 pts)
            cum_factor = 1.0
            cpi_cnt = 0
            for ty in range(max(2000, y - 4), y + 1):
                tc = series[ty]["cpi"]
                if tc is not None:
                    capped_tc = max(-20.0, min(500.0, tc))
                    cum_factor *= (1.0 + capped_tc / 100.0)
                    cpi_cnt += 1
            cum_5y_inf = (cum_factor - 1.0) * 100.0 if cpi_cnt > 0 else 0.0
            inf_pts = 0.0
            if cum_5y_inf > 20.0:
                inf_pts += min(20.0, (cum_5y_inf - 20.0) / 5.5)
            if cpi is not None and cpi > 6.0:
                inf_pts += min(12.0, (cpi - 6.0) / 2.8)
            inf_pts = min(32.0, inf_pts)

            # 2. Real/USD GDP per capita drawdown from 2000..y peak (0..22 pts)
            dd_pts = 0.0
            if dd > 6.0:
                dd_mult = 0.14 if iso in HIGH_INCOME_OIL_SWF else (0.25 if is_adv else 0.42)
                dd_pts = min(22.0, (dd - 6.0) * dd_mult)

            # 3. Unemployment / Livelihood strain (0..18 pts)
            unemp_pts = 0.0
            if unemp is not None and unemp > 6.5:
                unemp_pts = min(18.0, (unemp - 6.5) * 0.85)

            # 4. Debt, Reserves, Current Account & Acute Contraction (0..20 pts)
            macro_pts = 0.0
            if debt is not None:
                thresh = 115.0 if is_adv else 62.0
                if debt > thresh:
                    macro_pts += min(9.0, (debt - thresh) / 7.5)
            elif ext_d is not None and ext_d > 55.0:
                macro_pts += min(8.0, (ext_d - 55.0) / 8.0)
            if ca is not None and ca < -3.5:
                macro_pts += min(5.0, abs(ca + 3.5) * 0.75)
            if res is not None and res < 3.5:
                macro_pts += min(7.0, (3.5 - res) * 2.4)
            if gdp_g is not None and gdp_g < -1.0:
                macro_pts += min(10.0, abs(gdp_g + 1.0) * 1.45)
            macro_pts = min(20.0, macro_pts)

            # 5. Official World Bank Human Vulnerability & Political-Stability Pressure (0..26 pts)
            # Captures real everyday living/job/security strain hidden behind positive headline GDP
            pv_est = s.get("pv_est")
            yu = s.get("youth_unemp")
            pv_pts = 0.0
            if pv_est is not None and pv_est < -0.25:
                pv_pts = min(14.0, (-0.25 - pv_est) * 6.5)

            yu_pts = 0.0
            if yu is not None and yu > 14.0:
                yu_pts = min(8.0, (yu - 14.0) * 0.24)

            vuln_pts = 0.0
            p685 = h_latest.get("poverty_685_pct")
            p365 = h_latest.get("poverty_365_pct")
            v_emp = h_latest.get("vulnerable_employment_pct")
            undern = h_latest.get("undernourishment_pct")
            if p685 is not None and p685 > 25.0:
                vuln_pts += min(6.5, (p685 - 25.0) * 0.10)
            if p365 is not None and p365 > 12.0:
                vuln_pts += min(3.5, (p365 - 12.0) * 0.08)
            if v_emp is not None and v_emp > 35.0:
                vuln_pts += min(4.5, (v_emp - 35.0) * 0.11)
            if undern is not None and undern > 7.5:
                vuln_pts += min(4.0, (undern - 7.5) * 0.25)
            human_stab_pts = min(26.0, round(pv_pts + yu_pts + min(13.0, vuln_pts), 1))

            # 5b. Objective UCDP Battle-Related Deaths (time-aware: drops immediately to 0 once conflict ends!)
            bd = s.get("battle_deaths") or 0.0
            battle_pts = 0.0
            if bd >= 25.0:
                battle_pts = min(18.0, round(math.log10(1.0 + bd) * 4.2, 1))

            # 6. IMF Systemic Crisis + Documented Political/Security/Crisis Spells + Persistence
            is_imf = (iso, y) in IMF_HISTORICAL_CRISES
            spell_pts, _ = _get_spell_bonus(iso, y)
            # Avoid double-counting when UCDP battle deaths AND a conflict spell both fire in the same year
            conflict_combined = max(spell_pts, battle_pts) + 0.30 * min(spell_pts, battle_pts)
            raw_stress = inf_pts + dd_pts + unemp_pts + macro_pts + human_stab_pts + (14.0 if is_imf else 0.0) + conflict_combined

            in_strain_this_yr = (
                is_imf
                or conflict_combined >= 10.0
                or raw_stress >= 26.0
                or (cpi is not None and cpi >= 12.0)
                or (unemp is not None and unemp >= 14.0)
                or (pv_est is not None and pv_est <= -1.1)
                or (dd >= 18.0)
            )
            if in_strain_this_yr:
                consec_strain += 1
            else:
                consec_strain = max(0, consec_strain - 2)

            persist_pts = min(14.0, consec_strain * 1.8) if consec_strain >= 2 else 0.0
            # Smooth non-clipping saturation curve (zero pile-up at 98.0%!)
            total = _smooth_risk_pct(raw_stress + persist_pts, scale=54.0, cap=94.5)

            # Fallback baseline for micro-territories with zero IMF + zero WDI series (use EW score softly)
            has_any_obs = any(s[k] is not None for k in ("cpi", "gdp_growth", "debt_gdp", "unemp", "gdp_pc", "pv_est"))
            if not has_any_obs and spell_pts == 0:
                ew_p = float(ew_rec.get("effective_realtime_risk_pct", 18.0))
                total = round(min(88.0, ew_p * (0.85 if y < 2022 else 1.0)), 1)

            yearly_scores[y] = total
            yearly_components[y] = {
                "inflation_erosion": round(inf_pts, 1),
                "cum_5y_inflation_pct": round(cum_5y_inf, 1),
                "price_5y_multiplier": round(1.0 + cum_5y_inf / 100.0, 2),
                "gdp_pc_drawdown": round(dd_pts, 1),
                "unemployment_strain": round(unemp_pts, 1),
                "debt_external": round(macro_pts, 1),
                "human_and_stability_pressure": round(human_stab_pts, 1),
                "ucdp_battle_intensity": round(battle_pts, 1),
                "protracted_spell_and_persistence": round(min(36.0, (14.0 if is_imf else 0.0) + conflict_combined + persist_pts), 1),
                "consecutive_strain_years": consec_strain,
            }
            history_by_year[str(y)][iso] = total

        # Determine ongoing episode start year walking backwards from 2026
        cur_chronic = yearly_scores[2026]
        spell_2026_pts, spell_2026_meta = _get_spell_bonus(iso, 2026)
        episode_start_year: Optional[int] = None
        if cur_chronic >= 26.0:
            y_ptr = 2026
            gap = 0
            start_cand = 2026
            while y_ptr >= 2000:
                if yearly_scores[y_ptr] >= 26.0 or (iso, y_ptr) in IMF_HISTORICAL_CRISES:
                    start_cand = y_ptr
                    gap = 0
                else:
                    gap += 1
                    if gap >= 2:
                        break
                y_ptr -= 1
            episode_start_year = start_cand
            if spell_2026_meta and spell_2026_meta[0] < episode_start_year:
                episode_start_year = spell_2026_meta[0]

        duration_yrs = (2026 - episode_start_year + 1) if episode_start_year else 0

        # Generate honest, plain-language bilingual status badge
        if cur_chronic >= 65.0 and duration_yrs >= 3:
            badge_en = f"Long-Term Crisis Since {episode_start_year}"
            badge_ar = f"أزمة طويلة الأمد منذ {episode_start_year}"
        elif cur_chronic >= 42.0 and duration_yrs >= 3:
            badge_en = f"Ongoing Economic Pressure Since {episode_start_year}"
            badge_ar = f"ضغط اقتصادي مستمر منذ {episode_start_year}"
        elif cur_chronic >= 42.0:
            badge_en = f"High Pressure ({episode_start_year or 2025})"
            badge_ar = f"ضغط مرتفع ({episode_start_year or 2025})"
        elif cur_chronic >= 26.0 and duration_yrs >= 3:
            badge_en = f"Ongoing Cost Pressure Since {episode_start_year}"
            badge_ar = f"ضغط معيشي مستمر منذ {episode_start_year}"
        elif cur_chronic >= 26.0:
            badge_en = "Watch: Rising Everyday Costs"
            badge_ar = "تحت المراقبة: ارتفاع تكاليف المعيشة"
        else:
            badge_en = "Stable Economy"
            badge_ar = "اقتصاد مستقر"

        # Identify top lived household pain points grounded strictly in observed metrics (plain language)
        s26 = series[2026]
        s25 = series[2025]
        c26 = yearly_components[2026]
        pain_points_en: List[str] = []
        pain_points_ar: List[str] = []
        if c26["cum_5y_inflation_pct"] >= 35.0:
            pain_points_en.append(f"Everyday prices have climbed roughly +{c26['cum_5y_inflation_pct']:.0f}% over the last five years, shrinking what salaries can buy.")
            pain_points_ar.append(f"ارتفعت الأسعار اليومية بنحو +{c26['cum_5y_inflation_pct']:.0f}% خلال آخر ٥ سنوات، مما أضعف قيمة الرواتب والمدخرات.")
        elif (s25["cpi"] or s26["cpi"] or 0) >= 8.0:
            cv = s25["cpi"] if s25["cpi"] is not None else s26["cpi"]
            pain_points_en.append(f"Prices are rising around {cv:.1f}% a year, putting pressure on groceries and monthly bills.")
            pain_points_ar.append(f"ترتفع الأسعار بنحو {cv:.1f}% سنوياً، مما يضغط على مصاريف الغذاء والفواتير الشهرية.")
        if (s25["unemp"] or s26["unemp"] or 0) >= 10.0:
            uv = s25["unemp"] if s25["unemp"] is not None else s26["unemp"]
            pain_points_en.append(f"Finding stable work remains difficult, with unemployment near {uv:.1f}%.")
            pain_points_ar.append(f"إيجاد عمل مستقر لا يزال صعباً مع بطالة تقارب {uv:.1f}%.")
        if (s25["drawdown_pct"] or 0) >= 15.0:
            pain_points_en.append(f"Average income per person (in USD) is still {s25['drawdown_pct']:.0f}% below its post-2000 peak.")
            pain_points_ar.append(f"متوسط دخل الفرد بالدولار لا يزال أقل بنسبة {s25['drawdown_pct']:.0f}% من أعلى مستوى وصل له بعد عام ٢٠٠٠.")
        if (s26["debt_gdp"] or s25["debt_gdp"] or 0) >= (115.0 if is_adv else 70.0):
            dv = s26["debt_gdp"] if s26["debt_gdp"] is not None else s25["debt_gdp"]
            pain_points_en.append(f"Heavy government debt ({dv:.0f}% of the economy) leaves less room for subsidies and public services.")
            pain_points_ar.append(f"ارتفاع الدين العام ({dv:.0f}% من حجم الاقتصاد) يقلل قدرة الحكومة على الدعم والخدمات.")
        if spell_2026_meta:
            sp_en = spell_2026_meta[2].replace("FX ", "Foreign-currency ").replace("BOP ", "Balance-of-payments ").replace(" & ", " and ")
            pain_points_en.append(sp_en + ("" if sp_en.endswith(".") else "."))
            pain_points_ar.append(spell_2026_meta[3] + ("" if spell_2026_meta[3].endswith(".") else "."))
        if (h_latest.get("youth_unemployment_pct") or 0) >= 16.0:
            yu_v = h_latest["youth_unemployment_pct"]
            pain_points_en.append(f"Youth job pressure is elevated, with roughly {yu_v:.1f}% of young workers struggling to find steady employment.")
            pain_points_ar.append(f"تواجه فئة الشباب ضغطاً في فرص العمل حيث تصل بطالة الشباب إلى نحو {yu_v:.1f}%.")
        if (h_latest.get("vulnerable_employment_pct") or 0) >= 45.0 or (h_latest.get("poverty_685_pct") or 0) >= 50.0:
            ve_v = h_latest.get("vulnerable_employment_pct")
            p6_v = h_latest.get("poverty_685_pct")
            if p6_v is not None and p6_v >= 50.0:
                pain_points_en.append(f"Most families live with thin savings cushions (about {p6_v:.0f}% below the global middle-income buffer), so food or job shocks hit immediately.")
                pain_points_ar.append(f"يعيش جزء كبير من الأسر بهامش ادخار محدود (نحو {p6_v:.0f}% دون مستوى الأمان المعيشي المتوسط)، مما يجعل أي ارتفاع في الأسعار مؤثراً فوراً.")
            elif ve_v is not None:
                pain_points_en.append(f"Roughly {ve_v:.0f}% of workers rely on informal or vulnerable jobs with limited income protection.")
                pain_points_ar.append(f"يعتمد نحو {ve_v:.0f}% من العاملين على وظائف غير رسمية أو هشة ذات حماية محدودة للدخل.")
        if not pain_points_en:
            pain_points_en.append("Prices and economic activity look generally steady, with global energy and trade shifts as the main things to watch.")
            pain_points_ar.append("الأسعار والنشاط الاقتصادي مستقران بشكل عام، مع متابعة تقلبات الطاقة والتجارة العالمية.")

        # Political stability plain label from official World Bank WGI PV.EST
        pv_lat = h_latest.get("political_stability")
        if pv_lat is None:
            pv_lbl_en, pv_lbl_ar = "Not reported", "غير متاح"
        elif pv_lat <= -1.2:
            pv_lbl_en, pv_lbl_ar = "Severe Security & Political Strain", "اضطراب أمني وسياسي حاد"
        elif pv_lat <= -0.45:
            pv_lbl_en, pv_lbl_ar = "Elevated Security & Political Tension", "توترات أمنية وسياسية ملحوظة"
        elif pv_lat <= 0.15:
            pv_lbl_en, pv_lbl_ar = "Moderate Political Sensitivity", "حساسية سياسية وإقليمية متوسطة"
        else:
            pv_lbl_en, pv_lbl_ar = "Generally Calm Domestic Stability", "استقرار داخلي جيد إجمالاً"

        # Build cited 2000–2026 story-style Turning-Point Chapters (IMF + WDI + WGI Stability + Historical Spells)
        timeline = _build_country_timeline(iso, series, yearly_scores, meta["name"])

        # Build cohesive plain-language story + "What people face" + "What should we do" (EN & AR)
        narrative = _build_country_story_and_actions(
            iso=iso,
            name=meta["name"],
            is_adv=is_adv,
            cur_chronic=cur_chronic,
            episode_start_year=episode_start_year,
            duration_yrs=duration_yrs,
            series=series,
            c26=c26,
            spell_meta=spell_2026_meta,
            pain_en=pain_points_en,
            pain_ar=pain_points_ar,
            timeline=timeline,
            h_latest=h_latest,
        )

        # True blended risk combining Layer A (12m Onset + Geopolitical Overlay) & Layer B (Chronic Hardship)
        ew_eff = round(float(ew_rec.get("effective_realtime_risk_pct", 0.0)), 1)
        ew_onset_only = round(float(ew_rec.get("structural_macro_probability", ew_rec.get("crisis_probability", 0.0))) * 100.0, 1)
        true_composite = round(min(98.0, max(ew_eff, cur_chronic)), 1)
        hidden_stress_flag = (ew_eff < 25.0 and cur_chronic >= 30.0)

        dossiers[iso] = {
            "iso3": iso,
            "name": meta["name"],
            "chronic_hardship_pct": cur_chronic,
            "onset_risk_pct": ew_onset_only,
            "true_composite_risk_pct": true_composite,
            "hidden_stress_flag": hidden_stress_flag,
            "episode_start_year": episode_start_year,
            "episode_duration_years": duration_yrs,
            "status_badge_en": badge_en,
            "status_badge_ar": badge_ar,
            "components_2026": c26,
            "human_indicators": {
                "political_stability_est": round(pv_lat, 2) if pv_lat is not None else None,
                "political_stability_label_en": pv_lbl_en,
                "political_stability_label_ar": pv_lbl_ar,
                "youth_unemployment_pct": round(h_latest["youth_unemployment_pct"], 1) if h_latest.get("youth_unemployment_pct") is not None else None,
                "vulnerable_employment_pct": round(h_latest["vulnerable_employment_pct"], 1) if h_latest.get("vulnerable_employment_pct") is not None else None,
                "poverty_685_pct": round(h_latest["poverty_685_pct"], 1) if h_latest.get("poverty_685_pct") is not None else None,
                "poverty_365_pct": round(h_latest["poverty_365_pct"], 1) if h_latest.get("poverty_365_pct") is not None else None,
                "gini_index": round(h_latest["gini_index"], 1) if h_latest.get("gini_index") is not None else None,
                "undernourishment_pct": round(h_latest["undernourishment_pct"], 1) if h_latest.get("undernourishment_pct") is not None else None,
            },
            "imf_latest": {
                "cpi_2025": s25["cpi"],
                "cpi_2026": s26["cpi"],
                "cpi_2027": _safe_float(imf.get("cpi", {}).get(iso, {}).get("2027")),
                "cpi_2028": _safe_float(imf.get("cpi", {}).get(iso, {}).get("2028")),
                "cum_5y_inflation_pct": c26["cum_5y_inflation_pct"],
                "price_5y_multiplier": c26["price_5y_multiplier"],
                "gdp_growth_2025": s25["gdp_growth"],
                "gdp_growth_2026": s26["gdp_growth"],
                "gdp_growth_2027": _safe_float(imf.get("gdp_growth", {}).get(iso, {}).get("2027")),
                "gdp_growth_2028": _safe_float(imf.get("gdp_growth", {}).get(iso, {}).get("2028")),
                "debt_gdp_2026": s26["debt_gdp"] if s26["debt_gdp"] is not None else s25["debt_gdp"],
                "unemp_latest": s26["unemp"] if s26["unemp"] is not None else s25["unemp"],
                "gdp_pc_drawdown_pct": s25["drawdown_pct"],
            },
            "pain_points_en": pain_points_en[:4],
            "pain_points_ar": pain_points_ar[:4],
            "story_2000_2026_en": narrative["story_2000_2026_en"],
            "story_2000_2026_ar": narrative["story_2000_2026_ar"],
            "facing_today_en": narrative["facing_today_en"],
            "facing_today_ar": narrative["facing_today_ar"],
            "what_to_do_families_en": narrative["what_to_do_families_en"],
            "what_to_do_families_ar": narrative["what_to_do_families_ar"],
            "what_to_do_policy_en": narrative["what_to_do_policy_en"],
            "what_to_do_policy_ar": narrative["what_to_do_policy_ar"],
            "timeline_2000_2026": timeline,
            "yearly_scores": {str(y): yearly_scores[y] for y in years},
        }

    # Historical Backtest Validation against the 7 Canonical Crises
    canonical_checks = [
        ("ARG", 2001, "Argentina 2001 Default"),
        ("ZWE", 2008, "Zimbabwe 2008 Hyperinflation"),
        ("GRC", 2010, "Greece 2010 Eurozone Debt Crisis"),
        ("VEN", 2014, "Venezuela 2013-2014 Collapse"),
        ("EGY", 2016, "Egypt 2016 FX Float & Inflation"),
        ("LBN", 2019, "Lebanon 2019 Banking Collapse"),
        ("LKA", 2022, "Sri Lanka 2022 Sovereign Default"),
    ]
    val_rows = []
    passed = 0
    for c_iso, c_yr, label in canonical_checks:
        sc = float(dossiers.get(c_iso, {}).get("yearly_scores", {}).get(str(c_yr), 0.0))
        ok = sc >= 40.0
        if ok:
            passed += 1
        val_rows.append({"iso3": c_iso, "year": c_yr, "episode": label, "chronic_score_at_year": sc, "detected_high_stress": ok})

    validation_report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "economies_scored": len(dossiers),
        "years_covered": "2000-2026",
        "hidden_stress_countries_flagged": sum(1 for d in dossiers.values() if d["hidden_stress_flag"]),
        "canonical_crises_detected": f"{passed}/{len(canonical_checks)}",
        "canonical_validation": val_rows,
        "sources": [
            "IMF World Economic Outlook (WEO) DataMapper API (2000-2026)",
            "World Bank World Development Indicators (WDI, 2000-2024)",
            "IMF Systemic Banking, Currency & Debt Crises Database (Laeven & Valencia)",
            "Documented Protracted Conflict & Sovereign Default Spells (UCDP / UN)",
        ],
    }

    EW_DIR.mkdir(parents=True, exist_ok=True)
    CHRONIC_OUT_PATH.write_text(json.dumps({"metadata": validation_report, "countries": dossiers}, indent=2, ensure_ascii=False), encoding="utf-8")
    HISTORY_OUT_PATH.write_text(json.dumps({"years": years, "by_year": history_by_year}, separators=(",", ":")), encoding="utf-8")
    VALIDATION_OUT_PATH.write_text(json.dumps(validation_report, indent=2, ensure_ascii=False), encoding="utf-8")
    return validation_report


def _pretty_country_name(name: str) -> str:
    clean = (name or "").strip()
    if "," in clean:
        head = clean.split(",", 1)[0].strip()
        if len(head) >= 4:
            return head
    return clean


def _pretty_country_name_ar(iso: str, en_name: str) -> str:
    return AR_NAME_MAP.get(iso.upper(), _pretty_country_name(en_name))


def _lowercase_start_safely(text: str) -> str:
    t = (text or "").strip()
    if not t:
        return t
    # Expand common shorthand into everyday language
    t = t.replace("FX ", "foreign-currency ").replace("BOP ", "balance-of-payments ").replace(" & ", " and ")
    first_word = t.split(" ", 1)[0]
    proper_starts = {
        "January", "February", "March", "April", "May", "June", "July", "August",
        "September", "October", "November", "December", "Arab", "Red", "Strait",
        "Persian", "Ukraine", "Taiwan", "South", "India", "Pakistan", "Eurozone",
        "Dubai", "Sahel", "Cartel", "Iran", "Houthi", "IMF", "USD", "US",
    }
    if first_word.isupper() or any(ch.isdigit() for ch in first_word) or first_word.rstrip("–-,") in proper_starts:
        return t
    return t[0].lower() + t[1:]


def _build_country_story_and_actions(
    iso: str,
    name: str,
    is_adv: bool,
    cur_chronic: float,
    episode_start_year: Optional[int],
    duration_yrs: int,
    series: Dict[int, Dict[str, Optional[float]]],
    c26: Dict[str, float],
    spell_meta: Optional[Tuple[int, int, str, str]],
    pain_en: List[str],
    pain_ar: List[str],
    timeline: List[Dict[str, Any]],
    h_latest: Optional[Dict[str, Optional[float]]] = None,
) -> Dict[str, str]:
    """
    Produces cohesive, plain-language English & Arabic narrative stories (NOT bullet points)
    plus practical, grounded guidance for both families and leaders — strictly citing real numbers.
    """
    pretty = _pretty_country_name(name)
    pretty_ar = _pretty_country_name_ar(iso, name)
    hl = h_latest or {}
    s26 = series[2026]
    s25 = series[2025]
    cpi_now = s25["cpi"] if s25["cpi"] is not None else s26["cpi"]
    cpi_next = s26["cpi"] if s26["cpi"] is not None else s25["cpi"]
    gdp_now = s25["gdp_growth"] if s25["gdp_growth"] is not None else s26["gdp_growth"]
    gdp_next = s26["gdp_growth"] if s26["gdp_growth"] is not None else s25["gdp_growth"]
    unemp = s26["unemp"] if s26["unemp"] is not None else s25["unemp"]
    debt = s26["debt_gdp"] if s26["debt_gdp"] is not None else s25["debt_gdp"]
    res_mo = s26["reserves_mo"] if s26["reserves_mo"] is not None else s25["reserves_mo"]
    cum5 = c26.get("cum_5y_inflation_pct", 0.0)
    yu = hl.get("youth_unemployment_pct")
    v_emp = hl.get("vulnerable_employment_pct")
    p685 = hl.get("poverty_685_pct")
    pv_est = hl.get("political_stability")

    # Find worst peak inflation & contraction across 2000-2025 for narrative arc
    cpi_peaks = [(series[y]["cpi"], y) for y in range(2000, 2026) if series[y]["cpi"] is not None]
    max_cpi, max_cpi_yr = max(cpi_peaks) if cpi_peaks else (None, None)
    gdp_lows = [(series[y]["gdp_growth"], y) for y in range(2000, 2026) if series[y]["gdp_growth"] is not None]
    min_gdp, min_gdp_yr = min(gdp_lows) if gdp_lows else (None, None)

    # 1. Flowing 2000–2026 Story (EN & AR)
    s_en: List[str] = []
    s_ar: List[str] = []
    if cur_chronic >= 60.0 and episode_start_year:
        s_en.append(f"Over the past {duration_yrs} years (since {episode_start_year}), {pretty} has been living through deep, ongoing economic strain rather than a brief downturn.")
        s_ar.append(f"على مدار السنوات الـ{duration_yrs} الماضية (منذ {episode_start_year})، تمر {pretty_ar} بضغط اقتصادي عميق ومستمر وليس مجرد تراجع عابر.")
    elif cur_chronic >= 30.0 and episode_start_year:
        s_en.append(f"Since {episode_start_year}, everyday life in {pretty} has carried noticeable economic and living-cost pressure that built up over several years.")
        s_ar.append(f"منذ عام {episode_start_year}، تواجه الحياة اليومية في {pretty_ar} ضغوطاً اقتصادية ومعيشية واضحة تراكمت عبر عدة سنوات.")
    else:
        s_en.append(f"Across 2000 to 2026, {pretty} has largely avoided prolonged economic crises, keeping everyday conditions relatively steady.")
        s_ar.append(f"بين عامي ٢٠٠٠ و٢٠٢٦، حافظت {pretty_ar} على استقرار اقتصادي ومعيشي نسبي دون الدخول في أزمات طويلة الأمد.")

    if spell_meta:
        s_en.append(f"A major turning point began around {spell_meta[0]}, driven by {_lowercase_start_safely(spell_meta[2])}.")
        s_ar.append(f"وكانت أبرز نقطة تحول قرابة عام {spell_meta[0]}، حيث شهدت البلاد {spell_meta[3]}.")
    elif max_cpi is not None and max_cpi >= 12.0 and max_cpi_yr:
        s_en.append(f"The sharpest price shock since 2000 hit in {max_cpi_yr}, when annual inflation reached {max_cpi:.1f}%.")
        s_ar.append(f"وجاءت أقوى موجة غلاء منذ عام ٢٠٠٠ في سنة {max_cpi_yr}، حين وصل التضخم السنوي إلى {max_cpi:.1f}%.")
    elif min_gdp is not None and min_gdp <= -3.0 and min_gdp_yr:
        s_en.append(f"Its toughest slowdown since 2000 happened in {min_gdp_yr}, when the economy shrank by {abs(min_gdp):.1f}%.")
        s_ar.append(f"وكان أصعب تراجع منذ عام ٢٠٠٠ في سنة {min_gdp_yr} حين انكمش الاقتصاد بنسبة {abs(min_gdp):.1f}%.")

    now_bits_en, now_bits_ar = [], []
    if gdp_next is not None:
        now_bits_en.append(f"economic growth is expected around {gdp_next:+.1f}%")
        now_bits_ar.append(f"يُتوقع نمو الاقتصاد بنحو {gdp_next:+.1f}%")
    if cpi_next is not None:
        now_bits_en.append(f"prices are projected to rise near {cpi_next:.1f}%")
        now_bits_ar.append(f"مع توقع ارتفاع الأسعار بنحو {cpi_next:.1f}%")
    if now_bits_en:
        s_en.append("Heading into 2026, " + " while ".join(now_bits_en) + ".")
        s_ar.append("ومع دخول عام ٢٠٢٦، " + "، ".join(now_bits_ar) + ".")

    # 2. What People Are Facing Today (flowing paragraph covering prices, jobs, security & human cushion)
    f_en: List[str] = []
    f_ar: List[str] = []
    if spell_meta and any(w in spell_meta[2].lower() for w in ("missile", "drone", "war", "conflict", "border", "hormuz", "security", "gang", "coup", "uprising")):
        f_en.append(f"Right now, everyday life and job confidence are shaped by {_lowercase_start_safely(spell_meta[2])}.")
        f_ar.append(f"في الوقت الحالي، تتأثر الحياة اليومية وثقة سوق العمل مباشرةً بسبب {spell_meta[3]}.")
    if cum5 >= 35.0:
        mult = round(1.0 + cum5 / 100.0, 1)
        if cpi_next is not None and max_cpi is not None and cpi_next < max_cpi * 0.72:
            f_en.append(
                f"Even though annual inflation has slowed from its peak ({max_cpi:.1f}%) toward {cpi_next:.1f}%, "
                f"everyday prices did NOT fall — groceries and bills are still roughly {mult:.1f}x higher than five years ago (+{cum5:.0f}%), and keep rising from that elevated base."
            )
            f_ar.append(
                f"ورغم تباطؤ وتيرة التضخم السنوي من ذروته ({max_cpi:.1f}%) نحو {cpi_next:.1f}%، فإن الأسعار لم تنخفض — "
                f"فأسعار الغذاء والفواتير لا تزال أعلى بنحو {mult:.1f} ضعف مقارنة بخمس سنوات مضت (+{cum5:.0f}%)، وتواصل الارتفاع فوق هذا المستوى المرتفع."
            )
        else:
            f_en.append(
                f"For ordinary households, the biggest daily headache is how much prices have piled up — roughly {mult:.1f}x higher (+{cum5:.0f}%) than five years ago, meaning salaries cover far fewer groceries and bills than before."
            )
            f_ar.append(
                f"التحدي اليومي الأكبر للأسر هو تراكم الغلاء؛ فقد أصبحت الأسعار أعلى بنحو {mult:.1f} ضعف (+{cum5:.0f}%) مقارنة بخمس سنوات مضت، مما جعل الراتب يغطي كمية أقل بكثير من الغذاء والفواتير."
            )
    elif cpi_now is not None and cpi_now >= 8.0:
        f_en.append(f"Families are feeling noticeable cost-of-living pressure, with everyday prices rising around {cpi_now:.1f}% per year across food, transport, and utilities.")
        f_ar.append(f"تشعر الأسر بضغط واضح في تكاليف المعيشة مع ارتفاع الأسعار بنحو {cpi_now:.1f}% سنوياً في الغذاء والمواصلات والفواتير.")
    elif not f_en:
        f_en.append("Headline prices are calmer than in high-inflation crises, though global shipping, energy, and regional tensions still require careful household budgeting.")
        f_ar.append("الأسعار العامة أهدأ مقارنة بالاقتصادات عالية التضخم، لكن تقلبات الشحن والطاقة والتوترات الإقليمية تستدعي تخطيطاً حذراً لميزانية الأسرة.")

    if (yu is not None and yu >= 16.0) or (unemp is not None and unemp >= 10.0):
        if yu is not None and yu >= 16.0:
            f_en.append(f"Job hunting is especially tough for young adults (youth unemployment near {yu:.1f}%), making it harder for families to grow their income.")
            f_ar.append(f"البحث عن وظيفة مستقرة صعب بشكل خاص للشباب (بطالة الشباب تقارب {yu:.1f}%)، مما يحد من نمو دخل الأسر.")
        elif unemp is not None:
            f_en.append(f"At the same time, job opportunities remain tight with unemployment around {unemp:.1f}%.")
            f_ar.append(f"في الوقت نفسه، لا تزال فرص العمل محدودة مع بطالة تقارب {unemp:.1f}%.")
    if p685 is not None and p685 >= 50.0:
        f_en.append(f"Even when national GDP grows, about {p685:.0f}% of people live below the global middle-income cushion" + (f" and {v_emp:.0f}% work in vulnerable or informal jobs" if (v_emp and v_emp >= 40.0) else "") + ", leaving little buffer when food prices or security shocks hit.")
        f_ar.append(f"حتى مع نمو الناتج المحلي، يعيش نحو {p685:.0f}% من السكان بهامش ادخار محدود" + (f" ويعمل {v_emp:.0f}% في وظائف غير رسمية أو هشة" if (v_emp and v_emp >= 40.0) else "") + "، مما يجعل صدمات الغذاء أو الأمن سريعة التأثير.")
    if debt is not None and debt >= (115.0 if is_adv else 70.0):
        f_en.append(f"Because government debt stands near {debt:.0f}% of the economy, public budgets stay tight for subsidies, healthcare, and energy support.")
        f_ar.append(f"وبسبب وصول الدين العام إلى نحو {debt:.0f}% من الناتج المحلي، تظل الميزانية العامة مضغوطة أمام الدعم والخدمات الأساسية.")

    # 3. What Should Families Do? (practical, calm, plain-language guidance)
    fam_en: List[str] = []
    fam_ar: List[str] = []
    if cum5 >= 35.0 or (cpi_now is not None and cpi_now >= 12.0):
        fam_en.append("Avoid keeping all long-term savings sitting idle in cash — split savings safely (for example, half liquid cash for emergencies, a portion in a value store like gold, and at most one extra month of dry kitchen staples).")
        fam_en.append("Compare local prices before large purchases, trim non-essential subscriptions, and plan ahead for seasonal spikes like holidays and school tuition.")
        fam_ar.append("تجنب ترك كل مدخراتك طويلة الأجل في صورة كاش فقط؛ قسّمها بأمان (مثل نصفها سيولة للطوارئ، وجزء في مخزن قيمة كالذهب، ومخزون شهر واحد إضافي كحد أقصى من السلع الجافة).")
        fam_ar.append("قارن الأسعار قبل المشتريات الكبيرة، وخطط مبكراً لمواسم الذروة مثل الأعياد والمدارس لتجنب ضغط اللحظة الأخيرة.")
    elif (unemp is not None and unemp >= 10.0) or cur_chronic >= 35.0:
        fam_en.append("Focus on building a 3-to-6 month emergency cash cushion before taking on new loans or installment debt.")
        fam_en.append("Track your essential monthly bills (food, rent, utilities) closely and keep flexible substitutes ready when imported goods jump in price.")
        fam_ar.append("ركّز على بناء صندوق طوارئ يغطي ٣ إلى ٦ أشهر من المصاريف الأساسية قبل الدخول في قروض أو أقساط جديدة.")
        fam_ar.append("تابع مصاريفك الأساسية شهرياً واحتفظ ببدائل محلية مرنة عند ارتفاع أسعار السلع المستوردة.")
    else:
        fam_en.append("Keep a steady emergency fund covering 3 to 6 months of expenses and avoid unnecessary high-interest debt.")
        fam_en.append("Watch global energy, shipping, and seasonal price shifts so temporary price bumps never catch your monthly budget off guard.")
        fam_ar.append("حافظ على صندوق طوارئ يغطي ٣ إلى ٦ أشهر من نفقاتك وتجنب الديون عالية الفائدة.")
        fam_ar.append("تابع تحركات الطاقة والشحن والمواسم السنوية حتى لا تفاجئك أي زيادة مؤقتة في الأسعار.")

    # 4. What Should Policymakers & Leaders Do? (clear priorities tied to real weaknesses)
    pol_en: List[str] = []
    pol_ar: List[str] = []
    if cpi_now is not None and cpi_now >= 12.0:
        pol_en.append("Prioritize bringing inflation down through steady monetary policy and removing supply bottlenecks on food and fuel.")
        pol_ar.append("إعطاء الأولوية لخفض التضخم عبر سياسة نقدية منضبطة وإزالة اختناقات إمدادات الغذاء والوقود.")
    if res_mo is not None and res_mo < 3.5:
        pol_en.append(f"Rebuild foreign currency savings above the 3-month safety line (currently near {res_mo:.1f} months) by boosting exports, tourism, and productive investment.")
        pol_ar.append(f"رفع احتياطي النقد الأجنبي فوق خط الأمان البالغ ٣ أشهر واردات (حالياً نحو {res_mo:.1f} شهر) عبر دعم التصدير والسياحة والاستثمار المنتج.")
    if debt is not None and debt >= (115.0 if is_adv else 65.0):
        pol_en.append("Ease debt pressure by curbing non-essential borrowing, lengthening repayment timelines, and directing support specifically to lower-income families.")
        pol_ar.append("تخفيف عبء الدين عبر ترشيد الاقتراض غير الضروري وتوجيه الدعم مباشرةً للأسر الأكثر احتياجاً.")
    if unemp is not None and unemp >= 10.0:
        pol_en.append("Support small businesses, vocational training, and reliable electricity/transport so private-sector jobs can grow faster.")
        pol_ar.append("دعم المشروعات الصغيرة والتدريب المهني واستقرار الطاقة والمواصلات لتسريع خلق فرص العمل.")
    if not pol_en:
        pol_en.append("Maintain strong import savings, diversify trade and energy supply routes, and keep public debt sustainable so the economy stays resilient against global shocks.")
        pol_ar.append("الحفاظ على احتياطيات قوية وتنويع سلاسل التوريد والطاقة وضبط الدين العام ليبقى الاقتصاد محصّناً أمام الصدمات العالمية.")

    return {
        "story_2000_2026_en": " ".join(s_en),
        "story_2000_2026_ar": " ".join(s_ar),
        "facing_today_en": " ".join(f_en),
        "facing_today_ar": " ".join(f_ar),
        "what_to_do_families_en": " ".join(fam_en),
        "what_to_do_families_ar": " ".join(fam_ar),
        "what_to_do_policy_en": " ".join(pol_en[:3]),
        "what_to_do_policy_ar": " ".join(pol_ar[:3]),
    }


def _build_country_timeline(
    iso: str,
    series: Dict[int, Dict[str, Optional[float]]],
    yearly_scores: Dict[int, float],
    country_name: str,
) -> List[Dict[str, Any]]:
    """Extracts 4 to 7 clear, story-style turning points across 2000–2026 in plain EN & AR."""
    pretty = _pretty_country_name(country_name)
    pretty_ar = _pretty_country_name_ar(iso, country_name)
    events: Dict[int, Dict[str, Any]] = {}

    # 1. Documented protracted spells & historical political/security turning points
    for s_yr, e_yr, en, ar, _ in DOCUMENTED_PROTRACTED_SPELLS.get(iso, []):
        body_en = _lowercase_start_safely(en)
        clean_en = body_en + ("." if not body_en.endswith(".") else "")
        clean_ar = ar + ("." if not ar.endswith(".") else "")
        events[s_yr] = {
            "year": s_yr,
            "score": yearly_scores.get(s_yr, 0.0),
            "tag": "Turning Point",
            "title_en": f"In {s_yr}, {pretty} entered a challenging period marked by {clean_en}",
            "title_ar": f"في عام {s_yr}، دخلت {pretty_ar} مرحلة صعبة تميزت بـ{clean_ar}",
            "source": "Historical Economic & Security Record",
        }

    # 1b. Automatic World Bank Political-Stability Shock detection across ALL 207 economies
    # Captures revolutions, coups, wars & civil unrest automatically even when not manually listed
    best_pv_drop = (0.0, None)
    for y in range(2002, 2025):
        cur_pv = series[y].get("pv_est")
        prev_pv = series[y - 2].get("pv_est")
        if cur_pv is not None and prev_pv is not None:
            drop = prev_pv - cur_pv
            if drop >= 0.55 and cur_pv <= -0.55 and drop > best_pv_drop[0]:
                best_pv_drop = (drop, y)
    if best_pv_drop[1] is not None:
        py = best_pv_drop[1]
        if not any(abs(py - ey) <= 1 for ey in events):
            events[py] = {
                "year": py,
                "score": yearly_scores.get(py, 0.0),
                "tag": "Political & Security Shock",
                "title_en": f"Around {py}, political and security stability dropped sharply in {pretty}, disrupting business confidence, tourism, and household incomes.",
                "title_ar": f"قرابة عام {py}، تراجع الاستقرار السياسي والأمني بشكل حاد في {pretty_ar}، مما أثّر على ثقة الأعمال والسياحة ودخل الأسر.",
                "source": "World Bank Stability Index",
            }

    # 1c. Objective UCDP Peak Armed-Conflict Year detection (only adds years with >= 250 documented battle deaths)
    bd_peaks = [(series[y].get("battle_deaths") or 0.0, y) for y in range(2000, 2025)]
    if bd_peaks:
        max_bd, max_bd_y = max(bd_peaks)
        if max_bd >= 250.0 and not any(abs(max_bd_y - ey) <= 1 for ey in events):
            events[max_bd_y] = {
                "year": max_bd_y,
                "score": yearly_scores.get(max_bd_y, 0.0),
                "tag": "Security Escalation",
                "title_en": f"In {max_bd_y}, armed conflict intensified sharply in {pretty}, disrupting local livelihoods, trade routes, and everyday security.",
                "title_ar": f"في عام {max_bd_y}، تصاعدت المواجهات المسلحة بشدة في {pretty_ar}، مما أثّر على سبل العيش وحركة التجارة والأمن اليومي.",
                "source": "UCDP Conflict Record",
            }

    # 2. IMF Systemic Crisis onset years (first year of each distinct cluster)
    imf_yrs = sorted(y for (c, y) in IMF_HISTORICAL_CRISES if c == iso and 2000 <= y <= 2026)
    for y in imf_yrs:
        if (y - 1) not in imf_yrs and y not in events:
            s = series[y]
            bits_en, bits_ar = [], []
            if s["cpi"] is not None:
                bits_en.append(f"prices jumped {s['cpi']:.1f}%")
                bits_ar.append(f"ارتفعت الأسعار بنسبة {s['cpi']:.1f}%")
            if s["gdp_growth"] is not None:
                bits_en.append(f"the economy moved {s['gdp_growth']:+.1f}%")
                bits_ar.append(f"تغير نمو الاقتصاد بنسبة {s['gdp_growth']:+.1f}%")
            detail_en = f", as {' and '.join(bits_en)}" if bits_en else ""
            detail_ar = f" حيث {' و'.join(bits_ar)}" if bits_ar else ""
            events[y] = {
                "year": y,
                "score": yearly_scores.get(y, 0.0),
                "tag": "Major Crisis",
                "title_en": f"A serious financial or currency crisis hit {pretty}{detail_en}.",
                "title_ar": f"شهدت {pretty_ar} أزمة مالية أو نقدية كبرى{detail_ar}.",
                "source": "International Crisis Archive",
            }

    # 3. Peak inflation shock year (if CPI >= 12%)
    cpi_candidates = [(series[y]["cpi"], y) for y in range(2000, 2026) if series[y]["cpi"] is not None]
    if cpi_candidates:
        max_cpi, max_cpi_y = max(cpi_candidates)
        if max_cpi >= 12.0 and max_cpi_y not in events:
            events[max_cpi_y] = {
                "year": max_cpi_y,
                "score": yearly_scores.get(max_cpi_y, 0.0),
                "tag": "Highest Prices",
                "title_en": f"Prices rose at their fastest pace since 2000 ({max_cpi:.1f}% in a single year), stretching household budgets.",
                "title_ar": f"ارتفعت الأسعار بأسرع وتيرة منذ عام ٢٠٠٠ ({max_cpi:.1f}% خلال عام واحد)، مما ضغط على ميزانيات الأسر.",
                "source": "Official Price Records",
            }

    # 4. Worst GDP contraction year (if GDP <= -3%)
    gdp_candidates = [(series[y]["gdp_growth"], y) for y in range(2000, 2026) if series[y]["gdp_growth"] is not None]
    if gdp_candidates:
        min_gdp, min_gdp_y = min(gdp_candidates)
        if min_gdp <= -3.0 and min_gdp_y not in events:
            events[min_gdp_y] = {
                "year": min_gdp_y,
                "score": yearly_scores.get(min_gdp_y, 0.0),
                "tag": "Sharp Slowdown",
                "title_en": f"The economy suffered its deepest drop since 2000, shrinking by {abs(min_gdp):.1f}% and hurting jobs and incomes.",
                "title_ar": f"تعرض الاقتصاد لأقوى تراجع منذ عام ٢٠٠٠ بانكماش قدره {abs(min_gdp):.1f}%، مما أثر على الوظائف والدخول.",
                "source": "Official Growth Records",
            }

    # 5. Always include latest 2026 Outlook in plain everyday language
    s26 = series[2026]
    s25 = series[2025]
    cpi_now = s26["cpi"] if s26["cpi"] is not None else s25["cpi"]
    gdp_now = s26["gdp_growth"] if s26["gdp_growth"] is not None else s25["gdp_growth"]
    parts_en, parts_ar = [], []
    if gdp_now is not None:
        parts_en.append(f"the economy is expected to move around {gdp_now:+.1f}%")
        parts_ar.append(f"يُتوقع أن يسجل الاقتصاد نمواً بنحو {gdp_now:+.1f}%")
    if cpi_now is not None:
        parts_en.append(f"annual inflation is projected near {cpi_now:.1f}%")
        parts_ar.append(f"مع تضخم سنوي يقارب {cpi_now:.1f}%")
    if parts_en:
        events[2026] = {
            "year": 2026,
            "score": yearly_scores.get(2026, 0.0),
            "tag": "Where Things Stand",
            "title_en": f"In 2026, {' while '.join(parts_en)}.",
            "title_ar": f"في عام ٢٠٢٦، {'، '.join(parts_ar)}.",
            "source": "2026 Economic Outlook",
        }

    # Keep chronological order (up to 7 clearest chapters)
    ordered = [events[y] for y in sorted(events.keys())]
    if len(ordered) > 7:
        ordered = ordered[:3] + ordered[-4:]
    return ordered


_CHRONIC_CACHE: Optional[Dict[str, Any]] = None
_HISTORY_CACHE: Optional[Dict[str, Any]] = None


def load_chronic_dossiers(force_reload: bool = False) -> Dict[str, Any]:
    global _CHRONIC_CACHE
    if _CHRONIC_CACHE is not None and not force_reload:
        return _CHRONIC_CACHE
    if CHRONIC_OUT_PATH.exists():
        _CHRONIC_CACHE = json.loads(CHRONIC_OUT_PATH.read_text(encoding="utf-8"))
        return _CHRONIC_CACHE
    return {"metadata": {}, "countries": {}}


def load_globe_history_2000_2026(force_reload: bool = False) -> Dict[str, Any]:
    global _HISTORY_CACHE
    if _HISTORY_CACHE is not None and not force_reload:
        return _HISTORY_CACHE
    if HISTORY_OUT_PATH.exists():
        _HISTORY_CACHE = json.loads(HISTORY_OUT_PATH.read_text(encoding="utf-8"))
        return _HISTORY_CACHE
    return {"years": list(range(2000, 2027)), "by_year": {}}


if __name__ == "__main__":
    report = compute_all_chronic_hardship(force_imf_refresh=False)
    print(json.dumps(report, indent=2))
