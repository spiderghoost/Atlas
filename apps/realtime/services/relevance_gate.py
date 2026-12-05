from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional, Tuple

ECONOMIC_KEYWORDS = [
    r"\bgdp\b", r"\binflation\b", r"\binterest rate", r"\brate hike", r"\brate cut",
    r"\bcentral bank\b", r"\bdebt\b", r"\bcurrency\b", r"\bdevaluation\b", r"\bexchange rate\b",
    r"\bfx\b", r"\btariff", r"\bsanction", r"\btrade war\b", r"\bexport\b", r"\bimport\b",
    r"\bgrain\b", r"\bwheat\b", r"\boil\b", r"\bcrude\b", r"\bgas\b", r"\benergy\b", r"\bfood\b",
    r"\bfamine\b", r"\bdrought\b", r"\bblockade\b", r"\bport\b", r"\bshipping\b", r"\bcanal\b",
    r"\bdefault\b", r"\bimf\b", r"\bworld bank\b", r"\bbanking crisis\b", r"\bbailout\b",
    r"\bfiscal\b", r"\breserves\b", r"\bcommodity\b", r"\bsupply chain\b", r"\brecession\b",
    r"\bstagflation\b", r"\bsubsidy\b", r"\bremittance", r"\bshortage", r"\bblackout",
    r"\bpower cut", r"\belectricity\b", r"\bfuel\b", r"\bpetrol\b", r"\bdiesel\b",
    r"\blng\b", r"\bhormuz\b", r"\bsuez\b", r"\bred sea\b", r"\bbab el-mandeb\b",
]

JOBS_AND_HOUSEHOLD_KEYWORDS = [
    r"\bjob\b", r"\bjobs\b", r"\blayoff", r"\bjob cut", r"\bunemployment\b", r"\bhiring freeze\b",
    r"\bwage", r"\bsalary\b", r"\bcost of living\b", r"\brent\b", r"\bhousing\b", r"\bpoverty\b",
    r"\bgrocer", r"\bfood price", r"\bprice hike", r"\bprice surge", r"\btourism\b",
    r"\bflights? suspended\b", r"\bairspace\b", r"\bairline", r"\baviation\b", r"\bevacuat",
]

GEOPOLITICAL_KEYWORDS = [
    r"\bwar\b", r"\bconflict\b", r"\bmissile", r"\bdrone", r"\bairstrike", r"\brocket",
    r"\bstrike", r"\bshelling\b", r"\bbomb", r"\battack", r"\bclash", r"\bmilitary\b",
    r"\bhouthi", r"\bhezbollah\b", r"\bhamas\b", r"\bkashmir\b", r"\bborder tension",
    r"\bescalation\b", r"\bretaliat", r"\bintercep", r"\bceasefire\b", r"\btroops\b",
    r"\bterror", r"\binsurgent", r"\bpiracy\b", r"\bhijack", r"\btreaty\b", r"\belection\b",
    r"\bcoup\b", r"\brevolution\b", r"\bprotest", r"\briot", r"\bunrest\b", r"\bmartial law\b",
    r"\bsummit\b", r"\bdiplomat", r"\bgeopolitic", r"\bsecurity crisis\b",
]

NOISE_FLUFF_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"\bexhibition\b", r"\bheritage\b", r"\bcamel\b", r"\bmuseum\b", r"\bfestival\b",
        r"\bconcert\b", r"\bmovie\b", r"\bfilm\b", r"\bcelebrity\b", r"\bfashion\b",
        r"\bcricket\b", r"\bfootball\b", r"\bsoccer\b", r"\bolympic", r"\btennis\b",
        r"\brecipe\b", r"\bwedding\b", r"\btale of two\b", r"\btravel guide\b",
    ]
]

COMPILED_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (ECONOMIC_KEYWORDS + JOBS_AND_HOUSEHOLD_KEYWORDS + GEOPOLITICAL_KEYWORDS)
]

# Weighted shock patterns for real-time news severity scoring (channel, weight, regex)
SHOCK_RULES: List[Tuple[str, float, re.Pattern]] = [
    # Direct military, missile, drone & security strikes (directly disrupts safety, flights, tourism & jobs)
    ("security_strike", 9.5, re.compile(r"\b(missile|airstrike|air strike|drone attack|drone strike|ballistic|rocket attack|bombing|shelling|downed|warship|retaliatory strike)\b", re.I)),
    ("security_strike", 8.5, re.compile(r"\b(airspace closed|flights suspended|evacuation|invasion|full-scale war|cross-border clash|border clash|military clash|armed conflict|civil war|houthi attack|iran strike)\b", re.I)),
    ("security_strike", 7.0, re.compile(r"\b(war|conflict|houthi|hezbollah|kashmir|border tension|military escalation|insurgent|terror attack|coup|martial law|security crisis|tanker attack|ship attack)\b", re.I)),
    # Shipping, energy & trade choke-points
    ("trade_chokepoint", 8.0, re.compile(r"\b(hormuz blockade|strait of hormuz|red sea crisis|bab el-mandeb|suez canal.*(drop|plunge|halt|rerout)|port blockade|shipping halt|tanker war-risk)\b", re.I)),
    ("trade_chokepoint", 6.0, re.compile(r"\b(blockade|sanctions|tariff war|trade war|export ban|oil surge|oil spike|energy crisis|supply disruption|freight.*(jump|surge|spike))\b", re.I)),
    # Jobs, layoffs, social unrest & household cost-of-living squeeze
    ("jobs_household", 7.5, re.compile(r"\b(mass layoffs|layoffs|job cuts|hiring freeze|unemployment.*(surge|high|rise)|cost-of-living protest|violent protest|nationwide strike|revolution|riots|famine|food shortage|blackout|power outage|fuel queue)\b", re.I)),
    ("jobs_household", 5.5, re.compile(r"\b(protest|unrest|food prices|cost of living|housing crisis|rent surge|poverty|tourism drop|job losses|worker strike|water shortage)\b", re.I)),
    # Acute monetary, currency & sovereign-debt distress
    ("macro_shock", 7.5, re.compile(r"\b(sovereign default|debt default|currency crash|currency collapse|devaluation|hyperinflation|imf bailout|banking crisis|capital flight|fx shortage|reserve.*(plunge|exhaust))\b", re.I)),
    ("macro_shock", 5.5, re.compile(r"\b(surprise.*hike|rate hike|inflation.*(surge|spike|risks? grow|risks? rise|above target|jumps)|recession|downgrade|stagflation|debt distress|fiscal crisis)\b", re.I)),
]

# Resolution / de-escalation / passed-event signals:
# Prevents naive keyword alarms when a crisis has cooled, ended, been intercepted safely, or flights reopened.
RESOLUTION_PATTERN = re.compile(
    r"\b(ceasefire|truce|peace deal|peace talks|peace agreement|de-escalat\w*|calm returns|"
    r"tensions? ease\w*|flights? resume\w*|airspace reopens?|reopened|blockade lifted|"
    r"sanctions lifted|stopped\b.*\b(conflict|war|fighting|clashes)|averted|ended|"
    r"no casualties|no damage|intercepted safely|no injuries|recovers? after|rebounds? after|"
    r"stabiliz\w*|inflation (cools?|eases?|falls?|slows?|moderates?)|mediation efforts?|"
    r"strengthen business|promote trade|diplomatic talks)\b",
    re.IGNORECASE,
)

# Retrospective / anniversary references (past history, not an active shock today)
HISTORICAL_RETRO_PATTERN = re.compile(
    r"\b(anniversary|years ago|decades ago|years after|years later|seventy years|fifty years|"
    r"twenty years|ten years on|history of|remembering|commemorat\w*|looking back)\b",
    re.IGNORECASE,
)

# Active escalation override (e.g., "ceasefire collapses" or "fresh missile strikes" is NOT resolved)
ACTIVE_ESCALATION_PATTERN = re.compile(
    r"\b(ceasefire (collapses?|breaks?|broken|fails?|violated)|violates? truce|"
    r"new strikes?|fresh strikes?|renewed attacks?|under fire|clashes erupt|"
    r"war widens?|airspace closed|flights? suspended|escalat\w+ (conflict|war|attacks?|exchanges?)|"
    r"downed it with missile|ship attacks?|defy.*blockade)\b",
    re.IGNORECASE,
)

CHANNEL_LABELS: Dict[str, Tuple[str, str]] = {
    "security_strike": (
        "Active security / missile / border threats affecting safety, travel & jobs",
        "توترات أمنية وضربات صاروخية أو حدودية تؤثر على الأمان والسفر والوظائف",
    ),
    "trade_chokepoint": (
        "Shipping, energy & trade corridor disruptions raising business & import costs",
        "اضطرابات الشحن والطاقة وممرات التجارة التي ترفع تكاليف الاستيراد والأعمال",
    ),
    "jobs_household": (
        "Direct pressure on jobs, wages, protests & everyday household bills",
        "ضغوط مباشرة على الوظائف والرواتب والاحتجاجات وتكاليف المعيشة اليومية",
    ),
    "macro_shock": (
        "Acute inflation, interest-rate, currency or sovereign-debt shock signals",
        "مؤشرات تضخم حاد أو رفع فائدة مفاجئ أو ضغط عملة وديون",
    ),
}

HALF_LIFE_DAYS = 4.5
MAX_NEWS_AGE_DAYS = 30.0


def _parse_dt(val: Any) -> Optional[datetime]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    if isinstance(val, str) and val.strip():
        try:
            dt = datetime.fromisoformat(val.strip().replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            return None
    return None


def compute_recency_weight(published_at: Any, now_utc: Optional[datetime] = None) -> float:
    """
    Exponential half-life decay (4.5 days) so breaking shocks carry full weight today
    while passed events from 2–4 weeks ago fade automatically toward zero.
    """
    dt = _parse_dt(published_at)
    if dt is None:
        return 0.50
    now = now_utc or datetime.now(timezone.utc)
    age_days = max(0.0, (now - dt).total_seconds() / 86400.0)
    if age_days > MAX_NEWS_AGE_DAYS:
        return 0.0
    return round(0.5 ** (age_days / HALF_LIFE_DAYS), 4)


def evaluate_relevance(title: str, summary: str = "") -> Tuple[bool, str]:
    """
    Stage 0 Relevance Gate: Filters headlines to retain genuine macroeconomic,
    household/jobs, trade, or geopolitical/security signals and reject lifestyle/culture fluff.
    """
    text = f"{title} {summary}".strip()
    title_l = (title or "").lower()

    has_shock = any(rx.search(title or "") for _, _, rx in SHOCK_RULES)
    if not has_shock and any(rx.search(title_l) for rx in NOISE_FLUFF_PATTERNS):
        return False, "Unrelated"

    matches = [p for p in COMPILED_PATTERNS if p.search(text)]
    if not matches:
        return False, "Unrelated"

    text_lower = text.lower()
    if any(k in text_lower for k in ("missile", "drone", "airstrike", "houthi", "war", "conflict", "clash", "kashmir", "border", "coup", "revolution", "protest", "riot", "military", "sanction")):
        cluster = "Geopolitical & Conflict"
    elif any(k in text_lower for k in ("grain", "wheat", "food", "drought", "fertilizer", "famine", "grocer")):
        cluster = "Food Security & Agriculture"
    elif any(k in text_lower for k in ("oil", "crude", "gas", "brent", "opec", "energy", "pipeline", "lng", "hormuz", "blackout", "fuel")):
        cluster = "Energy & Commodities"
    elif any(k in text_lower for k in ("tariff", "trade", "export", "import", "port", "canal", "shipping", "supply chain", "red sea", "suez", "airspace", "flight")):
        cluster = "Trade & Supply Chains"
    else:
        cluster = "Macroeconomic & Financial"

    return True, cluster


def score_headline_shock(
    title: str,
    topic_cluster: str = "",
    published_at: Any = None,
    now_utc: Optional[datetime] = None,
) -> Tuple[float, str, str]:
    """
    Scores an individual headline's ACTIVE crisis/shock intensity on a 0–10 scale.
    Returns (effective_score, primary_channel, state) where state is one of:
      'active', 'resolved_or_cooling', 'historical', 'neutral'
    """
    t = (title or "").strip()
    if not t:
        return 0.0, "", "neutral"
    if any(rx.search(t) for rx in NOISE_FLUFF_PATTERNS) and not any(rx.search(t) for _, _, rx in SHOCK_RULES):
        return 0.0, "", "neutral"

    best_score = 0.0
    best_channel = ""
    hit_channels = set()
    for chan, weight, rx in SHOCK_RULES:
        if rx.search(t):
            hit_channels.add(chan)
            if weight > best_score:
                best_score = weight
                best_channel = chan

    if len(hit_channels) >= 2:
        best_score = min(10.0, best_score + 0.8)
    elif best_score == 0.0 and topic_cluster in ("Geopolitical & Conflict", "Food Security & Agriculture"):
        best_score = 1.8
        best_channel = "security_strike" if "Conflict" in topic_cluster else "jobs_household"

    # Distinguish ACTIVE shocks vs. PASSED/RESOLVED/HISTORICAL mentions
    is_active_override = bool(ACTIVE_ESCALATION_PATTERN.search(t))
    is_historical = bool(HISTORICAL_RETRO_PATTERN.search(t))
    is_resolved = bool(RESOLUTION_PATTERN.search(t))

    state = "active" if best_score > 0 else "neutral"
    if is_historical and not is_active_override:
        best_score *= 0.12
        state = "historical"
    elif is_resolved and not is_active_override:
        best_score *= 0.22
        state = "resolved_or_cooling"

    recency_w = compute_recency_weight(published_at, now_utc=now_utc)
    eff_score = round(best_score * recency_w, 2)
    return eff_score, best_channel, state


def analyze_country_live_news(
    headlines: List[Dict[str, Any]],
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Evaluates matched live headlines for a country with temporal half-life decay (4.5d)
    and active-vs-resolved polarity checking so past/ended battles or safe interceptions
    cool off instead of keeping a country falsely alarmed.
    """
    now = now_utc or datetime.now(timezone.utc)
    scored: List[Tuple[float, str, str, Dict[str, Any]]] = []
    channel_hits: Dict[str, float] = {}
    resolved_cnt = 0
    fresh_active_high = 0

    for h in headlines:
        sc, ch, state = score_headline_shock(
            h.get("title", ""),
            h.get("topic_cluster", ""),
            published_at=h.get("published_at"),
            now_utc=now,
        )
        if state == "resolved_or_cooling":
            resolved_cnt += 1
        if sc <= 0.05:
            continue
        scored.append((sc, ch, state, h))
        if state == "active" and sc >= 5.0:
            fresh_active_high += 1
        if ch and state == "active":
            channel_hits[ch] = channel_hits.get(ch, 0.0) + sc

    scored.sort(key=lambda x: x[0], reverse=True)
    top_scores = [x[0] for x in scored[:6]]

    if not top_scores:
        shock_pct = 0.0
    else:
        weighted_sum = sum(s * (0.74 ** idx) for idx, s in enumerate(top_scores))
        shock_pct = min(16.0, weighted_sum * 0.65)
        # If recent headlines show cooling/de-escalation AND there are no fresh active escalations, dampen further
        if resolved_cnt >= 1 and fresh_active_high == 0:
            shock_pct *= 0.62
        shock_pct = round(shock_pct, 1)

    ordered_chans = [c for c, _ in sorted(channel_hits.items(), key=lambda kv: -kv[1])[:3]]
    channels_en = [CHANNEL_LABELS[c][0] for c in ordered_chans if c in CHANNEL_LABELS]
    channels_ar = [CHANNEL_LABELS[c][1] for c in ordered_chans if c in CHANNEL_LABELS]

    cooling_note_en = ""
    cooling_note_ar = ""
    if resolved_cnt >= 1 and fresh_active_high == 0:
        cooling_note_en = "Recent news signals suggest tensions or disruptions may be easing or stabilizing."
        cooling_note_ar = "تشير الأخبار الحديثة إلى بوادر تهدئة أو استقرار تدريجي بعد الاضطرابات الأخيرة."

    prioritized = [x[3] for x in scored[:5]]
    if len(prioritized) < 5:
        seen_ids = {h.get("id") or h.get("title") for h in prioritized}
        for h in headlines:
            key = h.get("id") or h.get("title")
            if key in seen_ids:
                continue
            if any(rx.search(h.get("title", "")) for rx in NOISE_FLUFF_PATTERNS):
                continue
            prioritized.append(h)
            seen_ids.add(key)
            if len(prioritized) >= 5:
                break

    return {
        "live_news_shock_pct": shock_pct,
        "high_severity_count": fresh_active_high,
        "resolved_or_cooling_count": resolved_cnt,
        "cooling_note_en": cooling_note_en,
        "cooling_note_ar": cooling_note_ar,
        "channels_en": channels_en,
        "channels_ar": channels_ar,
        "prioritized_headlines": prioritized,
    }
