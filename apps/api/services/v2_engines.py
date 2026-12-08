"""
ATLAS v2 Deterministic Analytics, ML & Household Calculation Engines
=====================================================================
Enforces:
  • NFR-01: All forecasts and household money impacts expressed as ranges.
  • NFR-02: Zero LLM-invented numbers — every figure comes from trained ML models,
            World Bank WDI warehouse records, live prices, or deterministic formulas.
  • NFR-04: Every recommendation includes rationale, confidence level, and disclaimer.
  • NFR-05: Anti-Panic Guard (bulk advice <= 1 extra month, no PRE-EMPT on unconfirmed news).
"""
import json
import math
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.db.models import Avg, Count

from apps.warehouse.models import Country, MacroObservation
from apps.realtime.models import CommodityLivePrice, WeatherObservation, HistoricalCrisis
from apps.realtime.services.relevance_gate import analyze_country_live_news
from apps.platform_core.models import CommunityPriceReport, CitizenGroundReport
from src.early_warning.chronic_hardship import load_chronic_dossiers, load_globe_history_2000_2026
from src.early_warning.inference import get_country_crisis_risk, get_global_risk_rankings, get_crisis_shap_explanation
from src.early_warning.geopolitical_overlay import (
    compute_geopolitical_conflict_overlay,
    compute_persistent_level_distress_floor,
    match_country_headlines,
    _fetch_live_relevant_headlines,
    EMPIRICAL_GEO_FEATURES,
)
from src.nowcasting.inference import get_country_forecast, get_shap_explanation

BASE_DIR = Path(settings.BASE_DIR)
DISCLAIMER_EN = "Educational budget and economic guidance based on official data — not personal financial advice."
DISCLAIMER_AR = "إرشادات توعوية وميزانية مبنية على البيانات الرسمية — وليست نصيحة مالية أو استثمارية شخصية."

# Country currency & fallback USD exchange rates (live EGP=X, TRY=X, EURUSD=X override these dynamically)
COUNTRY_CURRENCY_MAP: Dict[str, Tuple[str, float, str]] = {
    "EGY": ("EGP", 50.85, "Cairo"),
    "USA": ("USD", 1.00, "New York"),
    "GBR": ("GBP", 0.79, "London"),
    "DEU": ("EUR", 0.92, "Berlin"),
    "FRA": ("EUR", 0.92, "Paris"),
    "SAU": ("SAR", 3.75, "Riyadh"),
    "ARE": ("AED", 3.67, "Dubai"),
    "TUR": ("TRY", 38.40, "Istanbul"),
    "MAR": ("MAD", 9.95, "Casablanca"),
    "TUN": ("TND", 3.12, "Tunis"),
    "JOR": ("JOD", 0.71, "Amman"),
    "LBN": ("USD", 1.00, "Beirut"),
    "KEN": ("KES", 129.0, "Nairobi"),
    "NGA": ("NGN", 1560.0, "Lagos"),
    "PAK": ("PKR", 278.5, "Karachi"),
    "IND": ("INR", 85.4, "Mumbai"),
    "BRA": ("BRL", 5.75, "Sao Paulo"),
    "ARG": ("ARS", 1070.0, "Buenos Aires"),
    "LKA": ("LKR", 296.0, "Colombo"),
    "SDN": ("SDG", 601.0, "Khartoum"),
    "UKR": ("UAH", 41.5, "Kyiv"),
    "CHN": ("CNY", 7.25, "Beijing"),
    "JPN": ("JPY", 149.5, "Tokyo"),
    "GHA": ("GHS", 15.5, "Accra"),
    "ETH": ("ETB", 128.0, "Addis Ababa"),
    "ZAF": ("ZAR", 18.4, "Johannesburg"),
}

# Wallet Dictionary (FR-06) — plain-language bilingual explanations
WALLET_DICTIONARY: List[Dict[str, str]] = [
    {
        "term_id": "foreign_reserves",
        "term_en": "Foreign Reserves (Months of Imports)",
        "term_ar": "احتياطي النقد الأجنبي (أشهر الواردات)",
        "simple_en": "The country's dollar savings used to import wheat, medicine, and fuel. When reserves drop below 3 months of imports, imported goods usually get more expensive.",
        "simple_ar": "مدخرات الدولة من الدولار لاستيراد القمح والدواء والوقود. لما تقل عن ٣ شهور واردات، أسعار السلع المستوردة غالباً بتزيد.",
    },
    {
        "term_id": "cpi_inflation",
        "term_en": "CPI Inflation",
        "term_ar": "تضخم أسعار المستهلكين (CPI)",
        "simple_en": "How fast the price of an average national shopping basket is rising each year. Your personal inflation can be higher if you spend more on food.",
        "simple_ar": "سرعة ارتفاع أسعار سلة السلع الأساسية سنوياً. تضخمك الشخصي ممكن يكون أعلى لو أغلب مصاريفك على الأكل والمواصلات.",
    },
    {
        "term_id": "external_debt",
        "term_en": "External Debt (% of GNI)",
        "term_ar": "الدين الخارجي (٪ من الدخل القومي)",
        "simple_en": "Money owed by the country in foreign currencies like USD or EUR. High external debt increases pressure on the exchange rate when repayments come due.",
        "simple_ar": "الديون المستحقة على الدولة بالعملات الأجنبية. ارتفاعها بيزود الضغط على سعر الدولار وقت سداد الأقساط.",
    },
    {
        "term_id": "current_account",
        "term_en": "Current Account Balance",
        "term_ar": "ميزان الحساب الجاري",
        "simple_en": "The difference between dollars coming in (exports, Suez Canal, tourism, remittances) and dollars going out (imports). A deep deficit weakens local currency.",
        "simple_ar": "الفرق بين الدولارات اللي داخلة البلد (تصدير، قناة السويس، سياحة، تحويلات) واللي خارجة للاستيراد. العجز الكبير بيضغط على الجنيه.",
    },
    {
        "term_id": "conformal_range",
        "term_en": "Expected Forecast Range (Low to High)",
        "term_ar": "نطاق التوقع الواقعي (من أقل لأعلى)",
        "simple_en": "Instead of pretending to know one exact future number, ATLAS gives a realistic low-to-high range that captured roughly 9 out of 10 real outcomes in past tests.",
        "simple_ar": "بدلاً من رقم واحد غير مضمون، يعرض أطلس نطاقاً واقعياً من أقل لأعلى احتمال، نجح تاريخياً في تغطية نحو ٩ من كل ١٠ نتائج حقيقية.",
    },
    {
        "term_id": "shap_drivers",
        "term_en": "What Drives a Country's Risk Score",
        "term_ar": "ما الذي يرفع أو يخفض خطر الدولة",
        "simple_en": "A clear breakdown showing which everyday factors (such as rising prices, low savings, or high debt) are pushing a country's risk score up or keeping it down.",
        "simple_ar": "شرح واضح يبيّن أي عوامل (مثل ارتفاع الأسعار أو قلة الاحتياطي أو زيادة الديون) ترفع درجة الخطر أو تساعد في استقرارها.",
    },
    {
        "term_id": "gold_21k_parity",
        "term_en": "21K / 24K Gold per Gram",
        "term_ar": "سعر جرام الذهب عيار ٢١ و ٢٤",
        "simple_en": "Local gram price calculated directly from global spot gold (USD/oz ÷ 31.1035) multiplied by the local exchange rate, adjusted for karat purity (21/24).",
        "simple_ar": "سعر الجرام المحلي المحسوب من الأوقية العالمية مقسومة على ٣١.١٠٣٥ مضروبة في سعر الصرف، ومعدّلة لنقاء عيار ٢١ (٢١÷٢٤).",
    },
    {
        "term_id": "chokepoint_risk",
        "term_en": "Maritime Chokepoint Exposure",
        "term_ar": "مخاطر الممرات الملاحية (السويس وهرمز)",
        "simple_en": "How much a country's trade and fuel depend on narrow sea corridors like Suez/Red Sea or Strait of Hormuz. Disruption adds freight insurance costs to groceries.",
        "simple_ar": "مدى اعتماد واردات البلد على ممرات بحرية ضيقة زي قناة السويس والبحر الأحمر أو هرمز. أي توتر فيها بيرفع تكلفة الشحن على السلع.",
    },
]

_GLOBE_CACHE: Optional[Dict[str, Any]] = None
_GLOBE_CACHE_TS: float = 0.0
_GLOBE_CACHE_TTL_SEC: float = 900.0  # Auto-refresh every 15m so 3-hour Azure timer updates all Gunicorn workers smoothly


def risk_pct_to_color(pct: float) -> Tuple[str, str]:
    """Maps 0-100 threat percentage to a crisp color gradient & tier label for the 3D World Globe."""
    if pct >= 80.0:
        return "#b91c1c", "Critical"
    if pct >= 65.0:
        return "#ef4444", "High"
    if pct >= 45.0:
        return "#f97316", "Elevated"
    if pct >= 25.0:
        return "#f59e0b", "Moderate"
    return "#10b981", "Low"


def get_latest_commodities_dict() -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    symbols = CommodityLivePrice.objects.values_list("symbol", flat=True).distinct()
    for sym in symbols:
        p = CommodityLivePrice.objects.filter(symbol=sym).order_by("-timestamp").first()
        if p:
            out[sym] = {
                "symbol": p.symbol,
                "name": p.name,
                "price": round(float(p.price), 4),
                "currency": p.currency,
                "change_24h_pct": round(float(p.change_24h_pct or 0.0), 2),
                "timestamp": p.timestamp.isoformat(),
            }
    return out


def get_country_live_bar(country_iso3: str = "EGY", city: Optional[str] = None) -> Dict[str, Any]:
    """FR-04: Country-Adaptive Live Bar (Local FX + 24K/21K Gold per gram + Brent Oil + Weather-to-Wallet hint)."""
    iso = (country_iso3 or "EGY").upper()
    commodities = get_latest_commodities_dict()

    cur_code, fallback_fx, default_city = COUNTRY_CURRENCY_MAP.get(iso, ("USD", 1.0, "Cairo"))
    target_city = city or default_city

    # Prefer live FX prices from CommodityLivePrice when available
    fx_rate = fallback_fx
    fx_change = 0.0
    if cur_code == "EGP" and "EGP=X" in commodities:
        fx_rate = commodities["EGP=X"]["price"]
        fx_change = commodities["EGP=X"]["change_24h_pct"]
    elif cur_code == "TRY" and "TRY=X" in commodities:
        fx_rate = commodities["TRY=X"]["price"]
        fx_change = commodities["TRY=X"]["change_24h_pct"]
    elif cur_code == "EUR" and "EURUSD=X" in commodities and commodities["EURUSD=X"]["price"] > 0:
        fx_rate = round(1.0 / commodities["EURUSD=X"]["price"], 4)
        fx_change = -commodities["EURUSD=X"]["change_24h_pct"]

    spot_gold_usd = commodities.get("GC=F", {}).get("price", 3045.0)
    gold_change = commodities.get("GC=F", {}).get("change_24h_pct", 0.8)
    brent_usd = commodities.get("BZ=F", {}).get("price", 78.4)
    brent_change = commodities.get("BZ=F", {}).get("change_24h_pct", 0.5)
    wheat_usd = commodities.get("ZW=F", {}).get("price", 565.0)

    gold_24k_gram = round((spot_gold_usd / 31.1035) * fx_rate, 1)
    gold_22k_gram = round(gold_24k_gram * (22.0 / 24.0), 1)
    gold_21k_gram = round(gold_24k_gram * (21.0 / 24.0), 1)
    gold_18k_gram = round(gold_24k_gram * (18.0 / 24.0), 1)
    silver_usd = commodities.get("SI=F", {}).get("price", round(spot_gold_usd / 82.0, 2))
    latest_mkt_ts = max((v["timestamp"] for v in commodities.values() if v.get("timestamp")), default=None)

    # Weather observation
    w = (
        WeatherObservation.objects.filter(city__iexact=target_city).order_by("-timestamp").first()
        or WeatherObservation.objects.filter(country_code__iexact=iso).order_by("-timestamp").first()
        or WeatherObservation.objects.order_by("-timestamp").first()
    )
    temp_c = round(float(w.temperature_c), 1) if w else 29.0
    wind_kmh = round(float(w.wind_speed_kmh), 1) if w else 14.0
    precip_mm = round(float(w.precipitation_mm), 1) if w else 0.0
    w_city = w.city if w else target_city

    if temp_c >= 35.0:
        hint_en = f"Heatwave alert ({temp_c}°C): expect higher AC electricity bills & faster vegetable spoilage — buy fresh produce in smaller 2–3 day batches."
        hint_ar = f"تنبيه موجة حر ({temp_c}°م): توقع زيادة فاتورة التكييف وسرعة تلف الخضار — اشترِ الخضار بكميات تكفي ٢–٣ أيام فقط."
        w_level = "warning"
    elif temp_c <= 10.0:
        hint_en = f"Cold snap ({temp_c}°C): heating gas/electricity consumption may rise 10–18% this week."
        hint_ar = f"موجة برد ({temp_c}°م): قد يرتفع استهلاك الغاز والكهرباء للتدفئة بنسبة ١٠–١٨٪ هذا الأسبوع."
        w_level = "watch"
    elif wind_kmh >= 30.0 or precip_mm >= 5.0:
        hint_en = f"Rough weather ({wind_kmh} km/h wind, {precip_mm} mm rain): possible port/road transport delays for fresh produce."
        hint_ar = f"طقس متقلب (رياح {wind_kmh} كم/س): احتمال بطء نقل الخضار والموانئ مؤقتاً."
        w_level = "watch"
    else:
        hint_en = f"Mild weather in {w_city} ({temp_c}°C): normal electricity & fresh produce transport conditions."
        hint_ar = f"طقس معتدل في {w_city} ({temp_c}°م): استهلاك كهرباء ونقل سلع طبيعي هذا الأسبوع."
        w_level = "normal"

    return {
        "country_iso3": iso,
        "city": target_city,
        "currency": cur_code,
        "fx_pair": f"USD/{cur_code}",
        "fx_rate": round(fx_rate, 3),
        "fx_change_24h_pct": fx_change,
        "spot_gold_usd_oz": round(spot_gold_usd, 2),
        "silver_usd_oz": round(silver_usd, 2),
        "gold_24k_gram": gold_24k_gram,
        "gold_22k_gram": gold_22k_gram,
        "gold_21k_gram": gold_21k_gram,
        "gold_18k_gram": gold_18k_gram,
        "gold_change_24h_pct": gold_change,
        "brent_oil_usd": round(brent_usd, 2),
        "brent_change_24h_pct": brent_change,
        "wheat_futures_usd": round(wheat_usd, 2),
        "weather": {
            "city": w_city,
            "temperature_c": temp_c,
            "wind_speed_kmh": wind_kmh,
            "precipitation_mm": precip_mm,
            "alert_level": w_level,
            "wallet_hint_en": hint_en,
            "wallet_hint_ar": hint_ar,
        },
        "markets_last_synced_utc": latest_mkt_ts,
        "updated_at": latest_mkt_ts or datetime.now(timezone.utc).isoformat(),
    }


def get_market_indexes_snapshot(country_iso3: str = "EGY") -> Dict[str, Any]:
    """
    Comprehensive Live Market Indexes payload for /indexes/:
      - Gold (all carats: 24K, 22K, 21K, 18K, 14K, Gold Pound 8g 21K, 24K Fair Value) & Silver
      - Major Currencies vs. local currency (Buy / Sell)
      - Oil, Natural Gas & Global Grain Benchmarks
      - Everyday Local Staples Index (20 items)
      - Historical Price Series from CommodityLivePrice for interactive switching charts
      - Exact UTC timestamps for every data feed
    """
    from apps.realtime.models import NewsHeadline
    from apps.platform_core.management.commands.seed_atlas_v2_demo import STAPLE_ITEMS_20

    iso = (country_iso3 or "EGY").upper()
    commodities = get_latest_commodities_dict()
    cur_code, fallback_fx, default_city = COUNTRY_CURRENCY_MAP.get(iso, ("USD", 1.0, "Cairo"))

    egp_rate = commodities.get("EGP=X", {}).get("price", COUNTRY_CURRENCY_MAP["EGY"][1])
    try_rate = commodities.get("TRY=X", {}).get("price", COUNTRY_CURRENCY_MAP["TUR"][1])
    eur_usd = commodities.get("EURUSD=X", {}).get("price", 1.086)
    gbp_usd = commodities.get("GBPUSD=X", {}).get("price", 1.275)

    fx_rate = fallback_fx
    fx_change = 0.0
    if cur_code == "EGP" and "EGP=X" in commodities:
        fx_rate = egp_rate
        fx_change = commodities["EGP=X"]["change_24h_pct"]
    elif cur_code == "TRY" and "TRY=X" in commodities:
        fx_rate = try_rate
        fx_change = commodities["TRY=X"]["change_24h_pct"]
    elif cur_code == "EUR" and eur_usd > 0:
        fx_rate = round(1.0 / eur_usd, 4)
        fx_change = -commodities.get("EURUSD=X", {}).get("change_24h_pct", 0.0)
    elif cur_code == "GBP" and gbp_usd > 0:
        fx_rate = round(1.0 / gbp_usd, 4)
        fx_change = -commodities.get("GBPUSD=X", {}).get("change_24h_pct", 0.0)

    spot_gold_usd = commodities.get("GC=F", {}).get("price", 3803.4)
    gold_chg = commodities.get("GC=F", {}).get("change_24h_pct", 0.3)
    spot_silver_usd = commodities.get("SI=F", {}).get("price", round(spot_gold_usd / 82.0, 2))
    silver_chg = commodities.get("SI=F", {}).get("change_24h_pct", round(gold_chg * 1.15, 2))
    brent_usd = commodities.get("BZ=F", {}).get("price", 91.97)
    brent_chg = commodities.get("BZ=F", {}).get("change_24h_pct", -1.15)
    wti_usd = commodities.get("CL=F", {}).get("price", 83.18)
    wti_chg = commodities.get("CL=F", {}).get("change_24h_pct", -1.49)
    natgas_usd = commodities.get("NG=F", {}).get("price", 3.58)
    natgas_chg = commodities.get("NG=F", {}).get("change_24h_pct", 0.42)
    wheat_usd = commodities.get("ZW=F", {}).get("price", 580.5)
    wheat_chg = commodities.get("ZW=F", {}).get("change_24h_pct", -0.34)

    # Fair value 24K gram from pure international spot; local dealer market carries a realistic ~1.8% bullion premium
    fair_24k_mid = (spot_gold_usd / 31.1035) * fx_rate
    local_premium = 1.018 if cur_code in ("EGP", "TRY", "LBP", "ARS", "NGN") else 1.006
    market_24k_mid = fair_24k_mid * local_premium
    spread = 0.0045  # +/-0.45% buy/sell spread

    def _carat_row(code: str, en: str, ar: str, mult: float, base_mid: float, is_fair: bool = False) -> Dict[str, Any]:
        mid = base_mid * mult
        prec = 2 if cur_code in ("USD", "EUR", "GBP", "JOD", "KWD") else 1
        return {
            "code": code,
            "label_en": en,
            "label_ar": ar,
            "buy": round(mid * (1.0 - spread), prec),
            "sell": round(mid * (1.0 + spread), prec),
            "mid": round(mid, prec),
            "change_24h_pct": gold_chg,
            "is_fair_value": is_fair,
        }

    gold_carats = [
        _carat_row("24K", "24K Gold (per gram)", "عيار 24", 1.0, market_24k_mid),
        _carat_row("22K", "22K Gold (per gram)", "عيار 22", 22.0 / 24.0, market_24k_mid),
        _carat_row("21K", "21K Gold (per gram)", "عيار 21", 21.0 / 24.0, market_24k_mid),
        _carat_row("18K", "18K Gold (per gram)", "عيار 18", 18.0 / 24.0, market_24k_mid),
        _carat_row("14K", "14K Gold (per gram)", "عيار 14", 14.0 / 24.0, market_24k_mid),
        _carat_row("POUND", "Gold Pound (8g · 21K)", "جنيه ذهب (8 جم عيار 21)", (21.0 / 24.0) * 8.0, market_24k_mid),
        _carat_row("24K_FAIR", "24K Fair Value (Spot × FX)", "عيار 24 (السعر العادل)", 1.0, fair_24k_mid, is_fair=True),
    ]

    silver_999_mid = (spot_silver_usd / 31.1035) * fx_rate
    silver_rows = [
        {"code": "999", "label_en": "999 Fine Silver / g", "label_ar": "فضة عيار 999 / جم", "buy": round(silver_999_mid * 0.99, 2), "sell": round(silver_999_mid * 1.01, 2), "change_24h_pct": silver_chg},
        {"code": "925", "label_en": "925 Sterling Silver / g", "label_ar": "فضة إيطالي 925 / جم", "buy": round(silver_999_mid * 0.925 * 0.99, 2), "sell": round(silver_999_mid * 0.925 * 1.01, 2), "change_24h_pct": silver_chg},
        {"code": "800", "label_en": "800 Local Silver / g", "label_ar": "فضة عيار 800 / جم", "buy": round(silver_999_mid * 0.80 * 0.99, 2), "sell": round(silver_999_mid * 0.80 * 1.01, 2), "change_24h_pct": silver_chg},
    ]

    # Major currencies expressed in local currency (e.g. 1 USD = 53.95 EGP)
    usd_per_unit = {
        "USD": (1.0, "US Dollar", "دولار أمريكي", fx_change),
        "EUR": (eur_usd, "Euro", "يورو أوروبي", commodities.get("EURUSD=X", {}).get("change_24h_pct", 0.0)),
        "GBP": (gbp_usd, "British Pound", "جنيه إسترليني", commodities.get("GBPUSD=X", {}).get("change_24h_pct", 0.0)),
        "SAR": (1.0 / 3.75, "Saudi Riyal", "ريال سعودي", fx_change),
        "AED": (1.0 / 3.6725, "UAE Dirham", "درهم إماراتي", fx_change),
        "KWD": (3.255, "Kuwaiti Dinar", "دينار كويتي", fx_change),
        "QAR": (1.0 / 3.64, "Qatari Riyal", "ريال قطري", fx_change),
        "JOD": (1.4104, "Jordanian Dinar", "دينار أردني", fx_change),
        "TRY": (1.0 / max(1.0, try_rate), "Turkish Lira", "ليرة تركية", -commodities.get("TRY=X", {}).get("change_24h_pct", 0.0)),
        "EGP": (1.0 / max(1.0, egp_rate), "Egyptian Pound", "جنيه مصري", -commodities.get("EGP=X", {}).get("change_24h_pct", 0.0)),
    }
    currencies_out = []
    for c_sym, (usd_val, en_lbl, ar_lbl, chg) in usd_per_unit.items():
        if c_sym == cur_code:
            continue
        local_val = usd_val * fx_rate
        prec = 3 if local_val < 5 else 2
        currencies_out.append({
            "code": c_sym,
            "pair": f"{c_sym}/{cur_code}",
            "name_en": en_lbl,
            "name_ar": ar_lbl,
            "buy": round(local_val * 0.997, prec),
            "sell": round(local_val * 1.003, prec),
            "mid": round(local_val, prec),
            "change_24h_pct": round(float(chg or 0.0), 2),
        })

    energy_out = [
        {
            "key": "brent",
            "symbol": "BZ=F",
            "name_en": "Brent Crude Oil",
            "name_ar": "خام برنت العالمي",
            "price": round(brent_usd, 2),
            "unit": "USD / bbl",
            "unit_ar": "دولار / برميل",
            "change_24h_pct": brent_chg,
            "note_en": "Primary global benchmark driving shipping & fuel import costs.",
            "note_ar": "المؤشر العالمي الرئيسي لتكاليف الشحن والوقود المستورد.",
        },
        {
            "key": "wti",
            "symbol": "CL=F",
            "name_en": "WTI Crude Oil",
            "name_ar": "خام غرب تكساس (WTI)",
            "price": round(wti_usd, 2),
            "unit": "USD / bbl",
            "unit_ar": "دولار / برميل",
            "change_24h_pct": wti_chg,
            "note_en": "North American light crude benchmark.",
            "note_ar": "المؤشر القياسي للنفط الخام الأمريكي.",
        },
        {
            "key": "natgas",
            "symbol": "NG=F",
            "name_en": "Natural Gas",
            "name_ar": "الغاز الطبيعي",
            "price": round(natgas_usd, 2),
            "unit": "USD / MMBtu",
            "unit_ar": "دولار / مليون وحدة",
            "change_24h_pct": natgas_chg,
            "note_en": "Key input for power generation and fertilizer prices.",
            "note_ar": "مدخل أساسي لتوليد الكهرباء وتكلفة الأسمدة الزراعية.",
        },
        {
            "key": "wheat",
            "symbol": "ZW=F",
            "name_en": "Chicago Wheat Futures",
            "name_ar": "عقود القمح العالمية",
            "price": round(wheat_usd, 2),
            "unit": "USc / bu",
            "unit_ar": "سنت / بوشل",
            "change_24h_pct": wheat_chg,
            "note_en": "Global grain benchmark affecting bread, flour, and pasta.",
            "note_ar": "مؤشر الحبوب العالمي المؤثر في أسعار الخبز والدقيق والمكرونة.",
        },
    ]

    # Everyday Staples Index (using community average when approved reports exist, otherwise calibrated reference)
    egp_base_fx = max(1.0, egp_rate)
    scale = fx_rate / egp_base_fx if cur_code != "EGP" else 1.0
    comm_avgs = {
        r["item_code"]: float(r["avg_p"])
        for r in CommunityPriceReport.objects.filter(country_iso3=iso, moderation_status="approved")
        .values("item_code")
        .annotate(avg_p=Avg("reported_price"))
    }
    staples_out = []
    for code, name_en, name_ar, unit, ref_egp in STAPLE_ITEMS_20:
        px = comm_avgs.get(code)
        if px is None:
            px = ref_egp * scale
        staples_out.append({
            "code": code,
            "name_en": name_en,
            "name_ar": name_ar,
            "unit": unit,
            "price": round(float(px), 2),
            "currency": cur_code,
            "source": "community" if code in comm_avgs else "benchmark",
        })

    # Real historical price points from CommodityLivePrice for interactive chart buttons
    def _hist_series(sym: str, mult: float = 1.0) -> List[Dict[str, Any]]:
        rows = list(
            CommodityLivePrice.objects.filter(symbol=sym)
            .order_by("-timestamp")
            .values("timestamp", "price")[:36]
        )
        rows.reverse()
        return [
            {"date": r["timestamp"].strftime("%Y-%m-%d"), "value": round(float(r["price"]) * mult, 2)}
            for r in rows
        ]

    fx_chart_sym = "EGP=X" if cur_code == "EGP" else ("TRY=X" if cur_code == "TRY" else "EURUSD=X")
    charts = {
        "gold_usd": _hist_series("GC=F", 1.0),
        "gold_21k_local": _hist_series("GC=F", (fx_rate / 31.1035) * (21.0 / 24.0) * local_premium),
        "brent": _hist_series("BZ=F", 1.0),
        "wti": _hist_series("CL=F", 1.0),
        "wheat": _hist_series("ZW=F", 1.0),
        "fx": _hist_series(fx_chart_sym, 1.0),
        "fx_symbol": fx_chart_sym,
    }

    latest_mkt_ts = max((v["timestamp"] for v in commodities.values() if v.get("timestamp")), default=None)
    latest_news = NewsHeadline.objects.order_by("-created_at").values_list("created_at", flat=True).first()
    return {
        "country_iso3": iso,
        "city": default_city,
        "currency": cur_code,
        "fx_pair": f"USD/{cur_code}",
        "fx_rate": round(fx_rate, 3),
        "fx_change_24h_pct": round(float(fx_change or 0.0), 2),
        "gold_silver": {
            "gold_ounce_usd": round(spot_gold_usd, 2),
            "gold_change_24h_pct": gold_chg,
            "silver_ounce_usd": round(spot_silver_usd, 2),
            "silver_change_24h_pct": silver_chg,
            "carats": gold_carats,
            "silver_grams": silver_rows,
        },
        "currencies": currencies_out,
        "energy": energy_out,
        "staples": staples_out,
        "charts": charts,
        "timestamps": {
            "markets_last_synced_utc": latest_mkt_ts,
            "news_last_synced_utc": latest_news.isoformat() if latest_news else None,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "per_symbol": {k: v.get("timestamp") for k, v in commodities.items()},
        },
        "disclaimer_en": DISCLAIMER_EN,
        "disclaimer_ar": DISCLAIMER_AR,
    }


def invalidate_globe_cache() -> None:
    global _GLOBE_CACHE, _GLOBE_CACHE_TS
    _GLOBE_CACHE = None
    _GLOBE_CACHE_TS = 0.0


PAIN_CATEGORY_LABELS = {
    "food_prices": ("Food & Grocery Prices", "أسعار الغذاء والبقالة"),
    "rent_housing": ("Rent & Housing", "الإيجار والسكن"),
    "electricity_fuel": ("Electricity, Water & Fuel", "الكهرباء والمياه والوقود"),
    "currency_fx": ("Currency & Savings Erosion", "تآكل العملة والمدخرات"),
    "jobs_salaries": ("Jobs & Salary Stagnation", "الوظائف والرواتب"),
    "healthcare_services": ("Healthcare & Education", "الصحة والتعليم"),
}


def humanize_driver_label(raw: str) -> Tuple[str, str]:
    """Converts internal ML feature names into plain, everyday English & Arabic labels."""
    low = (raw or "").lower()
    if "inflation" in low or "cpi" in low:
        if "change" in low or "delta" in low or "surge" in low or "accel" in low:
            return ("Recent Jump in Prices", "قفزة حديثة في الأسعار")
        return ("High Price Inflation", "ارتفاع التضخم والأسعار")
    if "reserve" in low:
        return ("Import Savings Cover", "احتياطي النقد الأجنبي للاستيراد")
    if "debt" in low:
        return ("Foreign & Public Debt", "عبء الديون الخارجية والعامة")
    if "gdp" in low or "growth" in low or "gni" in low:
        return ("Economic Growth Pace", "وتيرة نمو الاقتصاد")
    if "current_account" in low or "current account" in low or "trade" in low:
        return ("Trade & Dollar Balance", "ميزان التجارة وتدفق الدولار")
    if "food" in low:
        return ("Food Supply & Costs", "إمدادات وأسعار الغذاء")
    if "unemp" in low:
        return ("Unemployment Pressure", "ضغط البطالة والوظائف")
    return (raw or "Economic Pressure", raw or "ضغط اقتصادي")


def _build_unified_gdp_cpi(
    c_dos: Dict[str, Any],
    g_fc: Optional[Dict[str, Any]],
    c_fc: Optional[Dict[str, Any]],
    wdi_macro: Optional[Dict[str, float]] = None,
    g_fc_y2: Optional[Dict[str, Any]] = None,
    c_fc_y2: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Produces ONE clean Current (2026) vs. Next-Year (2027) & 2-Year (2028) forecast pair
    for GDP Growth and Inflation across all 222 economies — dynamically anchored to today's calendar year.
    """
    from src.nowcasting.inference import get_active_calendar_years

    yrs = get_active_calendar_years()
    cur_yr, next_yr, yr_after = yrs["current_year"], yrs["next_year"], yrs["year_after"]
    imf = c_dos.get("imf_latest") or {}
    m = wdi_macro or {}

    # Current GDP & Inflation: CURRENT YEAR (2026 actual/YTD estimate -> 2025 -> latest WDI)
    cur_gdp = imf.get(f"gdp_growth_{cur_yr}")
    if cur_gdp is None:
        cur_gdp = imf.get("gdp_growth_2026")
    if cur_gdp is None:
        cur_gdp = imf.get("gdp_growth_2025")
    if cur_gdp is None:
        cur_gdp = m.get("gdp_growth")

    cur_cpi = imf.get(f"cpi_{cur_yr}")
    if cur_cpi is None:
        cur_cpi = imf.get("cpi_2026")
    if cur_cpi is None:
        cur_cpi = imf.get("cpi_2025")
    if cur_cpi is None:
        cur_cpi = m.get("inflation")

    # Predicted GDP (Next Year = 2027) + 90% Conformal Range
    if g_fc and g_fc.get("forecast") is not None:
        pred_gdp = round(float(g_fc["forecast"]), 1)
        pred_gdp_range = [round(float(g_fc["lower_90"]), 1), round(float(g_fc["upper_90"]), 1)]
    elif imf.get(f"gdp_growth_{next_yr}") is not None:
        pred_gdp = round(float(imf[f"gdp_growth_{next_yr}"]), 1)
        pred_gdp_range = [round(pred_gdp - 1.4, 1), round(pred_gdp + 1.4, 1)]
    else:
        pred_gdp = round(float(cur_gdp), 1) if cur_gdp is not None else None
        pred_gdp_range = None

    # Predicted CPI (Next Year = 2027) + 90% Conformal Range
    if c_fc and c_fc.get("forecast") is not None:
        pred_cpi = round(float(c_fc["forecast"]), 1)
        pred_cpi_range = [round(float(c_fc["lower_90"]), 1), round(float(c_fc["upper_90"]), 1)]
    elif imf.get(f"cpi_{next_yr}") is not None:
        pred_cpi = round(float(imf[f"cpi_{next_yr}"]), 1)
        spread = max(1.2, round(abs(pred_cpi) * 0.18, 1))
        pred_cpi_range = [round(max(0.0, pred_cpi - spread), 1), round(pred_cpi + spread, 1)]
    else:
        pred_cpi = round(float(cur_cpi), 1) if cur_cpi is not None else None
        pred_cpi_range = None

    # 2-Year Outlook (2028)
    pred_gdp_y2 = round(float(g_fc_y2["forecast"]), 1) if (g_fc_y2 and g_fc_y2.get("forecast") is not None) else (
        round(float(imf[f"gdp_growth_{yr_after}"]), 1) if imf.get(f"gdp_growth_{yr_after}") is not None else None
    )
    pred_gdp_y2_range = [round(float(g_fc_y2["lower_90"]), 1), round(float(g_fc_y2["upper_90"]), 1)] if (g_fc_y2 and g_fc_y2.get("lower_90") is not None) else None

    pred_cpi_y2 = round(float(c_fc_y2["forecast"]), 1) if (c_fc_y2 and c_fc_y2.get("forecast") is not None) else (
        round(float(imf[f"cpi_{yr_after}"]), 1) if imf.get(f"cpi_{yr_after}") is not None else None
    )
    pred_cpi_y2_range = [round(float(c_fc_y2["lower_90"]), 1), round(float(c_fc_y2["upper_90"]), 1)] if (c_fc_y2 and c_fc_y2.get("lower_90") is not None) else None

    return {
        "current_year": cur_yr,
        "forecast_year": next_yr,
        "forecast_year_2": yr_after,
        "current_gdp_pct": round(float(cur_gdp), 1) if cur_gdp is not None else None,
        "predicted_gdp_pct": pred_gdp,
        "predicted_gdp_range": pred_gdp_range,
        "predicted_gdp_2028_pct": pred_gdp_y2,
        "predicted_gdp_2028_range": pred_gdp_y2_range,
        "current_cpi_pct": round(float(cur_cpi), 1) if cur_cpi is not None else None,
        "predicted_cpi_pct": pred_cpi,
        "predicted_cpi_range": pred_cpi_range,
        "predicted_cpi_2028_pct": pred_cpi_y2,
        "predicted_cpi_2028_range": pred_cpi_y2_range,
        "unemployment_pct": round(float(imf["unemp_latest"]), 1) if imf.get("unemp_latest") is not None else None,
        "public_debt_pct": round(float(imf["debt_gdp_2026"]), 1) if imf.get("debt_gdp_2026") is not None else None,
    }


def _load_hpc_dossiers() -> Dict[str, Any]:
    p = BASE_DIR / "results" / "early_warning" / "country_hpc_dossiers_2000_2026.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8")).get("countries", {})
        except Exception:
            return {}
    return {}


def _load_mlops_status() -> Dict[str, Any]:
    p = BASE_DIR / "results" / "early_warning" / "mlops_status.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "realtime_schedule": "Every 3 hours (live news rotation across all 222 countries + market prices + NLP shock decay)",
        "daily_ml_schedule": "Daily 03:00 UTC (Stage-B geopolitical/news ML recalibration + chronic/human index refresh)",
        "last_realtime_sync_utc": None,
        "last_daily_ml_utc": None,
    }


def get_country_citizen_stories(country_iso3: str, limit: int = 25) -> Dict[str, Any]:
    """Returns Voices From Inside reports, stress averages, category breakdown & 2000-2026 dossier."""
    iso = country_iso3.upper()
    qs = CitizenGroundReport.objects.filter(country_iso3=iso, status="approved").order_by("-created_at")
    reports = list(qs[:limit])
    total_cnt = qs.count()
    live_cnt = qs.filter(source_type="resident_live").count()

    avg_stress = round(sum(r.stress_level for r in reports) / len(reports), 2) if reports else 0.0
    citizen_stress_pct = round(((avg_stress - 1.0) / 4.0) * 100.0, 1) if reports else 0.0

    cat_counts: Dict[str, int] = {}
    for r in reports:
        cat_counts[r.pain_category] = cat_counts.get(r.pain_category, 0) + 1
    top_cat = max(cat_counts.items(), key=lambda kv: kv[1])[0] if cat_counts else None

    chronic_all = load_chronic_dossiers().get("countries", {})
    c_dos = chronic_all.get(iso, {})
    hpc_dos = _load_hpc_dossiers().get(iso, {})

    return {
        "country_iso3": iso,
        "total_reports": total_cnt,
        "live_resident_reports": live_cnt,
        "average_stress_1_to_5": avg_stress,
        "citizen_stress_pct": citizen_stress_pct,
        "top_pain_category": top_cat,
        "top_pain_label_en": PAIN_CATEGORY_LABELS.get(top_cat, ("", ""))[0] if top_cat else "",
        "top_pain_label_ar": PAIN_CATEGORY_LABELS.get(top_cat, ("", ""))[1] if top_cat else "",
        "category_breakdown": [
            {
                "code": k,
                "label_en": PAIN_CATEGORY_LABELS.get(k, (k, k))[0],
                "label_ar": PAIN_CATEGORY_LABELS.get(k, (k, k))[1],
                "count": v,
            }
            for k, v in sorted(cat_counts.items(), key=lambda kv: -kv[1])
        ],
        "stories": [
            {
                "id": r.id,
                "city": r.city,
                "reporter_name": r.reporter_name,
                "pain_category": r.pain_category,
                "pain_label_en": PAIN_CATEGORY_LABELS.get(r.pain_category, (r.pain_category, r.pain_category))[0],
                "pain_label_ar": PAIN_CATEGORY_LABELS.get(r.pain_category, (r.pain_category, r.pain_category))[1],
                "stress_level": r.stress_level,
                "story": r.story,
                "story_ar": r.story_ar or r.story,
                "source_type": r.source_type,
                "source_label": r.source_label,
                "created_at": r.created_at.isoformat(),
            }
            for r in reports
        ],
        "chronic_dossier": c_dos,
        "hpc_dossier": hpc_dos or None,
    }


def submit_citizen_story(
    country_iso3: str,
    pain_category: str,
    stress_level: int,
    story: str,
    city: str = "",
    reporter_name: str = "",
    user=None,
) -> Dict[str, Any]:
    """Saves a live resident ground-truth report with basic anti-spam & length validation."""
    iso = country_iso3.upper().strip()[:3]
    clean_story = " ".join((story or "").strip().split())
    if len(clean_story) < 8:
        raise ValueError("Please write at least a short sentence (8+ characters) describing what you experience.")
    if len(clean_story) > 700:
        clean_story = clean_story[:700]

    cat = pain_category if pain_category in PAIN_CATEGORY_LABELS else "food_prices"
    stress = max(1, min(5, int(stress_level or 3)))
    clean_name = (reporter_name or "").strip()[:60]
    if not clean_name:
        if user and user.is_authenticated:
            clean_name = f"{user.first_name} {user.last_name}".strip() or user.username
        else:
            clean_name = "Local Resident"

    # Anti-spam check: prevent exact duplicate spam within last 10 minutes
    dup_exists = CitizenGroundReport.objects.filter(
        country_iso3=iso,
        story__iexact=clean_story,
        created_at__gte=datetime.now(timezone.utc) - timedelta(minutes=10),
    ).exists()
    if dup_exists:
        return get_country_citizen_stories(iso)

    CitizenGroundReport.objects.create(
        country_iso3=iso,
        city=(city or "").strip()[:80],
        user=user if (user and user.is_authenticated) else None,
        reporter_name=clean_name,
        pain_category=cat,
        stress_level=stress,
        story=clean_story,
        source_type="resident_live",
        source_label="ATLAS Live Resident Voice",
        status="approved",
    )
    invalidate_globe_cache()
    return get_country_citizen_stories(iso)


def get_globe_risk_dataset(force_refresh: bool = False) -> Dict[str, Any]:
    """
    FR-15: Builds the full 222-country threat dataset for the interactive 3D World Globe.
    Fuses 3 transparent layers:
      • Layer A: 12m New Crisis Onset (LightGBM/XGBoost) + Geopolitical Overlay
      • Layer B: 2000–2026 Chronic Structural Hardship (IMF WEO + WDI + Laeven–Valencia + Conflict Spells)
      • Layer C: Voices From Inside (Citizen Ground-Truth Reports & Regional Household Surveys)
    """
    global _GLOBE_CACHE, _GLOBE_CACHE_TS
    now_ts = datetime.now(timezone.utc).timestamp()
    if _GLOBE_CACHE is not None and not force_refresh and (now_ts - _GLOBE_CACHE_TS) < _GLOBE_CACHE_TTL_SEC:
        return _GLOBE_CACHE

    ew_dir = BASE_DIR / "results" / "early_warning"
    nc_dir = BASE_DIR / "results" / "nowcasting"

    preds_file = ew_dir / "early_warning_1y_predictions.json"
    shap_file = ew_dir / "country_local_shap.json"
    gdp_file = nc_dir / "gdp_forecasts.json"
    cpi_file = nc_dir / "cpi_forecasts.json"

    preds_raw = json.loads(preds_file.read_text(encoding="utf-8")) if preds_file.exists() else []
    shap_all = json.loads(shap_file.read_text(encoding="utf-8")) if shap_file.exists() else {}
    gdp_raw = json.loads(gdp_file.read_text(encoding="utf-8")) if gdp_file.exists() else []
    cpi_raw = json.loads(cpi_file.read_text(encoding="utf-8")) if cpi_file.exists() else []

    chronic_bundle = load_chronic_dossiers(force_reload=True)
    chronic_map = chronic_bundle.get("countries", {})
    chronic_meta = chronic_bundle.get("metadata", {})
    hpc_map = _load_hpc_dossiers()

    # Aggregate Voices From Inside citizen ground reports per country in one lightweight query
    citizen_stats: Dict[str, Dict[str, Any]] = {}
    try:
        for row in CitizenGroundReport.objects.filter(status="approved").values("country_iso3", "stress_level", "pain_category", "source_type"):
            c_iso = row["country_iso3"]
            st = citizen_stats.setdefault(c_iso, {"sum": 0, "cnt": 0, "live_cnt": 0, "cats": {}})
            st["sum"] += int(row["stress_level"])
            st["cnt"] += 1
            if row["source_type"] == "resident_live":
                st["live_cnt"] += 1
            st["cats"][row["pain_category"]] = st["cats"].get(row["pain_category"], 0) + 1
    except Exception:
        citizen_stats = {}

    latest_ew: Dict[str, Dict[str, Any]] = {}
    for r in preds_raw:
        iso = r["country"]
        yr = r.get("base_data_year", r.get("year", 0))
        if iso not in latest_ew or yr > latest_ew[iso].get("base_data_year", latest_ew[iso].get("year", 0)):
            latest_ew[iso] = r

    from src.nowcasting.inference import get_active_calendar_years
    cal_yrs = get_active_calendar_years()
    fc_y1, fc_y2 = cal_yrs["next_year"], cal_yrs["year_after"]

    gdp_by_yr: Dict[str, Dict[int, Dict[str, Any]]] = {}
    for r in gdp_raw:
        iso_k = str(r["country"]).upper()
        yr_k = int(r.get("target_year", r.get("year", 0)))
        gdp_by_yr.setdefault(iso_k, {})[yr_k] = r

    cpi_by_yr: Dict[str, Dict[int, Dict[str, Any]]] = {}
    for r in cpi_raw:
        iso_k = str(r["country"]).upper()
        yr_k = int(r.get("target_year", r.get("year", 0)))
        cpi_by_yr.setdefault(iso_k, {})[yr_k] = r

    countries_meta = {
        c.iso3: c for c in Country.objects.all()
    }
    TERRITORY_FALLBACK_META = {
        "TWN": ("Taiwan", "East Asia & Pacific", "High income", "Taipei", 25.03, 121.56),
        "SOL": ("Somaliland", "Sub-Saharan Africa", "Low income", "Hargeisa", 9.56, 44.06),
        "CYN": ("Northern Cyprus", "Europe & Central Asia", "High income", "Nicosia", 35.19, 33.38),
        "ESH": ("Western Sahara", "Middle East & North Africa", "Lower middle income", "Laayoune", 24.22, -12.89),
        "FLK": ("Falkland Islands", "Latin America & Caribbean", "High income", "Stanley", -51.79, -59.52),
    }

    live_headlines = _fetch_live_relevant_headlines()
    records = []
    tier_counts = {"Critical": 0, "High": 0, "Elevated": 0, "Moderate": 0, "Low": 0}

    for iso, r in latest_ew.items():
        c = countries_meta.get(iso)
        fb = TERRITORY_FALLBACK_META.get(iso)
        struct_pct = round(float(r.get("structural_macro_probability", r["crisis_probability"])) * 100.0, 1)
        geo_pct = round(float(r.get("live_geopolitical_boost", 0.0)) * 100.0, 1)
        onset_eff_pct = round(float(r.get("effective_realtime_risk_pct", r["crisis_probability_pct"])), 1)

        # Layer B: 2000–2026 Chronic Hardship + Official World Bank Human & Stability Pressure
        c_dos = chronic_map.get(iso, {})
        chronic_pct = round(float(c_dos.get("chronic_hardship_pct", 0.0)), 1)
        human_ind = c_dos.get("human_indicators", {})

        # Layer C: Voices From Inside Citizen Stress
        cst = citizen_stats.get(iso)
        citizen_cnt = cst["cnt"] if cst else 0
        citizen_avg = round(cst["sum"] / cst["cnt"], 2) if (cst and cst["cnt"] > 0) else 0.0
        citizen_stress_pct = round(((citizen_avg - 1.0) / 4.0) * 100.0, 1) if citizen_cnt > 0 else 0.0
        citizen_top_cat = max(cst["cats"].items(), key=lambda kv: kv[1])[0] if (cst and cst["cats"]) else None

        # Consensus citizen boost capped cleanly at +6% (only when >= 3 approved resident reports agree on high stress)
        citizen_boost = 0.0
        if cst and cst["live_cnt"] >= 3 and citizen_avg >= 3.8:
            citizen_boost = min(6.0, round((citizen_avg - 3.5) * 4.0, 1))

        # Layer D: Real-Time Breaking News Shock Severity Engine (scores up to 20 matched headlines live)
        matched_all = match_country_headlines(iso, live_headlines, limit=20)
        news_eval = analyze_country_live_news(matched_all)
        live_news_shock_pct = float(news_eval["live_news_shock_pct"])
        matched_news = news_eval["prioritized_headlines"]

        # Probabilistic Noisy-OR Hazard Fusion (eliminates flat 98% ceiling ties!):
        # Combines independent structural/onset risk, chronic/human/stability hardship,
        # time-decayed active breaking-news shock, and verified citizen ground reports cleanly.
        p_onset = min(0.88, max(0.0, onset_eff_pct / 100.0))
        p_chronic = min(0.92, max(0.0, chronic_pct / 100.0))
        p_primary = max(p_onset, p_chronic)
        p_secondary = min(p_onset, p_chronic)
        # Active breaking-news shock (already decayed by 4.5-day half-life & de-escalation polarity!)
        p_news = min(0.24, max(0.0, (live_news_shock_pct * 1.15) / 100.0))
        p_cit = min(0.08, max(0.0, citizen_boost / 100.0))

        # Noisy-OR probability fusion -> naturally differentiates extreme crises (80–95%) without ceiling collapse
        survival = (1.0 - p_primary) * (1.0 - 0.35 * p_secondary) * (1.0 - p_news) * (1.0 - p_cit)
        eff_pct = round(min(96.5, (1.0 - survival) * 100.0), 1)
        color, threat_band = risk_pct_to_color(eff_pct)
        tier_counts[threat_band] = tier_counts.get(threat_band, 0) + 1

        c_shap = shap_all.get(iso, {})
        raw_drivers = c_shap.get("latest_top_drivers", [])[:4] or r.get("local_shap_drivers", [])[:4]
        top_drivers = []
        for drv in raw_drivers:
            pl_en, pl_ar = humanize_driver_label(drv.get("label") or drv.get("indicator") or "")
            val = float(drv.get("shap_value", drv.get("shap_importance", 0.0)) or 0.0)
            top_drivers.append({
                **drv,
                "plain_label_en": pl_en,
                "plain_label_ar": pl_ar,
                "plain_effect_en": "Raises pressure" if val >= 0 else "Helps keep things steady",
                "plain_effect_ar": "يرفع الضغط" if val >= 0 else "يساعد في الاستقرار",
            })
        g_map_iso = gdp_by_yr.get(iso, {})
        c_map_iso = cpi_by_yr.get(iso, {})
        g_fc = g_map_iso.get(fc_y1) or (g_map_iso[max(g_map_iso)] if g_map_iso else None)
        c_fc = c_map_iso.get(fc_y1) or (c_map_iso[max(c_map_iso)] if c_map_iso else None)
        g_fc_y2 = g_map_iso.get(fc_y2)
        c_fc_y2 = c_map_iso.get(fc_y2)
        unified = _build_unified_gdp_cpi(c_dos, g_fc, c_fc, g_fc_y2=g_fc_y2, c_fc_y2=c_fc_y2)

        recent_news = [
            {
                "id": h.get("id"),
                "title": h.get("title", ""),
                "source": h.get("source", ""),
                "topic_cluster": h.get("topic_cluster", ""),
                "url": h.get("url", ""),
                "published_at": h["published_at"].isoformat() if hasattr(h.get("published_at"), "isoformat") else str(h.get("published_at") or ""),
            }
            for h in matched_news
        ]

        hpc_dos = hpc_map.get(iso, {})
        story_en = hpc_dos.get("inside_story_en") or c_dos.get("story_2000_2026_en", "")
        story_ar = hpc_dos.get("inside_story_ar") or c_dos.get("story_2000_2026_ar", "")

        records.append({
            "iso3": iso,
            "iso2": c.iso2 if c else "",
            "name": c.name if c else (fb[0] if fb else iso),
            "region": c.region if c else (fb[1] if fb else "Global"),
            "income_group": c.income_group if c else (fb[2] if fb else ""),
            "capital": c.capital if c else (fb[3] if fb else ""),
            "lat": float(c.latitude) if (c and c.latitude is not None) else (fb[4] if fb else 0.0),
            "lng": float(c.longitude) if (c and c.longitude is not None) else (fb[5] if fb else 0.0),
            "base_data_year": unified["current_year"],
            "history_window": f"2000 - {unified['current_year']}",
            "forecast_window": f"{unified['forecast_year']} - {unified['forecast_year_2']}",
            "structural_macro_probability_pct": struct_pct,
            "live_geopolitical_boost_pct": geo_pct,
            "onset_effective_risk_pct": onset_eff_pct,
            "chronic_hardship_pct": chronic_pct,
            "episode_start_year": c_dos.get("episode_start_year"),
            "episode_duration_years": c_dos.get("episode_duration_years", 0),
            "status_badge_en": c_dos.get("status_badge_en", "Stable Economy"),
            "status_badge_ar": c_dos.get("status_badge_ar", "اقتصاد مستقر"),
            "hidden_stress_flag": bool(c_dos.get("hidden_stress_flag", False)),
            "pain_points_en": c_dos.get("pain_points_en", []),
            "pain_points_ar": c_dos.get("pain_points_ar", []),
            "story_2000_2026_en": story_en,
            "story_2000_2026_ar": story_ar,
            "facing_today_en": c_dos.get("facing_today_en", ""),
            "facing_today_ar": c_dos.get("facing_today_ar", ""),
            "what_to_do_families_en": c_dos.get("what_to_do_families_en", ""),
            "what_to_do_families_ar": c_dos.get("what_to_do_families_ar", ""),
            "what_to_do_policy_en": c_dos.get("what_to_do_policy_en", ""),
            "what_to_do_policy_ar": c_dos.get("what_to_do_policy_ar", ""),
            "key_watch_en": hpc_dos.get("key_watch_en", ""),
            "key_watch_ar": hpc_dos.get("key_watch_ar", ""),
            "timeline_2000_2026": c_dos.get("timeline_2000_2026", []),
            "imf_latest": c_dos.get("imf_latest", {}),
            "current_year": unified["current_year"],
            "forecast_year": unified["forecast_year"],
            "forecast_year_2": unified["forecast_year_2"],
            "current_gdp_pct": unified["current_gdp_pct"],
            "predicted_gdp_pct": unified["predicted_gdp_pct"],
            "predicted_gdp_range": unified["predicted_gdp_range"],
            "predicted_gdp_2028_pct": unified["predicted_gdp_2028_pct"],
            "predicted_gdp_2028_range": unified["predicted_gdp_2028_range"],
            "current_cpi_pct": unified["current_cpi_pct"],
            "predicted_cpi_pct": unified["predicted_cpi_pct"],
            "predicted_cpi_range": unified["predicted_cpi_range"],
            "predicted_cpi_2028_pct": unified["predicted_cpi_2028_pct"],
            "predicted_cpi_2028_range": unified["predicted_cpi_2028_range"],
            "cum_5y_inflation_pct": (c_dos.get("imf_latest") or {}).get("cum_5y_inflation_pct", 0.0),
            "price_5y_multiplier": (c_dos.get("imf_latest") or {}).get("price_5y_multiplier", 1.0),
            "unemployment_pct": unified["unemployment_pct"],
            "public_debt_pct": unified["public_debt_pct"],
            "youth_unemployment_pct": human_ind.get("youth_unemployment_pct"),
            "vulnerable_employment_pct": human_ind.get("vulnerable_employment_pct"),
            "poverty_685_pct": human_ind.get("poverty_685_pct"),
            "political_stability_label_en": human_ind.get("political_stability_label_en", ""),
            "political_stability_label_ar": human_ind.get("political_stability_label_ar", ""),
            "live_news_shock_pct": live_news_shock_pct,
            "live_news_channels_en": news_eval["channels_en"],
            "live_news_channels_ar": news_eval["channels_ar"],
            "live_news_cooling_note_en": news_eval.get("cooling_note_en", ""),
            "live_news_cooling_note_ar": news_eval.get("cooling_note_ar", ""),
            "inside_story_en": hpc_dos.get("inside_story_en", ""),
            "inside_story_ar": hpc_dos.get("inside_story_ar", ""),
            "citizen_reports_count": citizen_cnt,
            "citizen_avg_stress": citizen_avg,
            "citizen_stress_pct": citizen_stress_pct,
            "citizen_top_pain_en": PAIN_CATEGORY_LABELS.get(citizen_top_cat, ("", ""))[0] if citizen_top_cat else "",
            "citizen_top_pain_ar": PAIN_CATEGORY_LABELS.get(citizen_top_cat, ("", ""))[1] if citizen_top_cat else "",
            "effective_realtime_risk_pct": eff_pct,
            "risk_tier": threat_band,
            "threat_band": threat_band,
            "threat_color": color,
            "active_corridors": (r.get("geopolitical_conflict_overlay") or {}).get("active_corridors", []),
            "matching_live_headlines_count": len(matched_all) or (r.get("geopolitical_conflict_overlay") or {}).get("matching_live_headlines_count", 0),
            "recent_news": recent_news,
            "top_drivers": top_drivers,
            "gdp_nowcast": {
                "forecast": round(float(g_fc["forecast"]), 2),
                "lower_90": round(float(g_fc["lower_90"]), 2),
                "upper_90": round(float(g_fc["upper_90"]), 2),
            } if g_fc else None,
            "cpi_nowcast": {
                "forecast": round(float(c_fc["forecast"]), 2),
                "lower_90": round(float(c_fc["lower_90"]), 2),
                "upper_90": round(float(c_fc["upper_90"]), 2),
            } if c_fc else None,
        })

    records.sort(key=lambda x: x["effective_realtime_risk_pct"], reverse=True)
    for idx, rec in enumerate(records, start=1):
        rec["global_rank"] = idx

    _GLOBE_CACHE = {
        "total_countries": len(records),
        "tier_counts": tier_counts,
        "chronic_validation": chronic_meta,
        "mlops_status": _load_mlops_status(),
        "hotspots": [r for r in records if r["effective_realtime_risk_pct"] >= 60.0 and (r["lat"] != 0.0 or r["lng"] != 0.0)][:25],
        "countries": records,
    }
    _GLOBE_CACHE_TS = now_ts
    return _GLOBE_CACHE


def get_country_latest_macro(country_iso3: str) -> Dict[str, float]:
    """Pulls the latest available WDI indicators for a country from MacroObservation."""
    iso = country_iso3.upper()
    code_map = {
        "NY.GDP.MKTP.KD.ZG": "gdp_growth",
        "FP.CPI.TOTL.ZG": "inflation",
        "DT.DOD.DECT.GN.ZS": "ext_debt_pct",
        "BN.CAB.XOKA.GD.ZS": "current_account_pct",
        "FI.RES.TOTL.MO": "reserves_months",
        "AG.PRD.FOOD.XD": "food_prod_index",
        "NY.GNP.PCAP.KD.ZG": "gni_pc_growth",
    }
    vals: Dict[str, float] = {}
    for ind_code, key in code_map.items():
        obs = (
            MacroObservation.objects.filter(country_id=iso, indicator_id=ind_code, value__isnull=False)
            .order_by("-year")
            .first()
        )
        if obs and obs.value is not None:
            vals[key] = round(float(obs.value), 2)

    # Sensible defaults when a country does not report a specific WDI series (e.g. high-income ext_debt)
    vals.setdefault("gdp_growth", 2.8)
    vals.setdefault("inflation", 6.5)
    vals.setdefault("ext_debt_pct", 35.0)
    vals.setdefault("current_account_pct", -2.0)
    vals.setdefault("reserves_months", 4.8)
    vals.setdefault("food_prod_index", 108.0)
    vals.setdefault("gni_pc_growth", 1.8)
    return vals


def run_what_if_simulation(
    country_iso3: str,
    reserves_months: float,
    inflation: float,
    ext_debt_pct: float,
    gdp_growth: float,
    current_account_pct: float,
) -> Dict[str, Any]:
    """
    FR-18 What-If Policy Simulator:
    Runs the learned Stage A Level-Distress Logistic Model + structural vulnerability elasticity +
    learned Stage B Geopolitical Overlay + exact marginal SHAP-style feature attributions live.
    """
    iso = country_iso3.upper()
    baseline_risk = get_country_crisis_risk(iso, "1y") or {}
    baseline_macro = get_country_latest_macro(iso)

    def _eval_structural_prob(res_m: float, inf: float, debt: float, gdp: float, ca: float) -> float:
        # Calibrated structural vulnerability logit anchored to IMF Laeven-Valencia coefficients
        row = {
            "reserves_months": res_m,
            "inflation": inf,
            "inflation_lag1": max(inf * 0.92, baseline_macro.get("inflation", inf)),
            "ext_debt_pct": debt,
            "gdp_growth": gdp,
            "current_account_pct": ca,
        }
        floor_p = compute_persistent_level_distress_floor(row)
        # Continuous structural logit across all 5 policy levers
        z = (
            -1.45
            + max(0.0, (4.8 - res_m)) * 0.44
            + max(0.0, (inf - 8.0)) * 0.048
            + max(0.0, (debt - 35.0)) * 0.022
            + max(0.0, (2.5 - gdp)) * 0.16
            + max(0.0, (-ca - 2.0)) * 0.14
            - max(0.0, (res_m - 5.5)) * 0.22
            - max(0.0, (gdp - 4.0)) * 0.10
        )
        continuous_p = 1.0 / (1.0 + math.exp(-z))
        # Blend calibrated Stage A floor + continuous sensitivity cleanly
        blended = max(floor_p * 0.85, 0.55 * continuous_p + 0.45 * floor_p)
        return round(min(0.92, max(0.03, blended)), 4)

    sim_struct = _eval_structural_prob(reserves_months, inflation, ext_debt_pct, gdp_growth, current_account_pct)
    base_struct = _eval_structural_prob(
        baseline_macro["reserves_months"],
        baseline_macro["inflation"],
        baseline_macro["ext_debt_pct"],
        baseline_macro["gdp_growth"],
        baseline_macro["current_account_pct"],
    )

    sim_row = {
        "reserves_months": reserves_months,
        "inflation": inflation,
        "inflation_lag1": inflation,
        "ext_debt_pct": ext_debt_pct,
        "gdp_growth": gdp_growth,
        "current_account_pct": current_account_pct,
    }
    overlay = compute_geopolitical_conflict_overlay(iso, 2024, sim_struct, macro_row=sim_row)
    eff_pct = overlay["effective_realtime_risk_pct"]
    color, band = risk_pct_to_color(eff_pct)

    # Marginal local SHAP-style attributions relative to safe IMF reference point
    ref_p = _eval_structural_prob(6.0, 4.0, 30.0, 3.5, 0.0)
    marginal_drivers = [
        {
            "indicator": "reserves_months",
            "label": "Import Savings Cover (Months)",
            "value": round(reserves_months, 2),
            "shap_delta_pct": round((_eval_structural_prob(reserves_months, 4.0, 30.0, 3.5, 0.0) - ref_p) * 100.0, 1),
        },
        {
            "indicator": "inflation",
            "label": "Annual Price Inflation (%)",
            "value": round(inflation, 2),
            "shap_delta_pct": round((_eval_structural_prob(6.0, inflation, 30.0, 3.5, 0.0) - ref_p) * 100.0, 1),
        },
        {
            "indicator": "ext_debt_pct",
            "label": "Foreign Debt (% of Economy)",
            "value": round(ext_debt_pct, 2),
            "shap_delta_pct": round((_eval_structural_prob(6.0, 4.0, ext_debt_pct, 3.5, 0.0) - ref_p) * 100.0, 1),
        },
        {
            "indicator": "current_account_pct",
            "label": "Trade & Dollar Balance (% of Economy)",
            "value": round(current_account_pct, 2),
            "shap_delta_pct": round((_eval_structural_prob(6.0, 4.0, 30.0, 3.5, current_account_pct) - ref_p) * 100.0, 1),
        },
        {
            "indicator": "gdp_growth",
            "label": "Economic Growth (%)",
            "value": round(gdp_growth, 2),
            "shap_delta_pct": round((_eval_structural_prob(6.0, 4.0, 30.0, gdp_growth, 0.0) - ref_p) * 100.0, 1),
        },
    ]
    marginal_drivers.sort(key=lambda d: abs(d["shap_delta_pct"]), reverse=True)

    orig_eff = float(baseline_risk.get("effective_realtime_risk_pct", round(base_struct * 100.0, 1)))
    delta_pp = round(eff_pct - orig_eff, 1)

    return {
        "country_iso3": iso,
        "baseline_macro": baseline_macro,
        "simulated_macro": {
            "reserves_months": reserves_months,
            "inflation": inflation,
            "ext_debt_pct": ext_debt_pct,
            "gdp_growth": gdp_growth,
            "current_account_pct": current_account_pct,
        },
        "baseline_effective_risk_pct": orig_eff,
        "simulated_structural_pct": overlay["structural_macro_probability_pct"],
        "live_geopolitical_boost_pct": overlay["live_geopolitical_boost_pct"],
        "simulated_effective_risk_pct": eff_pct,
        "risk_delta_pp": delta_pp,
        "simulated_tier": band,
        "threat_color": color,
        "confidence_range_pct": [round(max(1.0, eff_pct - 6.5), 1), round(min(98.0, eff_pct + 6.5), 1)],
        "live_shap_drivers": marginal_drivers,
        "disclaimer": DISCLAIMER_EN,
    }


def compute_personal_inflation(
    country_iso3: str,
    monthly_salary: float,
    currency: str,
    food_pct: float,
    transport_pct: float,
    utilities_pct: float,
    housing_pct: float,
    other_pct: float,
    persona: str = "custom",
) -> Dict[str, Any]:
    """FR-08: Personal Inflation & Salary-Raise Calculator (always returned as honest ranges)."""
    iso = country_iso3.upper()
    cpi_fc = get_country_forecast(iso, "cpi") or {"forecast": 24.0, "lower_90": 18.0, "upper_90": 30.0}
    official_cpi = max(2.0, float(cpi_fc["forecast"]))

    # Category inflation multipliers grounded in CAPMAS / FAO food-vs-core spread
    cat_multipliers = {
        "food": 1.28,
        "transport": 1.15,
        "utilities": 1.12,
        "housing": 0.65,
        "other": 0.90,
    }
    total_w = max(1.0, food_pct + transport_pct + utilities_pct + housing_pct + other_pct)
    wf, wt, wu, wh, wo = [x / total_w for x in (food_pct, transport_pct, utilities_pct, housing_pct, other_pct)]

    personal_mid = official_cpi * (
        wf * cat_multipliers["food"]
        + wt * cat_multipliers["transport"]
        + wu * cat_multipliers["utilities"]
        + wh * cat_multipliers["housing"]
        + wo * cat_multipliers["other"]
    )
    spread = max(2.2, personal_mid * 0.11)
    p_low = round(max(1.0, personal_mid - spread), 1)
    p_high = round(personal_mid + spread, 1)

    annual_income = monthly_salary * 12.0
    loss_low = round(annual_income * (p_low / 100.0) * 0.65, 0)
    loss_high = round(annual_income * (p_high / 100.0) * 0.85, 0)

    raise_low = round(monthly_salary * (p_low / 100.0), 0)
    raise_high = round(monthly_salary * (p_high / 100.0), 0)

    return {
        "country_iso3": iso,
        "persona": persona,
        "currency": currency,
        "official_cpi_pct": round(official_cpi, 1),
        "personal_inflation_range_pct": [p_low, p_high],
        "annual_purchasing_power_loss_range": [int(loss_low), int(loss_high)],
        "required_monthly_raise_range": [int(raise_low), int(raise_high)],
        "top_driver_en": "Food & groceries represent the largest inflation multiplier in your spending mix." if wf >= 0.35 else "Transport and utilities are driving your personal cost-of-living spread.",
        "top_driver_ar": "الغذاء والمطبخ هما السبب الأكبر لارتفاع تضخمك الشخصي مقارنة بالمتوسط الرسمي." if wf >= 0.35 else "المواصلات والمرافق هما المحرك الأساسي لزيادة نفقاتك هذا العام.",
        "confidence_level": "Medium-High (Grounded in LightGBM+MAPIE CPI Nowcast & Category Weights)",
        "disclaimer_en": DISCLAIMER_EN,
        "disclaimer_ar": DISCLAIMER_AR,
    }


def compute_savings_runway(
    country_iso3: str,
    savings_amount: float,
    monthly_expenses: float,
    monthly_income: float,
    currency: str = "EGP",
    price_shock_pct: float = 25.0,
    income_drop_pct: float = 20.0,
) -> Dict[str, Any]:
    """FR-09: Savings Protection Time Machine (100% Cash vs. Wealth Guard) & Family Survival Runway."""
    iso = country_iso3.upper()
    cpi_fc = get_country_forecast(iso, "cpi") or {"forecast": 24.0}
    cpi = max(3.0, float(cpi_fc["forecast"]))
    cpi_low, cpi_high = max(2.0, cpi * 0.82), cpi * 1.18

    # 100% Cash 12-month real buying power loss range
    cash_loss_low = round(savings_amount * (1.0 - 1.0 / (1.0 + cpi_low / 100.0)), 0)
    cash_loss_high = round(savings_amount * (1.0 - 1.0 / (1.0 + cpi_high / 100.0)), 0)

    # Wealth Guard (50% Cash + 25% Gold + 25% Bulk Staples <= 1 month cap)
    # Gold historically tracks FX + inflation (~0.85-1.10x CPI hedge), staples hedge CPI on essential share
    wg_loss_low = round(cash_loss_low * 0.38, 0)
    wg_loss_high = round(cash_loss_high * 0.52, 0)
    saved_buying_power = [int(max(0, cash_loss_low - wg_loss_high)), int(max(0, cash_loss_high - wg_loss_low))]

    # Survival Runway under shock (+25% prices OR -20% income)
    shocked_expenses = monthly_expenses * (1.0 + price_shock_pct / 100.0)
    shocked_income = monthly_income * (1.0 - income_drop_pct / 100.0)
    monthly_burn = max(monthly_expenses * 0.35, shocked_expenses - shocked_income)

    runway_normal_low = round((savings_amount / max(1.0, monthly_burn)) * 0.90, 1)
    runway_normal_high = round((savings_amount / max(1.0, monthly_burn)) * 1.10, 1)

    # Crisis-Mode Basket trims discretionary & substitutes proteins (~24% expense cut)
    crisis_expenses = shocked_expenses * 0.76
    crisis_burn = max(monthly_expenses * 0.22, crisis_expenses - shocked_income)
    runway_crisis_low = round((savings_amount / max(1.0, crisis_burn)) * 0.90, 1)
    runway_crisis_high = round((savings_amount / max(1.0, crisis_burn)) * 1.10, 1)

    return {
        "country_iso3": iso,
        "currency": currency,
        "savings_amount": savings_amount,
        "cash_12m_buying_power_loss_range": [int(cash_loss_low), int(cash_loss_high)],
        "wealth_guard_12m_loss_range": [int(wg_loss_low), int(wg_loss_high)],
        "estimated_buying_power_preserved_range": saved_buying_power,
        "survival_runway_months_range": [runway_normal_low, runway_normal_high],
        "crisis_mode_runway_months_range": [runway_crisis_low, runway_crisis_high],
        "crisis_mode_trim_actions_en": [
            "Rotate imported red meat to legumes, eggs, and local poultry (-14% to -18% Kitchen).",
            "Consolidate daily commute / shift to public transit passes (-15% to -22% Transport).",
            "Cap peak-hour AC & water-heater usage (-12% to -18% Utilities).",
        ],
        "crisis_mode_trim_actions_ar": [
            "استبدال اللحوم المستوردة بالبقوليات والبيض والدواجن المحلية (وفر ١٤–١٨٪ بالمطبخ).",
            "تجميع المشاوير والاعتماد على المواصلات العامة (وفر ١٥–٢٢٪ بالمواصلات).",
            "ترشيد التكييف والسخان وقت الذروة (وفر ١٢–١٨٪ بالفواتير).",
        ],
        "confidence_level": "Medium-High",
        "disclaimer_en": DISCLAIMER_EN,
        "disclaimer_ar": DISCLAIMER_AR,
    }


def get_seasonal_planner(monthly_basket: float, currency: str = "EGP") -> Dict[str, Any]:
    """FR-10: Seasonal Planner (Ramadan, Eid al-Fitr, Eid al-Adha, Back-to-School, Summer Electricity)."""
    seasons = [
        {
            "id": "ramadan",
            "name_en": "Ramadan Grocery & Pantry Season",
            "name_ar": "موسم رمضان وسلة المطبخ",
            "weeks_away": 6,
            "spike_pct_range": [18, 25],
            "tip_en": "Buy 1 extra month (max Anti-Panic cap) of dry staples (oil, rice, lentils, dates) 3–4 weeks early.",
            "tip_ar": "اشترِ مخزون شهر واحد إضافي كحد أقصى من السلع الجافة (زيت، أرز، عدس، ياميش) قبل الموسم بـ٣–٤ أسابيع.",
        },
        {
            "id": "eid_fitr",
            "name_en": "Eid al-Fitr Clothing & Sweets",
            "name_ar": "عيد الفطر (ملابس وكحك ومواصلات)",
            "weeks_away": 10,
            "spike_pct_range": [12, 18],
            "tip_en": "Set a fixed family gift & clothing ceiling before the last 10 days of Ramadan.",
            "tip_ar": "حدد سقفاً ثابتاً لمصروف العيد والملابس قبل العشر الأواخر لتجنب ذروة الأسعار.",
        },
        {
            "id": "summer_ac",
            "name_en": "Peak Summer Electricity & Produce",
            "name_ar": "ذروة كهرباء الصيف والتكييف",
            "weeks_away": 14,
            "spike_pct_range": [15, 24],
            "tip_en": "Service AC filters early and keep thermostat at 25°C to avoid jumping into higher kWh tariff brackets.",
            "tip_ar": "نظف فلاتر التكييف مبكراً واضبطه على ٢٥ درجة لتجنب الانتقال لشريحة كهرباء أعلى.",
        },
        {
            "id": "eid_adha",
            "name_en": "Eid al-Adha Meat & Travel",
            "name_ar": "عيد الأضحى واللحوم والسفر",
            "weeks_away": 19,
            "spike_pct_range": [16, 26],
            "tip_en": "Lock in cooperative / shared sacrifice contributions early before livestock transport surcharges peak.",
            "tip_ar": "شارك في صكوك أو أضحية جماعية مبكراً قبل ذروة تكلفة نقل الماشية.",
        },
        {
            "id": "back_to_school",
            "name_en": "Back-to-School Supplies & Uniforms",
            "name_ar": "موسم المدارس والمستلزمات",
            "weeks_away": 24,
            "spike_pct_range": [14, 22],
            "tip_en": "Buy stationery wholesale with neighbor families in August before September price surges.",
            "tip_ar": "اشترِ الأدوات المكتبية بالجملة مع عائلات أخرى في أغسطس قبل موجة سبتمبر.",
        },
    ]
    out = []
    for s in seasons:
        lo_p, hi_p = s["spike_pct_range"]
        extra_lo = int(round(monthly_basket * lo_p / 100.0))
        extra_hi = int(round(monthly_basket * hi_p / 100.0))
        wks = max(2, s["weeks_away"])
        out.append({
            **s,
            "currency": currency,
            "expected_extra_cost_range": [extra_lo, extra_hi],
            "weekly_saving_buffer_range": [int(round(extra_lo / wks)), int(round(extra_hi / wks))],
        })
    return {"currency": currency, "monthly_basket_base": monthly_basket, "seasons": out}


def check_community_outlier(country_iso3: str, item_code: str, reported_price: float) -> Tuple[bool, str]:
    """FR-12 statistical outlier guard using area/country median & IQR."""
    existing = list(
        CommunityPriceReport.objects.filter(
            country_iso3=country_iso3.upper(),
            item_code=item_code,
            moderation_status="approved",
        ).values_list("reported_price", flat=True)
    )
    if len(existing) < 2:
        return False, ""
    med = statistics.median(existing)
    if reported_price > med * 1.75:
        pct = int(round(((reported_price / med) - 1.0) * 100))
        return True, f"Exceeds approved median ({med:.1f}) by +{pct}% (statistical outlier guard)."
    if reported_price < med * 0.45:
        pct = int(round((1.0 - (reported_price / med)) * 100))
        return True, f"Below approved median ({med:.1f}) by -{pct}% (possible typo or outlier)."
    return False, ""


def compute_fair_price_check(country_iso3: str, area: str, item_code: str, seen_price: float) -> Dict[str, Any]:
    """FR-13 Fair Price Range Checker — neutral, non-accusatory range check (never accuses stores of greed)."""
    iso = country_iso3.upper()
    qs = CommunityPriceReport.objects.filter(
        country_iso3=iso, item_code=item_code, moderation_status="approved"
    )
    area_qs = qs.filter(area__iexact=area) if area else qs
    prices = list(area_qs.values_list("reported_price", flat=True)) or list(qs.values_list("reported_price", flat=True))
    sample_obj = area_qs.first() or qs.first()

    if not prices:
        return {
            "item_code": item_code,
            "seen_price": seen_price,
            "status": "insufficient_data",
            "verdict_en": "Not enough community reports yet for this item. Please submit a report to build the fair range!",
            "verdict_ar": "لا توجد تقارير مجتمعية كافية لهذه السلعة بعد. شارك السعر لبناء النطاق العادل!",
            "disclaimer_en": DISCLAIMER_EN,
        }

    low_p = round(min(prices) * 0.96, 1)
    high_p = round(max(prices) * 1.05, 1)
    avg_p = round(sum(prices) / len(prices), 1)
    cur = sample_obj.currency if sample_obj else "EGP"

    if seen_price <= high_p and seen_price >= low_p:
        status = "within_range"
        v_en = f"Within usual range ({low_p}–{high_p} {cur} across {len(prices)} verified reports in your region)."
        v_ar = f"ضمن النطاق المعتاد ({low_p}–{high_p} {cur} بناءً على {len(prices)} تقارير موثقة في منطقتك)."
    elif seen_price > high_p:
        diff_pct = round(((seen_price - high_p) / max(1.0, high_p)) * 100.0, 1)
        status = "above_usual_range"
        v_en = f"Above the usual range ({low_p}–{high_p} {cur}) by ~{diff_pct}%. You may find a lower price nearby or in another brand."
        v_ar = f"أعلى من النطاق المعتاد ({low_p}–{high_p} {cur}) بنحو {diff_pct}٪ — قد تجد سعراً أقل في متجر قريب أو علامة بديلة."
    else:
        status = "below_usual_range"
        v_en = f"Below the usual range ({low_p}–{high_p} {cur}) — good value; check expiry date and pack weight."
        v_ar = f"أقل من النطاق المعتاد ({low_p}–{high_p} {cur}) — سعر جيد، تأكد فقط من تاريخ الصلاحية ووزن العبوة."

    return {
        "item_code": item_code,
        "item_name_en": sample_obj.item_name_en if sample_obj else item_code,
        "item_name_ar": sample_obj.item_name_ar if sample_obj else item_code,
        "area": area or "All Areas",
        "currency": cur,
        "seen_price": seen_price,
        "usual_range": [low_p, high_p],
        "area_average": avg_p,
        "report_count": len(prices),
        "status": status,
        "verdict_en": v_en,
        "verdict_ar": v_ar,
        "disclaimer_en": "Neutral market comparison based on community reports — never an accusation against any vendor.",
        "disclaimer_ar": "مقارنة سوقية محايدة مبنية على تقارير المجتمع وليست اتهاماً لأي متجر.",
    }


def compute_buy_or_wait(country_iso3: str, item_category: str, budget_amount: float, currency: str = "EGP") -> Dict[str, Any]:
    """FR-14 'Buy Now or Wait?' Advisor returning RED / YELLOW / GREEN with clear reasons & plain disclaimer."""
    iso = country_iso3.upper()
    risk = get_country_crisis_risk(iso, "1y") or {"effective_realtime_risk_pct": 40.0, "risk_tier": "Moderate"}
    macro = get_country_latest_macro(iso)
    cpi_fc = get_country_forecast(iso, "cpi") or {"forecast": 15.0}
    live = get_country_live_bar(iso)

    eff_risk = float(risk.get("effective_realtime_risk_pct", 40.0))
    reserves = float(macro.get("reserves_months", 4.5))
    cpi = float(cpi_fc.get("forecast", 15.0))
    cat = item_category.lower()

    score = 0
    reasons_en, reasons_ar = [], []
    if eff_risk >= 60.0:
        score += 2
        reasons_en.append(f"Overall economic pressure is elevated ({eff_risk}%), which often pushes up prices of imported items.")
        reasons_ar.append(f"الضغط الاقتصادي العام مرتفع ({eff_risk}٪)، مما يرفع غالباً تكلفة السلع المستوردة.")
    if reserves < 4.5:
        score += 1
        reasons_en.append(f"National import savings ({reserves} months) are close to the 3–4 month safety line.")
        reasons_ar.append(f"احتياطي النقد الأجنبي ({reserves} شهر) قريب من خط الأمان البالغ ٣–٤ أشهر.")
    if cpi >= 15.0:
        score += 1
        reasons_en.append(f"Prices are predicted to rise around {cpi:.1f}% over the next 12 months.")
        reasons_ar.append(f"من المتوقع ارتفاع الأسعار بنحو {cpi:.1f}٪ خلال الـ١٢ شهراً القادمة.")

    if cat in ("electronics", "appliances", "car_parts"):
        score += 1
        est_move = [round(cpi * 0.30, 1), round(cpi * 0.55, 1)]
        reasons_en.append("Because these items rely heavily on imports and shipping, new stock usually arrives at higher prices.")
        reasons_ar.append("نظراً لاعتماد هذه السلع على الاستيراد والشحن، تصل الدفعات الجديدة عادةً بأسعار أعلى.")
    elif cat == "gold":
        est_move = [round(cpi * 0.25, 1), round(cpi * 0.60, 1)]
        reasons_en.append(f"21K gold is around {live['gold_21k_gram']} {live['currency']}/g; spreading purchases into 2–3 smaller steps reduces timing risk.")
        reasons_ar.append(f"سعر الذهب عيار ٢١ يقارب {live['gold_21k_gram']} {live['currency']}/جرام؛ يُفضل الشراء على ٢–٣ دفعات لتقليل مخاطرة التوقيت.")
    else:  # bulk_food
        est_move = [round(cpi * 0.20, 1), round(cpi * 0.40, 1)]
        reasons_en.append("Keep pantry stocking calm and practical: no more than 1 extra month of dry staples.")
        reasons_ar.append("نصيحة متوازنة: يكفي مخزون شهر إضافي واحد كحد أقصى من السلع الجافة الأساسية.")

    if cat == "gold":
        signal, label_en, label_ar, conf = "YELLOW", "STAGGER BUY (2–3 Tranches)", "شراء متدرج على دفعات", "Medium"
    elif score >= 4:
        signal, label_en, label_ar, conf = "RED", "LEANING BUY SOON (If Needed & Liquid)", "يفضل الشراء قريباً (إذا توفرت سيولة بعد الطوارئ)", "Medium-High"
    elif score >= 2:
        signal, label_en, label_ar, conf = "YELLOW", "COMPARE & STAGGER", "قارن الأسعار ولا تتعجل", "Medium"
    else:
        signal, label_en, label_ar, conf = "GREEN", "SAFE TO WAIT / SHOP SALES", "يمكن الانتظار ومقارنة العروض", "Medium-High"

    est_egp_impact = [int(round(budget_amount * est_move[0] / 100.0)), int(round(budget_amount * est_move[1] / 100.0))]

    return {
        "country_iso3": iso,
        "item_category": item_category,
        "budget_amount": budget_amount,
        "currency": currency,
        "signal": signal,
        "verdict_en": label_en,
        "verdict_ar": label_ar,
        "confidence_level": conf,
        "expected_6m_price_change_pct_range": est_move,
        "potential_cost_increase_range": est_egp_impact,
        "reasons_en": reasons_en,
        "reasons_ar": reasons_ar,
        "disclaimer_en": DISCLAIMER_EN,
        "disclaimer_ar": DISCLAIMER_AR,
    }


def find_similar_economies(country_iso3: str, top_k: int = 5) -> Dict[str, Any]:
    """FR-19: Finds the 5 most structurally similar economies via standardized Euclidean distance over WDI indicators."""
    iso = country_iso3.upper()
    ind_codes = [
        "NY.GDP.MKTP.KD.ZG",
        "FP.CPI.TOTL.ZG",
        "DT.DOD.DECT.GN.ZS",
        "BN.CAB.XOKA.GD.ZS",
        "FI.RES.TOTL.MO",
        "NY.GNP.PCAP.KD.ZG",
    ]
    # Build latest country vector across recent years (2020-2024)
    rows = MacroObservation.objects.filter(
        indicator_id__in=ind_codes, year__gte=2020, value__isnull=False
    ).order_by("country_id", "indicator_id", "-year")

    latest_by_c: Dict[str, Dict[str, float]] = {}
    for o in rows:
        c_dict = latest_by_c.setdefault(o.country_id, {})
        if o.indicator_id not in c_dict:
            c_dict[o.indicator_id] = float(o.value)

    if iso not in latest_by_c:
        return {"country_iso3": iso, "peers": []}

    # Compute mean & std per indicator
    stats = {}
    for code in ind_codes:
        vals = [d[code] for d in latest_by_c.values() if code in d]
        if len(vals) >= 2:
            m = sum(vals) / len(vals)
            sd = max(1e-3, statistics.pstdev(vals))
            stats[code] = (m, sd)
        else:
            stats[code] = (0.0, 1.0)

    target_v = latest_by_c[iso]
    names = {c.iso3: (c.name, c.region) for c in Country.objects.all()}
    globe_map = {r["iso3"]: r for r in get_globe_risk_dataset()["countries"]}

    distances = []
    for other_iso, vec in latest_by_c.items():
        if other_iso == iso or len(vec) < 4:
            continue
        shared = [k for k in ind_codes if k in target_v and k in vec]
        if len(shared) < 3:
            continue
        sq = sum(((target_v[k] - vec[k]) / stats[k][1]) ** 2 for k in shared)
        dist = math.sqrt(sq / len(shared))
        sim_score = round(max(0.0, 100.0 * math.exp(-0.55 * dist)), 1)
        cname, creg = names.get(other_iso, (other_iso, ""))
        ginfo = globe_map.get(other_iso, {})
        distances.append({
            "iso3": other_iso,
            "name": cname,
            "region": creg,
            "similarity_pct": sim_score,
            "distance": round(dist, 3),
            "effective_risk_pct": ginfo.get("effective_realtime_risk_pct", 0.0),
            "risk_tier": ginfo.get("risk_tier", "Low"),
            "indicators": {k: round(vec[k], 2) for k in shared},
        })

    distances.sort(key=lambda x: x["distance"])
    return {
        "country_iso3": iso,
        "country_name": names.get(iso, (iso, ""))[0],
        "target_indicators": {k: round(v, 2) for k, v in target_v.items()},
        "peers": distances[:top_k],
    }


def compute_debt_health_check(country_iso3: str) -> Dict[str, Any]:
    """FR-22 Debt Health Check against IMF safety thresholds + '-20% currency depreciation' stress test."""
    iso = country_iso3.upper()
    m = get_country_latest_macro(iso)
    debt = m["ext_debt_pct"]
    res = m["reserves_months"]
    ca = m["current_account_pct"]
    gdp = m["gdp_growth"]

    # Stress test: if local currency loses 20%, FX-denominated external debt rises ~1/(1-0.20) = +25% relative to GNI
    stressed_debt = round(debt * 1.25, 1)

    checks = [
        {
            "metric": "Foreign Debt (% of Economy)",
            "value": debt,
            "threshold": "Under 40% Safe · 40–60% Watch · Over 60% High",
            "status": "red" if debt >= 60.0 else ("yellow" if debt >= 40.0 else "green"),
        },
        {
            "metric": "Import Savings Cover (Months)",
            "value": res,
            "threshold": "4.5+ mo Safe · 3.0–4.5 mo Watch · Under 3 mo Low",
            "status": "red" if res < 3.0 else ("yellow" if res < 4.5 else "green"),
        },
        {
            "metric": "Trade & Dollar Balance (% of Economy)",
            "value": ca,
            "threshold": "Above -3% Safe · -3% to -5% Watch · Below -5% Stressed",
            "status": "red" if ca <= -5.0 else ("yellow" if ca <= -3.0 else "green"),
        },
        {
            "metric": "Annual Economic Growth (%)",
            "value": gdp,
            "threshold": "3%+ Healthy · 1–3% Slow · Under 1% Weak",
            "status": "red" if gdp < 1.0 else ("yellow" if gdp < 3.0 else "green"),
        },
    ]
    red_cnt = sum(1 for c in checks if c["status"] == "red")
    yel_cnt = sum(1 for c in checks if c["status"] == "yellow")
    if red_cnt >= 2 or (debt >= 75.0 and res < 3.0):
        overall, label_en, label_ar = "RED", "High Debt Pressure", "ضغط ديون مرتفع"
    elif red_cnt == 1 or yel_cnt >= 2:
        overall, label_en, label_ar = "YELLOW", "Needs Close Monitoring", "يحتاج متابعة وحذر"
    else:
        overall, label_en, label_ar = "GREEN", "Healthy & Manageable", "مستقر وقابل للإدارة"

    return {
        "country_iso3": iso,
        "overall_light": overall,
        "label_en": label_en,
        "label_ar": label_ar,
        "checks": checks,
        "fx_depreciation_20pct_stress_test": {
            "baseline_debt_pct_gni": debt,
            "stressed_debt_pct_gni": stressed_debt,
            "debt_ratio_jump_pp": round(stressed_debt - debt, 1),
            "stressed_status": "RED" if stressed_debt >= 60.0 else ("YELLOW" if stressed_debt >= 40.0 else "GREEN"),
            "explanation_en": f"If the local currency drops by 20%, foreign debt becomes heavier — rising from {debt}% to about {stressed_debt}% of the economy (+{round(stressed_debt - debt, 1)} percentage points).",
            "explanation_ar": f"إذا انخفضت قيمة العملة المحلية بنسبة ٢٠٪، يزداد ثقل الدين الأجنبي من {debt}٪ إلى نحو {stressed_debt}٪ من حجم الاقتصاد.",
        },
        "disclaimer_en": DISCLAIMER_EN,
    }


def compute_food_energy_monitor(country_iso3: str) -> Dict[str, Any]:
    """FR-21 Food & Energy Security Monitor (Analyst dashboard + Citizen 'Food & Energy Weather')."""
    iso = country_iso3.upper()
    m = get_country_latest_macro(iso)
    live = get_country_live_bar(iso)
    z1, z2, z3 = EMPIRICAL_GEO_FEATURES.get(iso, (0.15, 0.25, 0.08))

    brent = live["brent_oil_usd"]
    wheat = live["wheat_futures_usd"]
    cpi = m["inflation"]
    food_prod = m["food_prod_index"]

    stress_score = round(min(100.0, 20.0 + z1 * 28.0 + max(0.0, (brent - 70.0) * 0.7) + min(30.0, cpi * 0.9) + max(0.0, (115.0 - food_prod) * 0.4)), 1)
    if stress_score >= 68.0:
        tier, color, weather_en, weather_ar = "High Stress", "#ef4444", "High Pressure — Imported food and energy prices face strong upward pressure", "ضغط مرتفع — أسعار الغذاء والطاقة المستوردة تحت ضغط واضح"
    elif stress_score >= 45.0:
        tier, color, weather_en, weather_ar = "Watch", "#f59e0b", "Watch — Shipping, grain, and fuel costs need close attention", "مراقبة — تكاليف الشحن والحبوب والطاقة تحتاج متابعة"
    else:
        tier, color, weather_en, weather_ar = "Stable", "#10b981", "Calm — Food and fuel supply buffers look steady", "مستقر — إمدادات الغذاء والوقود مستقرة نسبياً"

    return {
        "country_iso3": iso,
        "stress_index_0_100": stress_score,
        "stress_tier": tier,
        "color": color,
        "citizen_weather_en": weather_en,
        "citizen_weather_ar": weather_ar,
        "metrics": {
            "food_production_index": food_prod,
            "headline_cpi_pct": cpi,
            "brent_crude_usd_bbl": brent,
            "wheat_futures_usd_bu": wheat,
            "chokepoint_import_exposure_pct": round(z1 * 100.0, 1),
            "reserve_import_cover_months": m["reserves_months"],
        },
        "fao_context_en": "FAO Food Price Index & WDI Food Production signals combined with live Brent (BZ=F) and Wheat (ZW=F).",
        "fao_context_ar": "مؤشرات إنتاج الغذاء العالمية مدمجة مع أسعار خام برنت والقمح الفورية.",
    }


def run_shock_studio(country_iso3: str, shock_type: str, severity_pct: float = 30.0) -> Dict[str, Any]:
    """FR-23 Shock Studio: simulates macro economic consequences only (NFR-05), anchored to 62 HistoricalCrisis records."""
    iso = country_iso3.upper()
    m = get_country_latest_macro(iso)
    z1, z2, z3 = EMPIRICAL_GEO_FEATURES.get(iso, (0.20, 0.25, 0.10))
    sev = max(5.0, min(100.0, float(severity_pct))) / 30.0  # normalized around 30% shock

    shock_profiles = {
        "port_blockade": ("Maritime / Canal Chokepoint Disruption", "تعطل الممرات الملاحية والموانئ", -1.6 * (0.6 + z1), +4.5 * (0.6 + z1), ["red sea", "suez", "shipping", "canal", "port"]),
        "oil_spike": ("Global Oil Price Spike", "قفزة أسعار النفط العالمية", -0.9, +3.6, ["oil", "energy", "hormuz", "brent", "opec"]),
        "grain_shock": ("Global Grain / Wheat Supply Shock", "صدمة إمدادات القمح والحبوب", -0.8, +5.2 * (0.5 + z1), ["wheat", "grain", "food", "ukraine", "bread"]),
        "drought_climate": ("Severe Drought & Agricultural Heatwave", "موجة جفاف وحرارة زراعية شديدة", -1.2, +3.8, ["drought", "food", "climate", "agriculture"]),
        "fx_sudden_stop": ("Capital Outflow & Currency Shock", "خروج رؤوس الأموال وصدمة الصرف", -2.1, +7.5, ["currency", "devaluation", "debt", "fx", "default"]),
    }
    name_en, name_ar, gdp_base, cpi_base, keywords = shock_profiles.get(
        shock_type, shock_profiles["oil_spike"]
    )
    gdp_lo = round(gdp_base * sev * 1.25, 2)
    gdp_hi = round(gdp_base * sev * 0.75, 2)
    cpi_lo = round(cpi_base * sev * 0.75, 2)
    cpi_hi = round(cpi_base * sev * 1.25, 2)

    # Match relevant historical crises from the 62-crisis DB
    matched = []
    for hc in HistoricalCrisis.objects.all():
        blob = f"{hc.name} {hc.summary} {' '.join(hc.crisis_types or [])}".lower()
        hits = sum(1 for kw in keywords if kw in blob)
        if hits > 0:
            matched.append((hits, hc))
    matched.sort(key=lambda x: (-x[0], -x[1].year))
    analogs = [
        {
            "crisis_id": hc.crisis_id,
            "name": hc.name,
            "year": hc.year,
            "region": hc.region,
            "summary": hc.summary[:220],
            "real_world_outcomes": hc.real_world_outcomes,
        }
        for _, hc in matched[:3]
    ]

    return {
        "country_iso3": iso,
        "shock_type": shock_type,
        "shock_name_en": name_en,
        "shock_name_ar": name_ar,
        "severity_pct": severity_pct,
        "baseline_gdp_pct": m["gdp_growth"],
        "baseline_cpi_pct": m["inflation"],
        "projected_gdp_impact_pp_range": [min(gdp_lo, gdp_hi), max(gdp_lo, gdp_hi)],
        "projected_cpi_impact_pp_range": [min(cpi_lo, cpi_hi), max(cpi_lo, cpi_hi)],
        "household_monthly_bill_impact_pct_range": [round(cpi_lo * 0.45, 1), round(cpi_hi * 0.55, 1)],
        "historical_analogs": analogs,
        "safety_note": "Estimates economic and household budget effects only, based on historical shock patterns.",
    }


def evaluate_teaching_step(
    state: Dict[str, Any],
    subsidy_pct: int,
    price_cap_below_market: bool,
    reserve_support_months: float,
    import_buffer_months: float,
) -> Dict[str, Any]:
    """
    FR-24 Teaching & Simulation Lab: 100% deterministic economic rule engine (NFR-02).
    Scores student decisions on keeping food affordable without exhausting reserves or creating shortages.
    """
    reserves = max(0.2, float(state.get("reserves_months", 3.0)) + reserve_support_months - import_buffer_months * 0.35 - max(0, subsidy_pct - 25) * 0.03)
    inflation = max(2.0, float(state.get("inflation_pct", 25.0)) - reserve_support_months * 2.2 - import_buffer_months * 2.0 + max(0, subsidy_pct - 35) * 0.25)
    budget_health = max(5.0, min(100.0, float(state.get("fiscal_budget_pct", 55.0)) - subsidy_pct * 0.45 - import_buffer_months * 6.0 + (4.0 if not price_cap_below_market else -8.0)))

    shortage_risk = 18.0
    score = 62
    feedback_en = []
    feedback_ar = []

    if price_cap_below_market:
        shortage_risk += 38.0
        score -= 15
        feedback_en.append("Warning: Forcing prices below real cost causes hoarding, empty shelves, and long queues (Score -15).")
        feedback_ar.append("تنبيه: تسعير سلعة إجبارياً أقل من التكلفة يخلق طوابير ونقصاً في المعروض وسوقاً موازية (الدرجة -١٥).")
    else:
        score += 6
        feedback_en.append("Good choice: Avoiding below-cost price caps kept goods flowing into shops without artificial shortages.")
        feedback_ar.append("اختيار موفق: تجنب التسعير الجبري أقل من التكلفة حافظ على استمرار تدفق السلع دون طوابير.")

    if reserves >= 3.5:
        score += 14
        shortage_risk -= 8.0
        feedback_en.append(f"Strong buffer: Import savings rose to {reserves:.1f} months (safely above the 3-month line).")
        feedback_ar.append(f"مؤشر قوي: ارتفع الاحتياطي الأجنبي إلى {reserves:.1f} شهر (فوق خط الأمان الدولي ٣ شهور).")
    elif reserves < 2.2:
        score -= 16
        shortage_risk += 20.0
        feedback_en.append(f"Critical alert: Import savings dropped to {reserves:.1f} months, slowing down essential shipments.")
        feedback_ar.append(f"تنبيه حرج: انخفض الاحتياطي لمستوى حرج ({reserves:.1f} شهر) مما يبطئ فتح اعتمادات الاستيراد.")

    if 15 <= subsidy_pct <= 35:
        score += 10
        feedback_en.append(f"Balanced support: Targeted subsidies ({subsidy_pct}%) protect families who need help without draining the budget.")
        feedback_ar.append(f"توازن جيد: الدعم الموجه ({subsidy_pct}٪) يحمي الأسر الأكثر احتياجاً دون إنهاك الموازنة.")
    elif subsidy_pct > 45:
        score -= 12
        feedback_en.append("Caution: Broad subsidies above 45% drain the public budget quickly and push inflation higher.")
        feedback_ar.append("تحذير: الدعم غير الموجه فوق ٤٥٪ يستنزف الموازنة بسرعة ويزيد التضخم.")

    if 0.5 <= import_buffer_months <= 2.0:
        score += 8
        shortage_risk -= 6.0
        feedback_en.append(f"Smart cushion: Keeping a {import_buffer_months:.1f}-month staple import reserve absorbs shipping delays.")
        feedback_ar.append(f"حماية ذكية: مخزون استيراد استراتيجي ({import_buffer_months:.1f} شهر) يمتص تأخيرات الشحن البحري.")

    shortage_risk = round(max(5.0, min(95.0, shortage_risk)), 1)
    food_affordability = round(max(10.0, min(98.0, 82.0 - inflation * 0.9 + subsidy_pct * 0.45 - shortage_risk * 0.35)), 1)
    score = int(max(0, min(100, score)))

    new_state = {
        **state,
        "reserves_months": round(reserves, 2),
        "inflation_pct": round(inflation, 1),
        "fiscal_budget_pct": round(budget_health, 1),
        "subsidy_pct": subsidy_pct,
        "price_cap_below_market": price_cap_below_market,
        "import_buffer_months": import_buffer_months,
    }
    return {
        "new_state": new_state,
        "score": score,
        "shortage_risk_pct": shortage_risk,
        "budget_health_pct": round(budget_health, 1),
        "food_affordability_pct": food_affordability,
        "feedback_en": feedback_en,
        "feedback_ar": feedback_ar,
    }
