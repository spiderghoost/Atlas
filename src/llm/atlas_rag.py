"""
ATLAS Hybrid RAG & Country-to-Country Causal Transmission Engine
================================================================
Solves two critical flaws in naive LLM/news pipelines:
  1. False Causal Attribution (e.g., blaming a Florida opinion piece about Cuba's fuel
     embargo for "+108 to +230 EGP/month" on an Egyptian household's bills).
  2. Thin LLM Context — retrieves verified live telemetry, 384-d semantic matches over
     live NewsHeadline & HistoricalCrisis tables, official IMF/WDI/WGI country dossiers,
     and real bilateral trade/corridor links before generating any explanation.

Grounded strictly in real ATLAS SQLite, WDI/IMF, and ATLAS-CrisisEmbed (384-d) data.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from apps.realtime.models import CommodityLivePrice, HistoricalCrisis, NewsHeadline
from apps.realtime.services.embeddings import compute_384d_embedding, cosine_similarity
from src.early_warning.chronic_hardship import load_chronic_dossiers
from src.early_warning.geopolitical_overlay import COUNTRY_SEARCH_TERMS

# Regional & key bilateral supply-chain partners / chokepoints per user country
# Defines WHICH external countries & corridors genuinely transmit price shocks to a household.
REGIONAL_CORRIDOR_TERMS: Dict[str, Dict[str, Any]] = {
    "EGY": {
        "name_en": "Egypt",
        "name_ar": "مصر",
        "domestic": ["egypt", "egyptian", "cairo", "alexandria", "egp", "suez", "gasc", "capmas", "central bank of egypt", "cbe", "sinai", "aswan"],
        "corridor_terms": [
            "red sea", "bab el-mandeb", "houthi", "houthis", "yemen", "suez canal",
            "black sea", "ukraine", "russia", "russian", "wheat", "grain",
            "strait of hormuz", "persian gulf", "iran", "israel", "gaza", "lebanon",
            "saudi", "aramco", "uae", "qatar", "lng", "eastern med", "sudan", "opec",
        ],
        "corridor_isos": {"YEM", "SDN", "ISR", "PSE", "LBN", "IRN", "SAU", "ARE", "QAT", "UKR", "RUS", "TUR", "JOR", "LBY", "SYR", "IRQ", "OMN"},
        "trade_profile_en": "Egypt imports wheat primarily via the Black Sea (Russia/Ukraine) and Europe, relies on Suez Canal & Red Sea transit revenues, and imports fuel/LNG mainly from Gulf and Eastern Mediterranean markets.",
        "trade_profile_ar": "تستورد مصر القمح أساساً من البحر الأسود (روسيا وأوكرانيا) وأوروبا، وتعتمد على إيرادات قناة السويس والبحر الأحمر، وتستورد الطاقة والغاز المسال أساساً من الخليج وشرق المتوسط.",
    },
    "ARE": {
        "name_en": "the UAE",
        "name_ar": "الإمارات",
        "domestic": ["uae", "united arab emirates", "dubai", "abu dhabi", "fujairah", "jebel ali", "emirates", "etihad", "aed"],
        "corridor_terms": ["strait of hormuz", "persian gulf", "iran", "houthi", "yemen", "red sea", "saudi", "oman", "qatar", "bahrain", "kuwait", "opec", "oil", "aviation", "airspace", "us fed", "federal reserve", "dollar"],
        "corridor_isos": {"IRN", "YEM", "SAU", "OMN", "QAT", "BHR", "KWT", "ISR", "IRQ", "USA", "IND", "CHN", "EGY"},
        "trade_profile_en": "The UAE's AED is pegged to the US dollar (so US Fed rates pass straight into UAE loans/rent), while its aviation, shipping, tourism, and energy trade depend directly on Strait of Hormuz and Red Sea security.",
        "trade_profile_ar": "الدرهم الإماراتي مربوط بالدولار الأمريكي (فتنعكس الفائدة الأمريكية مباشرة على القروض)، بينما تعتمد قطاعات الطيران والشحن والسياحة والطاقة مباشرة على أمن مضيق هرمز والبحر الأحمر.",
    },
    "SAU": {
        "name_en": "Saudi Arabia",
        "name_ar": "السعودية",
        "domestic": ["saudi", "saudi arabia", "riyadh", "jeddah", "aramco", "sar"],
        "corridor_terms": ["opec", "strait of hormuz", "persian gulf", "red sea", "houthi", "yemen", "iran", "oil", "brent", "us fed", "federal reserve", "dollar"],
        "corridor_isos": {"IRN", "YEM", "ARE", "QAT", "BHR", "KWT", "OMN", "ISR", "EGY", "USA", "CHN", "PAK"},
        "trade_profile_en": "Saudi Arabia's SAR is pegged to the US dollar, while fiscal strength and shipping depend on global crude oil prices, Red Sea ports, and Strait of Hormuz security.",
        "trade_profile_ar": "الريال السعودي مربوط بالدولار الأمريكي، بينما تعتمد الميزانية والتجارة على أسعار النفط العالمية وأمن الملاحة في البحر الأحمر ومضيق هرمز.",
    },
    "IND": {
        "name_en": "India",
        "name_ar": "الهند",
        "domestic": ["india", "indian", "new delhi", "mumbai", "rupee", "rbi", "kashmir"],
        "corridor_terms": ["pakistan", "hormuz", "opec", "brent", "crude", "oil", "red sea", "china", "tariff", "us fed", "dollar", "rice", "edible oil"],
        "corridor_isos": {"PAK", "CHN", "IRN", "SAU", "ARE", "RUS", "USA", "BGD", "LKA", "QAT"},
        "trade_profile_en": "India imports over 80% of its crude oil (heavily via the Strait of Hormuz and Russia) and relies on stable monsoon harvests, rupee stability, and regional security along its borders.",
        "trade_profile_ar": "تستورد الهند أكثر من ٨٠٪ من نفطها الخام (عبر مضيق هرمز وروسيا)، وتتأثر الأسعار المحلية فيها بأسعار النفط العالمية والروبية وأمن الحدود الإقليمية.",
    },
    "PAK": {
        "name_en": "Pakistan",
        "name_ar": "باكستان",
        "domestic": ["pakistan", "pakistani", "islamabad", "karachi", "lahore", "rupee", "pkr"],
        "corridor_terms": ["india", "kashmir", "afghanistan", "imf", "hormuz", "lng", "oil", "brent", "saudi", "qatar", "china", "wheat"],
        "corridor_isos": {"IND", "AFG", "IRN", "SAU", "QAT", "ARE", "CHN", "USA"},
        "trade_profile_en": "Pakistan depends heavily on imported LNG and oil transiting the Strait of Hormuz, IMF financing, and remittance inflows from Gulf workers.",
        "trade_profile_ar": "تعتمد باكستان بدرجة كبيرة على استيراد الغاز والنفط عبر مضيق هرمز، وبرامج التمويل الدولية، وتحويلات العاملين في الخليج.",
    },
    "USA": {
        "name_en": "the United States",
        "name_ar": "الولايات المتحدة",
        "domestic": ["united states", "u.s.", "us ", "washington", "federal reserve", "wall street", "white house", "us tariff", "american", "wti"],
        "corridor_terms": ["china", "mexico", "canada", "europe", "tariff", "trade war", "oil", "brent", "hormuz", "iran", "taiwan", "semiconductor", "shipping"],
        "corridor_isos": {"CHN", "MEX", "CAN", "DEU", "GBR", "JPN", "KOR", "TWN", "IRN", "SAU", "RUS", "UKR"},
        "trade_profile_en": "US households feel global shocks mainly through gasoline/crude benchmarks, import tariffs on goods from China/Mexico/Canada/Europe, and Federal Reserve interest rates.",
        "trade_profile_ar": "تتأثر الأسر في الولايات المتحدة أساساً بأسعار الوقود العالمية والرسوم الجمركية على الواردات من الصين والمكسيك وكندا وأوروبا وأسعار فائدة الاحتياطي الفيدرالي.",
    },
}

# Truly global benchmark terms that affect almost every country's import/energy/FX costs
GLOBAL_BENCHMARK_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"\bbrent\b", r"\bwti\b", r"\bcrude oil\b", r"\boil prices?\b", r"\boil (jumps?|surges?|spikes?|soars?|falls?|drops?)\b",
        r"\bopec\b", r"\bspot gold\b", r"\bgold (hits?|breaches?|record|surges?)\b",
        r"\bchicago wheat\b", r"\bglobal (wheat|grain|food|freight|shipping|inflation|recession|economy|supply)\b",
        r"\bcontainer.*freight\b", r"\bfreight rates?\b", r"\bfederal reserve\b", r"\bfed (cuts?|hikes?|holds?|rates?)\b",
        r"\bworld bank\b", r"\bimf (warns?|cuts?|upgrades?|global)\b", r"\bus dollar\b", r"\bdollar index\b",
        r"\bsuez canal\b", r"\bstrait of hormuz\b", r"\bred sea\b", r"\bblack sea.*(grain|wheat|port)\b",
    ]
]

OPINION_PATTERNS = re.compile(
    r"(\|\s*opinion\b|\bopinion\s*:|\beditorial\b|\bcommentary\b|\bop-ed\b|\bcolumnist\b|\bletter to the editor\b)",
    re.IGNORECASE,
)

ISO_TAG_RE = re.compile(r"\(([A-Z]{3})\)")


def _extract_headline_iso(title: str, location: str) -> Optional[str]:
    m = ISO_TAG_RE.search(location or "")
    if m:
        return m.group(1).upper()
    blob = f"{title} {location}".lower()
    for iso, terms in COUNTRY_SEARCH_TERMS.items():
        for t in terms[:3]:
            if len(t) >= 4 and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", blob):
                return iso
    return None


def _country_label(iso: str, is_ar: bool = False) -> str:
    cfg = REGIONAL_CORRIDOR_TERMS.get(iso.upper())
    if cfg:
        return cfg["name_ar"] if is_ar else cfg["name_en"]
    chronic = load_chronic_dossiers().get("countries", {}).get(iso.upper(), {})
    name = (chronic.get("name") or iso).split(",")[0].strip()
    return name


def assess_headline_link_to_country(
    title: str,
    source: str,
    location: str,
    user_iso3: str = "EGY",
) -> Dict[str, Any]:
    """
    Determines HONESTLY whether a headline actually connects to the user's country
    through domestic events, real regional/trade corridors, or global commodity benchmarks —
    or whether it is an unrelated distant-country story / opinion column with ZERO direct bill impact.
    """
    u_iso = (user_iso3 or "EGY").upper()
    blob = f"{title or ''} {location or ''}".lower()
    headline_iso = _extract_headline_iso(title or "", location or "")
    is_opinion = bool(OPINION_PATTERNS.search(title or ""))

    cfg = REGIONAL_CORRIDOR_TERMS.get(u_iso)
    u_name_en = _country_label(u_iso, False)
    u_name_ar = _country_label(u_iso, True)
    h_name_en = _country_label(headline_iso, False) if headline_iso else (location or "abroad").split("(")[0].strip()

    # 1. Direct domestic hit
    dom_terms = (cfg["domestic"] if cfg else COUNTRY_SEARCH_TERMS.get(u_iso, [u_name_en.lower()]))
    is_domestic = (headline_iso == u_iso) or any(
        re.search(rf"(?<!\w){re.escape(t)}(?!\w)", blob) for t in dom_terms if len(t) >= 3
    )

    # 2. Global commodity / benchmark hit (Brent, OPEC, Wheat, Fed, Suez, Hormuz, Red Sea)
    is_global_bench = any(rx.search(blob) for rx in GLOBAL_BENCHMARK_PATTERNS)

    # 3. Regional / bilateral corridor hit
    is_regional = False
    if cfg:
        if headline_iso and headline_iso in cfg["corridor_isos"]:
            is_regional = True
        elif any(re.search(rf"(?<!\w){re.escape(t)}(?!\w)", blob) for t in cfg["corridor_terms"]):
            is_regional = True

    # Special guard: opinion pieces about distant non-partner countries (like Cuba embargo opinion in Florida)
    # are NEVER direct household bill drivers even if they contain the word "fuel" or "food"!
    if is_domestic:
        link_type = "direct_domestic"
        strength = 0.75 if is_opinion else 1.0
        reason_en = f"Directly involves {u_name_en}, so policy, currency, or local price shifts can touch household bills directly."
        reason_ar = f"يتعلق الخبر مباشرة بـ{u_name_ar}، لذا قد تنعكس التغييرات المحلية في الأسعار أو العملة أو السياسة مباشرة على فواتير الأسرة."
    elif is_global_bench and not (is_opinion and headline_iso and headline_iso not in (cfg["corridor_isos"] if cfg else set())):
        link_type = "global_benchmark"
        strength = 0.60 if is_opinion else 0.80
        reason_en = f"Moves a global commodity, shipping, or interest-rate benchmark that feeds into import costs in {u_name_en}."
        reason_ar = f"يؤثر الخبر على مؤشر عالمي للطاقة أو الغذاء أو الشحن أو الفائدة، مما ينعكس تدريجياً على تكاليف الاستيراد في {u_name_ar}."
    elif is_regional and not is_opinion:
        link_type = "regional_corridor"
        strength = 0.78
        reason_en = f"Involves a key regional trade, energy, or shipping corridor connected to {u_name_en} ({h_name_en})."
        reason_ar = f"يرتبط الخبر بممر تجاري أو إقليمي مهم للطاقة أو الشحن يؤثر على {u_name_ar}."
    else:
        link_type = "unrelated_local"
        strength = 0.0
        if is_opinion:
            reason_en = (
                f"This is an opinion column about {h_name_en}, not a confirmed policy or global market shock. "
                f"{u_name_en} does not rely on {h_name_en} for everyday fuel or food imports, so there is no direct impact on your monthly bills."
            )
            reason_ar = (
                f"هذا مقال رأي يخص {h_name_en} وليس قراراً فعلياً أو صدمة في الأسواق العالمية. "
                f"ولا تعتمد {u_name_ar} على {h_name_en} في واردات الوقود أو الغذاء اليومية، لذا لا يوجد تأثير مباشر على فواتيرك الشهرية."
            )
        else:
            reason_en = (
                f"This story is mainly local to {h_name_en}. Because {u_name_en} has no major direct fuel, grain, or supply-chain trade channel with {h_name_en}, "
                f"it has no direct impact on your monthly bills unless it spreads to global oil or freight benchmarks."
            )
            reason_ar = (
                f"هذا الخبر محلي بالأساس في {h_name_en}. وبما أن {u_name_ar} لا تعتمد بشكل مباشر على {h_name_en} في إمدادات الوقود أو الحبوب أو السلع الأساسية، "
                f"فلا يوجد تأثير مباشر على فواتيرك الشهرية ما لم يمتد لأسعار النفط أو الشحن العالمية."
            )

    return {
        "link_type": link_type,          # direct_domestic | regional_corridor | global_benchmark | unrelated_local
        "strength": strength,            # 0.0 for unrelated_local, 0.60..1.0 otherwise
        "is_opinion": is_opinion,
        "headline_iso": headline_iso,
        "headline_country": h_name_en,
        "user_iso": u_iso,
        "user_country_en": u_name_en,
        "user_country_ar": u_name_ar,
        "trade_profile_en": (cfg or {}).get("trade_profile_en", ""),
        "trade_profile_ar": (cfg or {}).get("trade_profile_ar", ""),
        "link_reason_en": reason_en,
        "link_reason_ar": reason_ar,
    }


def retrieve_rag_context(
    query_text: str,
    user_iso3: str = "EGY",
    headline_iso: Optional[str] = None,
    exclude_headline_id: Optional[int] = None,
    top_news: int = 3,
    top_crises: int = 2,
) -> Dict[str, Any]:
    """
    Genuine Hybrid RAG Retrieval across ATLAS live & historical stores:
      1. Live Commodity & FX prices from SQLite CommodityLivePrice
      2. User's country macro/5-year price reality & trade profile
      3. Headline's origin country 2000-2026 dossier (when cross-country)
      4. Top-K semantically similar live NewsHeadlines via 384-d ATLAS-CrisisEmbed cosine similarity
      5. Top-K semantically similar HistoricalCrisis precedents via 384-d cosine similarity
    """
    u_iso = (user_iso3 or "EGY").upper()
    q_vec = compute_384d_embedding(query_text or u_iso)

    # 1. Live market prices
    market_map: Dict[str, Dict[str, Any]] = {}
    for sym in ("EGP=X", "BZ=F", "GC=F", "ZW=F", "EURUSD=X"):
        row = CommodityLivePrice.objects.filter(symbol=sym).order_by("-timestamp").first()
        if row:
            market_map[sym] = {"name": row.name, "price": round(float(row.price), 2), "pct_24h": round(float(row.change_24h_pct or 0.0), 2)}

    # 2. Country dossiers (User country + Headline country)
    chronic_all = load_chronic_dossiers().get("countries", {})
    u_dos = chronic_all.get(u_iso, {})
    h_dos = chronic_all.get(headline_iso.upper(), {}) if headline_iso else {}

    # 3. Semantic 384-d retrieval over recent relevant NewsHeadlines
    related_news: List[Dict[str, Any]] = []
    cand_news = list(
        NewsHeadline.objects.filter(is_relevant=True)
        .exclude(id=exclude_headline_id)
        .order_by("-published_at")
        .only("id", "title", "source", "location", "topic_cluster", "embedding")[:220]
    )
    scored_news: List[Tuple[float, NewsHeadline]] = []
    for n in cand_news:
        if isinstance(n.embedding, list) and len(n.embedding) == len(q_vec):
            sim = cosine_similarity(q_vec, n.embedding)
            if sim >= 0.22:
                scored_news.append((sim, n))
    scored_news.sort(key=lambda x: x[0], reverse=True)
    for sim, n in scored_news[:top_news]:
        related_news.append({
            "title": n.title,
            "source": n.source,
            "location": n.location,
            "similarity": round(sim, 2),
        })

    # 4. Semantic 384-d retrieval over HistoricalCrisis precedents
    related_crises: List[Dict[str, Any]] = []
    scored_crises: List[Tuple[float, HistoricalCrisis]] = []
    for hc in HistoricalCrisis.objects.all().only("crisis_id", "name", "year", "summary", "embedding"):
        if isinstance(hc.embedding, list) and len(hc.embedding) == len(q_vec):
            sim = cosine_similarity(q_vec, hc.embedding)
            if sim >= 0.20:
                scored_crises.append((sim, hc))
    scored_crises.sort(key=lambda x: x[0], reverse=True)
    for sim, hc in scored_crises[:top_crises]:
        related_crises.append({
            "name": hc.name,
            "year": hc.year,
            "summary": (hc.summary or "")[:180],
            "similarity": round(sim, 2),
        })

    # Format compact, high-signal RAG text block for the LLM prompt
    u_imf = u_dos.get("imf_latest") or {}
    u_hum = u_dos.get("human_indicators") or {}
    cfg = REGIONAL_CORRIDOR_TERMS.get(u_iso, {})

    lines: List[str] = []
    if market_map:
        m_bits = [f"{v['name']}={v['price']} ({v['pct_24h']:+.1f}%)" for v in market_map.values()]
        lines.append("Live Markets: " + " | ".join(m_bits))
    if u_imf:
        lines.append(
            f"User Country ({u_iso}) Economy: CPI {u_imf.get('cpi_2025')}%->{u_imf.get('cpi_2026')}%, "
            f"5-Yr Price Level {u_imf.get('price_5y_multiplier', 1.0)}x (+{u_imf.get('cum_5y_inflation_pct', 0):.0f}%), "
            f"GDP {u_imf.get('gdp_growth_2025')}%->{u_imf.get('gdp_growth_2026')}%, "
            f"Youth Unemployment {u_hum.get('youth_unemployment_pct')}%."
        )
    if cfg.get("trade_profile_en"):
        lines.append(f"Trade & Supply Links ({u_iso}): {cfg['trade_profile_en']}")
    if h_dos and headline_iso and headline_iso.upper() != u_iso:
        h_imf = h_dos.get("imf_latest") or {}
        lines.append(
            f"Headline Country ({headline_iso}) Context: {h_dos.get('status_badge_en', '')}; "
            f"CPI {h_imf.get('cpi_2025')}%, GDP {h_imf.get('gdp_growth_2025')}%."
        )
    if related_news:
        lines.append("Related Live Headlines: " + " ; ".join(f"{r['title']} ({r['source']})" for r in related_news))
    if related_crises:
        lines.append("Historical Precedents: " + " ; ".join(f"{c['name']} ({c['year']})" for c in related_crises))

    sources_used = []
    if market_map:
        sources_used.append("Live FX & Commodity Prices")
    if u_imf:
        sources_used.append(f"{_country_label(u_iso, False)} Economic Profile")
    if cfg.get("trade_profile_en"):
        sources_used.append("Trade & Supply-Chain Map")
    if related_news:
        sources_used.append(f"{len(related_news)} Related Live Headlines")
    if related_crises:
        sources_used.append(f"{len(related_crises)} Past Crises")

    return {
        "context_text": "\n".join(lines),
        "market_map": market_map,
        "related_news": related_news,
        "related_crises": related_crises,
        "sources_used": sources_used,
    }
