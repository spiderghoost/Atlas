/**
 * ATLAS Smart Branded Loader Controller
 * =====================================
 * Behavior:
 *   1. Initial website boot (first visit in tab or full reload):
 *      Plays at least 1 complete 395-triangle assembly cycle (3400ms: scatter -> snap -> brief crisp hold)
 *      and fades out once page assets finish loading.
 *   2. 3D World Globe (/globe/):
 *      Always plays at least 1 complete assembly cycle (3400ms) while WebGL, GeoJSON, and 222-country
 *      data finish booting behind the overlay, revealing the ready globe smoothly.
 *   3. All other pages & clicks:
 *      Completely instant (zero loader) unless loading actually stalls beyond 2000ms (2 seconds).
 *   4. Automatic pause-when-hidden (0% idle GPU/CPU), Back-button bfcache safety, and print safety.
 */
(function () {
  const FULL_CYCLE_MIN_MS = 3400;   // All 395 triangles complete scatter + snap-together by 2.88s; 3.4s gives crisp ~0.5s hold
  const LONG_LOAD_DELAY_MS = 2000;  // Only trigger on other pages if a delay exceeds 2 seconds
  const LONG_SHOW_MIN_MS = 900;     // Once triggered by a >2s delay, avoid jarring 1-frame flicker
  const LONG_NAV_TTL_MS = 10000;
  const MAX_FAILSAFE_MS = 9500;

  const params = new URLSearchParams(window.location.search);
  const keepPreview = params.get("show_loader") === "1";
  const fastPreview = params.get("static_preview") === "1";

  let visible = false;
  let shownAt = 0;
  let activeMinMs = 0;
  let pageLoaded = document.readyState === "complete";

  let hideTimer = null;
  let bootLongTimer = null;
  let navLongTimer = null;
  let failsafeTimer = null;

  const activeTasks = new Set();
  const pendingTaskTimers = new Map();
  let taskSeq = 0;

  function getEl() {
    return document.getElementById("atlas-page-loader");
  }

  function clearTimers(which) {
    if ((!which || which === "hide") && hideTimer) {
      clearTimeout(hideTimer);
      hideTimer = null;
    }
    if ((!which || which === "boot") && bootLongTimer) {
      clearTimeout(bootLongTimer);
      bootLongTimer = null;
    }
    if ((!which || which === "nav") && navLongTimer) {
      clearTimeout(navLongTimer);
      navLongTimer = null;
    }
    if ((!which || which === "failsafe") && failsafeTimer) {
      clearTimeout(failsafeTimer);
      failsafeTimer = null;
    }
  }

  function armFailsafe() {
    if (keepPreview) return;
    clearTimers("failsafe");
    failsafeTimer = setTimeout(() => {
      activeTasks.clear();
      pendingTaskTimers.forEach((t) => clearTimeout(t));
      pendingTaskTimers.clear();
      hide(true);
    }, MAX_FAILSAFE_MS);
  }

  function show(opts) {
    const el = getEl();
    if (!el || fastPreview) return;
    const options = opts || {};
    clearTimers("hide");

    if (!visible) {
      shownAt = Date.now();
      activeMinMs = typeof options.minMs === "number" ? options.minMs : LONG_SHOW_MIN_MS;
      visible = true;
      if (options.instant) {
        el.classList.add("is-instant");
        el.classList.remove("is-hidden");
        requestAnimationFrame(() => {
          requestAnimationFrame(() => el.classList.remove("is-instant"));
        });
      } else {
        el.classList.remove("is-instant");
        el.classList.remove("is-hidden");
      }
      armFailsafe();
    } else if (typeof options.minMs === "number" && options.minMs > activeMinMs) {
      activeMinMs = options.minMs;
    }
  }

  function hide(immediate) {
    if (keepPreview) return;
    const el = getEl();
    clearTimers("boot");
    clearTimers("nav");
    if (!el || !visible) {
      if (el && !el.classList.contains("is-hidden")) {
        el.classList.add("is-hidden");
      }
      visible = false;
      clearTimers("failsafe");
      return;
    }
    clearTimers("hide");

    if (immediate || fastPreview) {
      visible = false;
      clearTimers("failsafe");
      el.classList.remove("is-instant");
      el.classList.add("is-hidden");
      return;
    }

    const elapsed = Date.now() - shownAt;
    const wait = Math.max(0, activeMinMs - elapsed);
    hideTimer = setTimeout(() => {
      if (activeTasks.size > 0) return;
      visible = false;
      clearTimers("failsafe");
      el.classList.remove("is-instant");
      el.classList.add("is-hidden");
    }, wait);
  }

  function maybeFinish() {
    if (!pageLoaded) return;
    if (activeTasks.size > 0) return;
    clearTimers("boot");
    if (visible) hide(false);
  }

  /**
   * Track an async page boot task (such as 3D Globe initialization).
   * If delayMs === 0, ensures loader is shown with minMs; otherwise waits delayMs (default 2000ms).
   */
  function beginLongLoad(delayMs, opts) {
    const id = ++taskSeq;
    activeTasks.add(id);
    if (fastPreview || keepPreview) return id;
    const delay = typeof delayMs === "number" ? delayMs : LONG_LOAD_DELAY_MS;
    const minMs = opts && typeof opts.minMs === "number" ? opts.minMs : LONG_SHOW_MIN_MS;
    if (delay <= 0) {
      show({ instant: !visible, minMs: minMs });
    } else if (!visible) {
      const timer = setTimeout(() => {
        pendingTaskTimers.delete(id);
        if (activeTasks.has(id)) {
          show({ instant: false, minMs: minMs });
        }
      }, delay);
      pendingTaskTimers.set(id, timer);
    }
    return id;
  }

  function endLongLoad(id) {
    if (pendingTaskTimers.has(id)) {
      clearTimeout(pendingTaskTimers.get(id));
      pendingTaskTimers.delete(id);
    }
    activeTasks.delete(id);
    maybeFinish();
  }

  function scheduleNavLoader() {
    if (fastPreview || keepPreview) return;
    clearTimers("nav");
    navLongTimer = setTimeout(() => {
      navLongTimer = null;
      show({ instant: false, minMs: LONG_SHOW_MIN_MS });
      try {
        sessionStorage.setItem("atlas_long_nav", String(Date.now()));
      } catch (e) {}
    }, LONG_LOAD_DELAY_MS);
  }

  function navigate(url) {
    if (!url) return;
    scheduleNavLoader();
    window.location.href = url;
  }

  // Determine navigation type, first website boot, 3D Globe entry, or continuing >2s slow nav
  let navType = "navigate";
  try {
    const entries = performance.getEntriesByType && performance.getEntriesByType("navigation");
    if (entries && entries.length > 0 && entries[0].type) {
      navType = entries[0].type;
    } else if (performance.navigation && performance.navigation.type === 1) {
      navType = "reload";
    }
  } catch (e) {}

  let alreadyBooted = false;
  let continuingLongNav = false;
  try {
    alreadyBooted = sessionStorage.getItem("atlas_site_booted") === "1";
    const longNavTs = parseInt(sessionStorage.getItem("atlas_long_nav") || "0", 10);
    if (longNavTs > 0 && Date.now() - longNavTs < LONG_NAV_TTL_MS) {
      continuingLongNav = true;
    }
    sessionStorage.removeItem("atlas_long_nav");
  } catch (e) {}

  const isWebsiteBoot = !alreadyBooted || navType === "reload";
  const isGlobePage = window.location.pathname === "/globe/" || window.location.pathname === "/globe";

  if (keepPreview) {
    show({ instant: true, minMs: 0 });
  } else if (!fastPreview && (isWebsiteBoot || isGlobePage)) {
    // Website open/reload OR 3D Globe: always play at least one full assembly cycle (3.4s)
    try {
      sessionStorage.setItem("atlas_site_booted", "1");
    } catch (e) {}
    show({ instant: true, minMs: FULL_CYCLE_MIN_MS });
  } else if (!fastPreview && continuingLongNav) {
    try {
      sessionStorage.setItem("atlas_site_booted", "1");
    } catch (e) {}
    show({ instant: true, minMs: LONG_SHOW_MIN_MS });
  } else if (!fastPreview) {
    // All other pages: stay hidden unless loading actually stalls past 2000ms (2s)
    try {
      sessionStorage.setItem("atlas_site_booted", "1");
    } catch (e) {}
    if (!pageLoaded) {
      bootLongTimer = setTimeout(() => {
        bootLongTimer = null;
        if (!pageLoaded) {
          show({ instant: false, minMs: LONG_SHOW_MIN_MS });
        }
      }, LONG_LOAD_DELAY_MS);
    }
  }

  window.addEventListener("load", () => {
    pageLoaded = true;
    clearTimers("boot");
    maybeFinish();
  });

  // Never stay stuck on browser Back / Forward (bfcache) or leave stale timers
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      pageLoaded = true;
      activeTasks.clear();
      pendingTaskTimers.forEach((t) => clearTimeout(t));
      pendingTaskTimers.clear();
      clearTimers();
      hide(true);
    }
  });

  window.addEventListener("pagehide", () => {
    clearTimers("nav");
    clearTimers("boot");
  });

  // Never cover PDF / Print output
  window.addEventListener("beforeprint", () => hide(true));

  // On internal link clicks, ONLY show loader if navigation stalls past 2000ms (2 seconds)
  document.addEventListener(
    "click",
    (e) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) {
        return;
      }
      const link = e.target && e.target.closest ? e.target.closest("a[href]") : null;
      if (!link) return;

      const rawHref = (link.getAttribute("href") || "").trim();
      if (
        !rawHref ||
        rawHref.startsWith("#") ||
        rawHref.startsWith("javascript:") ||
        rawHref.startsWith("mailto:") ||
        rawHref.startsWith("tel:") ||
        link.hasAttribute("download") ||
        (link.target && link.target.toLowerCase() !== "_self")
      ) {
        return;
      }

      let dest;
      try {
        dest = new URL(link.href, window.location.href);
      } catch (err) {
        return;
      }

      if (dest.origin !== window.location.origin) return;
      if (dest.pathname.endsWith("/csv") || dest.pathname.startsWith("/api/")) return;
      if (dest.pathname === window.location.pathname && dest.search === window.location.search) return;

      scheduleNavLoader();
    },
    true
  );

  window.ATLAS_LOADER = {
    show,
    hide,
    navigate,
    beginLongLoad,
    endLongLoad,
  };
})();
