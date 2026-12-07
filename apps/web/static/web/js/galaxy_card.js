/**
 * ATLAS Monochrome Black Galaxy & Liquid Chrome 3D Card Engine
 * - Injects the sculpted black liquid-chrome drip skirt with unique SVG IDs per card
 * - Paints a monochrome cosmic starfield once on load/resize (zero ongoing CPU/GPU load)
 * - Binds smooth RAF-throttled 3D pointer tilt & chrome rim light tracking
 */
(function () {
  let uidCounter = 0;

  function buildSkirtSvg(uid) {
    const tar = `atlasTarBody_${uid}`;
    const rim = `atlasMercuryRim_${uid}`;
    const spec = `atlasChromeSpec_${uid}`;
    const shd = `atlasDripShadow_${uid}`;
    return `<svg class="liquid-skirt" viewBox="0 0 1000 175" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="${tar}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#020305" />
          <stop offset="45%" stop-color="#090b0f" />
          <stop offset="82%" stop-color="#1b1e25" />
          <stop offset="100%" stop-color="#040507" />
        </linearGradient>
        <linearGradient id="${rim}" x1="0" y1="0" x2="1" y2="0.5">
          <stop offset="0%" stop-color="#ffffff" stop-opacity="0.38" />
          <stop offset="45%" stop-color="#9ca3af" stop-opacity="0.18" />
          <stop offset="100%" stop-color="#ffffff" stop-opacity="0.35" />
        </linearGradient>
        <linearGradient id="${spec}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#ffffff" stop-opacity="0.92" />
          <stop offset="55%" stop-color="#d4d8e0" stop-opacity="0.45" />
          <stop offset="100%" stop-color="#ffffff" stop-opacity="0.04" />
        </linearGradient>
        <filter id="${shd}" x="-10%" y="-10%" width="120%" height="140%">
          <feDropShadow dx="0" dy="14" stdDeviation="10" flood-color="#000000" flood-opacity="0.36" />
        </filter>
      </defs>
      <path filter="url(#${shd})" fill="url(#${tar})" d="
        M 12 0 L 988 0 L 988 14
        C 986 22, 976 22, 964 22
        C 944 22, 934 24, 926 36
        C 918 48, 920 68, 916 80
        C 913 89, 905 90, 901 82
        C 896 70, 898 52, 886 38
        C 874 24, 860 28, 852 46
        C 844 64, 846 92, 842 110
        C 839 122, 826 123, 822 111
        C 817 94, 822 68, 812 46
        C 802 24, 786 22, 764 22
        L 556 22
        C 534 22, 524 38, 520 68
        C 516 102, 522 134, 517 152
        C 514 164, 501 164, 498 152
        C 493 132, 499 98, 495 66
        C 491 36, 480 22, 456 22
        L 378 22
        C 362 22, 356 34, 344 34
        C 332 34, 326 22, 310 22
        L 246 22
        C 222 22, 208 32, 196 54
        C 182 78, 180 112, 176 134
        C 173 149, 154 149, 151 134
        C 147 110, 140 82, 124 62
        C 108 42, 94 36, 86 52
        C 78 68, 82 92, 81 108
        C 80 120, 66 121, 63 110
        C 58 92, 66 68, 60 48
        C 54 28, 44 22, 24 22
        C 16 22, 12 18, 12 12 Z" />
      <g fill="#ffffff" opacity="0.55">
        <circle cx="142" cy="36" r="0.9" />
        <circle cx="176" cy="54" r="0.7" />
        <circle cx="504" cy="42" r="0.85" />
        <circle cx="834" cy="32" r="0.8" />
        <circle cx="892" cy="24" r="0.65" />
      </g>
      <path fill="none" stroke="url(#${rim})" stroke-width="2" stroke-linecap="round" d="
        M 65 107 C 63 92, 66 74, 64 56
        M 155 132 C 152 110, 146 86, 134 68
        M 501 149 C 498 130, 501 98, 498 70
        M 825 108 C 822 90, 824 66, 816 48
        M 904 79 C 901 66, 902 52, 892 40" />
      <path fill="url(#${spec})" d="
        M 66 96 C 65 82, 68 68, 70 62 C 72 68, 70 84, 71 98 C 71 104, 66 104, 66 96 Z
        M 156 124 C 154 102, 152 84, 156 72 C 160 84, 161 106, 163 126 C 163 135, 157 134, 156 124 Z
        M 122 52 C 134 62, 142 74, 144 82 C 138 74, 130 62, 118 54 Z
        M 502 142 C 500 122, 502 96, 504 82 C 507 96, 507 124, 508 144 C 508 151, 503 150, 502 142 Z
        M 826 102 C 824 88, 825 70, 828 60 C 831 70, 831 90, 832 103 C 832 109, 827 108, 826 102 Z
        M 905 74 C 904 64, 905 54, 907 48 C 909 54, 909 66, 910 74 C 910 78, 906 78, 905 74 Z" />
      <ellipse cx="69" cy="107" rx="2.6" ry="3.4" fill="#ffffff" opacity="0.78" />
      <ellipse cx="160" cy="136" rx="4.2" ry="4.8" fill="#ffffff" opacity="0.82" />
      <ellipse cx="505" cy="153" rx="3.2" ry="4" fill="#ffffff" opacity="0.86" />
      <ellipse cx="829" cy="112" rx="3.2" ry="3.8" fill="#ffffff" opacity="0.8" />
      <g filter="url(#${shd})">
        <path fill="url(#${tar})" d="M 164 156 C 168 164, 171 170, 164 174 C 157 170, 160 164, 164 156 Z" />
        <ellipse cx="162.5" cy="168.5" rx="1.6" ry="2.2" fill="#ffffff" opacity="0.82" />
      </g>
    </svg>`;
  }

  function enhanceStage(stage) {
    if (stage.dataset.galaxyReady === "1") return;
    const card = stage.querySelector(".atlas-3d-card");
    if (!card) return;
    stage.dataset.galaxyReady = "1";
    const uid = ++uidCounter;

    // 1. Ensure chassis + starfield canvas + sheen + rim exist at bottom of stack
    let chassis = card.querySelector(".card-chassis");
    if (!chassis) {
      chassis = document.createElement("div");
      chassis.className = "card-chassis";
      chassis.innerHTML = '<canvas class="galaxy-canvas"></canvas><div class="card-sheen"></div><div class="card-rim"></div>';
      card.insertBefore(chassis, card.firstChild);
    }
    const canvas = chassis.querySelector(".galaxy-canvas");

    // 2. Ensure unique liquid-chrome skirt SVG exists
    if (!card.querySelector(".liquid-skirt")) {
      chassis.insertAdjacentHTML("afterend", buildSkirtSvg(uid));
    }

    // 3. Paint pure monochrome starfield once on load / resize (zero idle CPU load)
    if (canvas) {
      const ctx = canvas.getContext("2d");
      const colors = ["#ffffff", "#e5e7eb", "#cbd5e1", "#9ca3af"];
      const count = stage.classList.contains("atlas-3d-stage--compact") ? 90 : 145;
      const stars = Array.from({ length: count }, () => ({
        x: Math.random(),
        y: Math.random(),
        r: 0.35 + Math.random() * 1.15,
        alpha: 0.2 + Math.random() * 0.72,
        color: colors[Math.floor(Math.random() * colors.length)],
      }));

      const paintStars = () => {
        const rect = card.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        canvas.width = Math.floor(rect.width * dpr);
        canvas.height = Math.floor(rect.height * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, rect.width, rect.height);
        for (const s of stars) {
          ctx.globalAlpha = s.alpha;
          ctx.fillStyle = s.color;
          ctx.beginPath();
          ctx.arc(s.x * rect.width, s.y * rect.height, s.r, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.globalAlpha = 1;
      };
      paintStars();
      if (window.ResizeObserver) new ResizeObserver(paintStars).observe(card);
    }

    // 4. Smooth RAF-throttled 3D pointer tilt & chrome rim tracking
    const prefersReduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) return;

    const maxTiltY = stage.classList.contains("atlas-3d-stage--compact") ? 6 : 8.5;
    const maxTiltX = stage.classList.contains("atlas-3d-stage--compact") ? 5 : 6.5;
    let rafQueued = false;
    let latestE = null;

    stage.addEventListener("pointermove", (e) => {
      latestE = e;
      if (rafQueued) return;
      rafQueued = true;
      requestAnimationFrame(() => {
        rafQueued = false;
        if (!latestE) return;
        const rect = stage.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        const px = Math.max(0, Math.min(1, (latestE.clientX - rect.left) / rect.width));
        const py = Math.max(0, Math.min(1, (latestE.clientY - rect.top) / rect.height));
        const rotY = (px - 0.5) * maxTiltY;
        const rotX = (0.5 - py) * maxTiltX;
        card.style.transform = `rotateX(${rotX.toFixed(2)}deg) rotateY(${rotY.toFixed(2)}deg)`;
        stage.style.setProperty("--mx", `${(px * 100).toFixed(1)}%`);
        stage.style.setProperty("--my", `${(py * 100).toFixed(1)}%`);
      });
    });

    stage.addEventListener("pointerleave", () => {
      latestE = null;
      card.style.transform = "rotateX(0deg) rotateY(0deg)";
      stage.style.setProperty("--mx", "50%");
      stage.style.setProperty("--my", "50%");
    });
  }

  function initAll() {
    document.querySelectorAll(".atlas-3d-stage").forEach(enhanceStage);
  }

  window.ATLAS_GALAXY_CARDS = { init: initAll, enhance: enhanceStage };
  document.addEventListener("DOMContentLoaded", initAll);
})();
