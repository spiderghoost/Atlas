/**
 * ATLAS Smart Branded Loader Controller
 * =====================================
 * Shows the 395-triangle low-poly ATLAS SVG animation ONLY when it genuinely helps:
 *   1. Initial website boot (first visit in session or full browser reload)
 *   2. Long loading — page navigations, asset loads, or heavy data boots (e.g. 3D Globe)
 *      that take longer than 550ms. Fast in-site clicks stay completely instant (zero flash).
 *   3. Automatic pause-when-hidden (0% idle GPU/CPU cost), bfcache Back-button & print safety.
 */
(function () {
  const INITIAL_BOOT_MIN_MS = 750;
  const LONG_LOAD_DELAY_MS = 550;
  const LONG_SHOW_MIN_MS = 320;
  const LONG_NAV_TTL_MS = 8000;
  const MAX_FAILSAFE_MS = 4500;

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
   * Track a potentially slow async page load (e.g. 3D Globe WebGL + GeoJSON boot).
   * If it finishes before delayMs (default 550ms), the loader never appears at all.
   */
  function beginLongLoad(delayMs) {
    const id = ++taskSeq;
    activeTasks.add(id);
    if (!visible && !fastPreview && !keepPreview) {
      const delay = typeof delayMs === "number" ? delayMs : LONG_LOAD_DELAY_MS;
      const timer = setTimeout(() => {
        pendingTaskTimers.delete(id);
        if (activeTasks.has(id)) {
          show({ instant: false, minMs: LONG_SHOW_MIN_MS });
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

  // Determine navigation type & whether this is initial website boot or a continuing slow nav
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

  if (keepPreview) {
    show({ instant: true, minMs: 0 });
  } else if (!fastPreview && (isWebsiteBoot || continuingLongNav)) {
    try {
      sessionStorage.setItem("atlas_site_booted", "1");
    } catch (e) {}
    show({
      instant: true,
      minMs: isWebsiteBoot ? INITIAL_BOOT_MIN_MS : LONG_SHOW_MIN_MS,
    });
  } else if (!fastPreview) {
    // Fast intra-site navigation: stay hidden unless this page takes >550ms to finish loading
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

  // On internal link clicks, ONLY show loader if navigation takes > 550ms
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
