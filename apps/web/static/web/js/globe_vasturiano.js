/**
 * ATLAS 3D World Globe — Powered by vasturiano/globe.gl (Official Choropleth + Maritime Arcs Style)
 * ===================================================================================================
 * Uses official globe.gl / three-globe high-res NASA textures (earth-night.jpg, earth-blue-marble.jpg,
 * earth-dark.jpg, earth-topology.png, night-sky.png), 3D extruded country polygons dynamically colored
 * by threat percentage, hover elevation transitions, animated Red Sea/Suez & Strait of Hormuz trade arcs,
 * and smooth click-to-zoom camera focusing.
 */
(function () {
  const ISO_ALIASES = {
    KOS: "XKX",
    KSV: "XKX",
    PSX: "PSE",
    WBG: "PSE",
    SDS: "SSD",
  };

  function resolveIso3(feat) {
    const p = (feat && feat.properties) || {};
    for (const k of [p.ISO_A3, p.ISO_A3_EH, p.ADM0_A3, p.WB_A3, p.BRK_A3, p.SOV_A3]) {
      if (k && k !== "-99" && String(k).length === 3) {
        const up = String(k).toUpperCase();
        return ISO_ALIASES[up] || up;
      }
    }
    return "";
  }

  function threatColor(pct) {
    if (pct === null || pct === undefined || Number.isNaN(pct)) return "#10B981";
    if (pct >= 80) return "#B91C1C";
    if (pct >= 65) return "#EF4444";
    if (pct >= 45) return "#F97316";
    if (pct >= 25) return "#F59E0B";
    return "#10B981";
  }

  const TEXTURES = {
    night: "/static/web/img/globe/earth-night.jpg",
    marble: "/static/web/img/globe/earth-blue-marble.jpg",
    dark: "/static/web/img/globe/earth-dark.jpg",
  };

  // Real maritime, energy & tariff shock corridors worldwide (Red Sea, Hormuz/Oman/UAE, Black Sea, US-EU, Taiwan Strait)
  const TRADE_ARCS = [
    { startLat: 12.6, startLng: 43.3, endLat: 29.97, endLng: 32.55, color: ["#EF4444", "#F59E0B"], label: "Bab el-Mandeb (Yemen) -> Suez Canal Corridor" },
    { startLat: 26.5, startLng: 56.2, endLat: 23.61, endLng: 58.54, color: ["#F97316", "#F59E0B"], label: "Strait of Hormuz -> Oman / UAE Gulf Energy Lane" },
    { startLat: 25.2, startLng: 55.27, endLat: 30.04, endLng: 31.23, color: ["#F97316", "#38BDF8"], label: "UAE / Gulf Maritime Hub -> MENA & Suez" },
    { startLat: 46.48, startLng: 30.72, endLat: 31.20, endLng: 29.92, color: ["#F59E0B", "#EF4444"], label: "Black Sea Grain -> Alexandria Port" },
    { startLat: 25.03, startLng: 121.56, endLat: 34.05, endLng: -118.24, color: ["#EF4444", "#38BDF8"], label: "Taiwan Strait / East Asia -> US Pacific Corridor" },
    { startLat: 40.71, startLng: -74.0, endLat: 51.92, endLng: 4.48, color: ["#F59E0B", "#38BDF8"], label: "US Atlantic Tariff & Trade Lane -> Europe" },
  ];

  class VasturianoAtlasGlobe {
    constructor(containerId, onCountrySelect) {
      this.el = document.getElementById(containerId);
      this.onCountrySelect = onCountrySelect;
      this.riskMap = {};
      this.features = [];
      this.selectedIso = "EGY";
      this.hoverFeature = null;
      this.autoRotate = !window.location.search.includes("static_preview=1");
      this.globe = null;
      this.currentSkin = "night";
      this.displayYear = 2026;
      this.yearOverrideMap = null;
    }

    _scoreForIso(iso) {
      if (this.yearOverrideMap && this.displayYear < 2026 && this.yearOverrideMap[iso] !== undefined) {
        return Number(this.yearOverrideMap[iso]);
      }
      const rec = this.riskMap[iso];
      return rec ? Number(rec.effective_realtime_risk_pct) : null;
    }

    setDisplayYear(year, yearScoreMap) {
      this.displayYear = Number(year || 2026);
      this.yearOverrideMap = this.displayYear < 2026 ? (yearScoreMap || null) : null;
      if (this.globe) {
        this.globe
          .polygonAltitude(this.globe.polygonAltitude())
          .polygonCapColor(this.globe.polygonCapColor())
          .polygonSideColor(this.globe.polygonSideColor());
      } else if (this.d3Fallback) {
        const self = this;
        d3.select(this.el).selectAll("svg g path")
          .attr("fill", (d) => threatColor(self._scoreForIso(d._iso3)));
      }
    }

    async init(dataset) {
      this.countries = dataset.countries || [];
      this.riskMap = {};
      for (const c of this.countries) this.riskMap[c.iso3] = c;

      const geo = await fetch("/static/web/data/countries.geojson").then((r) => r.json());
      this.features = (geo.features || []).filter((f) => {
        const iso = resolveIso3(f);
        return iso !== "ATA" && iso !== "ATF" && (f.properties?.ADMIN || "") !== "Antarctica";
      });
      for (const f of this.features) {
        f._iso3 = resolveIso3(f);
        if (window.d3 && d3.geoCentroid) {
          const ct = d3.geoCentroid(f);
          f._lat = Number.isFinite(ct[1]) ? ct[1] : 26.8;
          f._lng = Number.isFinite(ct[0]) ? ct[0] : 30.8;
        }
      }

      if (this._hasWebGL() && typeof window.Globe === "function") {
        this._mountGlobeGL(dataset);
      } else {
        this._mountD3Fallback();
      }
    }

    _hasWebGL() {
      try {
        const c = document.createElement("canvas");
        return !!(window.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl")));
      } catch (e) { return false; }
    }

    _mountGlobeGL(dataset) {
      const self = this;
      const w = this.el.clientWidth || window.innerWidth;
      const h = this.el.clientHeight || 680;

      const world = new window.Globe(this.el)
        .width(w)
        .height(h)
        .globeImageUrl(TEXTURES[this.currentSkin])
        .bumpImageUrl("/static/web/img/globe/earth-topology.png")
        .backgroundImageUrl("/static/web/img/globe/night-sky.png")
        .showAtmosphere(true)
        .atmosphereColor("#38BDF8")
        .atmosphereAltitude(0.20)
        .lineHoverPrecision(0)
        .polygonsData(this.features)
        .polygonGeoJsonGeometry((d) => d.geometry)
        .polygonAltitude((d) => {
          const pct = self._scoreForIso(d._iso3) || 0;
          if (d._iso3 === self.selectedIso) return 0.13;
          if (d === self.hoverFeature) return 0.11;
          return 0.015 + (pct / 100) * 0.055;
        })
        .polygonCapColor((d) => {
          if (d === self.hoverFeature) return "#38BDF8";
          return threatColor(self._scoreForIso(d._iso3));
        })
        .polygonSideColor((d) => {
          if (d._iso3 === self.selectedIso) return "rgba(255, 255, 255, 0.85)";
          const col = threatColor(self._scoreForIso(d._iso3));
          return col + "88";
        })
        .polygonStrokeColor((d) =>
          d._iso3 === self.selectedIso ? "#FFFFFF" : "rgba(255, 255, 255, 0.24)"
        )
        .polygonLabel((d) => {
          const rec = self.riskMap[d._iso3];
          const name = rec?.name || d.properties?.ADMIN || d._iso3;
          if (!rec) {
            return `<div style="background:rgba(13,17,23,0.9);backdrop-filter:blur(12px);padding:8px 12px;border-radius:10px;border:1px solid rgba(255,255,255,0.18);font-family:Inter,sans-serif;font-size:12px;"><b>${name}</b></div>`;
          }
          const score = self._scoreForIso(d._iso3);
          const col = threatColor(score);
          const yrTag = self.displayYear < 2026 ? `${self.displayYear}` : "2026 Live";
          const ar = window.ATLAS_CORE && window.ATLAS_CORE.lang === "ar";
          const badge = ar ? (rec.status_badge_ar || rec.status_badge_en || "") : (rec.status_badge_en || "");
          const gdpTxt = rec.current_gdp_pct != null && rec.predicted_gdp_pct != null
            ? (ar ? `النمو: ${rec.current_gdp_pct}% الآن → ${rec.predicted_gdp_pct}% متوقع` : `GDP: ${rec.current_gdp_pct}% now → ${rec.predicted_gdp_pct}% predicted`)
            : "";
          return `<div style="background:rgba(13,17,23,0.93);backdrop-filter:blur(14px);padding:10px 13px;border-radius:12px;border:1px solid ${col};font-family:Inter,sans-serif;font-size:12px;color:#F8FAFC;">
            <div style="font-weight:700;font-size:13px;">${name} · <span style="color:#7DD3FC;font-size:11px;">${yrTag}</span></div>
            <div style="margin-top:4px;">${ar ? "مستوى الضغط" : "Economic Pressure"}: <strong style="color:${col}">${score}%</strong></div>
            ${badge ? `<div style="color:#FDE68A;font-size:11px;margin-top:2px;">${badge}</div>` : ""}
            ${gdpTxt ? `<div style="color:#CBD5E1;font-size:11px;margin-top:2px;">${gdpTxt}</div>` : ""}
            <div style="color:#7DD3FC;font-size:11px;margin-top:4px;">${ar ? "اضغط لقراءة القصة وماذا تفعل" : "Click to read the story & what to do"}</div>
          </div>`;
        })
        .onPolygonHover((hoverD) => {
          self.hoverFeature = hoverD;
          world
            .polygonAltitude(world.polygonAltitude())
            .polygonCapColor(world.polygonCapColor());
        })
        .onPolygonClick((poly) => {
          if (poly && poly._iso3) self.focusCountry(poly._iso3, true);
        })
        .polygonsTransitionDuration(320)
        .arcsData(TRADE_ARCS)
        .arcColor("color")
        .arcDashLength(0.45)
        .arcDashGap(0.25)
        .arcDashAnimateTime(2600)
        .arcStroke(0.55)
        .arcAltitudeAutoScale(0.32)
        .ringsData((dataset.hotspots || []).slice(0, 12).map((c) => ({
          lat: c.lat, lng: c.lng, maxR: 4.5, propagationSpeed: 1.8, repeatPeriod: 1400, color: c.threat_color,
        })))
        .ringColor((d) => (t) => `rgba(239, 68, 68, ${Math.max(0, 1 - t).toFixed(2)})`)
        .ringMaxRadius("maxR")
        .ringPropagationSpeed("propagationSpeed")
        .ringRepeatPeriod("repeatPeriod");

      const ctrl = world.controls();
      ctrl.autoRotate = this.autoRotate;
      ctrl.autoRotateSpeed = 0.45;
      ctrl.enableDamping = true;
      ctrl.minDistance = 130;
      ctrl.maxDistance = 520;

      world.pointOfView({ lat: 24, lng: 30, altitude: 2.05 }, 0);
      this.globe = world;

      window.addEventListener("resize", () => {
        if (this.globe && this.el.clientWidth) {
          this.globe.width(this.el.clientWidth).height(this.el.clientHeight || 680);
        }
      });
    }

    _mountD3Fallback() {
      const self = this;
      const w = this.el.clientWidth || 960;
      const h = this.el.clientHeight || 680;
      const baseScale = Math.min(w, h) * 0.44;
      const proj = d3.geoOrthographic().scale(baseScale).translate([w / 2, h / 2]).rotate([-30, -24]).clipAngle(90);
      const path = d3.geoPath(proj);
      const svg = d3.select(this.el).append("svg").attr("width", "100%").attr("height", "100%").attr("viewBox", `0 0 ${w} ${h}`);
      svg.append("path").datum({ type: "Sphere" }).attr("fill", "#081426").attr("stroke", "#38BDF8").attr("stroke-opacity", 0.55);
      svg.append("path").datum(d3.geoGraticule10()).attr("fill", "none").attr("stroke", "rgba(125,211,252,0.12)");
      const paths = svg.append("g").selectAll("path").data(this.features).enter().append("path")
        .attr("fill", (d) => threatColor(self.riskMap[d._iso3]?.effective_realtime_risk_pct))
        .attr("stroke", (d) => (d._iso3 === self.selectedIso ? "#FFFFFF" : "#0B1220"))
        .attr("stroke-width", (d) => (d._iso3 === self.selectedIso ? 1.8 : 0.6))
        .style("cursor", "pointer")
        .on("click", (_, d) => { if (d._iso3) self.focusCountry(d._iso3, true); });
      const redraw = () => {
        svg.selectAll("path").attr("d", path);
        paths.attr("stroke", (d) => (d._iso3 === self.selectedIso ? "#FFFFFF" : "#0B1220"))
             .attr("stroke-width", (d) => (d._iso3 === self.selectedIso ? 2.0 : 0.6));
      };
      redraw();
      this.d3Fallback = { proj, redraw, baseScale };
    }

    setSkin(skin) {
      if (!TEXTURES[skin] || !this.globe) return;
      this.currentSkin = skin;
      this.globe.globeImageUrl(TEXTURES[skin]);
    }

    focusCountry(iso3, triggerCallback = true) {
      const iso = String(iso3 || "EGY").toUpperCase();
      this.selectedIso = iso;
      this.autoRotate = false;
      const rec = this.riskMap[iso];
      const poly = this.features.find((f) => f._iso3 === iso);
      let lat = (rec && rec.lat) || (poly && poly._lat) || 26.8;
      let lng = (rec && rec.lng) || (poly && poly._lng) || 30.8;
      if (lat === 0 && lng === 0 && poly) { lat = poly._lat; lng = poly._lng; }

      if (this.globe) {
        this.globe.controls().autoRotate = false;
        this.globe.pointOfView({ lat, lng, altitude: 1.05 }, 1050);
        this.globe
          .polygonAltitude(this.globe.polygonAltitude())
          .polygonStrokeColor(this.globe.polygonStrokeColor())
          .polygonSideColor(this.globe.polygonSideColor());
      } else if (this.d3Fallback) {
        const { proj, redraw, baseScale } = this.d3Fallback;
        proj.rotate([-lng, -lat]).scale(baseScale * 2.1);
        redraw();
      }
      if (triggerCallback && typeof this.onCountrySelect === "function") this.onCountrySelect(iso);
    }

    resetView() {
      this.autoRotate = true;
      if (this.globe) {
        this.globe.controls().autoRotate = true;
        this.globe.pointOfView({ lat: 24, lng: 30, altitude: 2.1 }, 950);
      } else if (this.d3Fallback) {
        this.d3Fallback.proj.scale(this.d3Fallback.baseScale);
        this.d3Fallback.redraw();
      }
    }

    toggleRotate() {
      this.autoRotate = !this.autoRotate;
      if (this.globe) this.globe.controls().autoRotate = this.autoRotate;
      return this.autoRotate;
    }
  }

  window.VasturianoAtlasGlobe = VasturianoAtlasGlobe;
})();
