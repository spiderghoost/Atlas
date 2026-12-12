/**
 * ATLAS Core Shared Frontend Module (Zero-Emoji, Bilingual AR/EN, Auth/RBAC, Live Bar)
 */
(function () {
  const MS = (window.ATLAS_CONFIG && window.ATLAS_CONFIG.active_milestone) || 100;

  const ICONS = {
    overview: '<svg class="svg-ic" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
    globe: '<svg class="svg-ic" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg>',
    news: '<svg class="svg-ic" viewBox="0 0 24 24"><rect x="5" y="2" width="14" height="20" rx="2.5"/><path d="M9 7h6M9 11h6M9 15h4"/></svg>',
    market: '<svg class="svg-ic" viewBox="0 0 24 24"><path d="M6 6h15l-1.5 9h-12z"/><circle cx="9" cy="19" r="1.5"/><circle cx="17" cy="19" r="1.5"/><path d="M6 6L5 3H2"/></svg>',
    analytics: '<svg class="svg-ic" viewBox="0 0 24 24"><path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-7"/></svg>',
    wallet: '<svg class="svg-ic" viewBox="0 0 24 24"><rect x="2" y="5" width="20" height="14" rx="2.5"/><path d="M16 12h4"/><circle cx="16" cy="12" r="1"/></svg>',
    lab: '<svg class="svg-ic" viewBox="0 0 24 24"><path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3"/></svg>',
    trust: '<svg class="svg-ic" viewBox="0 0 24 24"><path d="M12 2l7 4v6c0 5-3.5 8.5-7 10-3.5-1.5-7-5-7-10V6z"/><path d="M9 12l2 2 4-4"/></svg>',
    admin: '<svg class="svg-ic" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
  };

  const CORE = {
    ms: MS,
    lang: localStorage.getItem("atlas_lang") || "en",
    token: localStorage.getItem("atlas_token") || "",
    session: { authenticated: false, user: null, profile: null },
    icons: ICONS,

    getVoterId() {
      let vid = localStorage.getItem("atlas_voter_id");
      if (!vid) {
        vid = "v_" + Math.random().toString(36).slice(2, 12) + Date.now().toString(36);
        localStorage.setItem("atlas_voter_id", vid);
      }
      return vid;
    },

    async api(path, opts = {}) {
      const headers = Object.assign({ "Content-Type": "application/json", "X-Atlas-Voter": this.getVoterId() }, opts.headers || {});
      if (this.token) headers["Authorization"] = "Bearer " + this.token;
      const csrf = document.cookie.match(/csrftoken=([^;]+)/);
      if (csrf && opts.method && opts.method !== "GET") headers["X-CSRFToken"] = csrf[1];
      const res = await fetch("/api" + path, Object.assign({ credentials: "same-origin" }, opts, { headers }));
      const txt = await res.text();
      let data = {};
      try { data = txt ? JSON.parse(txt) : {}; } catch (e) { data = { raw: txt }; }
      if (!res.ok) {
        const msg = data.detail || data.error || `HTTP ${res.status}`;
        this.toast(msg);
        throw new Error(msg);
      }
      return data;
    },

    toast(msg) {
      const el = document.getElementById("atlas-toast");
      if (!el) return;
      const displayMsg = (this.lang === "ar" && window.ATLAS_I18N_ENGINE)
        ? window.ATLAS_I18N_ENGINE.translateString(String(msg))
        : String(msg);
      el.textContent = displayMsg;
      el.style.display = "block";
      clearTimeout(this._t);
      this._t = setTimeout(() => { el.style.display = "none"; }, 3400);
    },

    openModal(id) { document.getElementById(id)?.classList.add("open"); },
    closeModal(id) { document.getElementById(id)?.classList.remove("open"); },

    applyLang(lang) {
      this.lang = lang || this.lang;
      localStorage.setItem("atlas_lang", this.lang);
      document.documentElement.lang = this.lang;
      document.documentElement.dir = this.lang === "ar" ? "rtl" : "ltr";
      const lbl = document.getElementById("lang-label");
      if (lbl) lbl.textContent = this.lang === "ar" ? "English" : "العربية";
      if (window.ATLAS_I18N_ENGINE) {
        window.ATLAS_I18N_ENGINE.startObserver();
        window.ATLAS_I18N_ENGINE.translateDOM(this.lang);
      }
      this.syncAiButtonsLang(this.lang);
      this.loadLiveBar().catch(() => {});
      window.dispatchEvent(new CustomEvent("atlas:lang", { detail: this.lang }));
    },

    aiBtnMarkup(opts) {
      const idAttr = opts.id ? `id="${opts.id}"` : "";
      const smCls = opts.sm ? " ai-btn-sm" : "";
      const onclickAttr = opts.onclick ? `onclick="${opts.onclick}"` : "";
      const enIdle = opts.enIdle || "Generate";
      const enBusy = opts.enBusy || "Generating";
      const arIdle = opts.arIdle || "توليد";
      const arBusy = opts.arBusy || "جاري التوليد";
      const ar = this.lang === "ar";
      const toLetters = (txt) => txt.split("").map((ch) =>
        ch === " " ? `<span class="ai-btn-letter is-space">&nbsp;</span>` : `<span class="ai-btn-letter">${ch}</span>`
      ).join("");
      const t1 = ar ? `<span class="ai-btn-word">${arIdle}</span>` : toLetters(enIdle);
      const t2 = ar ? `<span class="ai-btn-word">${arBusy}</span>` : toLetters(enBusy);
      const longest = ar
        ? (arBusy.length >= arIdle.length ? arBusy : arIdle)
        : (enBusy.length >= enIdle.length ? enBusy : enIdle);
      return `<span class="ai-btn-wrapper" data-no-i18n="1"${opts.wrapStyle ? ` style="${opts.wrapStyle}"` : ""}>
        <button type="button" ${idAttr} class="ai-btn${smCls}" ${onclickAttr}
          data-en-idle="${enIdle}" data-en-busy="${enBusy}" data-ar-idle="${arIdle}" data-ar-busy="${arBusy}" data-no-i18n="1">
          <svg class="ai-btn-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9.813 15.904 9 18.75l-.813-2.846a4.5 4.5 0 0 0-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 0 0 3.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 0 0 3.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 0 0-3.09 3.09ZM18.259 8.715 18 9.75l-.259-1.035a3.375 3.375 0 0 0-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 0 0 2.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 0 0 2.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 0 0-2.456 2.456ZM16.894 20.567 16.5 21.75l-.394-1.183a2.25 2.25 0 0 0-1.423-1.423L13.5 18.75l1.183-.394a2.25 2.25 0 0 0 1.423-1.423l.394-1.183.394 1.183a2.25 2.25 0 0 0 1.423 1.423l1.183.394-1.183.394a2.25 2.25 0 0 0-1.423 1.423Z"></path>
          </svg>
          <span class="txt-wrapper">
            <span class="txt-sizer">${longest}</span>
            <span class="txt-1">${t1}</span>
            <span class="txt-2">${t2}</span>
          </span>
        </button>
      </span>`;
    },

    syncAiButtonsLang(lang) {
      const ar = (lang || this.lang) === "ar";
      const toLetters = (txt) => txt.split("").map((ch) =>
        ch === " " ? `<span class="ai-btn-letter is-space">&nbsp;</span>` : `<span class="ai-btn-letter">${ch}</span>`
      ).join("");
      document.querySelectorAll("button.ai-btn[data-en-idle]").forEach((btn) => {
        const enIdle = btn.dataset.enIdle || "Generate";
        const enBusy = btn.dataset.enBusy || "Generating";
        const arIdle = btn.dataset.arIdle || "توليد";
        const arBusy = btn.dataset.arBusy || "جاري التوليد";
        const t1El = btn.querySelector(".txt-1");
        const t2El = btn.querySelector(".txt-2");
        const szEl = btn.querySelector(".txt-sizer");
        if (t1El) t1El.innerHTML = ar ? `<span class="ai-btn-word">${arIdle}</span>` : toLetters(enIdle);
        if (t2El) t2El.innerHTML = ar ? `<span class="ai-btn-word">${arBusy}</span>` : toLetters(enBusy);
        if (szEl) {
          szEl.textContent = ar
            ? (arBusy.length >= arIdle.length ? arBusy : arIdle)
            : (enBusy.length >= enIdle.length ? enBusy : enIdle);
        }
      });
    },

    setAiBtnLoading(btnOrId, loading) {
      const el = typeof btnOrId === "string" ? document.getElementById(btnOrId) : btnOrId;
      if (!el) return;
      el.classList.toggle("is-loading", !!loading);
      el.disabled = !!loading;
    },

    toggleLang() {
      this.applyLang(this.lang === "en" ? "ar" : "en");
      if (this.session.authenticated) {
        this.api("/auth/profile", { method: "PATCH", body: JSON.stringify({ preferred_lang: this.lang }) }).catch(() => {});
      }
    },

    toggleLargeText() {
      document.body.classList.toggle("large-text");
      localStorage.setItem("atlas_large_text", document.body.classList.contains("large-text") ? "1" : "0");
    },

    applyMilestoneGating() {
      document.querySelectorAll("[data-min-ms]").forEach((el) => {
        const req = parseInt(el.getAttribute("data-min-ms") || "60", 10);
        if (MS < req) el.style.display = "none";
      });
    },

    async refreshSession() {
      try {
        this.session = await this.api("/auth/me");
      } catch (e) {
        this.session = { authenticated: false, user: null, profile: null };
      }
      if (!this.session?.authenticated) {
        if (this.token) {
          this.token = "";
          localStorage.removeItem("atlas_token");
        }
        const onLanding = location.pathname === "/" || location.pathname === "";
        if (!onLanding) {
          const reason = this.session?.expired_reason || "";
          if (reason === "guest_expired") {
            window.location.href = "/?expired=guest";
            return this.session;
          }
          if (reason === "idle_timeout") {
            window.location.href = "/?expired=idle";
            return this.session;
          }
          const nxt = encodeURIComponent(location.pathname + location.search);
          window.location.href = `/?auth_required=1&next=${nxt}`;
          return this.session;
        }
      } else {
        this.startGuestTimer();
        this.initIdleLogoutWatcher();
      }
      this.renderUserChrome();
      return this.session;
    },

    _guestTimerHandle: null,
    _guestExpireTriggered: false,

    startGuestTimer() {
      if (this._guestTimerHandle) {
        clearInterval(this._guestTimerHandle);
        this._guestTimerHandle = null;
      }
      const badge = document.getElementById("hdr-guest-timer");
      const landBadge = document.getElementById("lm-guest-timer");
      const isGuest = Boolean(this.session?.authenticated && this.session?.user?.is_guest);
      if (!isGuest) {
        if (badge) badge.style.display = "none";
        if (landBadge) landBadge.style.display = "none";
        return;
      }
      const sessMeta = this.session?.session || {};
      let expMs = null;
      if (sessMeta.guest_expires_at_utc) {
        const parsed = Date.parse(sessMeta.guest_expires_at_utc);
        if (!Number.isNaN(parsed)) expMs = parsed;
      }
      if (expMs === null) {
        const rem = typeof sessMeta.guest_remaining_sec === "number" ? sessMeta.guest_remaining_sec : 60;
        expMs = Date.now() + Math.max(0, rem) * 1000;
      }
      const clockSvg = '<svg style="width:13px;height:13px;flex-shrink:0;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>';

      const updateTick = () => {
        const remSec = Math.max(0, Math.ceil((expMs - Date.now()) / 1000));
        const mm = String(Math.floor(remSec / 60)).padStart(2, "0");
        const ss = String(remSec % 60).padStart(2, "0");
        const ar = this.lang === "ar";
        const label = ar ? `ضيف: ${mm}:${ss}` : `Guest: ${mm}:${ss}`;

        [badge, landBadge].forEach((el) => {
          if (!el) return;
          el.style.display = "inline-flex";
          el.innerHTML = `${clockSvg}<span>${label}</span>`;
          el.classList.toggle("is-warn", remSec <= 15 && remSec > 10);
          el.classList.toggle("is-crit", remSec <= 10);
        });

        if (remSec <= 0 && !this._guestExpireTriggered) {
          this._guestExpireTriggered = true;
          clearInterval(this._guestTimerHandle);
          this._guestTimerHandle = null;
          this.forceExpireLogout("guest");
        }
      };

      updateTick();
      this._guestTimerHandle = setInterval(updateTick, 1000);
    },

    _idleWatcherBound: false,
    _idleIntervalHandle: null,
    _idleLogoutTriggered: false,

    initIdleLogoutWatcher() {
      if (!this.session?.authenticated) return;
      const idleMins = Number(this.session?.session?.idle_timeout_minutes || 60);
      const idleLimitMs = Math.max(1, idleMins) * 60 * 1000;
      const touchNow = () => {
        const now = Date.now();
        const prev = Number(localStorage.getItem("atlas_last_active_ts") || "0");
        if (now - prev >= 4000) {
          localStorage.setItem("atlas_last_active_ts", String(now));
        }
      };
      localStorage.setItem("atlas_last_active_ts", String(Date.now()));

      if (!this._idleWatcherBound) {
        this._idleWatcherBound = true;
        ["mousemove", "mousedown", "keydown", "scroll", "touchstart", "click"].forEach((evt) => {
          window.addEventListener(evt, touchNow, { passive: true });
        });
      }
      if (this._idleIntervalHandle) clearInterval(this._idleIntervalHandle);
      this._idleIntervalHandle = setInterval(() => {
        if (!this.session?.authenticated || this._idleLogoutTriggered) return;
        const lastTs = Number(localStorage.getItem("atlas_last_active_ts") || String(Date.now()));
        if (Date.now() - lastTs >= idleLimitMs) {
          this._idleLogoutTriggered = true;
          clearInterval(this._idleIntervalHandle);
          this._idleIntervalHandle = null;
          this.forceExpireLogout("idle");
        }
      }, 15000);
    },

    async forceExpireLogout(reason) {
      try {
        await fetch("/api/auth/logout", {
          method: "POST",
          credentials: "same-origin",
          headers: this.token ? { Authorization: "Bearer " + this.token } : {},
        });
      } catch (e) {}
      this.token = "";
      localStorage.removeItem("atlas_token");
      localStorage.removeItem("atlas_last_active_ts");
      const flag = reason === "guest" ? "guest" : "idle";
      window.location.href = `/?expired=${flag}`;
    },

    resolveCurrentPageName() {
      const p = (location.pathname || "/").replace(/\/+$/, "") || "/";
      const map = {
        "/": "Landing & Sign-In Page",
        "/app": "Overview Dashboard",
        "/globe": "3D World Globe",
        "/analytics": "Country Analytics",
        "/indexes": "Market Indexes",
        "/news": "News & Bill Impact",
        "/market": "Grocery Market",
        "/wallet": "Inflation & Savings",
        "/wallet/inflation": "Inflation & Savings",
        "/wallet/telegram": "Telegram Wallet Bot",
        "/wallet/ask": "Ask ATLAS AI",
        "/wallet/seasonal": "Seasonal Planner",
        "/trust": "Track Record",
        "/lab": "Teaching Lab",
        "/org": "Organization Portal",
        "/admin-panel": "Admin Control Panel",
      };
      if (map[p]) return map[p];
      if (p.startsWith("/brief/")) return `Country Brief (${p.split("/").pop().toUpperCase()})`;
      return document.title.replace(/^ATLAS\s*[—-]\s*/i, "").trim() || p;
    },

    openBugModal() {
      const path = location.pathname + location.search;
      const name = this.resolveCurrentPageName();
      const pageEl = document.getElementById("bug-page-display");
      if (pageEl) pageEl.textContent = `${name} (${path})`;
      const resEl = document.getElementById("bug-submit-feedback");
      if (resEl) { resEl.style.display = "none"; resEl.textContent = ""; }
      this.openModal("modal-bug-report");
      setTimeout(() => document.getElementById("bug-title")?.focus(), 40);
    },

    async submitBugReport() {
      const titleEl = document.getElementById("bug-title");
      const descEl = document.getElementById("bug-desc");
      const sevEl = document.getElementById("bug-severity");
      const btn = document.getElementById("bug-submit-btn");
      const fbEl = document.getElementById("bug-submit-feedback");
      const title = (titleEl?.value || "").trim();
      const description = (descEl?.value || "").trim();
      const severity = sevEl?.value || "medium";
      if (title.length < 3 || description.length < 5) {
        this.toast(this.lang === "ar" ? "يرجى كتابة عنوان ووصف واضح للمشكلة." : "Please enter a brief title and description of the issue.");
        return;
      }
      if (btn) { btn.disabled = true; btn.textContent = this.lang === "ar" ? "جاري الإرسال..." : "Submitting..."; }
      try {
        const res = await this.api("/bugs/report", {
          method: "POST",
          body: JSON.stringify({
            title,
            description,
            severity,
            page_path: location.pathname + location.search,
            page_name: this.resolveCurrentPageName(),
            viewport: `${window.innerWidth}x${window.innerHeight}`,
          }),
        });
        const msg = this.lang === "ar"
          ? `تم تسجيل البلاغ برقم ${res.bug_id} لصفحة ${res.page_name}${res.email_sent ? " وإرساله لبريد الدعم الفني" : ""}.`
          : `Reported ${res.bug_id} for ${res.page_name}${res.email_sent ? ` and emailed ${res.support_email}` : ""}.`;
        if (fbEl) {
          fbEl.textContent = msg;
          fbEl.style.display = "block";
        }
        this.toast(msg);
        if (titleEl) titleEl.value = "";
        if (descEl) descEl.value = "";
        setTimeout(() => this.closeModal("modal-bug-report"), 1600);
      } catch (e) {
      } finally {
        if (btn) { btn.disabled = false; btn.textContent = this.lang === "ar" ? "إرسال البلاغ" : "Submit Bug Report"; }
      }
    },

    renderUserChrome() {
      const u = this.session?.user;
      const role = u?.role || "visitor";
      const perms = u?.permissions || this.session?.permissions || {};
      const nameEl = document.getElementById("side-user-name");
      const roleEl = document.getElementById("side-user-role");
      const avEl = document.getElementById("side-user-avatar");
      if (nameEl) nameEl.textContent = u ? u.full_name : "Guest Visitor";
      const orgTag = u?.organizations?.length ? ` · ${u.organizations[0].organization_name}` : "";
      if (roleEl) roleEl.textContent = u ? (role.replace("_", " ").toUpperCase() + orgTag) : "NOT SIGNED IN";
      if (avEl) avEl.textContent = u ? (u.full_name || "A").slice(0, 2).toUpperCase() : "AT";

      const labLink = document.getElementById("side-link-lab");
      if (labLink) labLink.style.display = MS >= 100 && perms.can_access_teaching_lab ? "flex" : "none";

      const orgLink = document.getElementById("side-link-org");
      if (orgLink) orgLink.style.display = MS >= 80 && perms.can_access_org_portal ? "flex" : "none";

      const adminLink = document.getElementById("side-link-admin");
      if (adminLink) adminLink.style.display = MS >= 80 && perms.can_access_admin ? "flex" : "none";

      const apiLink = document.getElementById("hdr-api-docs-link");
      if (apiLink) apiLink.style.display = perms.can_access_api_docs ? "inline-flex" : "none";

      const retBtn = document.getElementById("btn-return-admin");
      if (retBtn) retBtn.style.display = this.session?.admin_preview_active ? "block" : "none";
    },

    authConfig: null,
    async getAuthConfig() {
      if (this.authConfig) return this.authConfig;
      try {
        this.authConfig = await this.api("/auth/config");
      } catch (e) {
        this.authConfig = { google_enabled: false, google_client_id: "", email_otp_enabled: true, smtp_configured: false };
      }
      return this.authConfig;
    },

    _gsiInitialized: false,
    _gsiRedirectTo: "/app/",
    _gsiOnNewUser: null,

    async mountGoogleButton(containerId, redirectTo, opts = {}) {
      const el = document.getElementById(containerId);
      if (!el) return;
      const cfg = await this.getAuthConfig();
      if (!cfg.google_enabled || !cfg.google_client_id) {
        if (!el.querySelector("button")) {
          el.style.display = "none";
        }
        return;
      }
      el.style.display = "";
      if (redirectTo) this._gsiRedirectTo = redirectTo;
      if (typeof opts.onNewUser === "function") this._gsiOnNewUser = opts.onNewUser;

      const renderGsi = () => {
        if (!window.google?.accounts?.id) return;
        if (!this._gsiInitialized) {
          this._gsiInitialized = true;
          window.google.accounts.id.initialize({
            client_id: cfg.google_client_id,
            callback: async (response) => {
              if (!response?.credential) return;
              try {
                const d = await this.api("/auth/google", {
                  method: "POST",
                  body: JSON.stringify({ credential: response.credential }),
                });
                this.token = d.token || "";
                localStorage.setItem("atlas_token", this.token);
                this.session = d;
                this.renderUserChrome();
                if (d.is_new_user && typeof this._gsiOnNewUser === "function") {
                  this.toast(`Welcome ${d.user.full_name}! Finish your quick profile to continue.`);
                  this._gsiOnNewUser(d);
                  return;
                }
                this.toast(`Signed in via Google as ${d.user.full_name} (${d.user.role.toUpperCase()})`);
                const dest = this._gsiRedirectTo || "/app/";
                if (window.ATLAS_LOADER) window.ATLAS_LOADER.navigate(dest);
                else window.location.href = dest;
              } catch (e) {}
            },
          });
        }
        el.innerHTML = "";
        const targetW = opts.fullWidth
          ? Math.max(220, Math.min(360, el.clientWidth || 280))
          : Math.max(140, Math.min(340, el.clientWidth || 168));
        window.google.accounts.id.renderButton(el, {
          theme: "outline",
          size: "large",
          width: targetW,
          text: opts.text || "signin",
          shape: "rectangular",
        });
      };
      if (window.google?.accounts?.id) {
        renderGsi();
      } else {
        let s = document.getElementById("atlas-gsi-sdk");
        if (!s) {
          s = document.createElement("script");
          s.id = "atlas-gsi-sdk";
          s.src = "https://accounts.google.com/gsi/client";
          s.async = true;
          s.defer = true;
          document.head.appendChild(s);
        }
        s.addEventListener("load", renderGsi, { once: true });
      }
    },

    openAuthModal() {
      this.openModal("modal-roles");
      this.switchModalAuth("pass");
      setTimeout(() => {
        this.mountGoogleButton("modal-google-slot", location.pathname, {
          text: "continue_with",
          fullWidth: true,
          onNewUser: (d) => this.openModalGoogleOnboard(d),
        });
      }, 30);
    },

    switchModalAuth(tab) {
      ["pass", "otp", "reg", "google-onboard"].forEach((t) => {
        const p = document.getElementById(`mauth-pane-${t}`);
        const b = document.getElementById(`mauth-tab-${t}`);
        if (p) p.style.display = t === tab ? "block" : "none";
        if (b) {
          b.classList.toggle("btn-glass-dark", t === tab);
          b.classList.toggle("btn-glass", t !== tab);
        }
      });
      const gSlot = document.getElementById("modal-google-slot");
      const tabsRow = document.getElementById("mauth-tabs-row");
      if (gSlot) gSlot.style.display = tab === "google-onboard" ? "none" : "flex";
      if (tabsRow) tabsRow.style.display = tab === "google-onboard" ? "none" : "flex";
      if (tab === "reg" || tab === "pass") {
        this.mountGoogleButton("modal-google-slot", location.pathname, {
          text: tab === "reg" ? "signup_with" : "continue_with",
          fullWidth: true,
          onNewUser: (d) => this.openModalGoogleOnboard(d),
        });
      }
    },

    openModalGoogleOnboard(sessionData) {
      const u = sessionData?.user || {};
      const wEl = document.getElementById("mgo-welcome");
      const eEl = document.getElementById("mgo-email");
      if (wEl) wEl.textContent = `Welcome, ${u.full_name || u.username || "Citizen"}!`;
      if (eEl) eEl.value = u.email || "";
      this.switchModalAuth("google-onboard");
    },

    async finishModalGoogleOnboard() {
      try {
        await this.api("/auth/profile", {
          method: "PATCH",
          body: JSON.stringify({
            country_iso3: document.getElementById("mgo-iso")?.value || "EGY",
            city: (document.getElementById("mgo-city")?.value || "Cairo").trim(),
            family_size: parseInt(document.getElementById("mgo-fam")?.value || "4", 10),
            income_bracket: document.getElementById("mgo-inc")?.value || "10000-15000",
            monthly_rent: parseFloat(document.getElementById("mgo-rent")?.value || "3500"),
            preferred_lang: this.lang,
          }),
        });
        this.toast("Profile saved!");
        this.closeModal("modal-roles");
        window.location.reload();
      } catch (e) {}
    },

    async modalRegisterCitizen() {
      const username = (document.getElementById("mr-user")?.value || "").trim();
      const email = (document.getElementById("mr-email")?.value || "").trim();
      const password = document.getElementById("mr-pass")?.value || "";
      const res = await this.api("/auth/register", {
        method: "POST",
        body: JSON.stringify({ username, email, password }),
      });
      this.toast(res.delivery_note || "Confirmation code sent to your email.");
      const emIn = document.getElementById("m-otp-email");
      if (emIn) emIn.value = email;
      this.switchModalAuth("otp");
    },

    async requestEmailCode(email, purpose = "login") {
      const res = await this.api("/auth/request-email-code", {
        method: "POST",
        body: JSON.stringify({ email: (email || "").trim(), purpose }),
      });
      this.toast(res.delivery_note || "6-digit confirmation code sent.");
      return res;
    },

    async verifyEmailCode(email, code, purpose = "signup", redirectTo = "/app/") {
      const d = await this.api("/auth/verify-email", {
        method: "POST",
        body: JSON.stringify({ email: (email || "").trim(), code: (code || "").trim(), purpose }),
      });
      this.token = d.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = d;
      this.renderUserChrome();
      this.toast(`Email verified! Signed in as ${d.user.full_name} (${d.user.role.toUpperCase()}).`);
      if (redirectTo) {
        if (window.ATLAS_LOADER) window.ATLAS_LOADER.navigate(redirectTo);
        else window.location.href = redirectTo;
      }
      return d;
    },

    async impersonateRole(role, redirectTo) {
      const d = await this.api("/admin/impersonate", { method: "POST", body: JSON.stringify({ role }) });
      this.token = d.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = d;
      this.renderUserChrome();
      this.toast(`Previewing role: ${d.user.role.toUpperCase()} (Return to Admin anytime).`);
      if (redirectTo) {
        if (window.ATLAS_LOADER) window.ATLAS_LOADER.navigate(redirectTo);
        else window.location.href = redirectTo;
      }
    },

    async returnToAdmin() {
      const d = await this.api("/admin/impersonate/return", { method: "POST" });
      this.token = d.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = d;
      this.renderUserChrome();
      this.toast("Returned to Platform Admin session.");
      if (window.ATLAS_LOADER) window.ATLAS_LOADER.navigate("/admin-panel/");
      else window.location.href = "/admin-panel/";
    },

    async loadLiveBar() {
      const fxEl = document.getElementById("lb-fx");
      if (!fxEl) return;
      const iso = this.session?.profile?.country_iso3 || "EGY";
      const city = this.session?.profile?.city || "Cairo";
      try {
        const d = await this.api(`/realtime/live-bar?country_iso3=${iso}&city=${encodeURIComponent(city)}`);
        document.getElementById("lb-country").textContent = `${d.country_iso3} · ${d.city}`;
        fxEl.textContent = `${d.fx_pair} ${d.fx_rate}`;
        document.getElementById("lb-gold").textContent = `21K ${d.gold_21k_gram} ${d.currency}/g`;
        document.getElementById("lb-oil").textContent = `Brent $${d.brent_oil_usd}`;
        const w = document.getElementById("lb-weather");
        if (w) w.textContent = `${d.weather.temperature_c}°C · ${this.lang === "ar" ? d.weather.wallet_hint_ar : d.weather.wallet_hint_en}`;
      } catch (e) {}
    },

    async demoLogin(role, redirectTo) {
      const d = await this.api("/auth/demo-login", { method: "POST", body: JSON.stringify({ role }) });
      this.token = d.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = d;
      this.renderUserChrome();
      this.toast(`Signed in as ${d.user.full_name} (${d.user.role.toUpperCase()})`);
      if (redirectTo) {
        if (window.ATLAS_LOADER) window.ATLAS_LOADER.navigate(redirectTo);
        else window.location.href = redirectTo;
      }
    },

    async login(username, password, redirectTo) {
      const d = await this.api("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
      this.token = d.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = d;
      this.renderUserChrome();
      if (redirectTo) {
        if (window.ATLAS_LOADER) window.ATLAS_LOADER.navigate(redirectTo);
        else window.location.href = redirectTo;
      }
      return d;
    },

    async register(payload, redirectTo) {
      const d = await this.api("/auth/register", { method: "POST", body: JSON.stringify(payload) });
      this.token = d.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = d;
      this.renderUserChrome();
      if (redirectTo) {
        if (window.ATLAS_LOADER) window.ATLAS_LOADER.navigate(redirectTo);
        else window.location.href = redirectTo;
      }
      return d;
    },

    async startGuest(payload, redirectTo) {
      const d = await this.api("/auth/guest", { method: "POST", body: JSON.stringify(payload) });
      this.token = d.token || "";
      localStorage.setItem("atlas_token", this.token);
      this.session = d;
      this.renderUserChrome();
      if (redirectTo) {
        if (window.ATLAS_LOADER) window.ATLAS_LOADER.navigate(redirectTo);
        else window.location.href = redirectTo;
      }
      return d;
    },

    async logout() {
      await this.api("/auth/logout", { method: "POST" }).catch(() => {});
      this.token = "";
      localStorage.removeItem("atlas_token");
      window.location.href = "/";
    },

    async deleteMyData() {
      if (!confirm("Permanently delete all your household, expense, and session data?")) return;
      await this.api("/auth/delete-my-data", { method: "DELETE" });
      this.token = "";
      localStorage.removeItem("atlas_token");
      this.toast("All personal data deleted.");
      setTimeout(() => { window.location.href = "/"; }, 900);
    },

    _telemetryInit: false,
    _dwellStart: null,
    _dwellAccumSec: 0,

    trackEvent(eventType, targetId = "", metadata = {}, durationSec = 0, useBeacon = false) {
      try {
        const body = JSON.stringify({
          event_type: eventType || "page_view",
          page_path: location.pathname + location.search,
          target_id: targetId || "",
          duration_sec: Math.max(0, Math.min(1800, Number(durationSec) || 0)),
          lang: this.lang || "en",
          device_type: window.innerWidth <= 768 ? "mobile" : "desktop",
          session_key: this.getVoterId(),
          token: this.token || "",
          metadata: metadata || {},
        });
        if (useBeacon && navigator.sendBeacon) {
          const blob = new Blob([body], { type: "application/json" });
          navigator.sendBeacon("/api/telemetry/event", blob);
          return;
        }
        const headers = { "Content-Type": "application/json", "X-Atlas-Voter": this.getVoterId() };
        if (this.token) headers["Authorization"] = "Bearer " + this.token;
        fetch("/api/telemetry/event", {
          method: "POST",
          credentials: "same-origin",
          keepalive: true,
          headers,
          body,
        }).catch(() => {});
      } catch (e) {}
    },

    initTelemetry() {
      if (this._telemetryInit) return;
      this._telemetryInit = true;
      const countryParam = (new URLSearchParams(location.search).get("country") || new URLSearchParams(location.search).get("focus") || "").toUpperCase();
      this.trackEvent("page_view", countryParam, { referrer: document.referrer ? document.referrer.slice(0, 120) : "" }, 0, false);

      this._dwellStart = document.visibilityState === "visible" ? Date.now() : null;
      this._dwellAccumSec = 0;

      const captureElapsed = () => {
        if (this._dwellStart != null) {
          const delta = (Date.now() - this._dwellStart) / 1000.0;
          if (delta > 0 && delta < 1800) this._dwellAccumSec += delta;
          this._dwellStart = document.visibilityState === "visible" ? Date.now() : null;
        }
      };

      const flushDwell = (useBeacon) => {
        captureElapsed();
        const sec = Math.round(this._dwellAccumSec * 10) / 10;
        if (sec >= 1.5) {
          this._dwellAccumSec = 0;
          this.trackEvent("page_dwell", countryParam, {}, sec, useBeacon);
        }
      };

      document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "hidden") {
          flushDwell(true);
          this._dwellStart = null;
        } else {
          this._dwellStart = Date.now();
        }
      });
      window.addEventListener("pagehide", () => flushDwell(true));
      // Heartbeat every 45s while visible so long research sessions record accurately
      setInterval(() => {
        if (document.visibilityState === "visible") flushDwell(false);
      }, 45000);
    },

    toggleSidebar(forceOpen) {
      const side = document.getElementById("app-sidebar");
      const bd = document.getElementById("sidebar-backdrop");
      const isMobile = window.innerWidth <= 960;
      if (isMobile) {
        const nextOpen = typeof forceOpen === "boolean" ? forceOpen : !side?.classList.contains("open");
        side?.classList.toggle("open", nextOpen);
        bd?.classList.toggle("open", nextOpen);
        document.body.style.overflow = nextOpen ? "hidden" : "";
      } else {
        const nextCollapsed = typeof forceOpen === "boolean" ? !forceOpen : !document.body.classList.contains("sidebar-collapsed");
        document.body.classList.toggle("sidebar-collapsed", nextCollapsed);
        localStorage.setItem("atlas_sidebar_collapsed", nextCollapsed ? "1" : "0");
      }
      setTimeout(() => window.dispatchEvent(new Event("resize")), 260);
    },

    restoreSidebarState() {
      if (window.innerWidth > 960 && localStorage.getItem("atlas_sidebar_collapsed") === "1") {
        document.body.classList.add("sidebar-collapsed");
      }
      if (!this._sidebarEscBound) {
        this._sidebarEscBound = true;
        document.addEventListener("keydown", (ev) => {
          if (ev.key === "Escape" && window.innerWidth <= 960) {
            const side = document.getElementById("app-sidebar");
            if (side?.classList.contains("open")) this.toggleSidebar(false);
          }
        });
        window.addEventListener("resize", () => {
          if (window.innerWidth > 960) {
            document.getElementById("app-sidebar")?.classList.remove("open");
            document.getElementById("sidebar-backdrop")?.classList.remove("open");
            document.body.style.overflow = "";
          }
        });
      }
    },

    bot: {
      history: [],
      toggle(forceOpen) {
        const dr = document.getElementById("atlas-bot-drawer");
        if (!dr) return;
        const open = typeof forceOpen === "boolean" ? forceOpen : !dr.classList.contains("open");
        dr.classList.toggle("open", open);
        if (open) {
          const ar = CORE.lang === "ar";
          const sub = document.getElementById("atlas-bot-sub");
          const inp = document.getElementById("atlas-bot-in");
          if (sub) sub.textContent = ar ? "دليل الاقتصاد والميزانية الذكي" : "Live Economy & Wallet Guide";
          if (inp) { inp.placeholder = ar ? "اسأل أطلس بالعربي أو الإنجليزي..." : "Ask ATLAS AI..."; inp.focus(); }
        }
      },
      clear() {
        this.history = [];
        const box = document.getElementById("atlas-bot-msgs");
        if (!box) return;
        const ar = CORE.lang === "ar";
        box.innerHTML = `<div class="atlas-bot-msg bot">${ar ? "أهلاً! اسألني عن الأسعار أو الذهب أو الدولار أو ميزانية بيتك." : "Hi! Ask me anything about your country's prices, gold, FX, or monthly budget — in English or Arabic."}</div>`;
      },
      quick(q) {
        const inp = document.getElementById("atlas-bot-in");
        if (inp) inp.value = q;
        this.send();
      },
      async send() {
        const inp = document.getElementById("atlas-bot-in");
        const btn = document.getElementById("atlas-bot-send");
        const box = document.getElementById("atlas-bot-msgs");
        if (!inp || !box) return;
        const q = inp.value.trim();
        if (!q) return;
        const ar = CORE.lang === "ar";
        const uEl = document.createElement("div");
        uEl.className = "atlas-bot-msg user";
        uEl.textContent = q;
        box.appendChild(uEl);
        inp.value = "";
        const wEl = document.createElement("div");
        wEl.className = "atlas-bot-msg bot";
        wEl.style.opacity = "0.7";
        wEl.textContent = ar ? "جاري التفكير..." : "Thinking...";
        box.appendChild(wEl);
        box.scrollTop = box.scrollHeight;
        if (btn) btn.disabled = true;
        CORE.trackEvent("ask_ai", CORE.session?.profile?.country_iso3 || "EGY");
        try {
          const r = await CORE.api("/ask-atlas/chat", {
            method: "POST",
            body: JSON.stringify({
              question: q,
              country_iso3: CORE.session?.profile?.country_iso3 || "EGY",
              lang: CORE.lang,
              history: this.history.slice(-6),
            }),
          });
          const ans = r.answer || (ar ? r.answer_ar : r.answer_en) || (ar ? "تعذر الحصول على إجابة الآن." : "Could not generate an answer right now.");
          wEl.style.opacity = "1";
          wEl.textContent = ans;
          this.history.push({ role: "user", content: q }, { role: "assistant", content: ans });
        } catch (e) {
          wEl.style.opacity = "1";
          wEl.textContent = ar ? "تعذر الاتصال بذكاء أطلس حالياً." : "Could not reach ATLAS AI right now. Please retry.";
        } finally {
          if (btn) btn.disabled = false;
          box.scrollTop = box.scrollHeight;
        }
      },
    },

    async bootShared() {
      if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
      if (localStorage.getItem("atlas_large_text") === "1") document.body.classList.add("large-text");
      this.restoreSidebarState();
      const urlLang = new URLSearchParams(location.search).get("lang");
      if (urlLang === "ar" || urlLang === "en") this.lang = urlLang;
      this.applyLang(this.lang);
      this.applyMilestoneGating();
      await this.refreshSession();
      this.initTelemetry();
      this.loadLiveBar();
    },
  };

  window.ATLAS_CORE = CORE;
})();
