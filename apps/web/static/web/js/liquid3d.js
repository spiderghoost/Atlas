/**
 * ATLAS Real-Time 3D Liquid / Melting Obsidian Mesh Engine (Three.js)
 * =====================================================================
 * Renders a glossy, high-reflection melting black obsidian/liquid-chrome orb
 * with animated procedural fluid displacement + falling viscous liquid droplets
 * suspended over a neutral studio cyclorama backdrop (#EAE9E4).
 */
(function () {
  function initLiquidObsidian(canvasContainerId) {
    const host = document.getElementById(canvasContainerId);
    if (!host || typeof window.THREE === "undefined") return;

    try {
      const w = host.clientWidth || 560;
      const h = host.clientHeight || 460;
      const scene = new THREE.Scene();

      const camera = new THREE.PerspectiveCamera(36, w / h, 0.1, 100);
      camera.position.set(0, 0.15, 5.4);

      const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(w, h);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.25;
      host.innerHTML = "";
      host.appendChild(renderer.domElement);

      // Studio Cyclorama Softbox Lighting (strong glossy specular highlights on obsidian black)
      const amb = new THREE.AmbientLight(0xffffff, 0.65);
      scene.add(amb);

      const keyLight = new THREE.DirectionalLight(0xffffff, 3.6);
      keyLight.position.set(4.5, 6.0, 5.5);
      scene.add(keyLight);

      const rimLight = new THREE.DirectionalLight(0x9bd7ff, 2.2);
      rimLight.position.set(-5.0, 3.5, -3.5);
      scene.add(rimLight);

      const bounceLight = new THREE.PointLight(0xf6f5f0, 1.8, 18);
      bounceLight.position.set(0, -3.5, 2.5);
      scene.add(bounceLight);

      // Glossy Liquid Black Latex / Melted Chrome Material
      const liquidMat = new THREE.MeshPhysicalMaterial({
        color: 0x0a0b0e,
        roughness: 0.06,
        metalness: 0.35,
        clearcoat: 1.0,
        clearcoatRoughness: 0.03,
        reflectivity: 1.0,
      });

      // Main Sculptural Melting Mesh
      const geo = new THREE.IcosahedronGeometry(1.38, 5);
      const posAttr = geo.attributes.position;
      const basePositions = new Float32Array(posAttr.array.length);
      basePositions.set(posAttr.array);

      const orb = new THREE.Mesh(geo, liquidMat);
      orb.position.y = 0.28;
      scene.add(orb);

      // Falling Glossy Liquid Droplet + Studio Floor Puddle Drop (like reference image 1!)
      const dropGeo = new THREE.SphereGeometry(0.14, 24, 24);
      const fallingDrop = new THREE.Mesh(dropGeo, liquidMat);
      fallingDrop.position.set(0.12, -1.25, 0.25);
      scene.add(fallingDrop);

      const floorDropGeo = new THREE.SphereGeometry(0.22, 28, 16, 0, Math.PI * 2, 0, Math.PI * 0.5);
      const floorDrop = new THREE.Mesh(floorDropGeo, liquidMat);
      floorDrop.scale.set(1.2, 0.45, 1.2);
      floorDrop.position.set(0.12, -1.78, 0.25);
      scene.add(floorDrop);

      // Soft studio floor shadow disc
      const shadowCanvas = document.createElement("canvas");
      shadowCanvas.width = 128; shadowCanvas.height = 128;
      const sctx = shadowCanvas.getContext("2d");
      const sg = sctx.createRadialGradient(64, 64, 4, 64, 64, 60);
      sg.addColorStop(0, "rgba(15, 20, 25, 0.28)");
      sg.addColorStop(1, "rgba(15, 20, 25, 0)");
      sctx.fillStyle = sg;
      sctx.fillRect(0, 0, 128, 128);
      const shadowTex = new THREE.CanvasTexture(shadowCanvas);
      const shadowPlane = new THREE.Mesh(
        new THREE.PlaneGeometry(3.2, 1.4),
        new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false })
      );
      shadowPlane.rotation.x = -Math.PI / 2;
      shadowPlane.position.set(0.2, -1.80, 0);
      scene.add(shadowPlane);

      let mouseX = 0, mouseY = 0;
      window.addEventListener("mousemove", (e) => {
        mouseX = (e.clientX / window.innerWidth - 0.5) * 0.65;
        mouseY = (e.clientY / window.innerHeight - 0.5) * 0.45;
      });

      const isStatic = window.location.search.includes("static_preview=1");
      let t = 0;

      function deform(timeVal) {
        const arr = posAttr.array;
        for (let i = 0; i < arr.length; i += 3) {
          const bx = basePositions[i];
          const by = basePositions[i + 1];
          const bz = basePositions[i + 2];

          // Smooth viscous fluid waves + gravity dripping pull toward -Y
          const wave1 = Math.sin(bx * 2.4 + timeVal * 1.1) * Math.cos(by * 2.2 - timeVal * 0.9) * 0.14;
          const wave2 = Math.sin(bz * 3.1 + timeVal * 1.4) * 0.08;
          const dripFactor = by < 0 ? Math.pow(Math.abs(by), 1.8) * (0.18 + 0.08 * Math.sin(bx * 3.5 + timeVal)) : 0;

          const scale = 1.0 + wave1 + wave2;
          arr[i] = bx * scale;
          arr[i + 1] = by * scale - dripFactor;
          arr[i + 2] = bz * scale;
        }
        posAttr.needsUpdate = true;
        geo.computeVertexNormals();
      }

      function animate() {
        t += 0.014;
        deform(t);
        orb.rotation.y += (mouseX - orb.rotation.y) * 0.04 + 0.004;
        orb.rotation.x += (mouseY - orb.rotation.x) * 0.04;

        // Subtle falling drip loop
        const cycle = (t * 0.35) % 1.0;
        fallingDrop.position.y = -0.85 - cycle * 0.92;
        const dropScale = cycle < 0.85 ? 0.85 + Math.sin(cycle * Math.PI) * 0.3 : (1 - cycle) * 4;
        fallingDrop.scale.set(dropScale * 0.85, dropScale * 1.25, dropScale * 0.85);

        renderer.render(scene, camera);
        if (!isStatic) requestAnimationFrame(animate);
      }

      deform(1.2);
      renderer.render(scene, camera);
      if (!isStatic) animate();

      window.addEventListener("resize", () => {
        if (!host.clientWidth) return;
        camera.aspect = host.clientWidth / (host.clientHeight || 460);
        camera.updateProjectionMatrix();
        renderer.setSize(host.clientWidth, host.clientHeight || 460);
      });
    } catch (err) {
      // Cleanly fall back to the studio-rendered hero image if WebGL isn't available
      console.warn("Liquid 3D fallback active:", err);
    }
  }

  window.initLiquidObsidian = initLiquidObsidian;
})();
