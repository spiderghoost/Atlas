/**
 * ATLAS Interactive 3D World Globe Threat Heat Map (FR-15)
 * =========================================================
 * Renders all countries on an interactive 3D Earth sphere colored dynamically by
 * effective real-time crisis threat percentage (Green -> Amber -> Orange -> Red -> Crimson).
 * Clicking any country smoothly rotates & zooms the globe onto that country and triggers
 * the Country Intelligence inspection drawer.
 *
 * Primary Engine : Globe.gl (Three.js WebGL 3D Globe, bundled locally)
 * Fallback Engine: D3.js 3D Orthographic Globe (bundled locally) if WebGL is unavailable.
 */
(function () {
  function resolveIso3(feature) {
    const p = (feature && feature.properties) || {};
    const candidates = [p.ISO_A3, p.ISO_A3_EH, p.ADM0_A3, p.BRK_A3, p.SOV_A3];
    for (const c of candidates) {
      if (c && c !== "-99" && String(c).length === 3) return String(c).toUpperCase();
    }
    return "";
  }

  function threatColor(pct) {
    if (pct === null || pct === undefined || Number.isNaN(pct)) return "#1e293b";
    if (pct >= 80) return "#b91c1c";
    if (pct >= 65) return "#ef4444";
    if (pct >= 45) return "#f97316";
    if (pct >= 25) return "#f59e0b";
    return "#10b981";
  }

  function computeFeatureCentroid(feature) {
    if (window.d3 && window.d3.geoCentroid) {
      const c = window.d3.geoCentroid(feature);
      if (Array.isArray(c) && Number.isFinite(c[0]) && Number.isFinite(c[1])) {
        return { lng: c[0], lat: c[1] };
      }
    }
    return { lng: 31.2, lat: 26.8 };
  }

  class AtlasWorldGlobe {
    constructor(containerId, onSelectCountry) {
      this.container = document.getElementById(containerId);
      this.onSelectCountry = onSelectCountry;
      this.riskMap = {};
      this.countriesList = [];
      this.features = [];
      this.selectedIso3 = "EGY";
      this.autoRotate = !window.location.search.includes("static_preview=1");
      this.mode = "webgl";
      this.globe = null;
      this.d3State = null;
    }

    async init(globeDataset) {
      this.countriesList = globeDataset.countries || [];
      this.riskMap = {};
      for (const c of this.countriesList) {
        this.riskMap[c.iso3] = c;
      }

      const geoResp = await fetch("/static/web/data/countries.geojson");
      const geoJson = await geoResp.json();
      this.features = (geoJson.features || []).filter(
        (f) => resolveIso3(f) !== "ATA" && (f.properties?.ADMIN || "") !== "Antarctica"
      );

      // Enrich each GeoJSON polygon with its centroid & ISO3
      for (const f of this.features) {
        f._iso3 = resolveIso3(f);
        f._centroid = computeFeatureCentroid(f);
      }

      const canWebGL = this._hasWebGL() && typeof window.Globe === "function";
      if (canWebGL) {
        try {
          this._initWebGL(globeDataset);
          this.mode = "webgl";
          return;
        } catch (err) {
          console.warn("WebGL Globe init failed, switching to D3 3D Orthographic Globe:", err);
        }
      }
      this._initD3Globe();
      this.mode = "d3";
    }

    _hasWebGL() {
      try {
        const canvas = document.createElement("canvas");
        return !!(window.WebGLRenderingContext && (canvas.getContext("webgl2") || canvas.getContext("webgl")));
      } catch (e) {
        return false;
      }
    }

    _makeOceanTextureDataUrl() {
      const c = document.createElement("canvas");
      c.width = 512;
      c.height = 256;
      const ctx = c.getContext("2d");
      const grad = ctx.createLinearGradient(0, 0, 0, 256);
      grad.addColorStop(0, "#0a1936");
      grad.addColorStop(0.5, "#0d254c");
      grad.addColorStop(1, "#09152e");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, 512, 256);
      // Subtle latitude/longitude graticule lines for crisp 3D depth
      ctx.strokeStyle = "rgba(56, 189, 248, 0.10)";
      ctx.lineWidth = 1;
      for (let x = 0; x <= 512; x += 32) {
        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 256); ctx.stroke();
      }
      for (let y = 0; y <= 256; y += 32) {
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(512, y); ctx.stroke();
      }
      return c.toDataURL("image/png");
    }

    _initWebGL(globeDataset) {
      this.container.innerHTML = "";
      const w = this.container.clientWidth || 760;
      const h = this.container.clientHeight || 560;
      const self = this;

      const hotspots = (globeDataset.hotspots || []).slice(0, 14).map((c) => ({
        lat: c.lat,
        lng: c.lng,
        maxR: c.effective_realtime_risk_pct >= 80 ? 5.2 : 3.6,
        propagationSpeed: 1.6,
        repeatPeriod: 1500,
        color: c.threat_color,
      }));

      const g = window.Globe()(this.container)
        .width(w)
        .height(h)
        .backgroundColor("rgba(0,0,0,0)")
        .globeImageUrl(this._makeOceanTextureDataUrl())
        .showAtmosphere(true)
        .atmosphereColor("#38bdf8")
        .atmosphereAltitude(0.18)
        .polygonsData(this.features)
        .polygonGeoJsonGeometry((d) => d.geometry)
        .polygonCapColor((d) => {
          const rec = self.riskMap[d._iso3];
          const base = threatColor(rec ? rec.effective_realtime_risk_pct : null);
          return d._iso3 === self.selectedIso3 ? base : base + "e0";
        })
        .polygonSideColor((d) =>
          d._iso3 === self.selectedIso3 ? "rgba(250, 204, 21, 0.85)" : "rgba(15, 23, 42, 0.65)"
        )
        .polygonStrokeColor((d) =>
          d._iso3 === self.selectedIso3 ? "#fde047" : "rgba(148, 163, 184, 0.35)"
        )
        .polygonAltitude((d) => {
          const rec = self.riskMap[d._iso3];
          const pct = rec ? rec.effective_realtime_risk_pct : 0;
          if (d._iso3 === self.selectedIso3) return 0.068;
          return 0.012 + (pct / 100) * 0.032;
        })
        .polygonsTransitionDuration(450)
        .polygonLabel((d) => {
          const rec = self.riskMap[d._iso3];
          const nm = (rec && rec.name) || d.properties?.ADMIN || d._iso3;
          if (!rec) {
            return `<div style="background:#0f172a;padding:7px 10px;border-radius:8px;border:1px solid #334155;font-family:sans-serif;font-size:12px;">
              <strong>${nm}</strong><br/><span style="color:#94a3b8">No crisis score stored</span></div>`;
          }
          return `<div style="background:#0f172a;padding:8px 11px;border-radius:10px;border:1px solid ${rec.threat_color};font-family:sans-serif;font-size:12px;color:#f8fafc;">
            <div style="font-weight:800;font-size:13px;">${nm} (${rec.iso3})</div>
            <div style="margin-top:3px;">Threat: <strong style="color:${rec.threat_color};">${rec.effective_realtime_risk_pct}% (${rec.threat_band})</strong></div>
            <div style="color:#94a3b8;font-size:11px;">Structural ${rec.structural_macro_probability_pct}% + Geo +${rec.live_geopolitical_boost_pct}%</div>
            <div style="color:#38bdf8;font-size:11px;margin-top:3px;">Click to zoom &amp; inspect ↗</div>
          </div>`;
        })
        .onPolygonClick((poly) => {
          if (!poly) return;
          const iso = poly._iso3;
          if (iso) {
            self.focusCountry(iso, true);
          }
        })
        .ringsData(hotspots)
        .ringColor((d) => (t) => {
          const alpha = Math.max(0, 1 - t).toFixed(2);
          return d.color === "#b91c1c"
            ? `rgba(239, 68, 68, ${alpha})`
            : `rgba(249, 115, 22, ${alpha})`;
        })
        .ringMaxRadius("maxR")
        .ringPropagationSpeed("propagationSpeed")
        .ringRepeatPeriod("repeatPeriod");

      const controls = g.controls();
      controls.autoRotate = this.autoRotate;
      controls.autoRotateSpeed = 0.55;
      controls.enableDamping = true;
      controls.minDistance = 135;
      controls.maxDistance = 480;

      // Focus initially over MENA / Europe / Africa with Egypt visible
      g.pointOfView({ lat: 24, lng: 28, altitude: 2.15 }, 0);
      this.globe = g;

      window.addEventListener("resize", () => {
        if (this.globe && this.container.clientWidth > 0) {
          this.globe.width(this.container.clientWidth).height(this.container.clientHeight || 560);
        }
      });
    }

    _initD3Globe() {
      const self = this;
      this.container.innerHTML = "";
      const w = this.container.clientWidth || 760;
      const h = this.container.clientHeight || 560;
      const baseScale = Math.min(w, h) * 0.43;

      const projection = d3.geoOrthographic()
        .scale(baseScale)
        .translate([w / 2, h / 2])
        .rotate([-28, -24])
        .clipAngle(90);

      const path = d3.geoPath(projection);
      const svg = d3.select(this.container)
        .append("svg")
        .attr("width", "100%")
        .attr("height", "100%")
        .attr("viewBox", `0 0 ${w} ${h}`);

      const defs = svg.append("defs");
      const oceanGrad = defs.append("radialGradient").attr("id", "atlasOceanGrad").attr("cx", "40%").attr("cy", "35%");
      oceanGrad.append("stop").attr("offset", "0%").attr("stop-color", "#143466");
      oceanGrad.append("stop").attr("offset", "100%").attr("stop-color", "#061126");

      const sphere = svg.append("path")
        .datum({ type: "Sphere" })
        .attr("fill", "url(#atlasOceanGrad)")
        .attr("stroke", "#38bdf8")
        .attr("stroke-opacity", 0.5)
        .attr("stroke-width", 1.8);

      const graticule = svg.append("path")
        .datum(d3.geoGraticule10())
        .attr("fill", "none")
        .attr("stroke", "rgba(56,189,248,0.14)")
        .attr("stroke-width", 0.7);

      const tooltip = document.getElementById("globe-tooltip");

      const landPaths = svg.append("g")
        .selectAll("path")
        .data(this.features)
        .enter()
        .append("path")
        .attr("fill", (d) => threatColor(self.riskMap[d._iso3]?.effective_realtime_risk_pct))
        .attr("stroke", (d) => (d._iso3 === self.selectedIso3 ? "#fde047" : "rgba(15,23,42,0.75)"))
        .attr("stroke-width", (d) => (d._iso3 === self.selectedIso3 ? 2.0 : 0.7))
        .style("cursor", "pointer")
        .on("mousemove", (event, d) => {
          if (!tooltip) return;
          const rec = self.riskMap[d._iso3];
          const nm = (rec && rec.name) || d.properties?.ADMIN || d._iso3;
          tooltip.style.display = "block";
          const rect = self.container.getBoundingClientRect();
          tooltip.style.left = `${Math.min(rect.width - 230, event.clientX - rect.left + 14)}px`;
          tooltip.style.top = `${Math.max(10, event.clientY - rect.top - 10)}px`;
          tooltip.innerHTML = rec
            ? `<strong>${nm} (${rec.iso3})</strong><br/>Threat: <strong style="color:${rec.threat_color}">${rec.effective_realtime_risk_pct}% (${rec.threat_band})</strong><br/><span style="color:#94a3b8">Click to zoom in</span>`
            : `<strong>${nm}</strong><br/><span style="color:#94a3b8">No data</span>`;
        })
        .on("mouseleave", () => {
          if (tooltip) tooltip.style.display = "none";
        })
        .on("click", (_, d) => {
          if (d._iso3) self.focusCountry(d._iso3, true);
        });

      const redraw = () => {
        sphere.attr("d", path);
        graticule.attr("d", path);
        landPaths
          .attr("d", path)
          .attr("stroke", (d) => (d._iso3 === self.selectedIso3 ? "#fde047" : "rgba(15,23,42,0.75)"))
          .attr("stroke-width", (d) => (d._iso3 === self.selectedIso3 ? 2.2 : 0.7));
      };
      redraw();

      // Drag to rotate + scroll to zoom
      svg.call(
        d3.drag().on("drag", (event) => {
          self.autoRotate = false;
          const r = projection.rotate();
          const k = 75 / projection.scale();
          projection.rotate([r[0] + event.dx * k, Math.max(-70, Math.min(70, r[1] - event.dy * k))]);
          redraw();
        })
      );
      svg.on("wheel", (event) => {
        event.preventDefault();
        const factor = event.deltaY < 0 ? 1.12 : 0.89;
        projection.scale(Math.max(baseScale * 0.75, Math.min(baseScale * 3.8, projection.scale() * factor)));
        redraw();
      });

      let timer = null;
      if (!window.location.search.includes("static_preview=1")) {
        timer = d3.timer(() => {
          if (self.autoRotate) {
            const r = projection.rotate();
            projection.rotate([r[0] + 0.16, r[1]]);
            redraw();
          }
        });
      }

      this.d3State = { projection, path, redraw, baseScale, timer };
    }

    focusCountry(iso3, notifyCallback = true) {
      const iso = String(iso3 || "").toUpperCase();
      this.selectedIso3 = iso;
      this.autoRotate = false;

      const rec = this.riskMap[iso];
      const poly = this.features.find((f) => f._iso3 === iso);
      let lat = rec && rec.lat ? rec.lat : poly ? poly._centroid.lat : 26.8;
      let lng = rec && rec.lng ? rec.lng : poly ? poly._centroid.lng : 30.8;
      if (lat === 0 && lng === 0 && poly) {
        lat = poly._centroid.lat;
        lng = poly._centroid.lng;
      }

      if (this.mode === "webgl" && this.globe) {
        this.globe.controls().autoRotate = false;
        this.globe.pointOfView({ lat, lng, altitude: 1.02 }, 1050);
        // Trigger polygon altitude/color/stroke re-evaluation to pop selected country!
        this.globe
          .polygonAltitude(this.globe.polygonAltitude())
          .polygonStrokeColor(this.globe.polygonStrokeColor())
          .polygonSideColor(this.globe.polygonSideColor());
      } else if (this.d3State) {
        const { projection, redraw, baseScale } = this.d3State;
        const r0 = projection.rotate();
        const r1 = [-lng, -lat];
        const s0 = projection.scale();
        const s1 = baseScale * 2.25;
        const interpR = d3.interpolate(r0, r1);
        const interpS = d3.interpolateNumber(s0, s1);
        d3.transition()
          .duration(950)
          .tween("zoomCountry", () => (t) => {
            projection.rotate(interpR(t)).scale(interpS(t));
            redraw();
          });
      }

      if (notifyCallback && typeof this.onSelectCountry === "function") {
        this.onSelectCountry(iso);
      }
    }

    resetView() {
      this.autoRotate = true;
      if (this.mode === "webgl" && this.globe) {
        this.globe.controls().autoRotate = true;
        this.globe.pointOfView({ lat: 24, lng: 28, altitude: 2.25 }, 900);
      } else if (this.d3State) {
        const { projection, redraw, baseScale } = this.d3State;
        const s0 = projection.scale();
        d3.transition()
          .duration(750)
          .tween("resetGlobe", () => (t) => {
            projection.scale(d3.interpolateNumber(s0, baseScale)(t));
            redraw();
          });
      }
    }

    toggleAutoRotate() {
      this.autoRotate = !this.autoRotate;
      if (this.mode === "webgl" && this.globe) {
        this.globe.controls().autoRotate = this.autoRotate;
      }
      return this.autoRotate;
    }

    switchRenderer() {
      if (this.mode === "webgl") {
        this.globe = null;
        this._initD3Globe();
        this.mode = "d3";
      } else if (this._hasWebGL() && typeof window.Globe === "function") {
        if (this.d3State && this.d3State.timer) this.d3State.timer.stop();
        this._initWebGL({ hotspots: this.countriesList.filter((c) => c.effective_realtime_risk_pct >= 60) });
        this.mode = "webgl";
      }
      return this.mode;
    }
  }

  window.AtlasWorldGlobe = AtlasWorldGlobe;
})();
