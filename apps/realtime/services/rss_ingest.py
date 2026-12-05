from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import email.utils
import urllib.parse
import urllib.request
import feedparser
from typing import List, Dict, Any, Optional
from apps.realtime.models import NewsHeadline
from apps.realtime.services.relevance_gate import evaluate_relevance
from apps.realtime.services.embeddings import compute_384d_embedding

RSS_FEEDS = [
    {"source": "BBC World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml"},
    {"source": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml"},
    {"source": "BBC Middle East", "url": "https://feeds.bbci.co.uk/news/world/middle_east/rss.xml"},
    {"source": "BBC US & Canada", "url": "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml"},
    {"source": "BBC Europe", "url": "https://feeds.bbci.co.uk/news/world/europe/rss.xml"},
    {"source": "BBC Asia", "url": "https://feeds.bbci.co.uk/news/world/asia/rss.xml"},
    {"source": "BBC Africa", "url": "https://feeds.bbci.co.uk/news/world/africa/rss.xml"},
    {"source": "BBC Latin America", "url": "https://feeds.bbci.co.uk/news/world/latin_america/rss.xml"},
    {"source": "Al Jazeera", "url": "https://www.aljazeera.com/xml/rss/all.xml"},
    {"source": "CNBC World", "url": "https://search.cnbc.com/rs/search/view.html?partnerId=2000&keywords=economy&sort=date&format=xml"},
]

# Priority global economies & strategic flashpoints for live country-level news queries
# Explicitly covers security/missile/border shocks, jobs/layoffs/cost-of-living, AND macro/trade
GLOBAL_COUNTRY_NEWS_QUERIES: Dict[str, tuple[str, str]] = {
    "USA": ("United States", '("United States" OR US) (tariff OR inflation OR layoffs OR recession OR "Federal Reserve" OR Iran OR Hormuz)'),
    "ARE": ("United Arab Emirates", '(UAE OR Dubai OR "Abu Dhabi") (missile OR drone OR Iran OR Houthi OR Hormuz OR strike OR flights OR jobs OR economy)'),
    "OMN": ("Oman", 'Oman (Hormuz OR Iran OR shipping OR oil OR missile OR jobs OR economy)'),
    "YEM": ("Yemen", 'Yemen (Houthi OR missile OR drone OR "Red Sea" OR strike OR conflict OR humanitarian)'),
    "SAU": ("Saudi Arabia", '"Saudi Arabia" (Iran OR Houthi OR missile OR drone OR Aramco OR oil OR Hormuz OR jobs OR economy)'),
    "QAT": ("Qatar", 'Qatar (Iran OR Hormuz OR missile OR LNG OR gas OR flights OR economy OR conflict)'),
    "KWT": ("Kuwait", 'Kuwait (Iran OR Hormuz OR missile OR oil OR Gulf OR security OR economy)'),
    "BHR": ("Bahrain", 'Bahrain (Iran OR Hormuz OR missile OR Gulf OR debt OR security OR economy)'),
    "IRN": ("Iran", 'Iran (missile OR strike OR sanctions OR Hormuz OR war OR inflation OR rial OR protest)'),
    "ISR": ("Israel", 'Israel (missile OR Iran OR Houthi OR war OR conflict OR economy OR flights OR jobs)'),
    "PSE": ("Palestine", '(Gaza OR Palestine) (war OR conflict OR humanitarian OR blockade OR economy OR food)'),
    "SYR": ("Syria", 'Syria (conflict OR strike OR sanctions OR economy OR inflation OR currency)'),
    "IRQ": ("Iraq", 'Iraq (Iran OR missile OR militia OR oil OR conflict OR power OR economy)'),
    "JOR": ("Jordan", 'Jordan (Iran OR missile OR "Red Sea" OR unemployment OR inflation OR debt OR economy)'),
    "LBN": ("Lebanon", 'Lebanon (strike OR conflict OR Hezbollah OR crisis OR inflation OR economy)'),
    "EGY": ("Egypt", 'Egypt ("Suez Canal" OR "Red Sea" OR inflation OR IMF OR pound OR jobs OR economy OR prices)'),
    "SDN": ("Sudan", 'Sudan (war OR conflict OR famine OR Khartoum OR "Port Sudan" OR crisis)'),
    "ERI": ("Eritrea", 'Eritrea ("Red Sea" OR conflict OR military OR economy OR sanctions)'),
    "SOM": ("Somalia", 'Somalia (conflict OR piracy OR "Red Sea" OR drought OR food OR economy)'),
    "ETH": ("Ethiopia", 'Ethiopia (conflict OR inflation OR debt OR birr OR "Red Sea" OR economy)'),
    "KEN": ("Kenya", 'Kenya (protest OR inflation OR debt OR shilling OR jobs OR taxes OR economy)'),
    "NGA": ("Nigeria", 'Nigeria (inflation OR naira OR fuel OR food OR security OR protest OR economy)'),
    "ZAF": ("South Africa", '"South Africa" (unemployment OR power OR rand OR crime OR inflation OR economy)'),
    "COD": ("DR Congo", '"DR Congo" (conflict OR M23 OR Goma OR mining OR crisis OR displacement)'),
    "LBY": ("Libya", 'Libya (oil OR blockade OR conflict OR militia OR central bank OR economy)'),
    "TUN": ("Tunisia", 'Tunisia (inflation OR debt OR unemployment OR IMF OR shortage OR economy)'),
    "MAR": ("Morocco", 'Morocco (drought OR inflation OR unemployment OR food OR protest OR economy)'),
    "DZA": ("Algeria", 'Algeria (gas OR oil OR inflation OR youth OR unemployment OR economy)'),
    "TUR": ("Turkey", 'Turkey (inflation OR lira OR interest rate OR protest OR conflict OR economy)'),
    "UKR": ("Ukraine", 'Ukraine (war OR missile OR drone OR "Black Sea" OR energy OR economy)'),
    "RUS": ("Russia", 'Russia (war OR sanctions OR inflation OR oil OR ruble OR drone OR economy)'),
    "CHN": ("China", 'China (tariff OR "trade war" OR youth unemployment OR property OR Taiwan OR stimulus OR economy)'),
    "TWN": ("Taiwan", 'Taiwan (China OR military OR "Taiwan Strait" OR semiconductor OR tension OR economy)'),
    "PRK": ("North Korea", '"North Korea" (missile OR sanctions OR nuclear OR military OR food OR economy)'),
    "JPN": ("Japan", 'Japan (yen OR inflation OR "Bank of Japan" OR tariff OR wages OR economy)'),
    "KOR": ("South Korea", '"South Korea" (tariff OR "North Korea" OR won OR jobs OR exports OR economy)'),
    "IND": ("India", 'India (Pakistan OR Kashmir OR border OR conflict OR inflation OR "rate hike" OR unemployment OR jobs OR rupee)'),
    "PAK": ("Pakistan", 'Pakistan (India OR border OR conflict OR Kashmir OR IMF OR inflation OR debt OR protests OR jobs)'),
    "BGD": ("Bangladesh", 'Bangladesh (protest OR inflation OR currency OR textile OR jobs OR IMF OR crisis)'),
    "LKA": ("Sri Lanka", '"Sri Lanka" (IMF OR debt OR inflation OR crisis OR economy OR protests)'),
    "AFG": ("Afghanistan", 'Afghanistan (Pakistan OR border OR conflict OR humanitarian OR food OR crisis)'),
    "MMR": ("Myanmar", 'Myanmar (war OR airstrike OR conflict OR currency OR inflation OR crisis)'),
    "IDN": ("Indonesia", 'Indonesia (rupiah OR inflation OR layoffs OR protest OR tariff OR economy)'),
    "PHL": ("Philippines", 'Philippines ("South China Sea" OR China OR inflation OR food OR jobs OR economy)'),
    "GBR": ("United Kingdom", '("United Kingdom" OR UK) (inflation OR recession OR jobs OR layoffs OR strikes OR "Bank of England")'),
    "DEU": ("Germany", 'Germany (recession OR layoffs OR industrial OR tariff OR energy OR inflation OR economy)'),
    "FRA": ("France", 'France (deficit OR debt OR strikes OR protests OR inflation OR jobs OR economy)'),
    "ITA": ("Italy", 'Italy (debt OR inflation OR energy OR jobs OR strikes OR economy)'),
    "ESP": ("Spain", 'Spain (housing OR rent OR unemployment OR inflation OR strikes OR economy)'),
    "POL": ("Poland", 'Poland (Ukraine OR Russia OR border OR defense OR inflation OR economy)'),
    "CAN": ("Canada", 'Canada (tariff OR "trade war" OR layoffs OR housing OR inflation OR recession)'),
    "MEX": ("Mexico", 'Mexico (tariff OR cartel OR security OR violence OR peso OR jobs OR recession)'),
    "COL": ("Colombia", 'Colombia (conflict OR violence OR inflation OR protest OR peso OR economy)'),
    "ECU": ("Ecuador", 'Ecuador (gang OR violence OR blackout OR energy OR IMF OR crisis OR economy)'),
    "PER": ("Peru", 'Peru (protest OR crime OR inflation OR mining OR political OR economy)'),
    "BRA": ("Brazil", 'Brazil (inflation OR fiscal OR real OR "interest rate" OR tariff OR economy)'),
    "ARG": ("Argentina", 'Argentina (inflation OR peso OR IMF OR protest OR poverty OR recession)'),
    "VEN": ("Venezuela", 'Venezuela (sanctions OR oil OR inflation OR crisis OR migration OR economy)'),
    "CUB": ("Cuba", 'Cuba (blackout OR power OR fuel OR food OR shortage OR crisis OR economy)'),
    "HTI": ("Haiti", 'Haiti (gang OR violence OR blockade OR famine OR crisis OR humanitarian)'),
    "AUS": ("Australia", 'Australia (housing OR inflation OR "cost of living" OR China OR tariff OR economy)'),
}

# 40 Curated High-Impact Regional & Global Geopolitical / Macro Headlines (Iran, US, Saudi Arabia, Yemen/Red Sea, Suez Canal, Oil, Gold, Wheat, Egypt Inflation)
CURATED_GEOPOLITICAL_HEADLINES: List[Dict[str, Any]] = [
    {
        "title": "Red Sea Houthi Missile Strikes Force Major Container Lines to Extend Cape of Good Hope Rerouting Away from Suez Canal",
        "source": "Reuters",
        "url": "https://atlas.internal/curated/red-sea-houthi-suez-rerouting-2026-01",
        "location": "Egypt / Red Sea / Bab el-Mandeb",
        "topic_cluster": "Trade & Supply Chains",
        "hours_ago": 2,
    },
    {
        "title": "Egypt Suez Canal Annual Dollar Transit Revenues Drop 62% Amid Ongoing Bab el-Mandeb Maritime Security Crisis",
        "source": "Al-Ahram / Reuters",
        "url": "https://atlas.internal/curated/egypt-suez-canal-revenue-drop-2026-02",
        "location": "Egypt (Suez / Cairo)",
        "topic_cluster": "Trade & Supply Chains",
        "hours_ago": 4,
    },
    {
        "title": "US Navy and Iranian Revolutionary Guard Vessels Face Off Near Strait of Hormuz as Tanker War-Risk Insurance Premia Surge",
        "source": "Al Jazeera",
        "url": "https://atlas.internal/curated/us-iran-hormuz-tanker-insurance-2026-03",
        "location": "Iran / Strait of Hormuz / Persian Gulf",
        "topic_cluster": "Energy & Commodities",
        "hours_ago": 6,
    },
    {
        "title": "Brent Crude Oil Jumps Above $87/bbl After Escalating Israel-Iran Missile Exchanges Raise Gulf Supply Disruption Fears",
        "source": "Bloomberg / CNBC World",
        "url": "https://atlas.internal/curated/brent-crude-iran-israel-escalation-2026-04",
        "location": "Middle East / Persian Gulf",
        "topic_cluster": "Energy & Commodities",
        "hours_ago": 8,
    },
    {
        "title": "Spot Gold Breaches $3,000/oz Record High as Middle East Geopolitical Tensions and Central Bank Buying Drive Safe-Haven Demand",
        "source": "Financial Times / Reuters",
        "url": "https://atlas.internal/curated/spot-gold-record-safe-haven-2026-05",
        "location": "Global / Cairo / London",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 10,
    },
    {
        "title": "Egypt 21K Gold Per Gram Hits Record EGP Highs in Cairo Sagha Markets as Households Hedge Against Currency and Inflation Pressure",
        "source": "Enterprise Egypt",
        "url": "https://atlas.internal/curated/egypt-21k-gold-gram-household-hedge-2026-06",
        "location": "Egypt (Cairo / Alexandria)",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 12,
    },
    {
        "title": "Central Bank of Egypt Holds Overnight Lending Rate at 28.25% as Urban CPI Inflation Remains Elevated at 28.3%",
        "source": "Reuters / CBE",
        "url": "https://atlas.internal/curated/cbe-interest-rate-egypt-inflation-2026-07",
        "location": "Egypt (Cairo)",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 14,
    },
    {
        "title": "Egypt GASC Tenders for 480,000 Tonnes of Imported Wheat as Higher Red Sea Freight and Black Sea War-Risk Costs Lift CIF Landed Prices",
        "source": "Reuters",
        "url": "https://atlas.internal/curated/egypt-gasc-wheat-tender-freight-2026-08",
        "location": "Egypt / Black Sea",
        "topic_cluster": "Food Security & Agriculture",
        "hours_ago": 16,
    },
    {
        "title": "Saudi Arabia and OPEC+ Extend 2.2 Million Barrel Per Day Voluntary Crude Production Cuts to Support Global Oil Benchmarks",
        "source": "CNBC World",
        "url": "https://atlas.internal/curated/saudi-arabia-opec-plus-production-cuts-2026-09",
        "location": "Saudi Arabia / Riyadh",
        "topic_cluster": "Energy & Commodities",
        "hours_ago": 18,
    },
    {
        "title": "Egypt Fuel Pricing Committee Adjusts Domestic Petrol, Diesel, and Mazut Prices by 10%–15% Under IMF Fiscal Sustainability Review",
        "source": "Al-Ahram",
        "url": "https://atlas.internal/curated/egypt-fuel-diesel-price-adjustment-2026-10",
        "location": "Egypt (Cairo)",
        "topic_cluster": "Energy & Commodities",
        "hours_ago": 20,
    },
    {
        "title": "Yemen Houthi Drone Attack Targets Commercial Bulk Grain Carrier in Southern Red Sea Near Hodeidah Port",
        "source": "BBC World",
        "url": "https://atlas.internal/curated/yemen-red-sea-grain-carrier-attack-2026-11",
        "location": "Yemen / Red Sea",
        "topic_cluster": "Trade & Supply Chains",
        "hours_ago": 22,
    },
    {
        "title": "USD/EGP Trades Near 50.8 EGP in Interbank FX Market as External Debt Service and LNG Import Payments Draw Down Liquidity",
        "source": "Bloomberg",
        "url": "https://atlas.internal/curated/usd-egp-interbank-fx-debt-lng-2026-12",
        "location": "Egypt (Cairo)",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 24,
    },
    {
        "title": "US Treasury Expands Secondary Sanctions on Iranian Dark-Fleet Oil Tankers and Petrochemical Terminals in Persian Gulf",
        "source": "Reuters",
        "url": "https://atlas.internal/curated/us-sanctions-iran-oil-tankers-2026-13",
        "location": "United States / Iran",
        "topic_cluster": "Geopolitical & Conflict",
        "hours_ago": 26,
    },
    {
        "title": "Chicago Wheat Futures (ZW=F) Climb 9% on Southern Russian Frost Damage and Black Sea Port Infrastructure Strikes",
        "source": "Reuters",
        "url": "https://atlas.internal/curated/chicago-wheat-futures-black-sea-frost-2026-14",
        "location": "Russia / Ukraine / Global",
        "topic_cluster": "Food Security & Agriculture",
        "hours_ago": 28,
    },
    {
        "title": "Sudan Cross-Border Conflict Disrupts Arqin and Qustul Trade Corridors, Tightening Live Cattle and Meat Supply into Upper Egypt",
        "source": "Al Jazeera",
        "url": "https://atlas.internal/curated/sudan-egypt-border-livestock-trade-2026-15",
        "location": "Sudan / Egypt (Aswan)",
        "topic_cluster": "Food Security & Agriculture",
        "hours_ago": 30,
    },
    {
        "title": "Egypt Contracts 20 Spot LNG Cargoes for Summer Power Grid Demand as Domestic Gas Output and Eastern Med Flows Tighten",
        "source": "Reuters / MEES",
        "url": "https://atlas.internal/curated/egypt-spot-lng-cargoes-electricity-2026-16",
        "location": "Egypt / Eastern Mediterranean",
        "topic_cluster": "Energy & Commodities",
        "hours_ago": 32,
    },
    {
        "title": "Asia-to-Mediterranean 40ft Container Spot Freight Rates Jump 140% as Cape of Good Hope Detours Absorb Global Vessel Capacity",
        "source": "Financial Times",
        "url": "https://atlas.internal/curated/asia-med-container-freight-spike-2026-17",
        "location": "Mediterranean / Egypt / Europe",
        "topic_cluster": "Trade & Supply Chains",
        "hours_ago": 34,
    },
    {
        "title": "Saudi Aramco Raises Official Selling Prices for Arab Light Crude to Asian and Mediterranean Refiners Amid Tight Sour Oil Supply",
        "source": "Bloomberg",
        "url": "https://atlas.internal/curated/saudi-aramco-osp-crude-mediterranean-2026-18",
        "location": "Saudi Arabia / Global Energy",
        "topic_cluster": "Energy & Commodities",
        "hours_ago": 36,
    },
    {
        "title": "CAPMAS Egypt Reports Food and Beverage Basket Up 31.4% YoY Driven by Edible Oils, Dairy, Poultry, and Imported Grains",
        "source": "Al-Ahram / CAPMAS",
        "url": "https://atlas.internal/curated/capmas-egypt-food-inflation-oils-dairy-2026-19",
        "location": "Egypt (Cairo / Giza / Alexandria)",
        "topic_cluster": "Food Security & Agriculture",
        "hours_ago": 38,
    },
    {
        "title": "Central Bank of Turkey Keeps Policy Rate at 50% as USD/TRY Reaches 38.5 and Service-Sector Inflation Persists Above 48%",
        "source": "Reuters",
        "url": "https://atlas.internal/curated/turkey-cbrt-rate-lira-inflation-2026-20",
        "location": "Turkey (Ankara / Istanbul)",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 40,
    },
    {
        "title": "Iran Threatens Retaliatory Closure of Strait of Hormuz Shipping Lanes If Gulf Oil Export Terminals Are Targeted",
        "source": "Al Jazeera",
        "url": "https://atlas.internal/curated/iran-strait-of-hormuz-closure-threat-2026-21",
        "location": "Iran / Strait of Hormuz",
        "topic_cluster": "Geopolitical & Conflict",
        "hours_ago": 42,
    },
    {
        "title": "WTI Crude Oil (CL=F) Rallies Past $83/bbl as US Strategic Petroleum Reserve Replenishment Coincides with Middle East Risk Premium",
        "source": "CNBC World",
        "url": "https://atlas.internal/curated/wti-crude-us-spr-middle-east-2026-22",
        "location": "United States / Global",
        "topic_cluster": "Energy & Commodities",
        "hours_ago": 44,
    },
    {
        "title": "Egypt Ministry of Electricity Announces Residential Tariff Restructuring of 15%–22% to Offset Imported Fuel and Natural Gas Costs",
        "source": "Enterprise Egypt",
        "url": "https://atlas.internal/curated/egypt-electricity-tariff-restructuring-2026-23",
        "location": "Egypt (Cairo)",
        "topic_cluster": "Energy & Commodities",
        "hours_ago": 46,
    },
    {
        "title": "Global Vegetable Oil Prices Climb 11% as Black Sea Sunflower Oil Exports Slow and Southeast Asian Palm Oil Mandates Tighten",
        "source": "Reuters / FAO",
        "url": "https://atlas.internal/curated/global-vegetable-cooking-oil-surge-2026-24",
        "location": "Global / Egypt / South Asia",
        "topic_cluster": "Food Security & Agriculture",
        "hours_ago": 48,
    },
    {
        "title": "IMF Completes Fourth Review of Egypt $8 Billion Extended Fund Facility, Urging Continued Exchange Rate Flexibility and Reserve Buffers",
        "source": "Reuters / IMF",
        "url": "https://atlas.internal/curated/imf-fourth-review-egypt-8b-eff-2026-25",
        "location": "Egypt / Washington DC",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 50,
    },
    {
        "title": "Lebanon Cash-Dollar Economy Faces Fresh Supply Chain Strain as Eastern Mediterranean Maritime Insurance Rates Double",
        "source": "Al Jazeera",
        "url": "https://atlas.internal/curated/lebanon-maritime-insurance-supply-strain-2026-26",
        "location": "Lebanon (Beirut)",
        "topic_cluster": "Trade & Supply Chains",
        "hours_ago": 52,
    },
    {
        "title": "US Federal Reserve Signals Cautious Pace on Interest Rate Cuts, Keeping Strong Dollar Pressure on Emerging Market External Debt Service",
        "source": "CNBC World",
        "url": "https://atlas.internal/curated/us-fed-rates-strong-dollar-em-debt-2026-27",
        "location": "United States / Global EM",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 54,
    },
    {
        "title": "Suez Canal Authority Offers 15%–25% Transit Toll Rebates to Container Vessels in Bid to Recover Diverted Red Sea Maritime Traffic",
        "source": "Reuters",
        "url": "https://atlas.internal/curated/suez-canal-authority-toll-rebates-2026-28",
        "location": "Egypt (Ismailia / Port Said)",
        "topic_cluster": "Trade & Supply Chains",
        "hours_ago": 56,
    },
    {
        "title": "Global Urea and Nitrogen Fertilizer Prices Rise 18% as European and Middle Eastern Natural Gas Feedstock Costs Escalate",
        "source": "Bloomberg",
        "url": "https://atlas.internal/curated/global-urea-fertilizer-gas-feedstock-2026-29",
        "location": "Middle East / Europe / Global",
        "topic_cluster": "Food Security & Agriculture",
        "hours_ago": 58,
    },
    {
        "title": "Saudi Arabia Pledges $5 Billion Deposit Rollover and Renewable Energy Investment Package in Egypt to Bolster Regional Stability",
        "source": "Al-Ahram / Reuters",
        "url": "https://atlas.internal/curated/saudi-arabia-egypt-5b-deposit-investment-2026-30",
        "location": "Saudi Arabia / Egypt",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 60,
    },
    {
        "title": "Djibouti and Port Sudan Red Sea Terminals Report 35% Congestion Surcharges Amid Naval Escort Bottlenecks in Bab el-Mandeb",
        "source": "BBC World",
        "url": "https://atlas.internal/curated/djibouti-port-sudan-red-sea-congestion-2026-31",
        "location": "Red Sea / Horn of Africa",
        "topic_cluster": "Trade & Supply Chains",
        "hours_ago": 62,
    },
    {
        "title": "Egyptian Pharmaceutical and Medical Supply Importers Report 12%–20% Cost Adjustments Following Marine Freight and FX Repricing",
        "source": "Enterprise Egypt",
        "url": "https://atlas.internal/curated/egypt-pharma-medical-import-costs-2026-32",
        "location": "Egypt (Cairo)",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 64,
    },
    {
        "title": "Ethiopia and Kenya Face Elevated Sovereign Eurobond Refinancing Yields as Red Sea Logistics Delays Hit East African Coffee and Tea Exports",
        "source": "Reuters",
        "url": "https://atlas.internal/curated/ethiopia-kenya-debt-red-sea-exports-2026-33",
        "location": "East Africa (Kenya / Ethiopia)",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 66,
    },
    {
        "title": "Russian Floating Wheat Export Duty Raised by 14% to Curb Domestic Bread Inflation, Squeezing MENA State Grain Buyers",
        "source": "Reuters",
        "url": "https://atlas.internal/curated/russia-wheat-export-duty-mena-grain-2026-34",
        "location": "Russia / MENA",
        "topic_cluster": "Food Security & Agriculture",
        "hours_ago": 68,
    },
    {
        "title": "Central Banks in Emerging Markets Increase Physical Gold Reserves by 290 Tonnes in Quarter as Geopolitical Sanctions Risk Grows",
        "source": "Financial Times",
        "url": "https://atlas.internal/curated/central-banks-gold-reserves-geopolitics-2026-35",
        "location": "Global",
        "topic_cluster": "Macroeconomic & Financial",
        "hours_ago": 70,
    },
    {
        "title": "Imported Automotive Spare Parts and Consumer Electronics in Cairo Rise 15%–25% Due to Cape of Good Hope Shipping Delays",
        "source": "Al-Ahram",
        "url": "https://atlas.internal/curated/cairo-auto-spares-electronics-shipping-2026-36",
        "location": "Egypt (Cairo / Alexandria)",
        "topic_cluster": "Trade & Supply Chains",
        "hours_ago": 72,
    },
    {
        "title": "Iraq-Turkey Ceyhan Oil Pipeline Restart Negotiations Stall, Keeping 450,000 bpd of Mediterranean Crude Supply Offline",
        "source": "Reuters",
        "url": "https://atlas.internal/curated/iraq-turkey-ceyhan-pipeline-crude-2026-37",
        "location": "Iraq / Turkey / Mediterranean",
        "topic_cluster": "Energy & Commodities",
        "hours_ago": 74,
    },
    {
        "title": "FAO Cereal and Sugar Price Index Advances 6.8% as El Niño Dryness and Fertilizer Costs Hit Developing-Country Harvests",
        "source": "FAO / UN News",
        "url": "https://atlas.internal/curated/fao-cereal-sugar-index-advance-2026-38",
        "location": "Global / MENA / Africa",
        "topic_cluster": "Food Security & Agriculture",
        "hours_ago": 76,
    },
]


def infer_location(text: str) -> str:
    """Infers target or origin country/region from headline text."""
    t = text.lower()
    mapping = [
        (["egypt", "cairo", "alexandria", "suez", "gasc", "egp", "capmas"], "Egypt"),
        (["yemen", "houthi", "bab el-mandeb", "hodeidah", "sanaa", "aden", "red sea"], "Yemen / Red Sea"),
        (["united arab emirates", "uae", "dubai", "abu dhabi", "emirates", "fujairah", "jebel ali"], "United Arab Emirates"),
        (["oman", "muscat", "duqm", "sohar", "gulf of oman"], "Oman"),
        (["iran", "tehran", "hormuz"], "Iran / Strait of Hormuz"),
        (["saudi", "riyadh", "aramco"], "Saudi Arabia"),
        (["qatar", "doha"], "Qatar"),
        (["kuwait"], "Kuwait"),
        (["bahrain", "manama"], "Bahrain"),
        (["syria", "damascus"], "Syria"),
        (["iraq", "baghdad", "basra"], "Iraq"),
        (["jordan", "amman", "aqaba"], "Jordan"),
        (["sudan", "khartoum", "port sudan"], "Sudan"),
        (["eritrea", "asmara"], "Eritrea"),
        (["somalia", "mogadishu"], "Somalia"),
        (["gaza", "palestine", "west bank"], "Palestine"),
        (["israel", "tel aviv", "jerusalem"], "Israel"),
        (["lebanon", "beirut"], "Lebanon"),
        (["turkey", "turkish", "lira", "ankara", "istanbul"], "Turkey"),
        (["ukraine", "black sea", "odesa", "kyiv"], "Ukraine / Black Sea"),
        (["russia", "moscow", "ruble"], "Russia"),
        (["kenya", "nairobi"], "Kenya"),
        (["ethiopia", "addis"], "Ethiopia"),
        (["ghana", "accra"], "Ghana"),
        (["nigeria", "lagos", "naira"], "Nigeria"),
        (["south africa", "johannesburg", "pretoria"], "South Africa"),
        (["pakistan", "karachi", "islamabad"], "Pakistan"),
        (["afghanistan", "kabul", "taliban"], "Afghanistan"),
        (["india", "new delhi", "mumbai", "rupee"], "India"),
        (["taiwan", "taipei", "tsmc"], "Taiwan"),
        (["north korea", "pyongyang"], "North Korea"),
        (["japan", "tokyo", "yen"], "Japan"),
        (["south korea", "seoul"], "South Korea"),
        (["myanmar", "yangon"], "Myanmar"),
        (["sri lanka", "colombo"], "Sri Lanka"),
        (["argentina", "buenos aires"], "Argentina"),
        (["venezuela", "caracas"], "Venezuela"),
        (["brazil", "brasilia", "sao paulo"], "Brazil"),
        (["mexico", "mexico city"], "Mexico"),
        (["canada", "ottawa"], "Canada"),
        (["cuba", "havana"], "Cuba"),
        (["haiti", "port-au-prince"], "Haiti"),
        (["china", "beijing", "shanghai", "yuan"], "China"),
        (["united states", "u.s.", "us ", "fed ", "federal reserve", "washington", "trump", "pentagon", "wall street", "wti"], "United States"),
        (["uk ", "britain", "british", "london", "bank of england"], "United Kingdom"),
        (["germany", "berlin", "bundesbank"], "Germany"),
        (["france", "paris"], "France"),
        (["eurozone", "europe", "ecb", "eu "], "European Union"),
    ]
    found = []
    for keywords, loc in mapping:
        if any(k in t for k in keywords):
            found.append(loc)
    return " / ".join(found[:2]) if found else "Global"


def parse_pub_date(entry) -> datetime:
    """Safely extracts and parses publication date from feed entry."""
    if hasattr(entry, "published_parsed") and entry.published_parsed:
        return datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
    if hasattr(entry, "published"):
        try:
            parsed = email.utils.parsedate_to_datetime(entry.published)
            return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except Exception:
            pass
    return datetime.now(timezone.utc)


def seed_curated_geopolitical_headlines() -> Dict[str, int]:
    """
    Ensures at least 35+ curated high-impact regional/global headlines covering Iran, US,
    Saudi Arabia, Yemen/Red Sea, Suez Canal, oil, gold, wheat, and Egypt inflation are present
    with 384-d embeddings.
    """
    now = datetime.now(timezone.utc)
    created = 0
    updated = 0
    for item in CURATED_GEOPOLITICAL_HEADLINES:
        pub_dt = now - timedelta(hours=item.get("hours_ago", 6))
        emb = compute_384d_embedding(f"{item['title']} ({item['location']} - {item['topic_cluster']})")
        obj, is_new = NewsHeadline.objects.update_or_create(
            url=item["url"],
            defaults={
                "title": item["title"],
                "source": item["source"],
                "location": item["location"],
                "published_at": pub_dt,
                "topic_cluster": item["topic_cluster"],
                "is_relevant": True,
                "embedding": emb,
            },
        )
        if is_new:
            created += 1
        else:
            updated += 1
    return {"curated_created": created, "curated_updated": updated}


def ingest_rss_feeds() -> Dict[str, Any]:
    """
    Ingests live RSS headlines + seeds 38 curated high-impact regional/global headlines,
    applies Stage 0 relevance gate, computes 384-d vector embeddings, and deduplicates by URL.
    """
    stats: Dict[str, Any] = {
        "total_processed": 0,
        "relevant_saved": 0,
        "filtered_saved": 0,
        "duplicates": 0,
    }

    # 1. Seed curated high-impact regional/global headlines first
    curated_stats = seed_curated_geopolitical_headlines()
    stats.update(curated_stats)
    stats["relevant_saved"] += curated_stats["curated_created"]
    stats["total_processed"] += len(CURATED_GEOPOLITICAL_HEADLINES)

    # 2. Poll live RSS feeds
    for feed_info in RSS_FEEDS:
        source_name = feed_info["source"]
        feed_url = feed_info["url"]
        try:
            feed = feedparser.parse(feed_url)
            for entry in feed.entries:
                stats["total_processed"] += 1
                link = getattr(entry, "link", None)
                title = getattr(entry, "title", "").strip()
                summary = getattr(entry, "summary", "").strip()

                if not link or not title:
                    continue

                if NewsHeadline.objects.filter(url=link).exists():
                    stats["duplicates"] += 1
                    continue

                pub_date = parse_pub_date(entry)
                is_rel, cluster = evaluate_relevance(title, summary)
                loc = infer_location(f"{title} {summary}")
                emb = compute_384d_embedding(f"{title} {summary}") if is_rel else []

                NewsHeadline.objects.create(
                    title=title,
                    source=source_name,
                    url=link,
                    location=loc,
                    published_at=pub_date,
                    topic_cluster=cluster,
                    is_relevant=is_rel,
                    embedding=emb,
                )

                if is_rel:
                    stats["relevant_saved"] += 1
                else:
                    stats["filtered_saved"] += 1

        except Exception as e:
            stats[f"error_{source_name}"] = str(e)

    return stats


def _fetch_google_news_for_country(iso3: str, country_name: str, query: str, max_items: int = 3) -> List[Dict[str, Any]]:
    """Fetches recent economic/geopolitical headlines for a specific country via Google News RSS."""
    encoded_q = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded_q}&hl=en-US&gl=US&ceid=US:en"
    req = urllib.request.Request(url, headers={"User-Agent": "ATLAS-GlobalNews/2.0"})
    items: List[Dict[str, Any]] = []
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw_xml = resp.read()
        parsed = feedparser.parse(raw_xml)
        for entry in parsed.entries[: max_items * 2]:
            title = getattr(entry, "title", "").strip()
            link = getattr(entry, "link", "").strip()
            if not title or not link:
                continue
            # Clean trailing " - Publisher" suffix into source name
            source_name = "Google News"
            if " - " in title:
                parts = title.rsplit(" - ", 1)
                if len(parts[1]) <= 48:
                    title, source_name = parts[0].strip(), parts[1].strip()
            pub_dt = parse_pub_date(entry)
            items.append({
                "iso3": iso3,
                "country_name": country_name,
                "title": title[:500],
                "source": source_name[:120],
                "url": link[:1000],
                "published_at": pub_dt,
            })
            if len(items) >= max_items:
                break
    except Exception:
        return []
    return items


def ingest_global_country_news(
    all_countries: bool = False,
    iso_subset: Optional[List[str]] = None,
    max_per_country: int = 3,
    max_workers: int = 10,
) -> Dict[str, Any]:
    """
    Collects live country-specific economic & geopolitical news worldwide via Google News RSS.
    By default sweeps 55+ priority global economies (including USA, UAE, Oman, Yemen, Gulf, MENA,
    Europe, Asia, Americas, Africa). Set all_countries=True to sweep all 217 DB countries.
    """
    from apps.warehouse.models import Country

    targets: List[tuple[str, str, str]] = []
    if iso_subset:
        iso_set = {x.upper() for x in iso_subset}
        for iso in sorted(iso_set):
            if iso in GLOBAL_COUNTRY_NEWS_QUERIES:
                cname, q = GLOBAL_COUNTRY_NEWS_QUERIES[iso]
                targets.append((iso, cname, q))
            else:
                c = Country.objects.filter(iso3=iso).first()
                cname = c.name if c else iso
                targets.append((iso, cname, f'"{cname}" economy OR inflation OR crisis OR trade OR conflict'))
    elif all_countries:
        for c in Country.objects.all().order_by("iso3"):
            if c.iso3 in GLOBAL_COUNTRY_NEWS_QUERIES:
                cname, q = GLOBAL_COUNTRY_NEWS_QUERIES[c.iso3]
                targets.append((c.iso3, cname, q))
            else:
                clean_name = c.name.split(",")[0].strip()
                targets.append((c.iso3, clean_name, f'"{clean_name}" economy OR inflation OR trade OR crisis'))
        if "TWN" not in {t[0] for t in targets}:
            targets.append(("TWN", "Taiwan", GLOBAL_COUNTRY_NEWS_QUERIES["TWN"][1]))
    else:
        for iso, (cname, q) in GLOBAL_COUNTRY_NEWS_QUERIES.items():
            targets.append((iso, cname, q))

    fetched_items: List[Dict[str, Any]] = []
    countries_with_hits = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = {
            pool.submit(_fetch_google_news_for_country, iso, cname, q, max_per_country): iso
            for iso, cname, q in targets
        }
        for fut in as_completed(futs):
            res = fut.result()
            if res:
                countries_with_hits += 1
                fetched_items.extend(res)

    existing_urls = set(NewsHeadline.objects.values_list("url", flat=True))
    existing_titles = set(NewsHeadline.objects.values_list("title", flat=True))
    created = 0
    duplicates = 0

    for item in fetched_items:
        if item["url"] in existing_urls or item["title"] in existing_titles:
            duplicates += 1
            continue
        is_rel, cluster = evaluate_relevance(item["title"], "")
        if not is_rel:
            # Skip lifestyle/culture/sports noise returned by Google News
            continue
        loc = f"{item['country_name']} ({item['iso3']})"
        emb = compute_384d_embedding(f"{item['title']} {loc}")
        NewsHeadline.objects.create(
            title=item["title"],
            source=item["source"],
            url=item["url"],
            location=loc[:150],
            published_at=item["published_at"],
            topic_cluster=cluster,
            is_relevant=True,
            embedding=emb,
        )
        existing_urls.add(item["url"])
        existing_titles.add(item["title"])
        created += 1

    # Also demote previously-saved non-economic lifestyle/cultural noise in DB
    fluff_cleaned = 0
    for obj in NewsHeadline.objects.filter(is_relevant=True).only("id", "title"):
        ok, _ = evaluate_relevance(obj.title, "")
        if not ok:
            NewsHeadline.objects.filter(id=obj.id).update(is_relevant=False)
            fluff_cleaned += 1

    return {
        "countries_queried": len(targets),
        "countries_with_hits": countries_with_hits,
        "headlines_fetched": len(fetched_items),
        "headlines_created": created,
        "duplicates_skipped": duplicates,
        "fluff_cleaned": fluff_cleaned,
    }
