/**
 * ATLAS Main Frontend Application Controller
 * Integrates Auth/RBAC, 60/80/100 Milestone Gating, Arabic RTL/English LTR,
 * 3D World Globe, Charts, PocketRipple Feed, My Money, Telegram Bot,
 * Smart Shopper, Ask ATLAS, Teaching Lab, Track Record, and Admin Panel.
 */
(function () {
  const MS = (window.ATLAS_CONFIG && window.ATLAS_CONFIG.active_milestone) || 100;

  const ATLAS = {
    lang: "en",
    token: localStorage.getItem("atlas_token") || "",
    session: { authenticated: false, user: null, profile: null },
    globe: null,
    globeData: null,
    selectedIso3: "EGY",
    nowcastChart: null,
    feedCards: [],
    activeRippleCard: null,
    activeChallengeId: null,

    // ── Helper: API Fetch with Session Cookie + Bearer Token + CSRF ───────
    async api(path, opts = {}) {
      const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
      if (this.token) headers["Authorization"] = "Bearer " + this.token;
      const csrf = document.cookie.match(/csrftoken=([^;]+)/);
      if (csrf && opts.method && opts.method !== "GET") headers["X-CSRFToken"] = csrf[1];
      const res = await fetch("/api" + path, Object.assign({ credentials: "same-origin" }, opts, { headers }));
      const txt = await res.text();
      let data = {};
      try { data = txt ? JSON.parse(txt) : {}; } catch (e) { data = { raw: txt }; }
      if (!res.ok) {
        const msg = data.detail || data.error || `HTTP ${res.status}`;
        this.toast("⚠️ " + msg);
        throw new Error(msg);
      }
      return data;
    },

    toast(msg) {
      const el = document.getElementById("atlas-toast");
      if (!el) return;
      el.textContent = msg;
      el.style.display = "block";
      clearTimeout(this._toastTimer);
      this._toastTimer = setTimeout(() => { el.style.display = "none"; }, 3600);
    },

    openModal(id) { document.getElementById(id)?.classList.add("open"); },
    closeModal(id) { document.getElementById(id)?.classList.remove("open"); },

    // ── Boot & Milestone + RBAC UI Gating ─────────────────────────────────
    async boot() {
      if ("serviceWorker" in navigator) {
        navigator.serviceWorker.register("/sw.js").catch(() => {});
      }
      this.applyMilestoneGating();
      this.bindTabs();
      await this.refreshSession();
      await Promise.allSettled([
        this.loadLiveBar(),
        this.initGlobeAndMacro(),
        this.loadFeed(),
      ]);
      // Preload extra enabled modules cleanly
      if (MS >= 80) {
        this.loadDailyBrief().catch(() => {});
        this.loadShopperItems().catch(() => {});
        this.loadDictionary().catch(() => {});
      }
      if (MS >= 100) {
        this.loadSeasonalPlanner().catch(() => {});
        this.loadChallenges().catch(() => {});
        this.loadTrackRecord().catch(() => {});
      }
    },

    applyMilestoneGating() {
      document.querySelectorAll("[data-min-ms]").forEach((el) => {
        const req = parseInt(el.getAttribute("data-min-ms") || "60", 10);
        if (MS < req) el.style.display = "none";
      });
    },

    applyRoleGating() {
      const role = this.session?.user?.role || "guest";
      const isAdmin = role === "admin";
      const isTeacher = role === "teacher" || isAdmin;

      const adminTab = document.querySelector('[data-tab="tab-admin"]');
      if (adminTab) {
        adminTab.style.display = MS >= 80 && isAdmin ? "inline-flex" : "none";
      }
      const createBtn = document.getElementById("btn-create-challenge");
      if (createBtn) createBtn.style.display = isTeacher ? "inline-flex" : "none";

      const badgeWrap = document.getElementById("user-badge-wrap");
      if (badgeWrap) {
        if (this.session.authenticated && this.session.user) {
          const u = this.session.user;
          badgeWrap.innerHTML = `<span class="badge badge-purple">${u.full_name} · ${u.role.toUpperCase()}${u.is_guest ? " (Guest)" : ""}</span>`;
        } else {
          badgeWrap.innerHTML = `<span class="badge badge-blue">Visitor</span>`;
        }
      }
    },

    bindTabs() {
      document.querySelectorAll("#main-nav-tabs .nav-tab").forEach((btn) => {
        btn.addEventListener("click", () => {
          const target = btn.getAttribute("data-tab");
          document.querySelectorAll("#main-nav-tabs .nav-tab").forEach((b) => b.classList.remove("active"));
          document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
          btn.classList.add("active");
          document.getElementById(target)?.classList.add("active");

          if (target === "tab-money") {
            this.runBasketAndWealth();
            if (MS >= 80) this.loadFamilyMode().catch(() => {});
          } else if (target === "tab-bot") {
            this.loadExpenses().catch(() => {});
          } else if (target === "tab-shopper") {
            this.loadCommunityPrices().catch(() => {});
          } else if (target === "tab-admin") {
            this.loadAdminOverview().catch(() => {});
          } else if (target === "tab-lab") {
            this.loadChallenges().catch(() => {});
          } else if (target === "tab-trust") {
            this.loadTrackRecord().catch(() => {});
          }
        });
      });

      document.querySelectorAll("#macro-subtabs .subtab").forEach((btn) => {
        btn.addEventListener("click", () => {
          const target = btn.getAttribute("data-sub");
          document.querySelectorAll("#macro-subtabs .subtab").forEach((b) => b.classList.remove("active"));
          document.querySelectorAll(".msub-panel").forEach((p) => (p.style.display = "none"));
          btn.classList.add("active");
          const p = document.getElementById(target);
          if (p) p.style.display = "block";
          this.loadActiveMacroSubtab(target);
        });
      });
    },

    // ── FR-02 Arabic RTL / English LTR & NFR-08 Large Text ────────────────
    toggleLang(forceLang) {
      this.lang = forceLang || (this.lang === "en" ? "ar" : "en");
      document.documentElement.lang = this.lang;
      document.documentElement.dir = this.lang === "ar" ? "rtl" : "ltr";
      const dict = window.ATLAS_I18N[this.lang] || window.ATLAS_I18N.en;
      document.querySelectorAll("[data-i18n]").forEach((el) => {
        const k = el.getAttribute("data-i18n");
        if (dict[k]) el.textContent = dict[k];
      });
      this.loadLiveBar().catch(() => {});
      this.loadFeed().catch(() => {});
      if (MS >= 80) {
        this.loadDailyBrief().catch(() => {});
        this.loadDictionary().catch(() => {});
      }
      if (this.session.authenticated) {
        this.api("/auth/profile", { method: "PATCH", body: JSON.stringify({ preferred_lang: this.lang }) }).catch(() => {});
      }
    },

    toggleLargeText() {
      document.body.classList.toggle("large-text");
      this.toast(document.body.classList.contains("large-text") ? "Large Text Accessibility ON (NFR-08)" : "Standard Text Size");
    },

    // ── Auth, RBAC, Guest Mode (FR-01) & Delete My Data (NFR-03) ──────────
    async refreshSession() {
      try {
        const data = await this.api("/auth/me");
        this.session = data;
        if (data.authenticated && data.profile) {
          this.selectedIso3 = data.profile.country_iso3 || "EGY";
          document.getElementById("bk-city").value = data.profile.city || "Cairo";
          document.getElementById("bk-cur").value = data.profile.currency || "EGP";
          document.getElementById("bk-sal").value = Math.round(data.profile.income_midpoint || 12500);
          document.getElementById("bk-rent").value = Math.round(data.profile.monthly_rent || 3500);
          document.getElementById("bk-fam").value = data.profile.family_size || 4;
        }
      } catch (e) {
        this.session = { authenticated: false, user: null, profile: null };
      }
      this.applyRoleGating();
    },

    async demoLogin(role) {
      const data = await this.api("/auth/demo-login", { method: "POST", body: JSON.stringify({ role }) });
      this.token = data.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = data;
      this.applyRoleGating();
      this.closeModal("modal-auth");
      this.toast(`✅ Signed in as ${data.user.full_name} (${data.user.role.toUpperCase()})`);
      this.loadLiveBar().catch(() => {});
      this.loadFeed().catch(() => {});
      if (role === "admin" && MS >= 80) {
        document.querySelector('[data-tab="tab-admin"]')?.click();
      }
    },

    async login() {
      const username = document.getElementById("l-user").value.trim();
      const password = document.getElementById("l-pass").value;
      const data = await this.api("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
      this.token = data.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = data;
      this.applyRoleGating();
      this.closeModal("modal-auth");
      this.toast(`✅ Welcome back, ${data.user.full_name}!`);
      this.loadLiveBar().catch(() => {});
    },

    async register() {
      const payload = {
        username: document.getElementById("r-user").value.trim(),
        password: document.getElementById("r-pass").value,
        role: document.getElementById("r-role").value,
        preferred_lang: this.lang,
      };
      const data = await this.api("/auth/register", { method: "POST", body: JSON.stringify(payload) });
      this.token = data.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = data;
      this.applyRoleGating();
      this.closeModal("modal-auth");
      this.toast(`🎉 Account created (${data.user.role.toUpperCase()})!`);
    },

    async startGuestMode() {
      const payload = {
        country_iso3: document.getElementById("g-iso").value,
        city: document.getElementById("g-city").value.trim() || "Cairo",
        family_size: parseInt(document.getElementById("g-fam").value || "3", 10),
        income_bracket: document.getElementById("g-inc").value,
        monthly_rent: parseFloat(document.getElementById("g-rent").value || "3000"),
        preferred_lang: document.getElementById("g-lang").value,
      };
      const data = await this.api("/auth/guest", { method: "POST", body: JSON.stringify(payload) });
      this.token = data.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = data;
      this.selectedIso3 = payload.country_iso3;
      this.applyRoleGating();
      this.closeModal("modal-guest");
      if (payload.preferred_lang !== this.lang) this.toggleLang(payload.preferred_lang);
      this.toast("⚡ Guest Mode ready! Feed, Live Bar & Smart Basket personalized.");
      await this.refreshSession();
      this.loadLiveBar();
      this.selectCountry(this.selectedIso3, true);
    },

    async logout() {
      await this.api("/auth/logout", { method: "POST" }).catch(() => {});
      this.token = "";
      localStorage.removeItem("atlas_token");
      this.session = { authenticated: false, user: null, profile: null };
      this.applyRoleGating();
      this.closeModal("modal-auth");
      this.toast("Signed out.");
    },

    async deleteMyData() {
      if (!confirm("Permanently delete all your household, expense, and session data (NFR-03)?")) return;
      const res = await this.api("/auth/delete-my-data", { method: "DELETE" });
      this.token = "";
      localStorage.removeItem("atlas_token");
      this.session = { authenticated: false, user: null, profile: null };
      this.applyRoleGating();
      this.closeModal("modal-auth");
      this.toast("🗑️ " + (this.lang === "ar" ? res.message_ar : res.message_en));
    },

    // ── FR-04 Country-Adaptive Live Bar ───────────────────────────────────
    async loadLiveBar() {
      const iso = this.session?.profile?.country_iso3 || this.selectedIso3 || "EGY";
      const city = this.session?.profile?.city || "";
      const d = await this.api(`/realtime/live-bar?country_iso3=${iso}&city=${encodeURIComponent(city)}`);
      document.getElementById("lb-country").textContent = `${d.country_iso3} · ${d.city}`;
      document.getElementById("lb-fx").innerHTML = `${d.fx_pair}: <strong>${d.fx_rate}</strong>`;
      document.getElementById("lb-gold21").innerHTML = `21K: <strong>${d.gold_21k_gram} ${d.currency}/g</strong>`;
      document.getElementById("lb-gold24").innerHTML = `24K: <strong>${d.gold_24k_gram} ${d.currency}/g</strong>`;
      document.getElementById("lb-oil").innerHTML = `Brent: <strong>$${d.brent_oil_usd}</strong>`;
      document.getElementById("lb-weather").textContent =
        (this.lang === "ar" ? d.weather.wallet_hint_ar : d.weather.wallet_hint_en);
    },

    // ── FR-15 3D World Globe + Country Intelligence ───────────────────────
    async initGlobeAndMacro() {
      const data = await this.api("/globe/risk-data");
      this.globeData = data;

      // Populate country jump dropdown
      const sel = document.getElementById("globe-country-select");
      sel.innerHTML = data.countries
        .slice()
        .sort((a, b) => a.name.localeCompare(b.name))
        .map((c) => `<option value="${c.iso3}" ${c.iso3 === "EGY" ? "selected" : ""}>${c.name} (${c.iso3}) — ${c.effective_realtime_risk_pct}%</option>`)
        .join("");

      const tc = data.tier_counts || {};
      document.getElementById("globe-tier-summary").textContent =
        `${data.total_countries} economies · Critical: ${tc.Critical || 0} · High: ${tc.High || 0} · Elevated: ${tc.Elevated || 0}`;

      this.renderLeaderboard();

      this.globe = new window.AtlasWorldGlobe("atlas-globe-canvas", (iso) => {
        this.selectCountry(iso, false);
      });
      await this.globe.init(data);
      await this.selectCountry("EGY", false);
    },

    toggleGlobeRotate() {
      if (!this.globe) return;
      const active = this.globe.toggleAutoRotate();
      document.getElementById("btn-globe-rot").textContent = active ? "⏸ Pause Rotate" : "▶ Auto-Rotate";
    },

    switchGlobeRenderer() {
      if (!this.globe) return;
      const mode = this.globe.switchRenderer();
      this.toast(`Switched 3D Globe renderer to: ${mode.toUpperCase()}`);
    },

    renderLeaderboard() {
      if (!this.globeData) return;
      const q = (document.getElementById("leaderboard-filter")?.value || "").toLowerCase();
      const rows = this.globeData.countries
        .filter((c) => !q || c.name.toLowerCase().includes(q) || c.iso3.toLowerCase().includes(q) || (c.region || "").toLowerCase().includes(q))
        .slice(0, 45);
      document.getElementById("leaderboard-tbody").innerHTML = rows
        .map(
          (c) => `<tr class="clickable" onclick="ATLAS.selectCountry('${c.iso3}', true)">
            <td>${c.global_rank}</td>
            <td><strong>${c.name}</strong> <span class="sub-muted">(${c.iso3})</span></td>
            <td>${c.structural_macro_probability_pct}%</td>
            <td style="color:#fb923c;">+${c.live_geopolitical_boost_pct}%</td>
            <td><strong style="color:${c.threat_color};">${c.effective_realtime_risk_pct}%</strong></td>
            <td><span class="badge" style="background:${c.threat_color}28;color:${c.threat_color};border:1px solid ${c.threat_color};">${c.threat_band}</span></td>
          </tr>`
        )
        .join("");
    },

    async selectCountry(iso3, flyGlobe = true) {
      const iso = (iso3 || "EGY").toUpperCase();
      this.selectedIso3 = iso;
      const sel = document.getElementById("globe-country-select");
      if (sel && sel.value !== iso) sel.value = iso;
      if (flyGlobe && this.globe) this.globe.focusCountry(iso, false);

      const rec = this.globeData?.countries?.find((c) => c.iso3 === iso);
      document.getElementById("ci-country-title").textContent = rec ? `${rec.name} (${iso})` : iso;
      document.getElementById("ci-country-meta").textContent = rec
        ? `${rec.region} · ${rec.income_group || "Sovereign"} · Window ${rec.forecast_window}`
        : "";
      document.getElementById("ci-struct").textContent = rec ? `${rec.structural_macro_probability_pct}%` : "--";
      document.getElementById("ci-geo").textContent = rec ? `+${rec.live_geopolitical_boost_pct}%` : "--";
      const effEl = document.getElementById("ci-eff");
      effEl.textContent = rec ? `${rec.effective_realtime_risk_pct}%` : "--";
      if (rec) effEl.style.color = rec.threat_color;

      const b = document.getElementById("ci-risk-badge");
      if (rec) {
        b.textContent = `${rec.effective_realtime_risk_pct}% · ${rec.threat_band}`;
        b.style.background = rec.threat_color + "33";
        b.style.color = rec.threat_color;
        b.style.borderColor = rec.threat_color;
      }

      document.getElementById("ci-corridors").innerHTML = (rec?.active_corridors || [])
        .map((cor) => `<span class="badge badge-orange">⚠️ ${cor}</span>`)
        .join("");

      const pdfBtn = document.getElementById("btn-brief-pdf");
      const csvBtn = document.getElementById("btn-brief-csv");
      if (pdfBtn) pdfBtn.href = `/brief/${iso}/`;
      if (csvBtn) csvBtn.href = `/api/macro/country-brief/${iso}/csv`;

      // Load active macro subtab data
      const activeSub = document.querySelector("#macro-subtabs .subtab.active")?.getAttribute("data-sub") || "msub-overview";
      await this.loadOverviewCharts(iso);
      if (activeSub !== "msub-overview") {
        this.loadActiveMacroSubtab(activeSub);
      }
    },

    async loadOverviewCharts(iso) {
      const [hist, shap] = await Promise.all([
        this.api(`/nowcast/history/${iso}`),
        this.api(`/shap/${iso}`),
      ]);

      const gfc = hist.gdp_forecast;
      const cfc = hist.cpi_forecast;
      document.getElementById("ci-gdp-fc").textContent = gfc
        ? `${gfc.forecast.toFixed(1)}% [${gfc.lower_90.toFixed(1)} to ${gfc.upper_90.toFixed(1)}%]`
        : "N/A";
      document.getElementById("ci-cpi-fc").textContent = cfc
        ? `${cfc.forecast.toFixed(1)}% [${cfc.lower_90.toFixed(1)} to ${cfc.upper_90.toFixed(1)}%]`
        : "N/A";

      // Chart.js GDP & CPI Historical + 90% Conformal Forecast Fan
      const years = Array.from(new Set([...(hist.gdp_history || []).map((x) => x.year), ...(hist.cpi_history || []).map((x) => x.year)])).sort();
      const recentYrs = years.slice(-12);
      const nextYr = (recentYrs[recentYrs.length - 1] || 2024) + 1;
      const labels = [...recentYrs, `${nextYr} (Fcst)`];

      const gdpMap = Object.fromEntries((hist.gdp_history || []).map((x) => [x.year, x.value]));
      const cpiMap = Object.fromEntries((hist.cpi_history || []).map((x) => [x.year, x.value]));

      const gdpVals = [...recentYrs.map((y) => gdpMap[y] ?? null), gfc ? gfc.forecast : null];
      const cpiVals = [...recentYrs.map((y) => cpiMap[y] ?? null), cfc ? cfc.forecast : null];
      const cpiHi = [...recentYrs.map(() => null), cfc ? cfc.upper_90 : null];
      const cpiLo = [...recentYrs.map(() => null), cfc ? cfc.lower_90 : null];

      const ctx = document.getElementById("nowcast-chart");
      if (this.nowcastChart) this.nowcastChart.destroy();
      if (ctx && window.Chart) {
        this.nowcastChart = new Chart(ctx, {
          type: "line",
          data: {
            labels,
            datasets: [
              { label: "CPI Inflation %", data: cpiVals, borderColor: "#f97316", backgroundColor: "rgba(249,115,22,0.12)", tension: 0.3, borderWidth: 2 },
              { label: "GDP Growth %", data: gdpVals, borderColor: "#38bdf8", backgroundColor: "rgba(56,189,248,0.12)", tension: 0.3, borderWidth: 2 },
              { label: "CPI 90% Upper", data: cpiHi, borderColor: "#ef4444", borderDash: [4, 4], pointRadius: 4, showLine: false },
              { label: "CPI 90% Lower", data: cpiLo, borderColor: "#10b981", borderDash: [4, 4], pointRadius: 4, showLine: false },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { labels: { color: "#cbd5e1", boxWidth: 10, font: { size: 11 } } } },
            scales: {
              x: { ticks: { color: "#94a3b8", font: { size: 10 } }, grid: { color: "rgba(148,163,184,0.08)" } },
              y: { ticks: { color: "#94a3b8", font: { size: 10 } }, grid: { color: "rgba(148,163,184,0.08)" } },
            },
          },
        });
      }

      // FR-17 Local SHAP horizontal bars
      const drivers = (shap.crisis_local_shap && shap.crisis_local_shap.drivers) || [];
      const maxAbs = Math.max(0.2, ...drivers.map((d) => Math.abs(d.shap_value ?? d.shap_importance ?? 0)));
      document.getElementById("ci-shap-bars").innerHTML = drivers.length
        ? drivers
            .map((d) => {
              const v = d.shap_value ?? d.shap_importance ?? 0;
              const pct = Math.min(100, Math.round((Math.abs(v) / maxAbs) * 100));
              const isRiskUp = v >= 0;
              return `<div style="margin-bottom:7px;font-size:0.81rem;">
                <div style="display:flex;justify-content:space-between;">
                  <span>${d.label || d.indicator}</span>
                  <strong style="color:${isRiskUp ? "#f87171" : "#34d399"};">${v >= 0 ? "+" : ""}${Number(v).toFixed(3)}</strong>
                </div>
                <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:${isRiskUp ? "#ef4444" : "#10b981"};"></div></div>
              </div>`;
            })
            .join("")
        : `<div class="sub-muted">No local SHAP drivers for ${iso}.</div>`;

      // Honest 4-model Report Card
      const mc = shap.early_warning_model_card?.performance_comparison || {};
      const gmc = shap.gdp_model_card || {};
      document.getElementById("ci-model-card").innerHTML = `
        <table class="data-table">
          <thead><tr><th>Model (2020–2024 Out-of-Sample)</th><th>ROC-AUC</th><th>PR-AUC</th></tr></thead>
          <tbody>
            <tr><td>LightGBM Classifier</td><td><strong>${mc.lightgbm_roc_auc ?? "--"}</strong></td><td>${mc.lightgbm_pr_auc ?? "--"}</td></tr>
            <tr><td>IMF Logistic Baseline</td><td><strong>${mc.baseline_roc_auc ?? "--"}</strong></td><td>${mc.baseline_pr_auc ?? "--"}</td></tr>
            <tr><td>XGBoost Classifier</td><td><strong>${mc.xgboost_roc_auc ?? "--"}</strong></td><td>${mc.xgboost_pr_auc ?? "--"}</td></tr>
            <tr><td>Random Forest</td><td><strong>${mc.random_forest_roc_auc ?? "--"}</strong></td><td>${mc.random_forest_pr_auc ?? "--"}</td></tr>
          </tbody>
        </table>
        <div class="sub-muted" style="margin-top:6px;">Nowcasting GDP LightGBM MAE: ${gmc.lightgbm_mae_pp ?? "--"} pp vs Ridge ${gmc.baseline_mae_pp ?? "--"} pp · MAPIE 90% Coverage: ${gmc.conformal_coverage ?? "--"}</div>`;
    },

    async loadActiveMacroSubtab(subId) {
      const iso = this.selectedIso3 || "EGY";
      if (subId === "msub-whatif" && MS >= 80) {
        const base = await this.api(`/what-if/baseline/${iso}`);
        const m = base.macro;
        document.getElementById("wi-res").value = m.reserves_months;
        document.getElementById("wi-inf").value = m.inflation;
        document.getElementById("wi-debt").value = m.ext_debt_pct;
        document.getElementById("wi-gdp").value = m.gdp_growth;
        document.getElementById("wi-ca").value = m.current_account_pct;
        this.runWhatIf();
      } else if (subId === "msub-food" && MS >= 80) {
        const fe = await this.api(`/macro/food-energy/${iso}`);
        document.getElementById("food-energy-box").innerHTML = `
          <div class="kpi-box" style="border-color:${fe.color};margin-bottom:10px;">
            <div style="font-weight:800;font-size:1rem;">${this.lang === "ar" ? fe.citizen_weather_ar : fe.citizen_weather_en}</div>
            <div class="sub-muted">Stress Score: <strong style="color:${fe.color};">${fe.stress_index_0_100}/100 (${fe.stress_tier})</strong></div>
          </div>
          <div class="grid-2">
            <div class="kpi-box"><div class="kpi-label">Brent Crude</div><strong>$${fe.metrics.brent_crude_usd_bbl}/bbl</strong></div>
            <div class="kpi-box"><div class="kpi-label">Wheat Futures</div><strong>$${fe.metrics.wheat_futures_usd_bu}</strong></div>
            <div class="kpi-box"><div class="kpi-label">Food Production Index</div><strong>${fe.metrics.food_production_index}</strong></div>
            <div class="kpi-box"><div class="kpi-label">Chokepoint Exposure</div><strong>${fe.metrics.chokepoint_import_exposure_pct}%</strong></div>
          </div>`;
      } else if (subId === "msub-watch" && MS >= 80) {
        await this.loadWatchlists();
      } else if (subId === "msub-peers" && MS >= 100) {
        const peers = await this.api(`/macro/peers/${iso}`);
        document.getElementById("peers-box").innerHTML = `
          <div class="sub-muted" style="margin-bottom:6px;">Top 5 structurally similar economies to <strong>${peers.country_name}</strong>:</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            ${(peers.peers || []).map((p) => `<button class="btn btn-ghost btn-sm" onclick="ATLAS.selectCountry('${p.iso3}', true)">${p.name} (${p.similarity_pct}% · Risk ${p.effective_risk_pct}%)</button>`).join("")}
          </div>`;
        this.runCompare();
      } else if (subId === "msub-debt" && MS >= 100) {
        const d = await this.api(`/macro/debt-health/${iso}`);
        const col = d.overall_light === "RED" ? "badge-red" : d.overall_light === "YELLOW" ? "badge-amber" : "badge-green";
        document.getElementById("debt-health-box").innerHTML = `
          <div style="margin-bottom:10px;"><span class="badge ${col}">${d.overall_light} — ${this.lang === "ar" ? d.label_ar : d.label_en}</span></div>
          <table class="data-table">
            <thead><tr><th>Indicator</th><th>Value</th><th>Light</th></tr></thead>
            <tbody>${d.checks.map((c) => `<tr><td>${c.metric}<br/><span class="sub-muted" style="font-size:0.72rem;">${c.threshold}</span></td><td><strong>${c.value}</strong></td><td><span class="badge badge-${c.status === "red" ? "red" : c.status === "yellow" ? "amber" : "green"}">${c.status.toUpperCase()}</span></td></tr>`).join("")}</tbody>
          </table>
          <div class="kpi-box" style="margin-top:10px;">
            <div class="kpi-label">⚡ -20% Currency Depreciation Stress Test</div>
            <div style="font-size:0.86rem;margin-top:4px;">${this.lang === "ar" ? d.fx_depreciation_20pct_stress_test.explanation_ar : d.fx_depreciation_20pct_stress_test.explanation_en}</div>
          </div>`;
      } else if (subId === "msub-shock" && MS >= 100) {
        this.runShockStudio();
      }
    },

    async runWhatIf() {
      const payload = {
        country_iso3: this.selectedIso3 || "EGY",
        reserves_months: parseFloat(document.getElementById("wi-res").value),
        inflation: parseFloat(document.getElementById("wi-inf").value),
        ext_debt_pct: parseFloat(document.getElementById("wi-debt").value),
        gdp_growth: parseFloat(document.getElementById("wi-gdp").value),
        current_account_pct: parseFloat(document.getElementById("wi-ca").value),
      };
      document.getElementById("wi-res-v").textContent = payload.reserves_months;
      document.getElementById("wi-inf-v").textContent = payload.inflation;
      document.getElementById("wi-debt-v").textContent = payload.ext_debt_pct;
      document.getElementById("wi-gdp-v").textContent = payload.gdp_growth;
      document.getElementById("wi-ca-v").textContent = payload.current_account_pct;

      const r = await this.api("/what-if/simulate", { method: "POST", body: JSON.stringify(payload) });
      document.getElementById("whatif-output").innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <div>
            <div class="kpi-label">Simulated Effective Crisis Risk</div>
            <div class="kpi-val" style="color:${r.threat_color};">${r.simulated_effective_risk_pct}% <small style="font-size:0.85rem;">(${r.simulated_tier})</small></div>
            <div class="sub-muted">90% Range: ${r.confidence_range_pct[0]}%–${r.confidence_range_pct[1]}% · vs Baseline ${r.baseline_effective_risk_pct}% (${r.risk_delta_pp >= 0 ? "+" : ""}${r.risk_delta_pp} pp)</div>
          </div>
        </div>
        <div style="margin-top:8px;font-size:0.8rem;">
          ${r.live_shap_drivers.slice(0, 3).map((d) => `<div>• ${d.label}: <strong>${d.shap_delta_pct >= 0 ? "+" : ""}${d.shap_delta_pct} pp</strong></div>`).join("")}
        </div>`;
    },

    async loadWatchlists() {
      const [w, a] = await Promise.all([this.api("/watchlists"), this.api("/alerts/rules")]);
      document.getElementById("watchlists-box").innerHTML = `
        <div style="margin-bottom:8px;"><strong>Saved Watchlists (${w.watchlists.length})</strong></div>
        ${w.watchlists.map((wl) => `<div class="kpi-box" style="margin-bottom:6px;padding:8px 10px;"><strong>${wl.name}</strong><div class="sub-muted">${wl.countries.map((c) => c.iso3).join(", ")}</div></div>`).join("")}
        <div style="margin:10px 0 6px;"><strong>Triggered Alert History (${a.history.length})</strong></div>
        ${a.history.slice(0, 5).map((h) => `<div style="font-size:0.8rem;padding:6px;border-bottom:1px solid var(--border);">🚨 <strong>${h.country_iso3}</strong> (${h.indicator_code} = ${h.indicator_value})<br/><span class="sub-muted">${h.shap_summary}</span></div>`).join("")}`;
    },

    async createWatchlist() {
      const name = document.getElementById("wl-name").value.trim() || "Custom Watchlist";
      const countries = document.getElementById("wl-isos").value.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
      await this.api("/watchlists", { method: "POST", body: JSON.stringify({ name, countries }) });
      this.toast("✅ Watchlist saved!");
      this.loadWatchlists();
    },

    async createAlertRule() {
      await this.api("/alerts/rules", {
        method: "POST",
        body: JSON.stringify({
          country_iso3: this.selectedIso3,
          indicator_code: document.getElementById("al-ind").value,
          operator: document.getElementById("al-op").value,
          threshold_value: parseFloat(document.getElementById("al-val").value || "3.5"),
        }),
      });
      this.toast("✅ Alert rule created!");
      this.loadWatchlists();
    },

    async evaluateAlerts() {
      const r = await this.api("/alerts/evaluate", { method: "POST" });
      this.toast(`⚡ Evaluated rules: ${r.triggered_count} alert(s) triggered.`);
      this.loadWatchlists();
    },

    async runCompare() {
      const isos = document.getElementById("compare-isos").value.trim() || "EGY,TUR,MAR,KEN";
      const r = await this.api(`/macro/compare?countries=${encodeURIComponent(isos)}`);
      document.getElementById("compare-box").innerHTML = `
        <table class="data-table">
          <thead><tr><th>Country</th><th>Risk</th><th>CPI %</th><th>Debt %</th><th>Reserves</th></tr></thead>
          <tbody>${r.countries.map((c) => `<tr><td><strong>${c.iso3}</strong></td><td>${c.effective_risk_pct}%</td><td>${c.inflation}%</td><td>${c.ext_debt_pct}%</td><td>${c.reserves_months}m</td></tr>`).join("")}</tbody>
        </table>`;
    },

    async runShockStudio() {
      const r = await this.api("/macro/shock-studio", {
        method: "POST",
        body: JSON.stringify({
          country_iso3: this.selectedIso3,
          shock_type: document.getElementById("shock-type").value,
          severity_pct: parseFloat(document.getElementById("shock-sev").value || "30"),
        }),
      });
      document.getElementById("shock-output").innerHTML = `
        <div class="kpi-box">
          <strong>${this.lang === "ar" ? r.shock_name_ar : r.shock_name_en} (${r.severity_pct}%)</strong>
          <div style="margin-top:6px;font-size:0.86rem;">
            • GDP Impact Range: <strong>${r.projected_gdp_impact_pp_range[0]} to ${r.projected_gdp_impact_pp_range[1]} pp</strong><br/>
            • CPI Impact Range: <strong style="color:#fb923c;">+${r.projected_cpi_impact_pp_range[0]} to +${r.projected_cpi_impact_pp_range[1]} pp</strong><br/>
            • Household Monthly Bills: <strong>+${r.household_monthly_bill_impact_pct_range[0]}% to +${r.household_monthly_bill_impact_pct_range[1]}%</strong>
          </div>
          <div class="sub-muted" style="margin-top:8px;">Historical Analogs: ${(r.historical_analogs || []).map((a) => `${a.name} (${a.year})`).join(" · ")}</div>
        </div>`;
    },

    // ── FR-03 PocketRipple Feed & FR-05 Daily Brief ───────────────────────
    async loadDailyBrief() {
      if (MS < 80) return;
      const b = await this.api("/personal/daily-brief");
      document.getElementById("daily-brief-body").textContent = this.lang === "ar" ? b.brief_ar : b.brief_en;
    },

    async loadFeed() {
      const cat = document.getElementById("feed-cat-filter")?.value || "all";
      const data = await this.api(`/realtime/feed?category=${encodeURIComponent(cat)}&limit=24`);
      this.feedCards = data.cards || [];
      document.getElementById("feed-mode-label").textContent = `${data.milestone_mode} · ${data.count} analyzed cards · Anti-Panic Guard active`;

      document.getElementById("pocketripple-feed-grid").innerHTML = this.feedCards
        .map((c, idx) => {
          const trustClass = c.trust_badge.is_confirmed ? "badge-green" : "badge-amber";
          const impClass = c.impact_level === "HIGH" || c.impact_level === "CRITICAL" ? "badge-red" : "badge-orange";
          const summary = this.lang === "ar" ? c.slides.slide_1_what_happened.ar : c.slides.slide_1_what_happened.en;
          const billTxt = this.lang === "ar" ? c.slides.slide_2_your_bills_range.text_ar : c.slides.slide_2_your_bills_range.text_en;
          return `<article class="ripple-card">
            <div>
              <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;">
                <span class="badge ${impClass}">${c.impact_level}</span>
                <span class="badge badge-blue">${c.action_badge}</span>
                <span class="badge ${trustClass}">${this.lang === "ar" ? c.trust_badge.label_ar : c.trust_badge.label_en}</span>
              </div>
              <h4 style="margin:0 0 6px;font-size:0.96rem;">${c.title}</h4>
              <p class="sub-muted" style="margin:0 0 8px;font-size:0.84rem;">${summary.slice(0, 175)}${summary.length > 175 ? "..." : ""}</p>
              <div class="kpi-box" style="padding:8px 10px;font-size:0.82rem;">💸 ${billTxt}</div>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-top:8px;">
              <button class="btn btn-sm" onclick="ATLAS.openRippleCard(${idx})">Open 3 Slides →</button>
              ${MS >= 100 ? `<div style="display:flex;gap:4px;">
                <button class="btn btn-ghost btn-sm" onclick="ATLAS.sendFeedback('headline','${c.id}',true)">👍 ${c.feedback.useful}</button>
                <button class="btn btn-ghost btn-sm" onclick="ATLAS.sendFeedback('headline','${c.id}',false)">👎 ${c.feedback.not_useful}</button>
              </div>` : `<span class="sub-muted" style="font-size:0.75rem;">${c.source}</span>`}
            </div>
          </article>`;
        })
        .join("");
    },

    openRippleCard(idx) {
      const c = this.feedCards[idx];
      if (!c) return;
      this.activeRippleCard = c;
      document.getElementById("rp-modal-title").textContent = c.title;
      document.getElementById("rp-modal-badges").innerHTML = `
        <span class="badge badge-blue">${c.action_badge}</span>
        <span class="badge ${c.trust_badge.is_confirmed ? "badge-green" : "badge-amber"}">${this.lang === "ar" ? c.trust_badge.label_ar : c.trust_badge.label_en}</span>
        <span class="badge badge-purple">🛡️ Anti-Panic Max 1-Month Cap</span>`;
      this.showRippleSlide(1);
      this.openModal("modal-ripple");
    },

    showRippleSlide(num) {
      const c = this.activeRippleCard;
      if (!c) return;
      [1, 2, 3].forEach((i) => document.getElementById("sp-" + i)?.classList.toggle("active", i === num));
      const box = document.getElementById("rp-modal-content");
      if (num === 1) {
        box.innerHTML = `<p style="margin:0;">${this.lang === "ar" ? c.slides.slide_1_what_happened.ar : c.slides.slide_1_what_happened.en}</p>
          <div class="sub-muted" style="margin-top:10px;">Source: ${c.source} · Location: ${c.location}</div>`;
      } else if (num === 2) {
        const s2 = c.slides.slide_2_your_bills_range;
        box.innerHTML = `<div class="kpi-val" style="color:#fb923c;">+${s2.monthly_impact_range[0]} to +${s2.monthly_impact_range[1]} ${s2.currency}/mo</div>
          <p>${this.lang === "ar" ? s2.text_ar : s2.text_en}</p>
          <div class="sub-muted">${c.anti_panic_guard.rule_en}</div>`;
      } else {
        const s3 = c.slides.slide_3_action_and_analog;
        box.innerHTML = `<div style="margin-bottom:8px;"><span class="badge badge-blue">${s3.badge}</span></div>
          <p>${this.lang === "ar" ? s3.action_ar : s3.action_en}</p>
          <div style="margin-top:10px;"><strong>Historical Crisis Analogs:</strong>
            ${(s3.historical_matches || []).map((m) => `<div class="sub-muted">• ${m.name || m.crisis_id} (${m.year || ""}) — Similarity ${m.similarity ? Math.round(m.similarity * 100) + "%" : "Matched"}</div>`).join("") || "<div class='sub-muted'>Matched against 62-crisis library.</div>"}
          </div>`;
      }
    },

    // ── FR-07, FR-08, FR-09, FR-10 My Money ───────────────────────────────
    async runBasketAndWealth() {
      const payload = {
        city: document.getElementById("bk-city").value || "Cairo",
        currency: document.getElementById("bk-cur").value || "EGP",
        monthly_salary: parseFloat(document.getElementById("bk-sal").value || "15000"),
        monthly_rent: parseFloat(document.getElementById("bk-rent").value || "4000"),
        family_size: parseInt(document.getElementById("bk-fam").value || "4", 10),
        dietary_constraints: [document.getElementById("bk-diet").value],
      };
      const [bk, wg] = await Promise.all([
        this.api("/personal/basket/optimize", { method: "POST", body: JSON.stringify(payload) }),
        this.api("/personal/wealth/allocate", { method: "POST", body: JSON.stringify(payload) }),
      ]);
      document.getElementById("basket-results").innerHTML = `
        <div class="sub-muted" style="margin-bottom:6px;">Disposable Monthly Budget: <strong>${bk.disposable_income} ${bk.currency}</strong></div>
        <table class="data-table">
          <thead><tr><th>Category</th><th>Item</th><th>Plan Range</th><th>Badge</th></tr></thead>
          <tbody>${bk.items.map((it) => `<tr>
            <td>${it.category}</td>
            <td><strong>${it.item}</strong><br/><span class="sub-muted" style="font-size:0.74rem;">${it.rationale}</span></td>
            <td>${Math.round(it.allocated_amount * 0.92)}–${Math.round(it.allocated_amount * 1.08)} ${bk.currency}</td>
            <td><span class="badge badge-blue">${it.action_badge}</span></td>
          </tr>`).join("")}</tbody>
        </table>`;
      document.getElementById("wealth-results").innerHTML = `
        <div class="kpi-box">
          <div class="kpi-label">🛡️ Wealth Guard Savings Split (50% Cash / 25% Gold / 25% Pantry <=1m Cap)</div>
          <ul style="margin:6px 0 0;padding-inline-start:18px;font-size:0.84rem;">
            ${wg.recommendations.map((r) => `<li>${r}</li>`).join("")}
          </ul>
        </div>`;
    },

    async loadFamilyMode() {
      if (MS < 80) return;
      try {
        const d = await this.api("/personal/family-members");
        document.getElementById("family-mode-box").innerHTML = `
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px;">
            ${d.members.map((m) => `<span class="badge badge-purple">${m.member_name} (${m.relation})</span>`).join("") || "<span class='sub-muted'>No extra members yet.</span>"}
          </div>
          ${Object.entries(d.shared_budget_progress).map(([cat, p]) => `
            <div style="margin-bottom:8px;font-size:0.83rem;">
              <div style="display:flex;justify-content:space-between;"><span>${cat}</span><span>Spent <strong>${p.spent}</strong> / ${p.planned} ${d.currency} (Left: ${p.remaining})</span></div>
              <div class="bar-track"><div class="bar-fill" style="width:${p.pct_used}%;background:${p.pct_used > 85 ? "#ef4444" : "#38bdf8"};"></div></div>
            </div>`).join("")}`;
      } catch (e) {
        document.getElementById("family-mode-box").innerHTML = `<div class="sub-muted">Sign in or start 60s Guest Mode to activate Family Mode.</div>`;
      }
    },

    async addFamilyMember() {
      const name = document.getElementById("fm-name").value.trim();
      const rel = document.getElementById("fm-rel").value.trim() || "Member";
      if (!name) return;
      await this.api("/personal/family-members", { method: "POST", body: JSON.stringify({ member_name: name, relation: rel }) });
      document.getElementById("fm-name").value = "";
      this.toast("✅ Family member added to shared wallet!");
      this.loadFamilyMode();
    },

    applyInflationPreset(preset) {
      const map = { student: [40, 28, 12], family_4: [55, 16, 14], retiree: [48, 10, 22] };
      const [f, t, u] = map[preset] || [50, 18, 12];
      document.getElementById("pi-food").value = f;
      document.getElementById("pi-trans").value = t;
      document.getElementById("pi-util").value = u;
      this.runPersonalInflation(preset);
    },

    async runPersonalInflation(persona = "custom") {
      const r = await this.api("/personal/personal-inflation", {
        method: "POST",
        body: JSON.stringify({
          country_iso3: this.selectedIso3,
          monthly_salary: parseFloat(document.getElementById("bk-sal").value || "12000"),
          currency: document.getElementById("bk-cur").value || "EGP",
          persona,
          food_pct: parseFloat(document.getElementById("pi-food").value || "50"),
          transport_pct: parseFloat(document.getElementById("pi-trans").value || "18"),
          utilities_pct: parseFloat(document.getElementById("pi-util").value || "12"),
          housing_pct: 12,
          other_pct: 8,
        }),
      });
      document.getElementById("pi-result").innerHTML = `
        <div class="kpi-box">
          <div>Official CPI ≈ <strong>${r.official_cpi_pct}%</strong> · Your Personal Inflation: <strong style="color:#fb923c;">${r.personal_inflation_range_pct[0]}–${r.personal_inflation_range_pct[1]}%</strong></div>
          <div style="margin-top:4px;font-size:0.86rem;">12m Buying Power Loss: <strong>${r.annual_purchasing_power_loss_range[0]}–${r.annual_purchasing_power_loss_range[1]} ${r.currency}</strong></div>
          <div style="font-size:0.86rem;">Salary Raise Needed Next Year: <strong style="color:#38bdf8;">+${r.required_monthly_raise_range[0]} to +${r.required_monthly_raise_range[1]} ${r.currency}/mo</strong></div>
          <div class="sub-muted" style="margin-top:4px;">${this.lang === "ar" ? r.top_driver_ar : r.top_driver_en}</div>
        </div>`;
    },

    async runSavingsRunway() {
      const r = await this.api("/personal/savings-runway", {
        method: "POST",
        body: JSON.stringify({
          country_iso3: this.selectedIso3,
          savings_amount: parseFloat(document.getElementById("sr-sav").value || "50000"),
          monthly_expenses: parseFloat(document.getElementById("sr-exp").value || "11000"),
          monthly_income: parseFloat(document.getElementById("sr-inc").value || "13000"),
          currency: document.getElementById("bk-cur").value || "EGP",
        }),
      });
      document.getElementById("sr-result").innerHTML = `
        <div class="kpi-box">
          <div>100% Cash 12m Loss: <strong style="color:#ef4444;">-${r.cash_12m_buying_power_loss_range[0]} to -${r.cash_12m_buying_power_loss_range[1]} ${r.currency}</strong></div>
          <div>Wealth Guard Mix Loss: <strong style="color:#10b981;">-${r.wealth_guard_12m_loss_range[0]} to -${r.wealth_guard_12m_loss_range[1]} ${r.currency}</strong></div>
          <div style="margin-top:6px;">Survival Runway (+25% Shock): <strong>${r.survival_runway_months_range[0]}–${r.survival_runway_months_range[1]} mo</strong> → <strong style="color:#38bdf8;">${r.crisis_mode_runway_months_range[0]}–${r.crisis_mode_runway_months_range[1]} mo</strong> with Crisis-Mode Basket!</div>
        </div>`;
    },

    async loadSeasonalPlanner() {
      const d = await this.api("/personal/seasonal-planner");
      document.getElementById("seasonal-planner-box").innerHTML = d.seasons
        .map((s) => `<div class="kpi-box" style="margin-bottom:8px;padding:10px;">
          <div style="display:flex;justify-content:space-between;">
            <strong>${this.lang === "ar" ? s.name_ar : s.name_en}</strong>
            <span class="badge badge-amber">In ${s.weeks_away} wks (+${s.spike_pct_range[0]}–${s.spike_pct_range[1]}%)</span>
          </div>
          <div style="font-size:0.84rem;margin-top:4px;">Extra Cost: <strong>+${s.expected_extra_cost_range[0]} to +${s.expected_extra_cost_range[1]} ${s.currency}</strong> · Save <strong>${s.weekly_saving_buffer_range[0]}–${s.weekly_saving_buffer_range[1]} ${s.currency}/week</strong></div>
          <div class="sub-muted" style="font-size:0.78rem;">${this.lang === "ar" ? s.tip_ar : s.tip_en}</div>
        </div>`)
        .join("");
    },

    // ── FR-11 Telegram Wallet Bot ─────────────────────────────────────────
    quickTg(txt) {
      document.getElementById("tg-input").value = txt;
      this.sendTelegramMsg(false);
    },

    async sendTelegramMsg(isVoice = false) {
      const inp = document.getElementById("tg-input");
      let msg = inp.value.trim();
      if (isVoice && !msg) msg = "رسالة صوتية: اشتريت خضار وفاكهة ب 180 جنيه";
      if (!msg) return;
      const box = document.getElementById("tg-chat-box");
      box.innerHTML += `<div class="msg user">${isVoice ? "🎤 " : ""}${msg}</div>`;
      inp.value = "";
      try {
        const r = await this.api("/bot/telegram/simulate", {
          method: "POST",
          body: JSON.stringify({ message: msg, is_voice_note: isVoice }),
        });
        box.innerHTML += `<div class="msg bot">${this.lang === "ar" ? r.reply_ar : r.reply_en}</div>`;
        box.scrollTop = box.scrollHeight;
        this.loadExpenses();
      } catch (e) {
        box.innerHTML += `<div class="msg bot">⚠️ Please click "Sign In / Roles" → Citizen (or 60s Quick Start) first so expenses save to your wallet!</div>`;
      }
    },

    async loadExpenses() {
      const d = await this.api("/personal/expenses");
      document.getElementById("expenses-totals").innerHTML = Object.entries(d.totals || {})
        .map(([k, v]) => `<div class="kpi-box"><div class="kpi-label">${k}</div><div class="kpi-val" style="font-size:1.15rem;">${Math.round(v)} ${d.currency || "EGP"}</div></div>`)
        .join("");
      document.getElementById("expenses-tbody").innerHTML = (d.expenses || [])
        .map((e) => `<tr><td>${e.member_name}</td><td><span class="badge badge-blue">${e.category}</span></td><td><strong>${e.amount} ${e.currency}</strong></td><td>${e.source_channel}</td><td class="sub-muted">${(e.raw_text || "").slice(0, 42)}</td></tr>`)
        .join("");
    },

    // ── FR-12, FR-13, FR-14 Smart Shopper ─────────────────────────────────
    async loadShopperItems() {
      const d = await this.api("/shopper/items");
      const opts = d.items.map((it) => `<option value="${it.code}">${this.lang === "ar" ? it.name_ar : it.name_en} (${it.unit})</option>`).join("");
      const s1 = document.getElementById("cp-item");
      const s2 = document.getElementById("fp-item");
      if (s1) s1.innerHTML = opts;
      if (s2) s2.innerHTML = opts;
      this.loadCommunityPrices();
    },

    async loadCommunityPrices() {
      const d = await this.api("/shopper/community-prices?country_iso3=EGY");
      document.getElementById("cp-tbody").innerHTML = (d.summaries || [])
        .map((s) => `<tr><td><strong>${this.lang === "ar" ? s.item_name_ar : s.item_name_en}</strong> <span class="sub-muted">(${s.unit})</span></td><td><strong>${s.avg_price} ${s.currency}</strong></td><td>${s.price_range[0]}–${s.price_range[1]}</td><td>${s.report_count}</td></tr>`)
        .join("");
    },

    async submitCommunityPrice() {
      const r = await this.api("/shopper/community-prices", {
        method: "POST",
        body: JSON.stringify({
          country_iso3: "EGY",
          city: "Cairo",
          area: document.getElementById("cp-area").value.trim() || "Nasr City",
          item_code: document.getElementById("cp-item").value,
          reported_price: parseFloat(document.getElementById("cp-price").value || "0"),
          currency: "EGP",
        }),
      });
      document.getElementById("cp-submit-msg").innerHTML = `<span class="badge ${r.is_flagged_outlier ? "badge-amber" : "badge-green"}">${this.lang === "ar" ? r.message_ar : r.message_en}</span>`;
      this.loadCommunityPrices();
    },

    async runFairPriceCheck() {
      const r = await this.api("/shopper/fair-price-check", {
        method: "POST",
        body: JSON.stringify({
          country_iso3: "EGY",
          area: document.getElementById("fp-area").value.trim(),
          item_code: document.getElementById("fp-item").value,
          seen_price: parseFloat(document.getElementById("fp-price").value || "0"),
        }),
      });
      const cls = r.status === "within_range" ? "badge-green" : r.status === "above_usual_range" ? "badge-amber" : "badge-blue";
      document.getElementById("fp-result").innerHTML = `
        <div class="kpi-box">
          <span class="badge ${cls}">${r.status.replace(/_/g, " ").toUpperCase()}</span>
          <p style="margin:6px 0 4px;font-size:0.88rem;">${this.lang === "ar" ? r.verdict_ar : r.verdict_en}</p>
          <div class="sub-muted" style="font-size:0.75rem;">${this.lang === "ar" ? r.disclaimer_ar : r.disclaimer_en}</div>
        </div>`;
    },

    async runBuyOrWait() {
      const r = await this.api("/shopper/buy-or-wait", {
        method: "POST",
        body: JSON.stringify({
          country_iso3: this.selectedIso3,
          item_category: document.getElementById("bw-cat").value,
          budget_amount: parseFloat(document.getElementById("bw-amt").value || "15000"),
          currency: "EGP",
        }),
      });
      const cls = r.signal === "RED" ? "badge-red" : r.signal === "YELLOW" ? "badge-amber" : "badge-green";
      const reasons = this.lang === "ar" ? r.reasons_ar : r.reasons_en;
      document.getElementById("bw-result").innerHTML = `
        <div class="kpi-box">
          <span class="badge ${cls}">${r.signal} — ${this.lang === "ar" ? r.verdict_ar : r.verdict_en}</span>
          <span class="sub-muted" style="margin-inline-start:8px;">Confidence: ${r.confidence_level}</span>
          <div style="margin-top:6px;font-size:0.84rem;">Expected 6m move: <strong>+${r.expected_6m_price_change_pct_range[0]}% to +${r.expected_6m_price_change_pct_range[1]}%</strong> (+${r.potential_cost_increase_range[0]}–${r.potential_cost_increase_range[1]} ${r.currency})</div>
          <ul style="margin:6px 0 4px;padding-inline-start:18px;font-size:0.82rem;">${reasons.map((x) => `<li>${x}</li>`).join("")}</ul>
          <div class="sub-muted" style="font-size:0.74rem;">${this.lang === "ar" ? r.disclaimer_ar : r.disclaimer_en}</div>
        </div>`;
    },

    // ── FR-06 Ask ATLAS & Wallet Dictionary ───────────────────────────────
    quickAsk(q) {
      document.getElementById("ask-input").value = q;
      this.sendAskAtlas();
    },

    async sendAskAtlas() {
      const inp = document.getElementById("ask-input");
      const q = inp.value.trim();
      if (!q) return;
      const box = document.getElementById("ask-chat-box");
      box.innerHTML += `<div class="msg user">${q}</div>`;
      inp.value = "";
      const r = await this.api("/ask-atlas/chat", { method: "POST", body: JSON.stringify({ question: q, country_iso3: this.selectedIso3 }) });
      const ans = this.lang === "ar" ? r.answer_ar : r.answer_en;
      box.innerHTML += `<div class="msg bot"><strong>${r.topic}</strong>\n${ans}\n<span style="font-size:0.74rem;color:#94a3b8;">Sources: ${(r.sources || []).join(" · ")} | ${r.disclaimer}</span></div>`;
      box.scrollTop = box.scrollHeight;
    },

    async loadDictionary() {
      const q = document.getElementById("dict-search")?.value || "";
      const d = await this.api(`/ask-atlas/dictionary?q=${encodeURIComponent(q)}`);
      document.getElementById("dict-list").innerHTML = (d.terms || [])
        .map((t) => `<div class="kpi-box" style="padding:10px;">
          <strong style="color:var(--accent);">${this.lang === "ar" ? t.term_ar : t.term_en}</strong>
          <div style="font-size:0.84rem;margin-top:4px;">${this.lang === "ar" ? t.simple_ar : t.simple_en}</div>
        </div>`)
        .join("");
    },

    // ── FR-24 Teaching & Simulation Lab (100%) ────────────────────────────
    toggleTeacherForm() {
      const box = document.getElementById("teacher-create-box");
      box.style.display = box.style.display === "none" ? "block" : "none";
    },

    async loadChallenges() {
      if (MS < 100) return;
      const d = await this.api("/teaching/challenges");
      document.getElementById("challenges-list").innerHTML = (d.challenges || [])
        .map((ch) => `<div class="kpi-box" style="cursor:pointer;" onclick="ATLAS.selectChallenge(${ch.id}, '${ch.title.replace(/'/g, "")}')">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${this.lang === "ar" ? ch.title_ar : ch.title}</strong>
            <span class="badge badge-blue">${ch.classroom_code} · ${ch.country_iso3}</span>
          </div>
          <div class="sub-muted" style="font-size:0.82rem;margin-top:4px;">${this.lang === "ar" ? ch.description_ar : ch.description}</div>
          <div style="font-size:0.76rem;color:#38bdf8;margin-top:6px;">🎯 ${ch.goal_description} · Submissions: ${ch.submissions_count}</div>
        </div>`)
        .join("");
      if (d.challenges && d.challenges.length && !this.activeChallengeId) {
        this.selectChallenge(d.challenges[0].id, d.challenges[0].title);
      }
    },

    async selectChallenge(id, title) {
      this.activeChallengeId = id;
      document.getElementById("active-challenge-banner").innerHTML = `<strong>Active Challenge #${id}:</strong> ${title}`;
      const lb = await this.api(`/teaching/challenges/${id}/leaderboard`);
      document.getElementById("lab-lb-tbody").innerHTML = (lb.submissions || [])
        .map((s) => `<tr><td>${s.student_name}</td><td><strong>${s.score}/100</strong></td><td>${s.shortage_risk_pct}%</td><td>${s.food_affordability_pct}%</td><td><span class="badge ${s.completed ? "badge-green" : "badge-amber"}">${s.completed ? "PASSED" : "IN PROGRESS"}</span></td></tr>`)
        .join("") || `<tr><td colspan="5" class="sub-muted">No submissions yet — be the first to play!</td></tr>`;
    },

    async createChallenge() {
      await this.api("/teaching/challenges", {
        method: "POST",
        body: JSON.stringify({
          title: document.getElementById("tc-title").value.trim() || "New Class Crisis Challenge",
          description: document.getElementById("tc-desc").value.trim() || "Stabilize food prices and reserves.",
          country_iso3: document.getElementById("tc-iso").value.trim() || "EGY",
          reserves_months: parseFloat(document.getElementById("tc-res").value || "2.1"),
          inflation_pct: parseFloat(document.getElementById("tc-inf").value || "35"),
        }),
      });
      this.toast("🎓 Challenge published to class!");
      this.toggleTeacherForm();
      this.loadChallenges();
    },

    async submitLabStep() {
      if (!this.activeChallengeId) return this.toast("Select a challenge first.");
      const r = await this.api(`/teaching/challenges/${this.activeChallengeId}/step`, {
        method: "POST",
        body: JSON.stringify({
          subsidy_pct: parseInt(document.getElementById("lab-sub").value, 10),
          reserve_support_months: parseFloat(document.getElementById("lab-res").value),
          import_buffer_months: parseFloat(document.getElementById("lab-imp").value),
          price_cap_below_market: document.getElementById("lab-cap").checked,
        }),
      });
      const fb = this.lang === "ar" ? r.feedback_ar : r.feedback_en;
      document.getElementById("lab-step-result").innerHTML = `
        <div class="kpi-box" style="border-color:${r.score >= 75 ? "#10b981" : "#f59e0b"};">
          <div style="display:flex;justify-content:space-between;">
            <strong>Score: ${r.score}/100</strong>
            <span>Shortage Risk: ${r.shortage_risk_pct}% · Budget: ${r.budget_health_pct}% · Affordability: ${r.food_affordability_pct}%</span>
          </div>
          <ul style="margin:6px 0 0;padding-inline-start:18px;font-size:0.83rem;">${fb.map((f) => `<li>${f}</li>`).join("")}</ul>
        </div>`;
      this.selectChallenge(this.activeChallengeId, document.getElementById("active-challenge-banner").textContent.replace(/^Active Challenge #\d+:\s*/, ""));
    },

    // ── FR-25 Track Record & Feedback (100%) ──────────────────────────────
    async loadTrackRecord() {
      if (MS < 100) return;
      const d = await this.api("/trust/track-record");
      const s = d.summary;
      document.getElementById("track-kpis").innerHTML = `
        <div class="kpi-box"><div class="kpi-label">Verified Forecasts</div><div class="kpi-val">${s.verified_count}</div></div>
        <div class="kpi-box"><div class="kpi-label">Within Predicted Range</div><div class="kpi-val" style="color:#10b981;">${s.accurate_count} ✅</div></div>
        <div class="kpi-box"><div class="kpi-label">Honest Misses Logged</div><div class="kpi-val" style="color:#f59e0b;">${s.missed_count} ❌</div></div>
        <div class="kpi-box"><div class="kpi-label">Historical Hit Rate</div><div class="kpi-val" style="color:#38bdf8;">${s.hit_rate_pct}%</div></div>`;
      document.getElementById("track-tbody").innerHTML = (d.entries || [])
        .map((e) => `<tr>
          <td><strong>${e.country_iso3}</strong></td>
          <td>${e.category}</td>
          <td>${this.lang === "ar" ? e.predicted_summary_ar : e.predicted_summary_en} (${e.predicted_range[0]} to ${e.predicted_range[1]}${e.unit})</td>
          <td><strong>${e.actual_value}${e.unit}</strong></td>
          <td><span class="badge ${e.outcome_status === "accurate" ? "badge-green" : "badge-red"}">${e.outcome_status === "accurate" ? "✅ ACCURATE" : "❌ MISSED"}</span></td>
          <td class="sub-muted">${this.lang === "ar" ? e.lesson_learned_ar : e.lesson_learned_en}</td>
        </tr>`)
        .join("");
    },

    async sendFeedback(targetType, targetId, isUseful) {
      await this.api("/trust/feedback", {
        method: "POST",
        body: JSON.stringify({ target_type: targetType, target_id: String(targetId), is_useful: isUseful }),
      });
      this.toast(isUseful ? "👍 Thanks for your feedback!" : "👎 Feedback logged — we'll improve this card.");
      this.loadFeed();
    },

    // ── FR-26 Admin Control Panel (80%, RBAC Admin Only) ──────────────────
    async loadAdminOverview() {
      const d = await this.api("/admin/overview");
      const k = d.kpis;
      document.getElementById("admin-kpis").innerHTML = `
        <div class="kpi-box"><div class="kpi-label">Users</div><div class="kpi-val">${k.total_users}</div></div>
        <div class="kpi-box"><div class="kpi-label">Active RSS Sources</div><div class="kpi-val">${k.active_sources}</div></div>
        <div class="kpi-box"><div class="kpi-label">Flagged Price Outliers</div><div class="kpi-val" style="color:#f59e0b;">${k.flagged_price_reports}</div></div>
        <div class="kpi-box"><div class="kpi-label">Completed AI Cascades</div><div class="kpi-val" style="color:#10b981;">${k.completed_ai_analyses}</div></div>`;

      document.getElementById("admin-flagged-prices").innerHTML = (d.flagged_prices || [])
        .map((p) => `<div class="kpi-box" style="margin-bottom:8px;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${p.item_name_en} — ${p.reported_price} ${p.currency} (${p.area})</strong>
            <div style="display:flex;gap:4px;">
              <button class="btn btn-sm" onclick="ATLAS.adminModeratePrice(${p.id},'approved')">Approve</button>
              <button class="btn btn-danger btn-sm" onclick="ATLAS.adminModeratePrice(${p.id},'removed')">Remove</button>
            </div>
          </div>
          <div class="sub-muted" style="font-size:0.78rem;">${p.outlier_reason} (by ${p.reported_by})</div>
        </div>`)
        .join("") || `<div class="sub-muted">✅ Zero pending price outliers!</div>`;

      document.getElementById("admin-sources-list").innerHTML = (d.sources || [])
        .map((s) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:7px 0;border-bottom:1px solid var(--border);font-size:0.84rem;">
          <div><strong>${s.name}</strong> <span class="badge ${s.trust_tier === "confirmed" ? "badge-green" : s.trust_tier === "unverified" ? "badge-amber" : "badge-blue"}">${s.trust_tier}</span></div>
          <button class="btn btn-danger btn-sm" onclick="ATLAS.adminDeleteSource(${s.id})">✕</button>
        </div>`)
        .join("");

      document.getElementById("admin-users-tbody").innerHTML = (d.users || [])
        .map((u) => `<tr>
          <td><strong>${u.username}</strong></td>
          <td><span class="badge badge-purple">${u.role}</span></td>
          <td>${u.country_iso3}</td>
          <td><select style="width:110px;padding:4px;" onchange="ATLAS.adminChangeRole(${u.id}, this.value)">
            ${["citizen", "analyst", "teacher", "student", "admin"].map((r) => `<option value="${r}" ${u.role === r ? "selected" : ""}>${r}</option>`).join("")}
          </select></td>
        </tr>`)
        .join("");

      document.getElementById("admin-dq-tbody").innerHTML = (d.data_quality_alerts || [])
        .map((q) => `<tr><td>${q.country_iso3}</td><td>${q.indicator_code}</td><td>${q.missing_fraction_pct}%</td><td>${q.last_observed_year || "--"}</td></tr>`)
        .join("");
    },

    async adminModeratePrice(id, status) {
      await this.api(`/admin/price-reports/${id}`, { method: "PATCH", body: JSON.stringify({ moderation_status: status }) });
      this.toast(`✅ Report #${id} marked ${status}`);
      this.loadAdminOverview();
    },

    async adminAddSource() {
      const name = document.getElementById("adm-src-name").value.trim();
      const rss_url = document.getElementById("adm-src-url").value.trim();
      const trust_tier = document.getElementById("adm-src-tier").value;
      if (!name || !rss_url) return;
      await this.api("/admin/sources", { method: "POST", body: JSON.stringify({ name, rss_url, trust_tier }) });
      document.getElementById("adm-src-name").value = "";
      document.getElementById("adm-src-url").value = "";
      this.toast("✅ News source added!");
      this.loadAdminOverview();
    },

    async adminDeleteSource(id) {
      await this.api(`/admin/sources/${id}`, { method: "DELETE" });
      this.toast("Source removed.");
      this.loadAdminOverview();
    },

    async adminChangeRole(userId, role) {
      await this.api(`/admin/users/${userId}/role`, { method: "PATCH", body: JSON.stringify({ role }) });
      this.toast(`✅ Role updated to ${role.toUpperCase()}`);
      this.loadAdminOverview();
    },

    async adminSyncLive() {
      this.toast("⏳ Syncing live news, commodities & weather locally...");
      const r = await this.api("/admin/sync-live", { method: "POST" });
      this.toast("✅ " + r.message);
      this.loadLiveBar();
      this.loadFeed();
    },
  };

  window.ATLAS = ATLAS;
  document.addEventListener("DOMContentLoaded", () => ATLAS.boot());
})();
