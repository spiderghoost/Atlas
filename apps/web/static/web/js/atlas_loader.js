/**
 * ATLAS Page-Transition Loader Controller
 * =======================================
 * Shows the 395-triangle low-poly ATLAS SVG animation seamlessly during:
 *   1. Initial page load / data boot (zero blank flash)
 *   2. Every internal page-to-page link click & auth redirect
 *   3. Automatic pause-when-hidden (0% idle GPU/CPU cost) + bfcache Back-button safety
 */
(function () {
  const MIN_SHOW_MS = 420;
  const MAX_FAILSAFE_MS = 2600;
  const bootStart = Date.now();
  const params = new URLSearchParams(window.location.search);
  const keepPreview = params.get("show_loader") === "1";
  const fastPreview = params.get("static_preview") === "1";

  let hideTimer = null;
  let hidden = false;

  function getEl() {
    return document.getElementById("atlas-page-loader");
  }

  function show() {
    const el = getEl();
    if (!el) return;
    if (hideTimer) {
      clearTimeout(hideTimer);
      hideTimer = null;
    }
    hidden = false;
    el.classList.remove("is-hidden");
    try {
      sessionStorage.setItem("atlas_nav_ts", String(Date.now()));
    } catch (e) {}
  }

  function hide(immediate) {
    if (keepPreview) return;
    const el = getEl();
    if (!el || hidden) return;
    if (hideTimer) {
      clearTimeout(hideTimer);
      hideTimer = null;
    }
    if (immediate || fastPreview) {
      hidden = true;
      el.classList.add("is-hidden");
      return;
    }
    const elapsed = Date.now() - bootStart;
    const wait = Math.max(0, MIN_SHOW_MS - elapsed);
    hideTimer = setTimeout(() => {
      hidden = true;
      el.classList.add("is-hidden");
    }, wait);
  }

  function navigate(url) {
    if (!url) return;
    show();
    window.location.href = url;
  }

  // Hide cleanly once page assets finish loading (plus fail-safe timeout)
  window.addEventListener("load", () => hide(false));
  document.addEventListener("DOMContentLoaded", () => {
    setTimeout(() => hide(true), MAX_FAILSAFE_MS);
  });

  // Never stay stuck if user clicks browser Back / Forward (bfcache restore)
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) hide(true);
  });

  // Never cover PDF / Print output
  window.addEventListener("beforeprint", () => hide(true));

  // Intercept internal link clicks to show loader immediately before navigation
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

      // Only trigger for same-origin web pages (skip external sites & CSV downloads)
      if (dest.origin !== window.location.origin) return;
      if (dest.pathname.endsWith("/csv") || dest.pathname.startsWith("/api/")) return;
      if (dest.pathname === window.location.pathname && dest.search === window.location.search) return;

      show();
    },
    true
  );

  window.ATLAS_LOADER = { show, hide, navigate };
})();
