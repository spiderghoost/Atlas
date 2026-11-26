from typing import List, Dict, Any

HISTORICAL_CRISES_DATA: List[Dict[str, Any]] = [
    # ── 1. ONGOING & RECENT MULTI-MONTH GEOPOLITICAL / MARITIME CORRIDOR CRISES ──
    {
        "crisis_id": "red-sea-houthi-suez-disruption-2023-2026",
        "name": "2023–2026 Red Sea & Suez Canal Houthi Maritime Shipping Disruption",
        "year": 2024,
        "region": "Middle East / Red Sea / Egypt / Global Maritime",
        "crisis_types": ["supply_chain", "trade_route", "freight", "geopolitical", "currency_crisis"],
        "summary": "Prolonged Bab el-Mandeb missile and drone attacks diverting 60%+ of Suez Canal container and tanker traffic around the Cape of Good Hope, slashing Egypt's FX canal revenues by over $6B annually.",
        "what_happened": "Starting November 2023 and persisting through 2024–2026, Houthi attacks on commercial vessels in the Bab el-Mandeb Strait forced major shipping lines (Maersk, Hapag-Lloyd, MSC) to reroute Europe-Asia cargo around Africa's Cape of Good Hope. Container transit times rose by 10–14 days, war-risk insurance premiums jumped tenfold to 0.7%–1.0% of hull value, Asia-Mediterranean spot container rates surged 150%–280%, and Egypt's Suez Canal dollar revenues plunged by 60%–70%, worsening domestic hard-currency scarcity and import inflation.",
        "transmission_channels": [
            "Bab el-Mandeb chokepoint diversion around Cape of Good Hope (+12 to 14 days transit)",
            "Suez Canal sovereign FX revenue drop (-60% to -70%, ~$6B–$7B annual hard-currency loss for Egypt)",
            "Marine war-risk insurance surcharge and bunker fuel cost passthrough into imported food and electronics",
            "Container equipment dislocation across Mediterranean and Red Sea ports"
        ],
        "real_world_outcomes": {
            "suez_transit_drop_pct": 65.0,
            "egypt_fx_revenue_loss_usd_billions": 6.5,
            "spot_freight_rate_increase_pct": 210.0,
            "imported_goods_passthrough_pct_range": [8.0, 18.0],
            "household_monthly_kitchen_impact_egp_range": [180, 340],
            "impacted_regions": ["Egypt", "Middle East", "East Africa", "European Union"]
        }
    },
    {
        "crisis_id": "us-iran-israel-hormuz-escalation-2024-2026",
        "name": "2024–2026 US–Iran–Israel–Gulf & Strait of Hormuz Geopolitical Escalation",
        "year": 2025,
        "region": "Middle East / Persian Gulf / Global Energy",
        "crisis_types": ["energy_shock", "geopolitical", "inflation", "currency_crisis"],
        "summary": "Direct missile exchanges, energy infrastructure threats, and naval confrontation near the Strait of Hormuz driving crude oil risk premiums, gold safe-haven surges, and EM currency pressure.",
        "what_happened": "Escalating military exchanges between Iran, Israel, and US coalition forces across 2024–2026—including tanker seizures, sanctions tightening on Iranian crude exports, and heightened alerts across Gulf energy infrastructure and the Strait of Hormuz (through which 20% of global petroleum passes)—triggered recurring Brent crude spikes toward $85–$105/bbl and pushed spot gold to historic highs above $2,700–$3,000/oz. Net energy importers in MENA and South Asia faced immediate fuel subsidy fiscal strain, logistics cost increases, and parallel-market FX flight into gold.",
        "transmission_channels": [
            "Strait of Hormuz energy chokepoint risk premium (21M barrels/day transit exposure)",
            "Brent crude & diesel transport cost passthrough into domestic food distribution",
            "Safe-haven capital flight into physical gold (24K/21K) and USD",
            "Fiscal budget strain on fuel-subsidizing importers (Egypt, Jordan, Pakistan, Tunisia)"
        ],
        "real_world_outcomes": {
            "brent_crude_spike_pct_range": [18.0, 38.0],
            "gold_safe_haven_surge_pct": 34.0,
            "transport_logistics_inflation_pp_range": [3.5, 7.5],
            "household_monthly_fuel_transport_impact_egp_range": [150, 310],
            "impacted_regions": ["Middle East", "North Africa", "Persian Gulf", "Global"]
        }
    },
    {
        "crisis_id": "egypt-fx-inflation-surge-2022-2024",
        "name": "Egypt 2022–2024 Multi-Stage Currency Devaluations & Food Inflation Surge",
        "year": 2023,
        "region": "Middle East & North Africa (Egypt)",
        "crisis_types": ["currency_devaluation", "inflation", "food_security", "balance_of_payments"],
        "summary": "Four successive EGP devaluations from 15.7 to ~49–50 EGP/USD following capital outflows and import backlogs, driving headline CPI to 38% and food inflation above 70%.",
        "what_happened": "Triggered by $20B+ in hot-money portfolio outflows after the 2022 Ukraine war and global monetary tightening, Egypt experienced acute FX shortages, dual exchange rates, and port import backlogs. Between March 2022 and March 2024, the Egyptian pound depreciated by over 68% against the US dollar (from 15.70 to ~49.50 EGP/USD), accompanied by 800 bps of CBE interest rate hikes, Ras El-Hekma $35B FDI recapitalization, and an expanded $8B IMF EFF facility. Household food prices surged 73.6% YoY at peak, forcing widespread dietary substitution and gold hedging.",
        "transmission_channels": [
            "Exchange rate passthrough on 60%+ imported food and intermediate industrial inputs",
            "Parallel FX market premium and letter-of-credit import bottlenecks",
            "Administered fuel, electricity, and subsidized bread price adjustments",
            "Monetary tightening (+800 bps policy rate) raising domestic debt service to >50% of revenues"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 68.5,
            "headline_inflation_peak_pct": 38.0,
            "food_inflation_peak_pct": 73.6,
            "household_purchasing_power_loss_pct_range": [28.0, 42.0],
            "household_monthly_basket_increase_egp_range": [1200, 2400]
        }
    },
    {
        "crisis_id": "egypt-devaluation-imf-2016",
        "name": "Egypt November 2016 Currency Float & Subsidy Reform Shock",
        "year": 2016,
        "region": "Middle East & North Africa (Egypt)",
        "crisis_types": ["currency_devaluation", "inflation", "fiscal_reform"],
        "summary": "Overnight floating of the Egyptian pound from 8.88 to 18.0 EGP/USD under a $12B IMF program, sending headline inflation to 33% in 2017.",
        "what_happened": "Following years of foreign reserve depletion after 2011 (reserves falling to $15B), the Central Bank of Egypt floated the EGP on November 3, 2016, raised policy rates by 300 bps, introduced a 13%–14% Value Added Tax, and cut fuel and electricity subsidies. The pound lost 50% of its value against the USD within weeks, headline urban CPI peaked at 33.0% in July 2017, and imported staple prices doubled before macroeconomic stabilization took hold in 2018–2019.",
        "transmission_channels": [
            "50% overnight exchange rate devaluation passthrough",
            "Simultaneous energy subsidy cuts and VAT introduction",
            "Working-capital cost shock for import-dependent manufacturers"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 51.0,
            "headline_inflation_peak_pct": 33.0,
            "fuel_price_increase_pct_range": [30.0, 80.0],
            "real_wage_erosion_pct": 19.5
        }
    },
    {
        "crisis_id": "sudan-civil-war-regional-shock-2023-2026",
        "name": "2023–2026 Sudan Armed Conflict & Cross-Border Trade / Refugee Shock",
        "year": 2023,
        "region": "North Africa / Horn of Africa (Sudan, Egypt, Chad, South Sudan)",
        "crisis_types": ["geopolitical", "food_security", "currency_crisis", "supply_chain"],
        "summary": "Full-scale civil war in Sudan collapsing national GDP by 40%, halting livestock/agricultural border corridors with Egypt, and displacing over 11 million people.",
        "what_happened": "Armed conflict erupting in April 2023 destroyed Khartoum's banking, industrial, and agricultural logistics network. The Sudanese pound collapsed from 600 to over 2,600 SDG/USD, famine conditions emerged across Darfur and Kordofan, South Sudanese oil pipeline exports via Port Sudan suffered interruptions, and cross-border livestock, sesame, and gum arabic supply chains into southern Egypt were severely disrupted while over 1.2 million displaced persons entered Egyptian cities, raising urban rental and staple demand.",
        "transmission_channels": [
            "Cross-border livestock and agricultural trade disruption into Egypt (Arqin/Qustul crossings)",
            "Urban housing rent and staple food demand pressure in Cairo, Aswan, and Alexandria",
            "Red Sea Port Sudan logistics and pipeline disruption",
            "Complete collapse of domestic banking clearing and hyperinflation"
        ],
        "real_world_outcomes": {
            "gdp_contraction_pct": 42.0,
            "currency_depreciation_pct": 78.0,
            "regional_meat_livestock_price_impact_pct_range": [12.0, 25.0],
            "displaced_population_millions": 11.2
        }
    },
    {
        "crisis_id": "gaza-eastern-med-shock-2023-2025",
        "name": "2023–2025 Gaza Conflict & Eastern Mediterranean Energy / Tourism Shock",
        "year": 2023,
        "region": "Middle East / Eastern Mediterranean",
        "crisis_types": ["geopolitical", "energy_shock", "trade_route", "balance_of_payments"],
        "summary": "Regional conflict temporarily halting Tamar offshore gas flows, depressing Eastern Med tourism bookings, and triggering regional trade and shipping disruptions.",
        "what_happened": "The outbreak of war in Gaza in October 2023 rapidly spilled over into Eastern Mediterranean energy, tourism, and maritime corridors. Precautionary shutdowns of the Tamar offshore gas field temporarily reduced pipeline gas supplies to Egypt's LNG liquefaction plants (Idku and Damietta), cutting winter European LNG exports and forcing Egypt to import spot LNG cargoes in 2024 at elevated prices. Regional tourism and cross-border trade in Egypt, Jordan, and Lebanon contracted sharply.",
        "transmission_channels": [
            "Eastern Mediterranean offshore natural gas pipeline flow interruptions",
            "Shift from net LNG exporter to spot LNG importer ($1B+ summer electricity fuel bill)",
            "Regional tourism risk aversion and airline route suspensions",
            "Heightened sovereign CDS spreads across neighboring Levantine and North African economies"
        ],
        "real_world_outcomes": {
            "egypt_lng_export_drop_pct": 75.0,
            "regional_tourism_booking_shock_pct_range": [15.0, 45.0],
            "electricity_load_shedding_hours_per_day": 2.0,
            "sovereign_cds_widening_bps": 240
        }
    },
    {
        "crisis_id": "lebanon-banking-collapse-2019-2024",
        "name": "Lebanon 2019–2024 Systemic Banking, Sovereign Default & Currency Collapse",
        "year": 2019,
        "region": "Middle East & North Africa (Lebanon)",
        "crisis_types": ["banking_crisis", "debt_crisis", "currency_crisis", "hyperinflation"],
        "summary": "Sovereign Eurobond default, informal banking capital controls ('lollars'), and 98% depreciation of the Lebanese lira from 1,507 to 89,500 LBP/USD.",
        "what_happened": "Following years of central bank financial engineering that absorbed commercial bank dollar deposits to finance twin fiscal and current account deficits, sudden-stop capital inflows in October 2019 caused a nationwide bank closure and informal deposit freeze. Lebanon defaulted on its $31B Eurobonds in March 2020, the 2020 Beirut Port explosion destroyed the country's primary grain silos, the currency lost 98.3% of its value, and cumulative triple-digit inflation lasted four consecutive years, dollarizing the entire retail economy.",
        "transmission_channels": [
            "Sovereign-bank nexus insolvency and commercial deposit freeze",
            "98% parallel exchange rate collapse and hyperinflation (>200% YoY)",
            "Elimination of central bank fuel, wheat, and medicine import subsidies",
            "Port grain silo destruction leaving <1 month strategic wheat buffer"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 98.3,
            "headline_inflation_peak_pct": 268.0,
            "gdp_contraction_cumulative_pct": 38.0,
            "cash_savings_real_loss_pct": 95.0
        }
    },
    {
        "crisis_id": "turkey-lira-crisis-2021-2023",
        "name": "Turkey 2021–2023 Unorthodox Monetary Policy & Lira Inflation Crisis",
        "year": 2021,
        "region": "Europe & Central Asia / Middle East (Turkey)",
        "crisis_types": ["currency_crisis", "inflation", "monetary_policy"],
        "summary": "Aggressive interest rate cuts amid rising inflation triggered a 75% Turkish lira slide and pushed CPI inflation to 85.5%.",
        "what_happened": "In late 2021, the Central Bank of the Republic of Turkey (CBRT) cut policy interest rates from 19% to 8.5% despite accelerating price pressures. The Turkish lira plunged from 8.3 to over 28–34 TRY/USD across 2021–2024. Official CPI inflation reached 85.5% in October 2022 (and returned to 75% in May 2024 before orthodox monetary tightening raised rates to 50%). Turkish households rushed into physical gold, FX-protected deposits (KKM), durable goods, and real estate to escape negative real interest rates.",
        "transmission_channels": [
            "Deeply negative real interest rates (-50% to -70%) sparking domestic dollarization and gold rush",
            "Energy and industrial input cost passthrough from rapid TRY depreciation",
            "FX-protected deposit scheme (KKM) contingent fiscal and central bank losses",
            "Wage-price spiral from repeated 30%–50% minimum wage adjustments"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 76.0,
            "headline_inflation_peak_pct": 85.5,
            "food_and_housing_inflation_pct": 99.0,
            "household_gold_demand_surge_pct": 88.0
        }
    },

    # ── 2. ORIGINAL 7 CORE HISTORICAL CRISES (PRESERVED & ENRICHED) ──
    {
        "crisis_id": "ukraine-grain-2022",
        "name": "Black Sea Grain & Fertilizer Corridor Disruption",
        "year": 2022,
        "region": "Eastern Europe / Global / MENA",
        "crisis_types": ["food_security", "supply_chain", "geopolitical", "inflation"],
        "summary": "Blockade of Ukrainian Black Sea ports halting 20M tonnes of wheat and corn exports and doubling global fertilizer prices.",
        "what_happened": "In February 2022, military conflict halted shipping from Chornomorsk, Odesa, and Pivdennyi ports—which previously supplied over 80% of Egypt's and Lebanon's imported wheat. Global benchmark Chicago wheat futures spiked 53% in two weeks to $12.94/bushel. Fertilizer input costs (ammonia, urea, potash) doubled, triggering acute bread, flour, and cooking oil inflation across import-dependent countries in North Africa, the Middle East, and East Africa.",
        "transmission_channels": [
            "Maritime export blockade (Black Sea route supplying 30% of global traded wheat)",
            "Fertilizer supply shock (potash and ammonia natural gas feedstock surge)",
            "Global commodity market margin calls, sunflower oil shortage, and export hoarding"
        ],
        "real_world_outcomes": {
            "wheat_futures_spike_pct": 53.0,
            "sunflower_cooking_oil_spike_pct": 68.0,
            "fao_food_index_peak": 159.7,
            "household_monthly_kitchen_impact_egp_range": [250, 480],
            "impacted_regions": ["Middle East", "North Africa", "Horn of Africa"]
        }
    },
    {
        "crisis_id": "suez-blockage-2021",
        "name": "Ever Given Suez Canal Blockage",
        "year": 2021,
        "region": "Middle East / Egypt / Global Maritime",
        "crisis_types": ["supply_chain", "trade_route", "freight"],
        "summary": "Container ship Ever Given ran aground in the Suez Canal, stranding $9.6B daily in global maritime transit.",
        "what_happened": "For six days in March 2021, the 400-meter ultra-large container vessel Ever Given obstructed the single-lane southern section of the Suez Canal. Over 369 vessels carrying livestock, crude oil, LNG, and consumer components queued, diverting maritime traffic around the Cape of Good Hope (+14 days sailing time). Spot container freight rates doubled, European manufacturing faced intermediate input delays, and global inventory buffers tightened for three months.",
        "transmission_channels": [
            "Bottleneck transit failure (12% of global trade volume, 30% of container traffic)",
            "Container repositioning disruption and European port congestion ripples",
            "Bunker fuel consumption and emergency shipping surcharge spikes"
        ],
        "real_world_outcomes": {
            "daily_trade_delay_usd_billions": 9.6,
            "spot_freight_rate_increase_pct": 100.0,
            "transit_delay_days": 14,
            "imported_goods_passthrough_pct_range": [4.0, 9.0]
        }
    },
    {
        "crisis_id": "global-food-crisis-2008",
        "name": "Global Food & Commodity Price Crisis 2007–2008",
        "year": 2008,
        "region": "Global / MENA / Sub-Saharan Africa",
        "crisis_types": ["food_security", "inflation", "export_restrictions"],
        "summary": "Record surge in primary agricultural commodities driven by biofuel demand, $147/bbl oil prices, and cascading grain export bans.",
        "what_happened": "Severe drought in major grain exporters coincided with record crude oil prices ($147/bbl), low global cereal stocks, and domino export restrictions imposed by over 30 countries (including India, Vietnam, and Egypt rice export bans, plus Argentina and Russia grain export taxes). International wheat rose 136% and rice jumped 217%. Bread riots erupted across 30+ developing countries as low-income household food budgets exceeded 65%–75% of disposable income.",
        "transmission_channels": [
            "Beggar-thy-neighbor export tariff and export ban contagion across 33 nations",
            "Crude oil input cost passthrough into agrochemicals, irrigation, and bulk ocean freight",
            "Biofuel feedstock diversion of corn and vegetable oils"
        ],
        "real_world_outcomes": {
            "rice_price_surge_pct": 217.0,
            "wheat_price_surge_pct": 136.0,
            "food_riots_countries_count": 30,
            "developing_household_food_budget_share_pct": 70.0
        }
    },
    {
        "crisis_id": "sri-lanka-default-2022",
        "name": "Sri Lanka Sovereign Debt & Balance of Payments Collapse",
        "year": 2022,
        "region": "South Asia",
        "crisis_types": ["debt_crisis", "currency_devaluation", "balance_of_payments", "food_security"],
        "summary": "Exhaustion of foreign reserves to <$50M usable FX, overnight currency peg collapse, fuel queues, and $51B sovereign debt default.",
        "what_happened": "Following deep 2019 tax cuts, pandemic tourism losses, and an abrupt 2021 ban on chemical fertilizers that slashed domestic rice and tea yields, Sri Lanka's foreign exchange reserves fell below 0.5 months of imports. Unable to pay for fuel, cooking gas, or medicine shipments, the central bank abandoned the LKR peg in March 2022, resulting in an 80% currency depreciation, 69.8% headline inflation (94% food inflation), 12-hour power blackouts, and a sovereign default on $51B in external obligations.",
        "transmission_channels": [
            "Foreign exchange reserve depletion (<0.5 months import cover)",
            "Import compression leading to nationwide fuel queues and electricity blackouts",
            "Agricultural supply collapse from sudden chemical fertilizer import ban",
            "Sovereign default rating downgrade locking out international capital markets"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 80.0,
            "headline_inflation_peak_pct": 69.8,
            "food_inflation_peak_pct": 94.0,
            "external_debt_defaulted_usd_billions": 51.0,
            "gdp_contraction_pct": 7.8
        }
    },
    {
        "crisis_id": "covid-supply-shock-2020",
        "name": "COVID-19 Global Supply Chain Dislocation & Lockdowns",
        "year": 2020,
        "region": "Global",
        "crisis_types": ["supply_chain", "demand_shock", "transportation", "inflation"],
        "summary": "Synchronous factory shutdowns and maritime port congestion causing 7x container freight rates and global semiconductor/goods shortages.",
        "what_happened": "Early 2020 pandemic lockdowns shuttered factories across Asia, Europe, and North America. A sudden shift in household consumption toward manufactured electronics and home goods collided with port labor quarantines and container imbalances, sending 40ft container shipping rates from $1,500 to over $10,500 and creating 18-month lead times on automotive and industrial microchips, seeding the 2021–2022 global goods inflation wave.",
        "transmission_channels": [
            "Synchronous labor restrictions and industrial plant quarantines",
            "Bullwhip inventory effect across multi-tier manufacturing supply chains",
            "Empty container equipment imbalances across trans-Pacific and Asia-Europe lanes"
        ],
        "real_world_outcomes": {
            "container_rate_increase_x": 7.0,
            "gdp_contraction_global_pct": 3.1,
            "semiconductor_shortage_duration_months": 18,
            "electronics_and_appliances_price_increase_pct_range": [15.0, 35.0]
        }
    },
    {
        "crisis_id": "asian-financial-crisis-1997",
        "name": "1997–1998 Asian Financial & Currency Contagion",
        "year": 1997,
        "region": "Southeast Asia / East Asia",
        "crisis_types": ["currency_crisis", "banking_crisis", "capital_flight", "debt_crisis"],
        "summary": "Collapse of the Thai Baht peg triggering regional currency runs, unhedged USD corporate debt defaults, and IMF rescues in Thailand, Indonesia, and South Korea.",
        "what_happened": "Speculative attacks and exhausting forward FX interventions forced the Bank of Thailand to float the baht on July 2, 1997. Heavy short-term, unhedged USD debt in the corporate and banking sectors triggered domino currency collapses across Indonesia (-83%), Thailand (-52%), South Korea (-50%), Malaysia, and the Philippines, accompanied by severe banking insolvencies, real output contractions, and $118B in IMF-led bailout packages.",
        "transmission_channels": [
            "Fixed exchange rate peg exhaustion and central bank forward book depletion",
            "Balance-sheet mismatch from short-term unhedged USD corporate borrowing",
            "Regional investor panic and sudden-stop capital flight across emerging market peers"
        ],
        "real_world_outcomes": {
            "thai_baht_depreciation_pct": 52.0,
            "indonesian_rupiah_depreciation_pct": 83.0,
            "regional_gdp_contraction_pct": 8.5,
            "indonesian_inflation_peak_pct": 58.4
        }
    },
    {
        "crisis_id": "opec-oil-embargo-1973",
        "name": "1973 First OPEC Oil Embargo & Global Stagflation",
        "year": 1973,
        "region": "Middle East / OECD / Global",
        "crisis_types": ["energy_shock", "stagflation", "geopolitical", "inflation"],
        "summary": "OAPEC oil production cut and export embargo quadrupling global crude oil prices from $3 to $12/bbl and triggering 1970s stagflation.",
        "what_happened": "In October 1973, Arab members of OPEC (OAPEC) proclaimed an oil embargo and sequential 5% monthly production cuts during the October 1973 Arab-Israeli War. World crude oil prices quadrupled from $2.90 to $11.65 per barrel by January 1974, causing fuel rationing, double-digit cost-push inflation (11%–24% across OECD nations), sharp equity market declines, and simultaneous recession.",
        "transmission_channels": [
            "Coordinated crude oil export embargo and sovereign production cuts",
            "Energy input cost passthrough across power generation, petrochemicals, and freight",
            "Cost-push inflation colliding with wage indexation and monetary tightening"
        ],
        "real_world_outcomes": {
            "crude_oil_price_surge_pct": 300.0,
            "oecd_inflation_peak_pct": 13.5,
            "stock_market_drop_pct": 45.0,
            "gold_price_surge_pct": 73.0
        }
    },

    # ── 3. ENERGY, OIL & COMMODITY SHOCKS (1979–2023) ──
    {
        "crisis_id": "iranian-revolution-oil-shock-1979",
        "name": "1979 Second Oil Shock (Iranian Revolution & Iran-Iraq War)",
        "year": 1979,
        "region": "Middle East / Persian Gulf / Global",
        "crisis_types": ["energy_shock", "geopolitical", "inflation", "stagflation"],
        "summary": "Loss of 4.8M bpd of Iranian oil production followed by the 1980 Iran-Iraq War, doubling crude prices to $39.50/bbl and sending gold to $850/oz.",
        "what_happened": "Oil sector strikes during the 1978–1979 Iranian Revolution removed nearly 7% of world crude supply, and panic stockpiling compounded by the सितंबर 1980 outbreak of the Iran-Iraq War more than doubled crude prices from $14 to $39.50/bbl. Gold surged over 300% to $850/oz in January 1980 as US inflation hit 14.8%, prompting the Volcker Federal Reserve to hike interest rates to 20%, which subsequently triggered the 1982 developing-country debt crisis.",
        "transmission_channels": [
            "Persian Gulf oil production collapse and tanker panic stockpiling",
            "Aggressive Volcker Fed interest rate hikes (to 20%) to crush inflation expectations",
            "Precious metals safe-haven stampede (gold +300%, silver +700%)"
        ],
        "real_world_outcomes": {
            "crude_oil_price_surge_pct": 180.0,
            "us_inflation_peak_pct": 14.8,
            "gold_price_surge_pct": 310.0,
            "fed_funds_rate_peak_pct": 20.0
        }
    },
    {
        "crisis_id": "gulf-war-oil-spike-1990",
        "name": "1990–1991 Gulf War Oil Supply Shock & Remittance Collapse",
        "year": 1990,
        "region": "Middle East / Persian Gulf / MENA",
        "crisis_types": ["energy_shock", "geopolitical", "balance_of_payments"],
        "summary": "Iraq's invasion of Kuwait removed 4.3M bpd of crude oil from global markets, doubling oil prices and halting remittances for 1M+ Arab expatriate workers.",
        "what_happened": "In August 1990, Iraq's invasion of Kuwait and subsequent UN embargo removed 4.3 million barrels per day (9% of world supply) from the market. Crude oil prices jumped from $17 to $41/bbl in two months. Over 1 million Egyptian, Jordanian, Yemeni, and Palestinian workers were forced to return home from Iraq and Kuwait, slashing household remittance inflows across MENA by 30%–50% while airline and Suez shipping risk insurance surged.",
        "transmission_channels": [
            "Sudden loss of 4.3M bpd Iraqi and Kuwaiti crude exports",
            "Mass repatriation of expatriate workers and collapse of Gulf remittance inflows",
            "Aviation and maritime war-risk insurance spikes"
        ],
        "real_world_outcomes": {
            "crude_oil_price_surge_pct": 140.0,
            "regional_remittance_drop_pct": 42.0,
            "global_airline_fuel_cost_surge_pct": 95.0
        }
    },
    {
        "crisis_id": "european-gas-energy-crisis-2022",
        "name": "2022 European Natural Gas & Fertilizer Plant Shutdown Crisis",
        "year": 2022,
        "region": "European Union / Global Energy & Agriculture",
        "crisis_types": ["energy_shock", "inflation", "food_security", "supply_chain"],
        "summary": "Severance of Russian Nord Stream pipeline gas flows drove European TTF gas prices to €340/MWh, forcing 70% of European ammonia fertilizer capacity offline.",
        "what_happened": "Progressive cuts and the September 2022 rupture of the Nord Stream pipelines reduced Russian pipeline gas share in Europe from 40% to under 8%. Dutch TTF benchmark gas prices exploded 10x to over €340/MWh ($100/MMBtu equivalent). Wholesale electricity bills across Europe quadrupled, 70% of European nitrogen fertilizer plants curtailed ammonia production, and European buyers bid away global spot LNG cargoes from emerging importers like Pakistan, Bangladesh, and Egypt.",
        "transmission_channels": [
            "Pipeline natural gas cutoff and global LNG cargo diversion from emerging markets",
            "Marginal-cost electricity pricing driving 300%–500% utility bill surges",
            "Ammonia and urea fertilizer plant shutdowns raising global agricultural input costs"
        ],
        "real_world_outcomes": {
            "ttf_natural_gas_surge_pct": 650.0,
            "european_fertilizer_capacity_curtailed_pct": 70.0,
            "eurozone_headline_inflation_peak_pct": 10.6,
            "household_utility_bill_increase_pct_range": [45.0, 120.0]
        }
    },
    {
        "crisis_id": "opec-plus-oil-crash-and-rebound-2020-2022",
        "name": "2020 Oil Demand Collapse & 2021–2022 Post-Lockdown Energy Rebound",
        "year": 2021,
        "region": "Global / OPEC+",
        "crisis_types": ["energy_shock", "inflation", "supply_chain"],
        "summary": "Crude oil whipsawed from negative WTI prices in April 2020 to $120+/bbl in 2022 as global reopening outpaced constrained upstream refining capacity.",
        "what_happened": "After global oil demand fell 20M bpd in April 2020—driving WTI briefly to -$37/bbl and triggering historic 9.7M bpd OPEC+ cuts and refinery closures—rapid 2021–2022 economic reopening collided with depleted distillate inventories and underinvestment in refining. Diesel and jet fuel crack spreads hit record highs ($50–$60/bbl over crude), driving global trucking, agricultural machinery, and airline costs up sharply.",
        "transmission_channels": [
            "Refinery capacity closures widening diesel and middle-distillate crack spreads",
            "OPEC+ quota discipline constraining immediate crude supply elasticity",
            "Freight and agricultural diesel cost passthrough into retail food prices"
        ],
        "real_world_outcomes": {
            "brent_rebound_from_trough_pct": 480.0,
            "diesel_crack_spread_increase_pct": 320.0,
            "global_transport_cpi_increase_pct": 18.4
        }
    },
    {
        "crisis_id": "commodity-supercycle-collapse-2014-2016",
        "name": "2014–2016 Global Oil & Commodity Price Collapse",
        "year": 2015,
        "region": "Middle East / Africa / Latin America (Commodity Exporters)",
        "crisis_types": ["energy_shock", "currency_crisis", "balance_of_payments", "debt_crisis"],
        "summary": "Crude oil plunged 73% from $115 to $27/bbl, triggering currency devaluations and reserve drains across oil exporters and remittance-dependent neighbors.",
        "what_happened": "US shale production growth, slowing Chinese industrial demand, and OPEC's November 2014 decision to defend market share caused Brent crude to collapse from $115/bbl in June 2014 to $27/bbl in January 2016. Oil-exporting emerging markets (Nigeria, Angola, Venezuela, Azerbaijan, Kazakhstan, Russia) suffered severe terms-of-trade shocks, forced currency devaluations, and sovereign credit downgrades, while GCC fiscal tightening reduced remittance and aid flows to Egypt and Jordan.",
        "transmission_channels": [
            "73% terms-of-trade revenue collapse for hydrocarbon and mineral exporters",
            "Depletion of sovereign wealth funds and FX reserves defending currency pegs",
            "Secondary decline in Gulf FDI, bilateral deposits, and worker remittances to non-oil MENA"
        ],
        "real_world_outcomes": {
            "brent_crude_drop_pct": 73.0,
            "nigerian_naira_depreciation_pct": 45.0,
            "kazakh_tenge_depreciation_pct": 85.0,
            "oil_exporter_fiscal_deficit_gdp_pct": 11.5
        }
    },

    # ── 4. FOOD SECURITY, AGRICULTURAL & CLIMATE SUPPLY CRISES ──
    {
        "crisis_id": "russian-drought-wheat-ban-2010",
        "name": "2010–2011 Russian Heatwave, Wheat Export Ban & Arab Spring Food Shock",
        "year": 2010,
        "region": "Eastern Europe / Middle East & North Africa",
        "crisis_types": ["food_security", "climate_shock", "export_restrictions", "inflation"],
        "summary": "Severe Russian drought destroyed 30% of the grain harvest, prompting an August 2010 wheat export ban that doubled global wheat prices and fueled 2011 MENA unrest.",
        "what_happened": "An unprecedented summer 2010 heatwave and wildfires across Russia and Ukraine destroyed one-third of Russia's wheat crop. On August 5, 2010, Russia banned all grain exports through 2011. Global wheat prices surged 105% between June 2010 and February 2011, pushing the FAO Food Price Index above its 2008 peak. In world-leading wheat importers across North Africa (Egypt, Tunisia, Algeria) and the Middle East (Yemen, Syria), staple food inflation accelerated rapidly, acting as an immediate economic catalyst in the 2011 Arab Spring protests.",
        "transmission_channels": [
            "Climate-induced harvest failure in Black Sea breadbasket (-33% Russian wheat output)",
            "Sudden sovereign grain export ban forcing GASC (Egypt) into higher-cost US/French wheat tenders",
            "Un-subsidized flour, pasta, meat, and vegetable price contagion in urban MENA markets"
        ],
        "real_world_outcomes": {
            "wheat_price_surge_pct": 105.0,
            "fao_food_index_peak": 137.6,
            "egypt_food_inflation_2010_2011_pct": 21.5,
            "impacted_regions": ["Egypt", "Tunisia", "Yemen", "Syria", "Algeria"]
        }
    },
    {
        "crisis_id": "india-rice-sugar-export-bans-2023",
        "name": "2023–2024 El Niño & Indian Non-Basmati Rice / Sugar / Onion Export Bans",
        "year": 2023,
        "region": "South Asia / West Africa / Middle East / Global",
        "crisis_types": ["food_security", "export_restrictions", "climate_shock", "inflation"],
        "summary": "India's July 2023 ban on non-basmati white rice exports (40% of global trade) plus El Niño droughts sent benchmark Asian rice prices to 15-year highs.",
        "what_happened": "Uneven monsoon rains and El Niño heat across South and Southeast Asia prompted India—which accounts for 40% of world rice exports—to ban non-basmati white rice exports in July 2023, impose a 20% duty on parboiled rice, and restrict sugar and onion exports. Thai 5% broken benchmark white rice prices surged over 45% to $660/tonne (a 15-year high), creating severe staple food inflation across rice-importing households in West Africa, the Gulf, and Egypt.",
        "transmission_channels": [
            "Export prohibition by dominant market supplier (40% of global seaborne rice trade)",
            "El Niño yield reductions in Thailand, Vietnam, and Indonesia",
            "Retail hoarding and substitution pressures between rice, pasta, and bread"
        ],
        "real_world_outcomes": {
            "global_rice_benchmark_surge_pct": 46.0,
            "global_sugar_price_surge_pct": 38.0,
            "household_staple_grain_cost_increase_pct_range": [18.0, 35.0]
        }
    },
    {
        "crisis_id": "horn-of-africa-five-season-drought-2020-2023",
        "name": "2020–2023 Horn of Africa Five-Season Megadrought & Food Crisis",
        "year": 2022,
        "region": "Sub-Saharan Africa / Horn of Africa (Somalia, Kenya, Ethiopia)",
        "crisis_types": ["climate_shock", "food_security", "inflation"],
        "summary": "Five consecutive failed rainy seasons killed 13M livestock and coincided with the 2022 Black Sea grain cutoff, pushing 23M people into acute food insecurity.",
        "what_happened": "La Niña-driven failure of five consecutive rainy seasons from late 2020 to early 2023 across Somalia, eastern Kenya, and southern Ethiopia decimated local maize and sorghum harvests and killed over 13 million head of pastoralist livestock. Compounded by the 2022 spike in imported Black Sea wheat and diesel fuel costs, local staple cereal baskets rose 60%–140% across East African markets.",
        "transmission_channels": [
            "Multi-year La Niña rainfall deficit destroying rain-fed cereal crops and pasture",
            "Simultaneous collapse of pastoralist livestock asset values and surge in imported grain prices",
            "Rural-to-urban displacement straining municipal food and water infrastructure"
        ],
        "real_world_outcomes": {
            "livestock_losses_millions": 13.2,
            "local_cereal_basket_increase_pct": 95.0,
            "acute_food_insecure_population_millions": 23.4
        }
    },
    {
        "crisis_id": "indonesia-palm-oil-export-ban-2022",
        "name": "2022 Indonesia Palm Oil Export Ban & Global Edible Oil Shock",
        "year": 2022,
        "region": "Southeast Asia / Global / MENA / South Asia",
        "crisis_types": ["food_security", "export_restrictions", "supply_chain"],
        "summary": "Indonesia's April 2022 ban on palm oil exports (60% of global supply) during the Ukrainian sunflower oil blockade sent global cooking oil prices to all-time highs.",
        "what_happened": "With Ukrainian sunflower oil shipments already paralyzed by the Black Sea blockade and South American soybean oil hit by drought, Indonesia—producer of 60% of world palm oil—imposed a comprehensive export ban on crude and refined palm oil in April 2022 to cap domestic cooking oil prices. Global vegetable oil prices hit all-time highs, driving retail cooking oil bottles up 35%–70% across Egypt, Pakistan, India, and Kenya.",
        "transmission_channels": [
            "Simultaneous disruption of top two global vegetable oils (palm oil ban + sunflower oil blockade)",
            "Food processing and bakery input cost spike across developing markets",
            "Precautionary household panic-buying and supermarket rationing of cooking oil"
        ],
        "real_world_outcomes": {
            "fao_vegetable_oil_index_peak": 251.8,
            "retail_cooking_oil_price_surge_pct_range": [35.0, 70.0],
            "export_ban_duration_weeks": 4
        }
    },
    {
        "crisis_id": "panama-canal-drought-transit-cuts-2023-2024",
        "name": "2023–2024 Panama Canal El Niño Drought & Vessel Transit Restrictions",
        "year": 2023,
        "region": "Latin America & Caribbean / Global Maritime",
        "crisis_types": ["climate_shock", "trade_route", "supply_chain", "freight"],
        "summary": "Record low water levels in Gatun Lake forced the Panama Canal Authority to slash daily ship transits by 40%, coinciding with the Red Sea Suez crisis.",
        "what_happened": "The driest October in 73 years reduced freshwater levels in Gatun Lake, which feeds the Panama Canal locks. Between November 2023 and early 2024, daily vessel transits were cut from 36–38 down to 22–24 ships per day, and draft limits forced container ships to offload 20%–30% of cargo weight. Auction slots for priority passage reached $4M per ship, and US Gulf Coast grain and LNG carriers bound for Asia had to reroute thousands of miles, compounding the simultaneous Suez Canal disruption.",
        "transmission_channels": [
            "Freshwater lock constraint reducing canal daily slot capacity by 38%–40%",
            "Draft weight restrictions cutting effective container and dry-bulk payload per vessel",
            "Compound global maritime bottleneck alongside simultaneous Red Sea/Suez diversion"
        ],
        "real_world_outcomes": {
            "daily_transit_reduction_pct": 39.0,
            "dry_bulk_and_lpg_freight_increase_pct": 65.0,
            "transit_queue_delay_days": 11
        }
    },
    {
        "crisis_id": "west-africa-cocoa-coffee-supply-shock-2023-2025",
        "name": "2023–2025 West African Cocoa & Global Coffee Climate Supply Crisis",
        "year": 2024,
        "region": "Sub-Saharan Africa / Latin America / Global",
        "crisis_types": ["climate_shock", "food_security", "inflation"],
        "summary": "Extreme El Niño rainfall followed by Harmattan winds and swollen shoot virus in Côte d'Ivoire and Ghana tripled global cocoa prices above $10,000/tonne.",
        "what_happened": "Côte d'Ivoire and Ghana—which produce nearly 60% of the world's cocoa—suffered severe crop disease and extreme weather in 2023–2024, creating a 450,000-tonne global deficit (the third consecutive annual deficit). Benchmark cocoa futures surged over 250% from $2,800 to above $10,000–$11,000/tonne, while drought in Vietnam and Brazil sent Robusta and Arabica coffee prices to 45-year highs, driving global confectionery and beverage price hikes.",
        "transmission_channels": [
            "Geographic concentration of perennial tree crops (60% of world cocoa in two countries)",
            "Commodity futures margin calls squeezing physical traders and processors",
            "Shrinkflation and 25%–50% retail price increases across global food manufacturers"
        ],
        "real_world_outcomes": {
            "cocoa_futures_surge_pct": 265.0,
            "coffee_futures_surge_pct": 75.0,
            "retail_beverage_confectionery_increase_pct_range": [20.0, 45.0]
        }
    },

    # ── 5. SOVEREIGN DEBT, CURRENCY & BALANCE-OF-PAYMENTS CRISES (AFRICA, LATAM, ASIA, EUROPE) ──
    {
        "crisis_id": "ghana-debt-default-2022",
        "name": "Ghana 2022–2023 Sovereign Debt Default & Domestic Debt Exchange",
        "year": 2022,
        "region": "Sub-Saharan Africa (Ghana)",
        "crisis_types": ["debt_crisis", "currency_devaluation", "inflation", "banking_crisis"],
        "summary": "Loss of Eurobond market access, 54% Cedi depreciation, 54.1% inflation peak, and suspension of external debt payments alongside a $3B IMF bailout.",
        "what_happened": "With debt service consuming over 70% of tax revenues and global interest rate hikes shutting off Eurobond refinancing in 2022, Ghana's international reserves fell to under 1 month of imports. The Ghanaian Cedi lost over 54% of its value against the USD in 2022, headline CPI inflation surged to 54.1% in December 2022, and the government suspended payments on $13B of Eurobonds and executed a Domestic Debt Exchange Programme (DDEP) that imposed deep haircuts on local banks and pension funds.",
        "transmission_channels": [
            "External capital market lockout and Eurobond rollover failure",
            "54% Cedi depreciation passing directly into imported fuel, rice, and pharmaceuticals",
            "Domestic Debt Exchange (DDEP) impairing domestic bank capital and household bond savings"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 54.0,
            "headline_inflation_peak_pct": 54.1,
            "debt_service_to_revenue_pct": 72.0,
            "domestic_bond_real_haircut_pct": 35.0
        }
    },
    {
        "crisis_id": "zambia-eurobond-default-2020",
        "name": "Zambia 2020–2024 Sovereign Eurobond Default & G20 Common Framework Restructuring",
        "year": 2020,
        "region": "Sub-Saharan Africa (Zambia)",
        "crisis_types": ["debt_crisis", "currency_devaluation", "inflation"],
        "summary": "First African pandemic-era sovereign default after missing a $42.5M Eurobond coupon, followed by a four-year debt restructuring and severe drought shock.",
        "what_happened": "Rapid external debt accumulation between 2012 and 2019 pushed Zambia's public external debt above 120% of GDP. In November 2020, Zambia defaulted on a $42.5M Eurobond coupon, becoming the first country to enter the G20 Common Framework. Protracted restructuring negotiations between official bilateral creditors and private bondholders lasted nearly four years until 2024, while the Kwacha depreciated sharply and food inflation exceeded 30%.",
        "transmission_channels": [
            "Unsustainable external commercial and bilateral debt service burden",
            "Protracted multi-creditor restructuring overhang freezing private capital inflows",
            "Kwacha depreciation and hydro-electric drought power rationing"
        ],
        "real_world_outcomes": {
            "external_debt_to_gdp_peak_pct": 124.0,
            "currency_depreciation_pct": 48.0,
            "food_inflation_peak_pct": 31.2,
            "restructuring_duration_months": 43
        }
    },
    {
        "crisis_id": "ethiopia-debt-restructuring-2023",
        "name": "Ethiopia 2023–2024 Eurobond Default, FX Shortage & Birr Float",
        "year": 2023,
        "region": "Sub-Saharan Africa / Horn of Africa (Ethiopia)",
        "crisis_types": ["debt_crisis", "currency_devaluation", "inflation", "balance_of_payments"],
        "summary": "Missed $33M Eurobond coupon in December 2023 amid acute FX reserves scarcity (<1 month imports), followed by a 50%+ Birr float in July 2024 under a $3.4B IMF program.",
        "what_happened": "Post-conflict reconstruction costs, declining official aid, and high fuel/fertilizer import bills exhausted Ethiopia's foreign reserves to less than two weeks of import cover by late 2023, with the parallel FX market trading at double the official Birr rate. In December 2023, Ethiopia defaulted on its $1B Eurobond. In July 2024, to unlock a $3.4B IMF program and debt restructuring, the National Bank of Ethiopia floated the Birr, which dropped over 50% from 57 to 115+ ETB/USD.",
        "transmission_channels": [
            "Exhaustion of FX reserves (<0.5 months import cover) and 100% parallel FX market spread",
            "Sovereign Eurobond coupon default and Common Framework debt treatment",
            "Exchange rate unification and float passing into urban fuel, fertilizer, and food costs"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 52.0,
            "headline_inflation_peak_pct": 33.8,
            "reserves_months_at_trough": 0.4
        }
    },
    {
        "crisis_id": "nigeria-naira-float-fuel-subsidy-2023-2024",
        "name": "Nigeria 2023–2024 Fuel Subsidy Removal & Naira Devaluation Shock",
        "year": 2023,
        "region": "Sub-Saharan Africa (Nigeria)",
        "crisis_types": ["currency_devaluation", "inflation", "energy_shock", "food_security"],
        "summary": "Simultaneous removal of decades-old petrol subsidies and floating of the Naira led to a 70% currency drop, tripling pump fuel prices and sending food inflation past 40%.",
        "what_happened": "In May–June 2023, Nigeria abolished its fiscal petrol subsidy (which had cost $10B annually) and unified its multiple exchange rate windows. The Naira depreciated by over 70% from 460 to 1,500–1,650 NGN/USD across 2023–2024. Retail petrol pump prices tripled from 195 to over 600–1,000 NGN/liter, driving headline inflation to a 28-year high of 34.2% and food inflation to 40.9%.",
        "transmission_channels": [
            "Overnight removal of retail petrol subsidy tripling commuter and road-freight transport costs",
            "70% Naira devaluation raising imported wheat, sugar, medicine, and spare part prices",
            "Monetary policy tightening (+850 bps by CBN) raising SME borrowing costs"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 71.0,
            "petrol_pump_price_increase_pct": 280.0,
            "headline_inflation_peak_pct": 34.2,
            "food_inflation_peak_pct": 40.9
        }
    },
    {
        "crisis_id": "pakistan-bop-inflation-crisis-2022-2023",
        "name": "Pakistan 2022–2023 Floods, FX Reserve Depletion & 38% Inflation Crisis",
        "year": 2022,
        "region": "South Asia (Pakistan)",
        "crisis_types": ["balance_of_payments", "currency_devaluation", "climate_shock", "inflation"],
        "summary": "Catastrophic 2022 monsoon floods ($30B damage) combined with energy import shocks drained FX reserves to $3.1B (<3 weeks cover) and drove CPI inflation to 38%.",
        "what_happened": "In summer 2022, unprecedented monsoon floods submerged one-third of Pakistan, destroying 4 million acres of cotton, rice, and wheat crops and causing $30B in economic damages. Combined with high global LNG and oil prices and IMF program delays, State Bank of Pakistan reserves dropped to $3.1B (barely 3 weeks of imports) in early 2023. Import letters of credit were rationed, the Pakistani Rupee fell 45% from 175 to 285–300 PKR/USD, and headline CPI inflation hit an all-time high of 38.0% in May 2023.",
        "transmission_channels": [
            "Climate disaster destroying domestic cotton and food crops while requiring emergency food imports",
            "Central bank FX rationing halting industrial raw material and pharmaceutical letters of credit",
            "IMF-mandated electricity, gas tariff, and fuel tax hikes combined with 45% PKR devaluation"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 45.0,
            "headline_inflation_peak_pct": 38.0,
            "flood_economic_damage_usd_billions": 30.0,
            "reserves_months_at_trough": 0.7
        }
    },
    {
        "crisis_id": "argentina-sovereign-default-2001",
        "name": "Argentina 2001–2002 Convertibility Peg Collapse, 'Corralito' & $93B Default",
        "year": 2001,
        "region": "Latin America & Caribbean (Argentina)",
        "crisis_types": ["debt_crisis", "banking_crisis", "currency_crisis"],
        "summary": "Collapse of the 1-to-1 USD Convertibility board, bank deposit freeze ('Corralito'), sovereign default on $93B debt, and 75% Peso devaluation.",
        "what_happened": "After a three-year recession triggered by the strong US dollar and Brazil's 1999 devaluation, depositors pulled billions from Argentine banks in late 2001. In December 2001, the government imposed the 'Corralito' bank withdrawal freeze, declared a $93B sovereign debt default (then the largest in history), and in January 2002 abandoned the 1:1 USD peg ('asymmetric pesification'). The Peso plunged to 3.80 ARS/USD, real GDP contracted 10.9% in 2002, inflation spiked to 41%, and urban poverty exceeded 54%.",
        "transmission_channels": [
            "Hard currency peg collapse and asymmetric conversion of USD bank deposits into Pesos",
            "Bank withdrawal freeze ('Corralito') paralyzing retail payments and working capital",
            "Sovereign debt default cutting off trade finance and external credit lines"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 74.0,
            "gdp_contraction_pct": 10.9,
            "headline_inflation_peak_pct": 41.0,
            "external_debt_defaulted_usd_billions": 93.0
        }
    },
    {
        "crisis_id": "argentina-currency-hyperinflation-2018-2024",
        "name": "Argentina 2018–2024 Chronic Currency Crisis, IMF Restructuring & 289% Inflation",
        "year": 2023,
        "region": "Latin America & Caribbean (Argentina)",
        "crisis_types": ["currency_crisis", "inflation", "debt_crisis", "climate_shock"],
        "summary": "Persistent fiscal deficits, monetary financing, a historic 2023 agricultural drought (-$20B soy/corn exports), and Peso devaluation pushed annual CPI inflation to 289%.",
        "what_happened": "Following the 2018 currency run ($57B IMF facility) and 2020 $65B sovereign bond restructuring, Argentina relied heavily on central bank monetary issuance and strict capital controls ('cepo') that opened a 100%+ gap between the official and 'Blue' dollar rates. A catastrophic 2022–2023 drought wiped out $20B in soybean, corn, and wheat export earnings, leaving net central bank reserves negative (-$11B). A 54% official Peso devaluation in December 2023 alongside price deregulation sent annual inflation to 289% by April 2024 before sharp fiscal contraction slowed monthly price growth.",
        "transmission_channels": [
            "Monetary financing of fiscal deficits and central bank Leliq interest snowball",
            "Severe agricultural drought slashing soy/corn FX export receipts by $20B",
            "54% step devaluation and removal of retail food/fuel price controls"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 92.0,
            "headline_inflation_peak_pct": 289.4,
            "agricultural_export_loss_usd_billions": 20.0,
            "real_wage_drop_pct": 24.0
        }
    },
    {
        "crisis_id": "tunisia-fiscal-food-supply-stress-2021-2024",
        "name": "Tunisia 2021–2024 Fiscal Liquidity Stress & State Grain/Sugar Import Shortages",
        "year": 2022,
        "region": "Middle East & North Africa (Tunisia)",
        "crisis_types": ["debt_crisis", "food_security", "balance_of_payments", "inflation"],
        "summary": "Public wage/subsidy bill strain and sovereign credit downgrades to CCC- caused intermittent state-monopoly import shortages of subsidized flour, sugar, coffee, and vegetable oil.",
        "what_happened": "Burdened by a large public-sector wage bill, loss-making state-owned enterprises (Office des Céréales), and the 2022 global spike in wheat and energy prices, Tunisia faced sovereign credit downgrades to CCC-/Caa2 and stalled IMF negotiations. State monopolies struggled to finance cash-upfront grain and commodity cargoes, creating recurring supermarket and bakery shortages of subsidized baguettes, semolina, sugar, rice, and cooking oil while food inflation reached 15%–16%.",
        "transmission_channels": [
            "State-owned enterprise (SOE) liquidity shortage delaying bulk wheat and sugar ship unloading",
            "Loss of international bond market access forcing heavy domestic bank treasury borrowing",
            "Drought reducing domestic olive oil and cereal harvests for three consecutive years"
        ],
        "real_world_outcomes": {
            "food_inflation_peak_pct": 15.9,
            "domestic_cereal_harvest_drop_pct": 60.0,
            "public_debt_to_gdp_pct": 80.2
        }
    },
    {
        "crisis_id": "kenya-shilling-debt-fuel-stress-2022-2024",
        "name": "Kenya 2022–2024 Shilling Depreciation, Eurobond Maturity Stress & Fuel/Tax Protests",
        "year": 2023,
        "region": "Sub-Saharan Africa (Kenya)",
        "crisis_types": ["debt_crisis", "currency_devaluation", "inflation", "energy_shock"],
        "summary": "Kenyan Shilling slid 30% ahead of a $2B 2024 Eurobond maturity while fuel VAT doubling and living-cost taxes sparked nationwide cost-of-living unrest.",
        "what_happened": "Mounting external debt service (consuming >35% of revenues) and anxiety over a $2B June 2024 Eurobond maturity drove the Kenyan Shilling down nearly 30% from 115 to 160 KES/USD by early 2024. The removal of fuel and maize flour subsidies and doubling of VAT on petroleum from 8% to 16% pushed pump fuel prices to record highs before Kenya issued a new 10.375% Eurobond in February 2024 to refinance the maturity, though subsequent Finance Bill 2024 tax proposals triggered major public protests.",
        "transmission_channels": [
            "Eurobond refinancing wall driving FX depreciation and high sovereign yield repricing (10.375%)",
            "Petroleum VAT doubling and subsidy removal raising matatu commuter and food distribution costs",
            "High domestic treasury bill yields (16%–18%) crowding out private credit"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 28.5,
            "fuel_price_increase_pct": 42.0,
            "sovereign_refinancing_yield_pct": 10.38
        }
    },
    {
        "crisis_id": "venezuela-hyperinflation-collapse-2014-2020",
        "name": "Venezuela 2014–2020 Oil Collapse, Hyperinflation & Sovereign Default",
        "year": 2017,
        "region": "Latin America & Caribbean (Venezuela)",
        "crisis_types": ["hyperinflation", "debt_crisis", "energy_shock", "currency_crisis"],
        "summary": "Collapse of PDVSA oil output and 2014 oil prices combined with monetary financing and price controls triggered 100,000%+ hyperinflation, $60B+ default, and 75% GDP contraction.",
        "what_happened": "With oil accounting for 95% of export earnings, the 2014 oil price crash and chronic underinvestment in state oil company PDVSA (whose output fell from 2.8M to 0.4M bpd) starved Venezuela of foreign exchange. Strict retail price controls caused acute shortages of basic foods and medicines, while central bank money printing to cover 20% GDP fiscal deficits triggered hyperinflation peaking in 2018, a $60B+ sovereign/PDVSA bond default in late 2017, and the emigration of over 7 million citizens.",
        "transmission_channels": [
            "Single-commodity export collapse (95% oil dependence) eliminating FX for food/medicine imports",
            "Unbacked central bank monetary base expansion fueling hyperinflation",
            "Retail price caps below production cost wiping out domestic agricultural and supermarket supply"
        ],
        "real_world_outcomes": {
            "gdp_contraction_cumulative_pct": 75.0,
            "currency_depreciation_pct": 99.9,
            "oil_production_drop_pct": 85.0,
            "external_debt_defaulted_usd_billions": 65.0
        }
    },
    {
        "crisis_id": "zimbabwe-hyperinflation-currency-cycles-2008-2024",
        "name": "Zimbabwe 2008 Hyperinflation & 2019–2024 RTGS / ZiG Currency Collapse Cycles",
        "year": 2019,
        "region": "Sub-Saharan Africa (Zimbabwe)",
        "crisis_types": ["hyperinflation", "currency_crisis", "food_security"],
        "summary": "Repeated cycles of quasi-fiscal money printing, de-dollarization attempts, and El Niño maize droughts caused 500%+ inflation and forced transition to the gold-backed ZiG in 2024.",
        "what_happened": "After abandoning the hyperinflationary Zimbabwean dollar for USD multi-currency adoption in 2009, Zimbabwe reintroduced a local currency (RTGS / ZWL) in 2019. Quasi-fiscal central bank financing of agricultural inputs and gold purchase schemes, combined with severe El Niño droughts hitting domestic maize and tobacco output, caused annual inflation to surge past 550% in 2020 and again above 100%–300% in 2022–2024, losing 99% of value before replacement by the gold-backed ZiG currency in April 2024.",
        "transmission_channels": [
            "Quasi-fiscal central bank money creation driving parallel FX rate collapse",
            "Retail multi-pricing tiers (USD vs local mobile money/card markup of 30%–60%)",
            "El Niño drought forcing commercial maize imports amid acute USD scarcity"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 99.0,
            "headline_inflation_2020_peak_pct": 557.2,
            "maize_harvest_drought_drop_pct": 50.0
        }
    },
    {
        "crisis_id": "global-financial-crisis-2008",
        "name": "2008–2009 Global Financial Crisis & Great Trade Collapse",
        "year": 2008,
        "region": "Global / North America / Europe",
        "crisis_types": ["banking_crisis", "demand_shock", "credit_crunch"],
        "summary": "US subprime mortgage collapse and Lehman Brothers bankruptcy froze global interbank credit and trade finance, contracting world trade by 12% in 2009.",
        "what_happened": "The bursting of the US housing bubble and collapse of subprime mortgage-backed securities culminated in the September 2008 failure of Lehman Brothers and bailout of AIG, Fannie Mae, Freddie Mac, and major US/European banks. Global interbank lending and letter-of-credit trade finance froze, world merchandise trade volume fell 12% in 2009, unemployment doubled across OECD economies, and emerging markets suffered sudden-stop capital outflows and remittance declines.",
        "transmission_channels": [
            "Interbank repo and commercial paper market freeze halting letter-of-credit trade finance",
            "Household housing and equity wealth destruction collapsing global import demand",
            "Cross-border banking deleveraging pulling liquidity from emerging Europe and developing markets"
        ],
        "real_world_outcomes": {
            "global_trade_volume_drop_pct": 12.0,
            "sp500_equity_drawdown_pct": 56.8,
            "advanced_economies_gdp_drop_pct": 3.4,
            "gold_safe_haven_gain_2008_2011_pct": 120.0
        }
    },
    {
        "crisis_id": "greek-eurozone-sovereign-debt-2010-2015",
        "name": "2010–2015 Greek & Eurozone Sovereign Debt and Banking Crisis",
        "year": 2011,
        "region": "Europe (Greece, Portugal, Ireland, Spain, Cyprus)",
        "crisis_types": ["debt_crisis", "banking_crisis", "fiscal_austerity"],
        "summary": "Revelation of a 15.2% GDP Greek fiscal deficit triggered sovereign bond yield spikes, three EU-IMF bailouts (€289B), a 53.5% private debt haircut (PSI), and 2015 bank capital controls.",
        "what_happened": "In late 2009, Greece revised its budget deficit forecast from 6% to 15.2% of GDP, triggering rating downgrades that locked Greece, Ireland, Portugal, and Cyprus out of bond markets and sent Spanish and Italian yields above 7%. Because Eurozone members could not devalue a national currency, adjustment occurred through internal devaluation (fiscal austerity, pension/wage cuts), a €206B Private Sector Involvement (PSI) bond restructuring in 2012 (53.5% face-value haircut), and temporary ATM withdrawal limits (€60/day) in Greece in summer 2015. Greek GDP contracted by 26% cumulatively.",
        "transmission_channels": [
            "Sovereign-bank doom loop (domestic banks holding downgraded sovereign bonds)",
            "Absence of national exchange rate flexibility forcing internal wage/pension contraction",
            "ATM and cross-border bank capital controls (€60/day cash withdrawal cap in 2015)"
        ],
        "real_world_outcomes": {
            "greek_gdp_contraction_cumulative_pct": 26.0,
            "youth_unemployment_peak_pct": 58.0,
            "private_bondholder_haircut_pct": 53.5
        }
    },
    {
        "crisis_id": "iceland-banking-collapse-2008",
        "name": "2008 Iceland Systemic Banking & Krona Collapse",
        "year": 2008,
        "region": "Europe (Iceland)",
        "crisis_types": ["banking_crisis", "currency_crisis", "inflation"],
        "summary": "Failure of Iceland's three largest commercial banks (assets equal to 10x national GDP) caused a 50%+ Krona collapse, 18% inflation, and strict capital controls.",
        "what_happened": "In October 2008, Iceland's three major commercial banks—Kaupthing, Landsbanki, and Glitnir, whose combined foreign liabilities had ballooned to 10 times Iceland's GDP—collapsed within a single week when global wholesale funding froze. The Icelandic Krona lost more than 50% of its value against the Euro, imported food and car loan payments indexed to CPI/FX surged, inflation hit 18.6%, and the government imposed capital controls and secured a $2.1B IMF standby package.",
        "transmission_channels": [
            "Wholesale short-term FX funding rollover failure across oversized banking sector (10x GDP)",
            "50% Krona devaluation triggering jump in CPI-indexed and FX-linked household mortgages",
            "Emergency capital controls trapping offshore Krona balances"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 54.0,
            "headline_inflation_peak_pct": 18.6,
            "gdp_contraction_pct": 6.8,
            "bank_assets_to_gdp_multiple": 10.0
        }
    },
    {
        "crisis_id": "cyprus-banking-bail-in-2013",
        "name": "2013 Cyprus Banking Crisis & Uninsured Depositor Bail-In",
        "year": 2013,
        "region": "Eastern Mediterranean / Europe (Cyprus)",
        "crisis_types": ["banking_crisis", "debt_crisis"],
        "summary": "Exposure of Cypriot banks to the 2012 Greek debt haircut triggered a 2-week bank holiday, capital controls, and a 47.5% bail-in haircut on uninsured deposits over €100,000.",
        "what_happened": "Cypriot banks suffered losses exceeding 25% of Cyprus's GDP from the 2012 Greek sovereign bond restructuring. In March 2013, to secure a €10B Eurogroup/IMF bailout, Cyprus closed all banks for nearly two weeks, wound down its second-largest bank (Laiki Bank), converted 47.5% of uninsured deposits above €100,000 in Bank of Cyprus into equity, and enforced domestic and cross-border capital controls until 2015.",
        "transmission_channels": [
            "Cross-border sovereign bond contagion from Greek PSI debt haircut",
            "Direct 47.5% bail-in confiscation of uninsured commercial and household bank deposits >€100k",
            "Two-week bank closure and wire transfer freeze"
        ],
        "real_world_outcomes": {
            "uninsured_deposit_haircut_pct": 47.5,
            "gdp_contraction_2013_pct": 6.6,
            "bank_holiday_duration_days": 12
        }
    },
    {
        "crisis_id": "russian-ruble-default-1998",
        "name": "1998 Russian Sovereign GKO Default & Ruble Devaluation",
        "year": 1998,
        "region": "Eastern Europe & Central Asia (Russia)",
        "crisis_types": ["debt_crisis", "currency_crisis", "banking_crisis", "inflation"],
        "summary": "Low oil prices ($11/bbl) and short-term GKO treasury yields >100% forced Russia on August 17, 1998 to default on domestic debt, abandon the Ruble corridor, and freeze foreign bank payments.",
        "what_happened": "Hit by the 1997 Asian crisis commodity slump (oil dropping to $11/bbl) and chronic tax collection shortfalls, Russia financed its budget deficit with short-term Ruble treasury bills (GKOs) at yields reaching 140%. On August 17, 1998, the government simultaneously devalued the Ruble (which fell 75% from 6.2 to 24 RUB/USD), defaulted on $40B of domestic GKOs, and declared a 90-day moratorium on private foreign debt payments. Inflation spiked to 84% in 1998, wiping out Ruble bank deposits and triggering the collapse of hedge fund LTCM in the US.",
        "transmission_channels": [
            "Sovereign short-term domestic debt rollover failure combined with $11/bbl oil revenue collapse",
            "75% Ruble devaluation causing immediate spike in imported food and medicine prices",
            "Commercial bank failures freezing retail Ruble and USD deposits"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 74.0,
            "headline_inflation_peak_pct": 84.4,
            "domestic_debt_defaulted_usd_billions": 40.0
        }
    },
    {
        "crisis_id": "russian-sanctions-ruble-shock-2014-2015",
        "name": "2014–2015 Russian Oil Crash, Sanctions & Ruble Devaluation Crisis",
        "year": 2014,
        "region": "Eastern Europe & Central Asia (Russia / CIS)",
        "crisis_types": ["currency_crisis", "energy_shock", "geopolitical", "inflation"],
        "summary": "Dual shock of the 2014 oil price collapse and Western financial sanctions caused a 50% Ruble plunge, emergency night-time rate hike to 17%, and counter-sanctions food import bans.",
        "what_happened": "Following the 2014 Crimea crisis, Western capital market sanctions locked Russian banks and energy firms out of USD/EUR refinancing just as Brent crude fell from $115 to under $50/bbl. The Ruble lost 50% of its value in late 2014, forcing the Central Bank of Russia to hike rates by 650 bps overnight to 17% and spend $90B of FX reserves before free-floating the currency. Russia's retaliatory embargo on EU/US food imports combined with Ruble weakness pushed Russian food inflation above 20% and sharply reduced remittances to Central Asian households.",
        "transmission_channels": [
            "Compound external shock: external debt refinancing sanctions + 55% oil export price drop",
            "Retaliatory food import embargo and 50% Ruble depreciation driving 20%+ food inflation",
            "30%–45% drop in USD-equivalent worker remittances to Tajikistan, Kyrgyz Republic, and Uzbekistan"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 52.0,
            "food_inflation_peak_pct": 20.8,
            "fx_reserves_spent_usd_billions": 90.0
        }
    },
    {
        "crisis_id": "turkey-banking-currency-crisis-2001",
        "name": "2001 Turkish Banking & Crawling-Peg Currency Collapse",
        "year": 2001,
        "region": "Europe & Central Asia / Middle East (Turkey)",
        "crisis_types": ["banking_crisis", "currency_crisis", "debt_crisis", "inflation"],
        "summary": "Overnight interbank interest rates hit 6,200% in February 2001, breaking the Turkish Lira crawling peg, triggering 20+ bank takeovers, 53% devaluation, and 68% inflation.",
        "what_happened": "Fragile Turkish commercial banks holding massive unhedged sovereign bond portfolios and open FX positions suffered a severe liquidity run in November 2000 and February 2001. Overnight interbank interest rates spiked to 6,200% on February 21, 2001, forcing Turkey to abandon its IMF-backed crawling exchange rate peg. The Lira lost 53% of its value, over 20 insolvent banks were absorbed by the SDIF at a fiscal cost exceeding 30% of GDP, inflation jumped to 68.5%, and real GDP contracted 5.8%.",
        "transmission_channels": [
            "Commercial bank liquidity mismatch and sovereign bond portfolio mark-to-market collapse",
            "Abandonment of crawling FX peg leading to 53% Lira devaluation and 68.5% inflation",
            "Fiscal recapitalization of failed banks adding >30% of GDP to public debt"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 53.0,
            "headline_inflation_peak_pct": 68.5,
            "gdp_contraction_pct": 5.8,
            "bank_bailout_fiscal_cost_gdp_pct": 32.0
        }
    },
    {
        "crisis_id": "mexican-tequila-peso-crisis-1994",
        "name": "1994–1995 Mexican 'Tequila' Peso & Tesobonos Debt Crisis",
        "year": 1994,
        "region": "Latin America & Caribbean (Mexico)",
        "crisis_types": ["currency_crisis", "debt_crisis", "banking_crisis"],
        "summary": "Exhaustion of FX reserves defending the Peso band against $29B of short-term USD-indexed Tesobonos forced a 50% Peso devaluation, 52% inflation, and a $50B US/IMF rescue.",
        "what_happened": "Throughout 1994, Mexico financed a 7% GDP current account deficit by issuing short-term dollar-indexed treasury bills (Tesobonos) while US Federal Reserve rate hikes and domestic political shocks drained Banco de México's FX reserves from $29B to $6B. On December 20, 1994, Mexico widened and then abandoned the Peso band. The Peso fell 50% from 3.4 to 7.2 MXN/USD, inflation surged to 52%, domestic mortgage rates exceeded 70% (causing widespread bank defaults), and a $50B US Treasury/IMF liquidity package was deployed to prevent sovereign default.",
        "transmission_channels": [
            "Short-term USD-indexed sovereign debt (Tesobonos) exceeding remaining central bank FX reserves by 5x",
            "50% Peso devaluation and spike in domestic interest rates to 70%+ triggering household mortgage defaults",
            "Regional 'Tequila Effect' capital flight spreading to Argentina and Brazil"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 52.0,
            "headline_inflation_peak_pct": 52.0,
            "gdp_contraction_1995_pct": 6.2
        }
    },
    {
        "crisis_id": "brazilian-real-devaluation-1999",
        "name": "1999 Brazilian Real Crawling-Peg Collapse & Devaluation",
        "year": 1999,
        "region": "Latin America & Caribbean (Brazil)",
        "crisis_types": ["currency_crisis", "balance_of_payments"],
        "summary": "Contagion from the 1998 Russian default drained $30B of Brazilian reserves despite 45% Selic interest rates, forcing Brazil to float the Real (-40%) in January 1999.",
        "what_happened": "Following the August 1998 Russian sovereign default, emerging-market investors pulled $30B of capital from Brazil, where twin fiscal and current account deficits had accumulated under the Plano Real crawling peg. Even after the Central Bank of Brazil hiked the benchmark Selic rate above 40% and signed a $41.5B IMF package, reserve losses resumed in January 1999 when Minas Gerais state declared a debt moratorium. Brazil floated the Real on January 15, 1999; it depreciated 40% from 1.21 to 2.05 BRL/USD before stabilizing under a new inflation-targeting regime.",
        "transmission_channels": [
            "Emerging-market contagion draining $30B of central bank FX reserves",
            "Punitive 40%+ real interest rates compounding public domestic debt service",
            "40% exchange rate devaluation altering Mercosur intra-regional trade competitiveness"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 41.0,
            "selic_interest_rate_peak_pct": 45.0,
            "fx_reserves_lost_usd_billions": 30.0
        }
    },
    {
        "crisis_id": "brazilian-stagflation-recession-2015-2016",
        "name": "2015–2016 Brazilian Commodity Bust, Fiscal Crisis & Stagflation",
        "year": 2015,
        "region": "Latin America & Caribbean (Brazil)",
        "crisis_types": ["inflation", "currency_crisis", "debt_crisis"],
        "summary": "Commodity price collapse, fiscal deficit surge to 10% of GDP, and unfreezing of administered electricity/fuel tariffs caused a two-year -7% GDP recession with 10.7% inflation.",
        "what_happened": "The end of the iron ore, soy, and crude oil commodity boom collided with an expansionary fiscal deficit (10.3% of GDP), the Petrobras corruption scandal, and loss of Brazil's investment-grade credit rating in 2015. When previously suppressed electricity and petrol prices were adjusted upwards by 40%–50% alongside a 47% depreciation of the Real (from 2.2 to 4.0 BRL/USD), inflation jumped to 10.7% even as real GDP contracted 3.5% in 2015 and 3.3% in 2016.",
        "transmission_channels": [
            "Sudden unfreezing of administered household electricity (+50%) and fuel prices",
            "Loss of sovereign investment-grade rating and 47% Real depreciation",
            "Simultaneous monetary and fiscal tightening during an active corporate investment contraction"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 47.0,
            "headline_inflation_peak_pct": 10.7,
            "gdp_contraction_2y_cumulative_pct": 6.7,
            "electricity_tariff_increase_pct": 51.0
        }
    },
    {
        "crisis_id": "latin-american-lost-decade-debt-1982",
        "name": "1982 Latin American Sovereign Debt Crisis ('The Lost Decade')",
        "year": 1982,
        "region": "Latin America & Caribbean (Mexico, Brazil, Argentina, Chile)",
        "crisis_types": ["debt_crisis", "currency_crisis", "hyperinflation"],
        "summary": "Volcker Fed rate hikes to 20% and falling commodity prices caused Mexico's August 1982 debt moratorium, triggering 16 regional sovereign debt restructurings and a decade of stagflation.",
        "what_happened": "During the 1970s petrodollar recycling boom, Latin American sovereigns borrowed over $300B in floating-rate USD syndicated bank loans. When the US Federal Reserve raised interest rates to 20% in 1980–1982 to combat inflation, LIBOR debt-service costs doubled while global commodity demand slumped. On August 12, 1982, Mexico announced it could no longer service its $80B external debt. Commercial banks immediately froze lending across the continent, forcing 16 Latin American nations into multi-year reschedulings, deep devaluations, triple-digit inflation, and the 'Lost Decade' of falling per-capita incomes before the 1989 Brady Bond debt relief plan.",
        "transmission_channels": [
            "Floating-rate USD external debt shock as US LIBOR surged above 18%",
            "Sudden-stop cutoff of commercial bank rollover financing across 16 countries",
            "Import compression and monetary financing of fiscal deficits causing chronic high inflation"
        ],
        "real_world_outcomes": {
            "regional_external_debt_restructured_usd_billions": 315.0,
            "real_wage_drop_decade_pct": 28.0,
            "regional_per_capita_gdp_drop_pct": 9.0
        }
    },
    {
        "crisis_id": "ecuador-sovereign-defaults-1999-2020",
        "name": "Ecuador 1999 Banking Collapse / Dollarization & 2020 Sovereign Restructuring",
        "year": 2020,
        "region": "Latin America & Caribbean (Ecuador)",
        "crisis_types": ["debt_crisis", "banking_crisis", "energy_shock"],
        "summary": "1999 Sucre collapse and deposit freeze led to full USD dollarization; in 2020, the oil price crash and pandemic forced a $17.4B Eurobond restructuring.",
        "what_happened": "In 1999, El Niño flood damages, low oil prices, and a systemic banking collapse (freezing bank deposits for a year) caused the Ecuadorian Sucre to lose 75% of its value and Ecuador to default on its Brady bonds, leading to official adoption of the US Dollar in 2000. Two decades later, in April–August 2020, the simultaneous collapse of crude oil prices and COVID-19 fiscal shock forced Ecuador to restructure $17.4B in international Eurobonds, reducing near-term debt service by $10B.",
        "transmission_channels": [
            "Oil export revenue collapse under a rigid dollarized fiscal regime",
            "Absence of lender-of-last-resort money creation requiring rapid external bond restructuring",
            "Fiscal fuel-subsidy reform friction and transport strikes"
        ],
        "real_world_outcomes": {
            "eurobonds_restructured_2020_usd_billions": 17.4,
            "gdp_contraction_2020_pct": 7.8,
            "sucre_depreciation_1999_pct": 75.0
        }
    },
    {
        "crisis_id": "ukraine-macro-currency-crisis-2014-2015",
        "name": "Ukraine 2014–2015 Geopolitical Conflict, Banking Clean-Up & Hryvnia Crisis",
        "year": 2015,
        "region": "Eastern Europe (Ukraine)",
        "crisis_types": ["currency_crisis", "banking_crisis", "debt_crisis", "geopolitical"],
        "summary": "Armed conflict in Donbas, loss of industrial output, and reserve depletion to $5.6B caused a 70% Hryvnia depreciation, 48.7% inflation, 80+ bank closures, and a $15B Eurobond restructuring.",
        "what_happened": "Following the 2014 conflict in Crimea and industrial eastern Ukraine (Donbas), Ukraine's steel and coal exports collapsed and National Bank of Ukraine reserves fell to $5.6B (~1 month of imports). The Ukrainian Hryvnia depreciated by 70% from 8.0 to 27 UAH/USD in 2014–2015, headline CPI inflation surged to 48.7% in 2015 (driven by currency passthrough and a 4x hike in household natural gas heating tariffs under a $17.5B IMF program), over 80 insolvent banks were closed, and Ukraine restructured $15B of sovereign Eurobonds with a 20% haircut.",
        "transmission_channels": [
            "Destruction of eastern coal and steel export base and depletion of FX reserves to $5.6B",
            "70% Hryvnia depreciation combined with 280% increase in residential gas heating tariffs",
            "Closure of 80+ undercapitalized commercial banks and 20% sovereign Eurobond haircut"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 70.0,
            "headline_inflation_peak_pct": 48.7,
            "gdp_contraction_2014_2015_pct": 15.8,
            "household_gas_tariff_increase_pct": 285.0
        }
    },
    {
        "crisis_id": "belarus-ruble-bop-crisis-2011",
        "name": "Belarus 2011 Balance of Payments Collapse & 189% Ruble Devaluation",
        "year": 2011,
        "region": "Eastern Europe (Belarus)",
        "crisis_types": ["currency_crisis", "balance_of_payments", "inflation"],
        "summary": "Pre-election credit stimulus and rising Russian energy import prices widened the current account deficit to 15% of GDP, triggering a 65% currency collapse and 108.7% inflation.",
        "what_happened": "Aggressive state-directed wage and credit stimulus in 2010 combined with higher imported oil and gas duties widened Belarus's current account deficit to 15% of GDP and drained central bank FX reserves. Across May–October 2011, the Belarusian Ruble lost nearly two-thirds of its value against the USD (falling from 3,000 to 8,680 BYR/USD), triggering supermarket runs on sugar, cooking oil, and appliances and sending annual CPI inflation to 108.7%.",
        "transmission_channels": [
            "Current account deficit (15% of GDP) exhausting central bank hard-currency reserves",
            "Two-stage 65% currency devaluation sparking retail runs on imported durables and food",
            "Emergency interest rate hikes to 45% to halt local-currency bank deposit flight"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 65.4,
            "headline_inflation_peak_pct": 108.7,
            "policy_interest_rate_peak_pct": 45.0
        }
    },
    {
        "crisis_id": "uk-gilt-pension-energy-crisis-2022",
        "name": "2022 UK Mini-Budget Gilt Market Crisis, Pound Drop & 11.1% Energy Inflation",
        "year": 2022,
        "region": "Europe (United Kingdom)",
        "crisis_types": ["debt_crisis", "currency_crisis", "energy_shock", "inflation"],
        "summary": "Unfunded £45B tax-cut 'Mini-Budget' amid 11.1% energy-driven inflation sent GBP to a record low of $1.035 and triggered a pension fund LDI gilt sell-off requiring Bank of England intervention.",
        "what_happened": "Already facing a 41-year inflation peak of 11.1% driven by the European natural gas shock (which doubled the UK Ofgem household energy price cap), the UK government announced £45B of unfunded tax cuts on September 23, 2022. British Pound Sterling plunged to an all-time intraday low of $1.035/USD, 30-year UK Gilt yields surged 150 bps in three days, and liability-driven investment (LDI) pension funds faced catastrophic collateral margin calls, forcing the Bank of England to announce an emergency £65B gilt purchase operation and prompting a rapid reversal of the fiscal package.",
        "transmission_channels": [
            "Unfunded fiscal expansion during high inflation triggering sovereign bond market vigilante sell-off",
            "Leveraged pension LDI margin-call fire sales spiking long-term government bond yields",
            "Immediate 250 bps jump in fixed-rate UK residential mortgage rates and doubling of household utility caps"
        ],
        "real_world_outcomes": {
            "headline_inflation_peak_pct": 11.1,
            "gilt_30y_yield_spike_bps": 150,
            "household_energy_bill_increase_pct": 96.0
        }
    },
    {
        "crisis_id": "us-svb-regional-banking-stress-2023",
        "name": "2023 US Regional Banking Crisis (SVB, Signature, First Republic) & Credit Suisse Failure",
        "year": 2023,
        "region": "North America / Europe",
        "crisis_types": ["banking_crisis", "monetary_policy", "credit_crunch"],
        "summary": "Rapid 500 bps Federal Reserve rate hikes created $620B of unrealized bond losses in US banks, triggering digital bank runs on Silicon Valley Bank, Signature Bank, and First Republic.",
        "what_happened": "After the fastest Federal Reserve interest rate tightening cycle in four decades (from 0.25% to 5.25%–5.50% in 2022–2023), long-duration Treasury and agency MBS portfolios held by regional banks suffered deep mark-to-market losses. In March 2023, depositors pulled $42B in 24 hours from Silicon Valley Bank (which had 94% uninsured deposits), causing the second-, third-, and fourth-largest bank failures in US history (First Republic, SVB, Signature) and spilling over to force the emergency UBS takeover of Credit Suisse in Europe.",
        "transmission_channels": [
            "Duration mismatch between low-yield held-to-maturity bond portfolios and uninsured mobile deposits",
            "Social-media and mobile-banking accelerated deposit run ($42B withdrawn in a single day)",
            "Tightening of commercial real estate and SME bank lending standards"
        ],
        "real_world_outcomes": {
            "failed_bank_assets_total_usd_billions": 548.0,
            "svb_single_day_deposit_outflow_usd_billions": 42.0,
            "gold_safe_haven_rally_march_2023_pct": 10.5
        }
    },
    {
        "crisis_id": "yemen-conflict-currency-split-2015-2024",
        "name": "Yemen 2015–2024 Armed Conflict, Central Bank Split & Food Import Crisis",
        "year": 2016,
        "region": "Middle East & North Africa (Yemen)",
        "crisis_types": ["geopolitical", "currency_crisis", "food_security", "banking_crisis"],
        "summary": "Civil war, oil export halt, and bifurcation of the Central Bank of Yemen into competing Aden and Sana'a monetary zones caused an 85% Rial depreciation in Aden and acute food insecurity.",
        "what_happened": "Following the outbreak of full-scale war in 2015 and the 2016 split of the Central Bank of Yemen between Sana'a and Aden, Yemen's hydrocarbon export revenues ceased and distinct banknote regimes emerged. Because Yemen imports 90% of its staple wheat, rice, sugar, and cooking oil through Red Sea ports (Hodeidah and Aden), the collapse of the Aden Rial from 215 to over 1,600–2,000 YER/USD tripled the local-currency cost of the minimum household food basket, leaving over 17 million people requiring humanitarian food assistance.",
        "transmission_channels": [
            "Bifurcation of national central bank and currency into two competing exchange rate zones",
            "90% food import dependence exposed to Red Sea port insurance, blockade, and FX collapse",
            "Cessation of crude oil and LNG export terminals eliminating sovereign FX inflows"
        ],
        "real_world_outcomes": {
            "currency_depreciation_aden_pct": 87.0,
            "minimum_food_basket_increase_pct": 310.0,
            "food_import_dependence_pct": 90.0
        }
    },
    {
        "crisis_id": "angola-kwanza-oil-debt-crisis-2016-2023",
        "name": "Angola 2016–2023 Oil Revenue Contraction, Debt Stress & Kwanza Devaluations",
        "year": 2018,
        "region": "Sub-Saharan Africa (Angola)",
        "crisis_types": ["currency_devaluation", "debt_crisis", "energy_shock", "inflation"],
        "summary": "Declining mature oil field production and heavy oil-backed external debt service caused the Angolan Kwanza to depreciate 85% across 2018–2023 and kept inflation above 20%–30%.",
        "what_happened": "With oil accounting for over 90% of Angola's exports and a large share of crude cargoes pre-committed to service external oil-backed loans, structural decline in oil production (from 1.8M to 1.1M bpd) and volatile Brent prices forced Angola to abandon its Kwanza peg in 2018. The Kwanza depreciated from 166 to over 830–900 AOA/USD by 2023–2024, and when external debt moratoriums ended in June 2023, the currency fell 35% in a single month, fueling 25%–30% food and transport inflation in Luanda.",
        "transmission_channels": [
            "Oil-backed external debt service absorbing physical crude export cargoes and starving the FX auction market",
            "Multi-stage 85% Kwanza devaluation driving imported food Prices in Luanda",
            "Partial removal of retail gasoline subsidies sparking transport protests"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 82.0,
            "headline_inflation_peak_pct": 31.1,
            "public_debt_to_gdp_peak_pct": 130.0
        }
    },
    {
        "crisis_id": "mozambique-hidden-debt-default-2016",
        "name": "Mozambique 2016 'Tuna Bond' Hidden Debt Scandal & Metical Collapse",
        "year": 2016,
        "region": "Sub-Saharan Africa (Mozambique)",
        "crisis_types": ["debt_crisis", "currency_crisis", "inflation"],
        "summary": "Disclosure of $2B in undisclosed state-guaranteed maritime loans triggered an immediate IMF and donor aid freeze, sovereign Eurobond default, 45% Metical drop, and 26% inflation.",
        "what_happened": "In April 2016, it was revealed that state-owned companies in Mozambique had contracted over $2B (~15% of GDP) in undisclosed, government-guaranteed external loans without parliamentary approval. The IMF and international budget-support donors immediately suspended disbursements. Foreign exchange inflows dried up, the Mozambican Metical plunged 45% against the USD, Mozambique defaulted on its $727M sovereign Eurobond in January 2017, and inflation surged from 3.6% to 26.3%.",
        "transmission_channels": [
            "Governance shock and hidden debt disclosure triggering immediate suspension of IMF and donor FX grants",
            "45% Metical depreciation passing directly into imported wheat, rice, and fuel prices",
            "Central bank policy rate hikes to 23.25% to stabilize the exchange rate"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 45.0,
            "headline_inflation_peak_pct": 26.3,
            "undisclosed_debt_gdp_pct": 15.0
        }
    },
    {
        "crisis_id": "suriname-debt-currency-crisis-2020-2022",
        "name": "Suriname 2020–2022 Sovereign Eurobond Default & 60% Inflation Crisis",
        "year": 2020,
        "region": "Latin America & Caribbean (Suriname)",
        "crisis_types": ["debt_crisis", "currency_devaluation", "inflation"],
        "summary": "Public debt reaching 148% of GDP, depleted FX reserves, and monetary deficit financing caused three Eurobond defaults, an 80% Surinamese Dollar devaluation, and 60% inflation.",
        "what_happened": "Large fiscal deficits (exceeding 18% of GDP) financed by central bank money creation and short-term external borrowing exhausted Suriname's usable foreign reserves in 2020. Suriname defaulted on $675M of sovereign Eurobonds, devalued and floated the Surinamese Dollar from 7.5 to over 38 SRD/USD across 2020–2023, and experienced three consecutive years of 50%–60% annual consumer price inflation while negotiating an IMF program and bond restructuring.",
        "transmission_channels": [
            "Central bank monetary financing of 18% GDP fiscal deficits",
            "80% cumulative depreciation of the Surinamese Dollar raising all imported retail prices",
            "Utility and fuel subsidy phase-out under IMF fiscal consolidation"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 80.0,
            "headline_inflation_peak_pct": 60.7,
            "public_debt_to_gdp_peak_pct": 148.0
        }
    },
    {
        "crisis_id": "myanmar-kyat-supply-crisis-2021-2024",
        "name": "Myanmar 2021–2024 Banking Run, Kyat Collapse & Import License Rationing",
        "year": 2021,
        "region": "Southeast Asia (Myanmar)",
        "crisis_types": ["currency_crisis", "banking_crisis", "geopolitical", "inflation"],
        "summary": "Political upheaval, ATM cash shortages, compulsory FX surrender rules, and conflict along border trade corridors caused the Kyat to fall 70% and rice/palm oil prices to triple.",
        "what_happened": "Following the February 2021 political crisis, Myanmar experienced nationwide bank withdrawal runs, severe physical cash shortages (generating a 5%–10% fee just to convert bank transfers into paper cash), and strict import licensing and compulsory USD conversion mandates. The Myanmar Kyat fell from 1,330 to over 4,500–5,000 MMK/USD on the parallel market by 2024, GDP contracted 18% in 2021, and domestic prices of staple rice, palm cooking oil, and diesel fuel tripled.",
        "transmission_channels": [
            "Commercial bank liquidity freeze and physical banknote rationing",
            "Compulsory surrender of export FX earnings at an overvalued official rate driving trade to parallel markets",
            "Disruption of cross-border highway trade corridors with Thailand and China"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 72.0,
            "gdp_contraction_2021_pct": 18.0,
            "staple_rice_and_oil_price_increase_pct": 210.0
        }
    },
    {
        "crisis_id": "laos-kip-debt-inflation-2022-2024",
        "name": "Laos 2022–2024 External Debt Service Squeeze, Kip Collapse & 41% Inflation",
        "year": 2022,
        "region": "Southeast Asia (Laos)",
        "crisis_types": ["debt_crisis", "currency_devaluation", "inflation", "energy_shock"],
        "summary": "Public external debt exceeding 120% of GDP and thin FX reserves (<1.5 months) caused the Lao Kip to lose 60% against the USD and Thai Baht, sparking nationwide fuel queues and 41% inflation.",
        "what_happened": "Heavy external borrowing for hydropower and rail infrastructure pushed Laos's public and publicly guaranteed debt past 120% of GDP by 2022–2023. With annual external debt service exceeding total liquid FX reserves, commercial banks could not supply USD or Thai Baht to fuel and consumer-goods importers. Nationwide petrol queues formed in May–June 2022, the Lao Kip depreciated over 60% from 9,500 to 22,000+ LAK/USD, and headline CPI inflation hit 41.3% in early 2023.",
        "transmission_channels": [
            "External debt service obligations exceeding liquid central bank FX reserves",
            "60% Kip depreciation against the Thai Baht (source of 60%+ of Laos's consumer and fuel imports)",
            "Acute USD scarcity preventing fuel importers from paying international letters of credit"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 58.0,
            "headline_inflation_peak_pct": 41.3,
            "public_debt_to_gdp_pct": 122.0
        }
    },
    {
        "crisis_id": "malawi-kwacha-devaluation-cyclone-2022-2024",
        "name": "Malawi 2022–2024 Cyclone Freddy, FX Depletion & Twin Kwacha Devaluations",
        "year": 2023,
        "region": "Sub-Saharan Africa (Malawi)",
        "crisis_types": ["currency_devaluation", "climate_shock", "food_security", "inflation"],
        "summary": "Chronic FX shortages (<1 month reserves), Cyclone Freddy agricultural destruction, and twin 25% (2022) and 44% (2023) Kwacha devaluations pushed maize and food inflation past 40%.",
        "what_happened": "Facing acute foreign exchange shortages that created long fuel and fertilizer import queues, the Reserve Bank of Malawi devalued the Kwacha by 25% in May 2022 and by another 44% in November 2023 (from 825 to 1,700+ MWK/USD) to secure an IMF Extended Credit Facility. Meanwhile, Cyclone Freddy in March 2023 and subsequent El Niño dry spells devastated southern Malawi's smallholder maize harvest, pushing food inflation above 42% and headlines CPI to 35%.",
        "transmission_channels": [
            "Compound 55% cumulative Kwacha devaluation doubling imported fertilizer and fuel costs",
            "Cyclone Freddy flood destruction of southern agricultural infrastructure and maize stocks",
            "Lean-season maize price surges consuming >65% of rural and urban low-income budgets"
        ],
        "real_world_outcomes": {
            "currency_depreciation_pct": 54.0,
            "headline_inflation_peak_pct": 35.0,
            "food_inflation_peak_pct": 43.5
        }
    },
    {
        "crisis_id": "bangladesh-fx-energy-inflation-2022-2024",
        "name": "Bangladesh 2022–2024 FX Reserve Drain, Power Cutbacks & Taka Devaluation",
        "year": 2023,
        "region": "South Asia (Bangladesh)",
        "crisis_types": ["balance_of_payments", "energy_shock", "currency_devaluation", "inflation"],
        "summary": "Surge in global LNG/oil import costs drained Bangladesh's FX reserves by 55% ($48B to $20B), forcing 40%–50% fuel/electricity tariff hikes, Taka devaluation, and persistent 10%–12% food inflation.",
        "what_happened": "When spot LNG and crude oil prices spiked in 2022, Bangladesh halted spot LNG purchases and instituted rolling power cuts across garment factories while foreign exchange reserves dropped from $48B in 2021 to ~$20B by 2023–2024. To qualify for a $4.7B IMF loan, authorities raised domestic petrol/diesel prices by 42%–51%, hiked electricity and gas tariffs multiple times, and allowed the Taka to depreciate ~30% from 86 to 118–120 BDT/USD, keeping food inflation elevated above 10%–14% for two years.",
        "transmission_channels": [
            "High spot LNG and petroleum import bill draining central bank FX reserves by $28B",
            "42%–51% overnight retail diesel and petrol price hike passing into domestic food transport",
            "30% Taka depreciation and LC opening margins restricting non-essential and industrial imports"
        ],
        "real_world_outcomes": {
            "fx_reserves_drop_pct": 56.0,
            "currency_depreciation_pct": 28.0,
            "fuel_price_hike_pct": 47.0,
            "food_inflation_peak_pct": 14.1
        }
    },
    {
        "crisis_id": "bolivia-fx-reserve-depletion-2023-2025",
        "name": "Bolivia 2023–2025 Natural Gas Export Decline & US Dollar / Fuel Scarcity Crisis",
        "year": 2024,
        "region": "Latin America & Caribbean (Bolivia)",
        "crisis_types": ["balance_of_payments", "currency_crisis", "energy_shock"],
        "summary": "Declining natural gas production and costly domestic fuel subsidies exhausted Bolivia's liquid FX reserves (falling to <$200M cash), creating bank USD withdrawal limits, a 35% parallel FX premium, and diesel queues.",
        "what_happened": "After a decade of declining natural gas field investment saw Bolivian gas exports fall by more than half while the state spent $2B+ annually importing subsidized diesel and gasoline to defend its 6.96 BOB/USD currency peg (fixed since 2011), Banco Central de Bolivia's liquid cash FX reserves plunged below $200M in 2023–2024 (with remaining reserves tied up in gold). Commercial banks rationed USD withdrawals and charged 25%–35% wire commissions, parallel exchange rates rose above 9.5–11.0 BOB/USD, and agricultural trucking faced recurring diesel shortages.",
        "transmission_channels": [
            "Structural decline in natural gas export receipts alongside $2B+ annual imported fuel subsidy drain",
            "Exhaustion of liquid USD bank notes forcing commercial bank wire rationing and 30%+ parallel FX premium",
            "Diesel import bottlenecks delaying agricultural harvest transport in Santa Cruz"
        ],
        "real_world_outcomes": {
            "liquid_fx_reserves_drop_pct": 92.0,
            "parallel_fx_premium_pct": 38.0,
            "imported_goods_price_increase_pct_range": [20.0, 40.0]
        }
    }
]
