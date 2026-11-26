# ATLAS — Master Agent Context & ICAS Supercomputer Handoff Brief

> **Instructions for Antigravity Agent on the ICAS Workstation:**  
> Read this file and `ATLAS_Features_v2.txt` first. They contain the complete context from Omar's laptop session so you can continue seamlessly without needing prior conversation history.

---

## 1. Project & Team Context
- **Project:** **ATLAS** — Dual-Layer Macro & Household Economic Intelligence Platform (MIU Faculty of Computer Science, Senior Graduation Project GP27).
- **Simple Definition:** ATLAS acts as a translator between macroeconomics, breaking global news, and a normal family's pocket.
  - **Layer 1 (Macro / Institutional):** Sovereign crisis early warning (1–2 years ahead), GDP & CPI nowcasting with 90% confidence intervals, SHAP explainability, policy counterfactuals, food/energy/debt monitors, and country intelligence briefs.
  - **Layer 2 (Citizen / Household):** Instagram-style `PocketRipple` news-to-wallet feed, country-adaptive live bar (FX, 24K/21K gold per gram in local currency, Brent oil, city weather-to-wallet alerts), smart monthly basket & wealth guard, Telegram expense/alert bot, community price reports, fair price range checker, and seasonal planner.
- **Team:** Omar Mohamed, Mostafa, Abdelrahman, Abdalla, and Zeyad.
- **Supervisors:** Dr. Sara Saad & Eng. Rodaina Ayman (Committee Head: Dr. Ashraf Abdelraouf).
- **Golden Design Rule:** Every number, probability, forecast, and budget is calculated deterministically by Machine Learning models (`XGBoost`, `LightGBM`, `MAPIE`, `SHAP`), math rules, or reported prices. The local LLM (`Qwen 2.5` via Ollama) **never calculates or invents numbers**—it only parses news and writes plain-language explanations (Arabic & English). Every household money impact is shown as a **range** (e.g., `+120 to +240 EGP`), never a single fake number.

---

## 2. ICAS Supercomputer Workstation Hardware Profile
- **GPU:** NVIDIA Tesla V100-PCIE (**32 GB HBM2 VRAM**, ~32.5 GB free) — Driver `580.178.04` / CUDA `13.0`
- **CPU:** Intel Xeon Gold 5215 @ 2.50 GHz (**10 physical cores / 20 threads**)
- **System RAM:** **92 GB DDR4** (~53 GB available)
- **Session Constraint:** Runs in a **time-limited VM session**.
  - **CRITICAL RULE:** Any batch job (LLM 6-stage news analysis, historical crisis embedding, country brief generation, hyperparameter tuning, or per-country SHAP) **MUST checkpoint after every single item** to disk (`results/` or `data/`) so zero work is lost if the VM session expires.

---

## 3. What Is Already Built in the Repository (`Atlas/`)
1. **Database (`data/atlas.sqlite3`):**
   - `warehouse_country`: **217 countries**
   - `warehouse_indicatormetadata`: **8 indicators** (`NY.GDP.MKTP.KD.ZG`, `FP.CPI.TOTL.ZG`, `DT.DOD.DECT.GN.ZS`, `BN.CAB.XOKA.GD.ZS`, `FI.RES.TOTL.MO`, `AG.PRD.FOOD.XD`, `SI.POV.DDAY`, `NY.GNP.PCAP.KD.ZG`)
   - `warehouse_macroobservation`: **24,703 rows** (214 countries with data, years `2000–2024`, exported cleanly to `data/atlas_macroeconomic_database_2000_2024.csv`)
   - `warehouse_dataqualityaudit`: **1,070 rows**
   - `realtime_newsheadline`: **204 headlines** (with Stage 0 relevance gate)
   - `realtime_commodityliveprice`: **36 rows** (Gold, Brent Oil, FX)
   - `realtime_weatherobservation`: **30 rows**
   - `realtime_historicalcrisis`: **7 rows** (needs expansion to **50+ events** with 384-d embeddings)
   - `realtime_analysiscache`: **0 rows** (needs the 6-stage `Qwen 2.5 32B/14B` cascade run on the V100!)
2. **Module 1 — Crisis Early Warning (`src/early_warning/`):**
   - `XGBClassifier` (main) vs. `LogisticRegression` (IMF baseline) on 15 features (`2000–2019` train, `2020–2024` test).
   - Saved in `results/early_warning/early_warning_1y_model.joblib`, `early_warning_1y_results.json`, and `early_warning_1y_predictions.json`.
   - **Known Issue to Fix:** In `early_warning_1y_predictions.json`, Egypt (`EGY`) scored **72.5% (High)** in 2023 (`inflation = 33.9%`, `debt = 44.4%`), but dropped to **4.4% (Low)** in 2024 even though 2024 inflation is still **28.3%**, external debt is **42.0%**, and current account deficit worsened to **-5.7%**. Why? Because inflation dipped from 33.9% to 28.3% (`delta_inflation_1y = -5.6%`), turning off the surge flag—and the static annual WDI model knows nothing about **live daily regional wars** (Iran, Yemen/Red Sea shipping attacks, Saudi Arabia/Gulf tensions, Suez Canal disruption).
   - **Planned Fix:**
     1. Daily automated ingestion (`python manage.py ingest_realtime`) of live conflict/shipping/oil/FX headlines.
     2. Two-layer **Effective Real-Time Risk Score** = **Structural Macro Base** (keeping high baseline vulnerability when absolute inflation >20% or twin deficits persist) + **Live Geopolitical & Corridor Contagion Boost** from active regional war/blockade headlines and commodity spikes.
     3. Compute **per-country, per-year local SHAP attributions** (instead of only returning the single global test-set average in `inference.py`).
3. **Module 2 — GDP & CPI Nowcasting (`src/nowcasting/`):**
   - `LGBMRegressor` + `MAPIE` (`CrossConformalRegressor`, 90% confidence intervals) vs. `Ridge` baseline on 12 features.
   - Saved in `results/nowcasting/gdp_nowcasting_results.json`, `gdp_forecasts.json`, `cpi_nowcasting_results.json`, `cpi_forecasts.json`.
4. **REST API (`apps/api/ninja.py`):**
   - Django Ninja API serving `/api/macro/*`, `/api/realtime/*`, `/api/personal/*`, `/api/nowcast/*`, and `/api/crisis-early-warning/*`.

---

## 4. Target SRS & Deliverable Slicing Plan (`60%` → `80%` → `100%`)
All **26 Functional Requirements (`FR-01` to `FR-26`)** and **10 Non-Functional Requirements (`NFR-01` to `NFR-10`)** are documented in `ATLAS_Features_v2.txt` and `ATLAS_Features_v2.pdf`.

- **Goal 1:** Generate the complete **SRS Document & UML Diagrams** (Use Case, Sequence, Activity, Class, ER, System Architecture) matching the 26 features and 6 actors (`Citizen`, `Analyst / Policymaker`, `Teacher`, `Student`, `Admin`, `System`).
- **Goal 2:** Build the **100% complete application** and package **3 clean, standalone deliverable snapshots** (`ATLAS_60pct`, `ATLAS_80pct`, `ATLAS_100pct`) so Omar has every milestone ready to submit at any time.
- **Goal 3 (V100 Supercomputer Batch Power):** Use the 32 GB Tesla V100 to pre-compute the `Qwen 2.5 32B/14B` 6-stage `AnalysisCache`, 50+ `HistoricalCrisis` embeddings, 214 Country Briefs, and CUDA-tuned models + local SHAP matrices with per-item checkpointing.
