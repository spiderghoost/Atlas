/**
 * ATLAS — Ultra-Glossy Wet Black Oil 3D Sculpture (Landing Hero Module)
 * =====================================================================
 * Implements the user's upgraded HDR dark-room softbox envMap, pure jet-black
 * dielectric liquid oil material (metalness=0, ior=1.68, clearcoat=1), procedural
 * liquid-ripple normal map, clinging surface oil beads, domed floor droplets with
 * elastic impact wobble, soft studio contact shadow, and continuous Viscous Oil Drips
 * with an Auto-Rotate toggle.
 */
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

export function mountAtlasOilSculpture(containerId) {
  const container = document.getElementById(containerId);
  if (!container) return;

  const scene = new THREE.Scene();
  const getSize = () => ({
    w: Math.max(240, container.clientWidth || 680),
    h: Math.max(240, container.clientHeight || 520),
  });
  const initSz = getSize();

  const renderer = new THREE.WebGLRenderer({
    antialias: true,
    powerPreference: 'high-performance',
    preserveDrawingBuffer: true,
  });
  renderer.setSize(initSz.w, initSz.h);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.domElement.style.display = 'block';
  renderer.domElement.style.width = '100%';
  renderer.domElement.style.height = '100%';
  container.innerHTML = '';
  container.appendChild(renderer.domElement);

  const camera = new THREE.PerspectiveCamera(36, initSz.w / initSz.h, 0.1, 100);
  const applyResponsiveCamera = (sz) => {
    const aspect = sz.w / Math.max(1, sz.h);
    const zDist = aspect < 1.05 ? 14.2 : aspect < 1.3 ? 12.6 : 11.4;
    camera.position.set(0.35, 3.6, zDist);
  };
  applyResponsiveCamera(initSz);

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 2.95, 0);
  controls.enableDamping = true;
  controls.dampingFactor = 0.055;
  controls.enableZoom = false; // Keep page scrolling smooth; drag orbits smoothly
  controls.minDistance = 4.5;
  controls.maxDistance = 20;
  controls.maxPolarAngle = Math.PI * 0.505;
  controls.autoRotate = !window.location.search.includes('static_preview=1');
  controls.autoRotateSpeed = 1.1;
  controls.update();

  // High-contrast HDR studio environment map for deep jet-black + crisp white gloss
  function createLiquidOilEnvMap() {
    const pmrem = new THREE.PMREMGenerator(renderer);
    const envScene = new THREE.Scene();
    envScene.background = new THREE.Color(0x020203);

    const addSoftbox = (r, g, b, w, h, pos, rot) => {
      const mat = new THREE.MeshBasicMaterial({
        color: new THREE.Color(r, g, b),
        toneMapped: false,
        side: THREE.DoubleSide,
      });
      const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
      mesh.position.set(...pos);
      mesh.rotation.set(...rot);
      envScene.add(mesh);
    };

    addSoftbox(11.0, 10.8, 10.5, 11, 8, [-4, 11, 7], [Math.PI * 0.34, -0.25, 0]);
    addSoftbox(8.5, 8.7, 9.2, 6, 12, [11, 7, 6], [0.25, -Math.PI * 0.35, 0]);
    addSoftbox(6.5, 6.4, 6.2, 3.2, 14, [-13, 3.5, 2], [0, Math.PI * 0.48, 0]);
    addSoftbox(9.5, 9.5, 9.5, 14, 3.2, [0, 10, -11], [0.45, 0, 0]);
    addSoftbox(3.2, 3.1, 3.0, 5, 3, [6, 1.5, 12], [0, -0.45, 0]);
    addSoftbox(0.32, 0.31, 0.29, 34, 34, [0, -9, 0], [-Math.PI / 2, 0, 0]);

    const envRT = pmrem.fromScene(envScene, 0.018);
    pmrem.dispose();
    return envRT.texture;
  }

  scene.environment = createLiquidOilEnvMap();

  // Seamless procedural liquid-ripple normal map
  function createLiquidNormalMap(size = 256) {
    const heights = new Float32Array(size * size);
    const tau = Math.PI * 2;
    for (let y = 0; y < size; y++) {
      const v = y / size;
      for (let x = 0; x < size; x++) {
        const u = x / size;
        heights[y * size + x] =
          Math.sin(tau * (u * 2 + v * 1)) * 0.38 +
          Math.cos(tau * (u * 1 - v * 3) + 1.1) * 0.28 +
          Math.sin(tau * (u * 3 + v * 2) + 2.4) * 0.18 +
          Math.cos(tau * (u * 4 - v * 2) + 0.5) * 0.10 +
          Math.sin(tau * (v * 5 + u * 1)) * 0.06;
      }
    }

    const data = new Uint8Array(size * size * 4);
    const strength = 1.35;
    for (let y = 0; y < size; y++) {
      const ym = (y - 1 + size) % size;
      const yp = (y + 1) % size;
      for (let x = 0; x < size; x++) {
        const xm = (x - 1 + size) % size;
        const xp = (x + 1) % size;
        const dx = (heights[y * size + xp] - heights[y * size + xm]) * strength;
        const dy = (heights[yp * size + x] - heights[ym * size + x]) * strength;
        const dz = 1.0;
        const len = Math.hypot(dx, dy, dz);
        const i = (y * size + x) * 4;
        data[i]     = Math.round(((-dx / len) * 0.5 + 0.5) * 255);
        data[i + 1] = Math.round(((-dy / len) * 0.5 + 0.5) * 255);
        data[i + 2] = Math.round((( dz / len) * 0.5 + 0.5) * 255);
        data[i + 3] = 255;
      }
    }

    const tex = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(0.32, 0.32);
    tex.needsUpdate = true;
    return tex;
  }

  const liquidNormalMap = createLiquidNormalMap(256);

  // Warm Neutral Studio Backdrop matching landing cyclorama seamlessly
  scene.background = new THREE.Color(0xd5d1ca);
  scene.fog = new THREE.Fog(0xd5d1ca, 15, 36);

  const floorMat = new THREE.MeshStandardMaterial({
    color: 0xcfcac2,
    roughness: 0.96,
    metalness: 0.0,
    envMapIntensity: 0.05,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 80), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  // Soft studio ambient-occlusion contact shadow
  function createSoftShadowTex() {
    const c = document.createElement('canvas');
    c.width = 256; c.height = 256;
    const ctx = c.getContext('2d');
    const grad = ctx.createRadialGradient(128, 128, 12, 128, 128, 124);
    grad.addColorStop(0.0, 'rgba(0, 0, 0, 0.28)');
    grad.addColorStop(0.45, 'rgba(0, 0, 0, 0.12)');
    grad.addColorStop(1.0, 'rgba(0, 0, 0, 0.0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 256, 256);
    return new THREE.CanvasTexture(c);
  }

  const softShadowMesh = new THREE.Mesh(
    new THREE.PlaneGeometry(6.8, 3.6),
    new THREE.MeshBasicMaterial({ map: createSoftShadowTex(), transparent: true, depthWrite: false })
  );
  softShadowMesh.rotation.x = -Math.PI / 2;
  softShadowMesh.position.set(0.15, 0.004, -0.15);
  scene.add(softShadowMesh);

  const keyLight = new THREE.DirectionalLight(0xfffdf8, 2.2);
  keyLight.position.set(-3.2, 11.0, 7.2);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(2048, 2048);
  keyLight.shadow.camera.near = 2;
  keyLight.shadow.camera.far = 26;
  keyLight.shadow.camera.left = -5.5;
  keyLight.shadow.camera.right = 5.5;
  keyLight.shadow.camera.top = 8.0;
  keyLight.shadow.camera.bottom = -1.5;
  keyLight.shadow.bias = -0.0004;
  keyLight.shadow.radius = 5.5;
  scene.add(keyLight);

  const specLight = new THREE.DirectionalLight(0xffffff, 1.5);
  specLight.position.set(6.5, 8.5, 5.0);
  scene.add(specLight);

  const hemiLight = new THREE.HemisphereLight(0xfaf8f5, 0xbab4aa, 0.55);
  scene.add(hemiLight);

  // Ultra-glossy wet jet-black oil materials
  const oilMaterial = new THREE.MeshPhysicalMaterial({
    color: 0x000000,
    metalness: 0.0,
    roughness: 0.022,
    ior: 1.68,
    specularIntensity: 1.0,
    specularColor: new THREE.Color(0xffffff),
    clearcoat: 1.0,
    clearcoatRoughness: 0.012,
    clearcoatNormalMap: liquidNormalMap,
    clearcoatNormalScale: new THREE.Vector2(0.085, 0.085),
    normalMap: liquidNormalMap,
    normalScale: new THREE.Vector2(0.04, 0.04),
    envMapIntensity: 1.55,
  });

  const pureDropMaterial = new THREE.MeshPhysicalMaterial({
    color: 0x000000,
    metalness: 0.0,
    roughness: 0.015,
    ior: 1.72,
    specularIntensity: 1.0,
    specularColor: new THREE.Color(0xffffff),
    clearcoat: 1.0,
    clearcoatRoughness: 0.008,
    envMapIntensity: 1.65,
  });

  function createRibbonShape(points, halfWidth) {
    const leftPts = [];
    const rightPts = [];
    for (let i = 0; i < points.length; i++) {
      const prev = points[Math.max(0, i - 1)];
      const next = points[Math.min(points.length - 1, i + 1)];
      const tx = next.x - prev.x;
      const ty = next.y - prev.y;
      const len = Math.hypot(tx, ty) || 1;
      const nx = -ty / len;
      const ny = tx / len;
      leftPts.push(new THREE.Vector2(points[i].x + nx * halfWidth, points[i].y + ny * halfWidth));
      rightPts.push(new THREE.Vector2(points[i].x - nx * halfWidth, points[i].y - ny * halfWidth));
    }
    const shape = new THREE.Shape();
    shape.moveTo(leftPts[0].x, leftPts[0].y);
    for (let i = 1; i < leftPts.length; i++) shape.lineTo(leftPts[i].x, leftPts[i].y);
    for (let i = rightPts.length - 1; i >= 0; i--) shape.lineTo(rightPts[i].x, rightPts[i].y);
    shape.closePath();
    return shape;
  }

  const sculptureGroup = new THREE.Group();
  scene.add(sculptureGroup);

  // Top Globe Symbol (Rounded Wet Bevels)
  function buildGlobe() {
    const globeGroup = new THREE.Group();
    const R = 1.56;
    const stroke = 0.175;
    const extrudeOpts = {
      depth: 0.48,
      bevelEnabled: true,
      bevelThickness: 0.075,
      bevelSize: 0.05,
      bevelSegments: 8,
      curveSegments: 48,
    };

    const addExtruded = (shape, zOff = 0) => {
      const geo = new THREE.ExtrudeGeometry(shape, extrudeOpts);
      geo.center();
      const mesh = new THREE.Mesh(geo, oilMaterial);
      mesh.position.z = zOff;
      mesh.castShadow = true; mesh.receiveShadow = true;
      return mesh;
    };

    const ringShape = new THREE.Shape();
    ringShape.absarc(0, 0, R, 0, Math.PI * 2, false);
    const innerHole = new THREE.Path();
    innerHole.absarc(0, 0, R - stroke, 0, Math.PI * 2, true);
    ringShape.holes.push(innerHole);
    globeGroup.add(addExtruded(ringShape, 0));

    const vBar = new THREE.Shape();
    const hw = stroke * 0.45;
    const hLen = R - stroke * 0.45;
    vBar.moveTo(-hw, -hLen); vBar.lineTo(hw, -hLen); vBar.lineTo(hw, hLen); vBar.lineTo(-hw, hLen); vBar.closePath();
    globeGroup.add(addExtruded(vBar, -0.002));

    const hBar = new THREE.Shape();
    hBar.moveTo(-hLen, -hw); hBar.lineTo(hLen, -hw); hBar.lineTo(hLen, hw); hBar.lineTo(-hLen, hw); hBar.closePath();
    globeGroup.add(addExtruded(hBar, -0.004));

    for (const side of [-1, 1]) {
      const pts = [];
      for (let i = 0; i <= 36; i++) {
        const t = -Math.PI / 2 + (i / 36) * Math.PI;
        pts.push(new THREE.Vector2(side * 0.80 * Math.cos(t), hLen * Math.sin(t)));
      }
      const geo = new THREE.ExtrudeGeometry(createRibbonShape(pts, hw), extrudeOpts);
      geo.translate(0, 0, -extrudeOpts.depth / 2);
      const mesh = new THREE.Mesh(geo, oilMaterial);
      mesh.position.z = -0.006;
      mesh.castShadow = true; mesh.receiveShadow = true;
      globeGroup.add(mesh);
    }

    for (const sign of [1, -1]) {
      const curve = new THREE.QuadraticBezierCurve(
        new THREE.Vector2(-1.31, sign * 0.72),
        new THREE.Vector2(0, sign * 0.28),
        new THREE.Vector2(1.31, sign * 0.72)
      );
      const geo = new THREE.ExtrudeGeometry(createRibbonShape(curve.getPoints(36), hw), extrudeOpts);
      geo.translate(0, 0, -extrudeOpts.depth / 2);
      const mesh = new THREE.Mesh(geo, oilMaterial);
      mesh.position.z = -0.008;
      mesh.castShadow = true; mesh.receiveShadow = true;
      globeGroup.add(mesh);
    }

    globeGroup.position.set(0, 4.72, -0.06);
    return globeGroup;
  }

  sculptureGroup.add(buildGlobe());

  // Atlas Cradling Arms + Stylized "A" + Organic Clinging Wet Oil Beads
  const beadGeo = new THREE.SphereGeometry(1, 24, 18);

  function buildAtlasEmblem() {
    const emblem = new THREE.Group();
    const bodyExtrude = {
      depth: 0.54, bevelEnabled: true, bevelThickness: 0.09,
      bevelSize: 0.062, bevelSegments: 8, curveSegments: 32,
    };

    const s = new THREE.Shape();
    s.moveTo(-1.86, 4.46);
    s.lineTo(-1.62, 4.46);
    s.quadraticCurveTo(-1.42, 3.62, -0.58, 3.24);
    s.lineTo(0.0, 4.48);
    s.lineTo(0.58, 3.24);
    s.quadraticCurveTo(1.42, 3.62, 1.62, 4.46);
    s.lineTo(1.86, 4.46);
    s.lineTo(1.82, 3.70);
    s.quadraticCurveTo(1.62, 3.24, 1.18, 2.86);
    s.lineTo(1.84, 1.98);
    s.quadraticCurveTo(1.86, 1.84, 1.68, 1.84);
    s.lineTo(0.92, 1.86);
    s.quadraticCurveTo(0.58, 2.28, 0.22, 2.55);
    s.quadraticCurveTo(0.0, 2.66, -0.22, 2.55);
    s.quadraticCurveTo(-0.58, 2.28, -0.92, 1.86);
    s.lineTo(-1.72, 1.84);
    s.quadraticCurveTo(-1.90, 1.84, -1.86, 1.98);
    s.lineTo(-1.18, 2.86);
    s.quadraticCurveTo(-1.62, 3.24, -1.82, 3.70);
    s.closePath();

    const aHole = new THREE.Path();
    aHole.moveTo(0.0, 3.78);
    aHole.lineTo(-0.34, 3.04);
    aHole.lineTo(0.34, 3.04);
    aHole.closePath();
    s.holes.push(aHole);

    const mainGeo = new THREE.ExtrudeGeometry(s, bodyExtrude);
    mainGeo.translate(0, 0, -bodyExtrude.depth / 2);
    const mainMesh = new THREE.Mesh(mainGeo, oilMaterial);
    mainMesh.castShadow = true; mainMesh.receiveShadow = true;
    emblem.add(mainMesh);

    const slashExtrude = { depth: 0.66, bevelEnabled: true, bevelThickness: 0.075, bevelSize: 0.052, bevelSegments: 7 };
    const slashPts = [new THREE.Vector2(-1.18, 2.02), new THREE.Vector2(-0.20, 2.62), new THREE.Vector2(1.06, 3.26)];
    const slashGeo = new THREE.ExtrudeGeometry(createRibbonShape(slashPts, 0.145), slashExtrude);
    slashGeo.translate(0, 0, -slashExtrude.depth / 2 + 0.03);
    const slashMesh = new THREE.Mesh(slashGeo, oilMaterial);
    slashMesh.castShadow = true; slashMesh.receiveShadow = true;
    emblem.add(slashMesh);

    const chevExtrude = { depth: 0.63, bevelEnabled: true, bevelThickness: 0.07, bevelSize: 0.048, bevelSegments: 7 };
    const leftLegPts = [new THREE.Vector2(-1.26, 2.05), new THREE.Vector2(-0.62, 3.08), new THREE.Vector2(0.0, 4.38)];
    const rightLegPts = [new THREE.Vector2(0.0, 4.38), new THREE.Vector2(0.62, 3.08), new THREE.Vector2(1.24, 2.08)];
    for (const pts of [leftLegPts, rightLegPts]) {
      const geo = new THREE.ExtrudeGeometry(createRibbonShape(pts, 0.13), chevExtrude);
      geo.translate(0, 0, -chevExtrude.depth / 2 + 0.02);
      const mesh = new THREE.Mesh(geo, oilMaterial);
      mesh.castShadow = true; mesh.receiveShadow = true;
      emblem.add(mesh);
    }

    const addStaticOoze = (x, y, z, rTop, rBot, len) => {
      const pts = [];
      for (let i = 0; i <= 18; i++) {
        const t = i / 18;
        let r;
        if (t < 0.45) r = THREE.MathUtils.lerp(rTop, rTop * 0.48, t / 0.45);
        else if (t < 0.82) r = THREE.MathUtils.lerp(rTop * 0.48, rBot, Math.sin(((t - 0.45) / 0.37) * Math.PI * 0.5));
        else r = rBot * Math.cos(((t - 0.82) / 0.18) * Math.PI * 0.5);
        pts.push(new THREE.Vector2(Math.max(0.001, r), -t * len));
      }
      const mesh = new THREE.Mesh(new THREE.LatheGeometry(pts, 22), pureDropMaterial);
      mesh.position.set(x, y, z);
      mesh.castShadow = true;
      emblem.add(mesh);
    };

    addStaticOoze(-1.56, 3.44, 0.10, 0.13, 0.11, 0.48);
    addStaticOoze(-0.02, 3.55, 0.08, 0.11, 0.095, 0.46);
    addStaticOoze(-0.78, 3.16, 0.24, 0.085, 0.075, 0.40);
    addStaticOoze(0.86, 3.18, 0.22, 0.08, 0.07, 0.30);
    addStaticOoze(-0.56, 2.22, -0.04, 0.09, 0.08, 0.36);

    const surfaceBeads = [
      [-1.38, 3.45, 0.34, 0.10, 0.15, 0.07],
      [-0.36, 3.92, 0.35, 0.08, 0.13, 0.06],
      [ 0.46, 3.40, 0.36, 0.09, 0.14, 0.07],
      [-1.34, 2.38, 0.35, 0.11, 0.16, 0.08],
      [ 1.32, 2.32, 0.34, 0.10, 0.15, 0.07],
      [-0.58, 2.58, 0.39, 0.09, 0.11, 0.06],
      [ 0.62, 3.06, 0.39, 0.08, 0.12, 0.06],
      [ 0.02, 4.18, 0.36, 0.07, 0.12, 0.06],
      [-0.86, 5.78, 0.24, 0.09, 0.13, 0.07],
      [ 0.92, 5.56, 0.24, 0.08, 0.12, 0.06],
      [-1.36, 4.92, 0.24, 0.08, 0.14, 0.06],
    ];
    for (const [x, y, z, sx, sy, sz] of surfaceBeads) {
      const b = new THREE.Mesh(beadGeo, pureDropMaterial);
      b.position.set(x, y, z);
      b.scale.set(sx, sy, sz);
      b.castShadow = true;
      emblem.add(b);
    }

    return emblem;
  }

  sculptureGroup.add(buildAtlasEmblem());

  // 3D Extruded "ATLAS" Typography
  function buildAtlasText() {
    const textGroup = new THREE.Group();
    const H = 0.88;
    const extrudeOpts = {
      depth: 0.23, bevelEnabled: true, bevelThickness: 0.042,
      bevelSize: 0.03, bevelSegments: 6, curveSegments: 24,
    };

    const makeMesh = (shape, xPos) => {
      const geo = new THREE.ExtrudeGeometry(shape, extrudeOpts);
      geo.translate(0, 0, -extrudeOpts.depth / 2);
      const mesh = new THREE.Mesh(geo, oilMaterial);
      mesh.position.set(xPos, 0.03, 0.06);
      mesh.castShadow = true; mesh.receiveShadow = true;
      return mesh;
    };

    const makeA = () => {
      const sh = new THREE.Shape();
      sh.moveTo(-0.44, 0); sh.lineTo(-0.23, 0); sh.lineTo(-0.15, 0.20); sh.lineTo(0.15, 0.20);
      sh.lineTo(0.23, 0); sh.lineTo(0.44, 0); sh.lineTo(0.105, H); sh.lineTo(-0.105, H); sh.closePath();
      const hole = new THREE.Path();
      hole.moveTo(-0.095, 0.35); hole.lineTo(0.0, 0.64); hole.lineTo(0.095, 0.35); hole.closePath();
      sh.holes.push(hole);
      return sh;
    };
    const makeT = () => {
      const sh = new THREE.Shape();
      sh.moveTo(-0.10, 0); sh.lineTo(0.10, 0); sh.lineTo(0.10, H - 0.17); sh.lineTo(0.39, H - 0.17);
      sh.lineTo(0.39, H); sh.lineTo(-0.39, H); sh.lineTo(-0.39, H - 0.17); sh.lineTo(-0.10, H - 0.17); sh.closePath();
      return sh;
    };
    const makeL = () => {
      const sh = new THREE.Shape();
      sh.moveTo(-0.30, 0); sh.lineTo(0.31, 0); sh.lineTo(0.31, 0.175);
      sh.lineTo(-0.10, 0.175); sh.lineTo(-0.10, H); sh.lineTo(-0.30, H); sh.closePath();
      return sh;
    };
    const makeS = () => {
      const c1 = new THREE.CubicBezierCurve(new THREE.Vector2(0.27, 0.72), new THREE.Vector2(0.16, 0.85), new THREE.Vector2(-0.23, 0.84), new THREE.Vector2(-0.23, 0.64));
      const c2 = new THREE.CubicBezierCurve(new THREE.Vector2(-0.23, 0.64), new THREE.Vector2(-0.23, 0.49), new THREE.Vector2(0.26, 0.45), new THREE.Vector2(0.26, 0.25));
      const c3 = new THREE.CubicBezierCurve(new THREE.Vector2(0.26, 0.25), new THREE.Vector2(0.26, 0.04), new THREE.Vector2(-0.14, 0.03), new THREE.Vector2(-0.29, 0.16));
      return createRibbonShape([...c1.getPoints(22), ...c2.getPoints(22).slice(1), ...c3.getPoints(22).slice(1)], 0.09);
    };

    textGroup.add(makeMesh(makeA(), -1.72));
    textGroup.add(makeMesh(makeT(), -0.82));
    textGroup.add(makeMesh(makeL(), -0.02));
    textGroup.add(makeMesh(makeA(),  0.80));
    textGroup.add(makeMesh(makeS(),  1.66));
    return textGroup;
  }

  sculptureGroup.add(buildAtlasText());

  // Continuous Viscous Oil Drips & 3D Domed Floor Droplets
  class ViscousDripEmitter {
    constructor(config) {
      this.origin = new THREE.Vector3(...config.origin);
      this.baseRadius = config.baseRadius;
      this.dropRadius = config.dropRadius;
      this.minLength = config.minLength;
      this.maxLength = config.maxLength;
      this.cycleDuration = config.cycleDuration;
      this.phase = config.initialPhase || 0;
      this.staticLen = config.staticLen || (config.maxLength * 0.72);
      this.recoil = 0;

      this.rings = 26;
      this.segs = 22;
      this.geometry = this._createGeometry();
      this.mesh = new THREE.Mesh(this.geometry, pureDropMaterial);
      this.mesh.position.copy(this.origin);
      this.mesh.castShadow = true;
      this.mesh.receiveShadow = true;
      sculptureGroup.add(this.mesh);
    }

    _createGeometry() {
      const vertCount = (this.rings + 1) * (this.segs + 1);
      const positions = new Float32Array(vertCount * 3);
      const indices = [];
      for (let r = 0; r < this.rings; r++) {
        for (let s = 0; s < this.segs; s++) {
          const a = r * (this.segs + 1) + s;
          const b = a + this.segs + 1;
          indices.push(a, b, a + 1);
          indices.push(b, b + 1, a + 1);
        }
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
      geo.setIndex(indices);
      return geo;
    }

    updateShape(length, bulbScale, pinchFactor) {
      const pos = this.geometry.attributes.position.array;
      let idx = 0;
      for (let r = 0; r <= this.rings; r++) {
        const v = r / this.rings;
        const y = -v * length;
        let radius;
        if (v < 0.12) {
          radius = THREE.MathUtils.lerp(this.baseRadius * 1.15, this.baseRadius * 0.72, v / 0.12);
        } else if (v < 0.70) {
          const u = (v - 0.12) / 0.58;
          const neckMin = this.dropRadius * THREE.MathUtils.lerp(0.52, 0.13, pinchFactor);
          const curve = Math.sin(u * Math.PI);
          radius = THREE.MathUtils.lerp(this.baseRadius * 0.72, this.dropRadius * bulbScale * 0.78, u);
          radius = THREE.MathUtils.lerp(radius, neckMin, curve * (0.45 + 0.55 * pinchFactor));
        } else {
          const u = (v - 0.70) / 0.30;
          const angle = (u - 0.32) / 0.68 * (Math.PI * 0.5);
          if (u < 0.32) {
            radius = THREE.MathUtils.lerp(this.dropRadius * bulbScale * 0.78, this.dropRadius * bulbScale, Math.sin((u / 0.32) * Math.PI * 0.5));
          } else {
            radius = Math.max(0.0005, this.dropRadius * bulbScale * Math.cos(angle));
          }
        }
        for (let s = 0; s <= this.segs; s++) {
          const theta = (s / this.segs) * Math.PI * 2;
          pos[idx++] = Math.cos(theta) * radius;
          pos[idx++] = y;
          pos[idx++] = Math.sin(theta) * radius;
        }
      }
      this.geometry.attributes.position.needsUpdate = true;
      this.geometry.computeVertexNormals();
    }

    update(dt, isStaticPreview, onSpawnDrop) {
      if (isStaticPreview) {
        this.updateShape(this.staticLen, 0.94, 0.42);
        return;
      }
      this.phase += dt / this.cycleDuration;
      if (this.phase >= 1.0) {
        this.phase -= 1.0;
        this.recoil = 1.0;
        const spawnY = this.origin.y - this.maxLength + this.dropRadius * 0.75;
        onSpawnDrop(new THREE.Vector3(this.origin.x, spawnY, this.origin.z), this.dropRadius);
      }
      this.recoil = Math.max(0, this.recoil - dt * 3.8);
      const wobble = Math.sin(this.recoil * Math.PI * 3.5) * this.recoil * 0.14;
      const ease = Math.pow(this.phase, 1.65);
      const currentLen = THREE.MathUtils.lerp(this.minLength, this.maxLength, ease) * (1 + wobble);
      const bulbScale = THREE.MathUtils.lerp(0.42, 1.06, Math.pow(this.phase, 0.75));
      const pinch = THREE.MathUtils.smoothstep(this.phase, 0.52, 0.99);
      this.updateShape(currentLen, bulbScale, pinch);
    }
  }

  const sphereGeo = new THREE.SphereGeometry(1, 32, 24);
  const domeGeo = new THREE.SphereGeometry(1, 32, 20, 0, Math.PI * 2, 0, Math.PI * 0.52);
  const fallingDrops = [];
  const floorDomes = [];

  function spawnFallingDrop(pos, radius) {
    const mesh = new THREE.Mesh(sphereGeo, pureDropMaterial);
    mesh.position.copy(pos);
    mesh.scale.setScalar(radius);
    mesh.castShadow = true; mesh.receiveShadow = true;
    sculptureGroup.add(mesh);
    fallingDrops.push({ mesh, radius, vy: -0.35, age: 0 });
  }

  function spawnFloorDome(x, z, radius) {
    const mesh = new THREE.Mesh(domeGeo, pureDropMaterial);
    mesh.position.set(x, 0.0, z);
    mesh.scale.set(radius * 1.1, radius * 0.72, radius * 1.1);
    mesh.castShadow = true; mesh.receiveShadow = true;
    scene.add(mesh);
    floorDomes.push({
      mesh, targetR: radius * 1.55, targetH: radius * 0.85, age: 0, maxAge: 3.8,
    });
  }

  // Static preview bead so even single-frame renders show the iconic droplet mid-fall
  const previewBead = new THREE.Mesh(sphereGeo, pureDropMaterial);
  previewBead.scale.setScalar(0.195);
  previewBead.position.set(0, 1.24, 0.04);
  previewBead.castShadow = true;
  previewBead.visible = false;
  sculptureGroup.add(previewBead);

  const emitters = [
    new ViscousDripEmitter({ origin: [0.0, 2.66, 0.04], baseRadius: 0.16, dropRadius: 0.185, minLength: 0.42, maxLength: 1.06, staticLen: 0.96, cycleDuration: 2.75, initialPhase: 0.62 }),
    new ViscousDripEmitter({ origin: [-1.72, 1.92, 0.04], baseRadius: 0.145, dropRadius: 0.105, minLength: 0.24, maxLength: 0.78, staticLen: 0.68, cycleDuration: 3.35, initialPhase: 0.28 }),
    new ViscousDripEmitter({ origin: [1.56, 1.92, 0.04], baseRadius: 0.15, dropRadius: 0.11, minLength: 0.16, maxLength: 0.56, staticLen: 0.24, cycleDuration: 4.10, initialPhase: 0.80 }),
  ];

  // Minimal clean controller: ONLY Auto-Rotate toggle (always runs Viscous Oil Drips)
  window.ATLAS_OIL_CTRL = {
    toggleRotate(btn) {
      controls.autoRotate = !controls.autoRotate;
      if (btn) {
        btn.classList.toggle('active', controls.autoRotate);
        btn.textContent = controls.autoRotate ? 'Auto-Rotate: On' : 'Auto-Rotate: Off';
      }
    },
  };

  const isStatic = window.location.search.includes('static_preview=1');
  const clock = new THREE.Clock();

  function renderFrame(dt) {
    if (!isStatic) {
      liquidNormalMap.offset.y += dt * 0.045;
    }
    for (const em of emitters) em.update(dt, isStatic, spawnFallingDrop);
    previewBead.visible = isStatic;

    const gravity = 6.2;
    for (let i = fallingDrops.length - 1; i >= 0; i--) {
      const d = fallingDrops[i];
      d.age += dt;
      d.vy -= gravity * dt;
      d.mesh.position.y += d.vy * dt;
      const stretch = 1 + Math.min(0.45, Math.abs(d.vy) * 0.065) + Math.sin(d.age * 24) * 0.05;
      const squash = 1 / Math.sqrt(stretch);
      d.mesh.scale.set(d.radius * squash, d.radius * stretch, d.radius * squash);
      if (d.mesh.position.y <= d.radius * 0.45) {
        spawnFloorDome(d.mesh.position.x, d.mesh.position.z, d.radius);
        sculptureGroup.remove(d.mesh);
        fallingDrops.splice(i, 1);
      }
    }

    for (let i = floorDomes.length - 1; i >= 0; i--) {
      const p = floorDomes[i];
      p.age += dt;
      const progress = p.age / p.maxAge;
      if (progress >= 1) {
        scene.remove(p.mesh);
        floorDomes.splice(i, 1);
      } else {
        const settle = 1 - Math.exp(-p.age * 10);
        const wobble = Math.sin(p.age * 22) * Math.exp(-p.age * 6) * 0.16;
        const fadeOut = progress > 0.72 ? 1 - (progress - 0.72) / 0.28 : 1;
        const r = p.targetR * (0.65 + 0.35 * settle + wobble) * fadeOut;
        const h = p.targetH * (1.25 - 0.25 * settle - wobble) * fadeOut;
        p.mesh.scale.set(Math.max(0.001, r), Math.max(0.001, h), Math.max(0.001, r));
      }
    }

    controls.update();
    renderer.render(scene, camera);
  }

  function animate() {
    requestAnimationFrame(animate);
    renderFrame(Math.min(clock.getDelta(), 0.05));
  }

  if (isStatic) {
    renderFrame(0.016);
  } else {
    animate();
  }

  const ro = new ResizeObserver(() => {
    const sz = getSize();
    camera.aspect = sz.w / sz.h;
    applyResponsiveCamera(sz);
    camera.updateProjectionMatrix();
    controls.update();
    renderer.setSize(sz.w, sz.h);
    renderer.render(scene, camera);
  });
  ro.observe(container);
}
