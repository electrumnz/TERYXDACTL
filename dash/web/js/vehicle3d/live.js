// The live 3D Teryx for the dash, Tesla style: the parts model (model/data/teryx-parts.glb) posed
// from the real state. Steering from the column angle, wheels turning with the speed, the tray at
// its real height, 4WD and diff lock lit on the driveline, lights glowing, the body tilted by the
// Pi's IMU. No physics here: the dash shows what the Teryx says it's doing.
//
// Light on the Pi 5: no shadows, pixel ratio 1, the hidden parts (motor bay, wiring boxes) left
// out, and it only draws when something changed (at most 20 times a second while the wheels turn).
// three.js and the model load the first time a screen asks for it, so the dash starts as fast as
// before. If WebGL or the model is missing it stays on the flat drawing it was given.
//
//   const v = liveTeryx(holder, { fallback: svgElement, view: "drivetrain" });
//   v.update(st);      // st.get(key, default), the dash state
//   v.dispose();

const COLUMN_LOCK_DEG = 450;          // lock to lock 2.5 turns (guess, same as the sim)
const HIDE = /^(BayLimits|Motor|MotorMount|Act|AuxBox|Battery|Contactor|ControlBox|Controller|Dcdc|Eps|PiBox|Screen$|Winch)/;
const VIEWS = {
  // camera spot and the point it looks at, Teryx frame (x forward, y up, z right)
  drivetrain: { pos: [3.9, 2.5, 3.3], at: [0, 0.55, 0], fov: 30 },
  tray: { pos: [-4.6, 1.9, 2.6], at: [-0.6, 0.7, 0], fov: 32 },
  drive: { pos: [-6.4, 2.9, 3.4], at: [0.1, 0.5, 0], fov: 27 },
};

let shared = null;          // three.js + the model, loaded once for every screen that wants it
function load(base) {
  const abs = (p) => new URL(base + p, document.baseURI).href;     // the page's folder, not this file's
  if (!shared) {
    shared = (async () => {
      const THREE = await import("three");
      const { GLTFLoader } = await import(abs("vendor/three/GLTFLoader.js"));
      const [gltf, spec] = await Promise.all([
        new GLTFLoader().loadAsync(abs("model/data/teryx-parts.glb")),
        fetch(abs("model/data/vehicle.json")).then((r) => { if (!r.ok) throw new Error("vehicle.json " + r.status); return r.json(); }),
      ]);
      const { cornerNodes } = await import("./physics.js");
      return { THREE, gltf, spec, cornerNodes };
    })();
    shared.catch(() => {});
  }
  return shared;
}

export function webglOk() {
  try {
    const c = document.createElement("canvas");
    return !!(window.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl")));
  } catch { return false; }
}

export function liveTeryx(holder, { fallback = null, view = "drivetrain", base = "", wheelGlow = view !== "drive" } = {}) {
  const off = new URLSearchParams(location.search).has("nomodel");
  const api = { ready: false, update() {}, dispose() {} };
  if (fallback && !fallback.parentNode) holder.appendChild(fallback);
  if (off || !webglOk()) return api;
  let st = null, disposed = false;
  api.update = (s) => { st = s; };            // until the model is in, just keep the latest state

  load(base).then(({ THREE, gltf, spec, cornerNodes }) => {
    if (disposed) return;
    const box = document.createElement("div");
    box.className = "live3d";
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
    renderer.setPixelRatio(1);
    box.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.add(new THREE.HemisphereLight(0xfff2e0, 0x2a2018, 0.9));   // low fill so the red stays red
    const key = new THREE.DirectionalLight(0xffffff, 1.6);
    key.position.set(-3, 6, 4);
    scene.add(key);
    const v = VIEWS[view] || VIEWS.drivetrain;
    const camera = new THREE.PerspectiveCamera(v.fov, 1, 0.1, 50);
    const at = new THREE.Vector3(...v.at);
    let yaw = 0;
    const placeCam = () => {
      const p = new THREE.Vector3(...v.pos).sub(at).applyAxisAngle(new THREE.Vector3(0, 1, 0), yaw).add(at);
      camera.position.copy(p);
      camera.lookAt(at);
    };
    placeCam();

    // our own copy of the model, so each screen can pose it differently
    const root = gltf.scene.clone(true);
    const nodes = {};
    root.traverse((o) => { if (o.name) nodes[o.name] = o; });
    for (const o of Object.values(nodes)) if (HIDE.test(o.name)) o.visible = false;
    const tilt = new THREE.Group();
    tilt.add(root);
    // a soft shadow under it (a picture, not real shadows: cheap on the Pi)
    const sc = document.createElement("canvas");
    sc.width = sc.height = 128;
    const sg = sc.getContext("2d"), grad = sg.createRadialGradient(64, 64, 4, 64, 64, 64);
    grad.addColorStop(0, "rgba(0,0,0,.75)"); grad.addColorStop(.6, "rgba(0,0,0,.35)"); grad.addColorStop(1, "rgba(0,0,0,0)");
    sg.fillStyle = grad; sg.fillRect(0, 0, 128, 128);
    const shadow = new THREE.Mesh(new THREE.PlaneGeometry(3.6, 2.2),
      new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(sc), transparent: true, depthWrite: false }));
    shadow.rotation.x = -Math.PI / 2;
    shadow.position.y = 0.005;
    scene.add(shadow);
    scene.add(tilt);
    const wheelBase = {};
    for (const o of Object.values(nodes)) if (/^Wheel(FL|FR|RL|RR)_\d+$/.test(o.name)) wheelBase[o.name] = o.quaternion.clone();
    // glowing bits: each gets its own material copy
    const glowMats = (names, hex) => {
      const out = [];
      for (const nm of names) nodes[nm]?.traverse((o) => {
        if (!o.isMesh) return;
        o.material = o.material.clone();
        o.material.emissive = new THREE.Color(hex);
        o.material.emissiveIntensity = 0;
        out.push(o.material);
      });
      return out;
    };
    const ACCENT = 0xff7a1a;
    const glow = {
      bar: [1, 2, 3, 4].map((i) => glowMats([`LightBar${i}`], 0xfff4d8)),
      cab: glowMats(["LightInterior"], 0xfff4d8),
      flood: glowMats(["FloodL", "FloodR"], 0xfff4d8),
      head: glowMats(["Body_HeadLens"], 0xfff4d8),
      tail: glowMats(["Tray_TailLens"], 0xff2010),
      rear: glowMats(["FinalRear", "PropRear", "CouplerRear", "HalfShaftRL", "HalfShaftRR"], ACCENT),
      front: glowMats(["PropFront", "CouplerFront", "HalfShaftFL", "HalfShaftFR"], ACCENT),
      diff: glowMats(["FinalFront"], ACCENT),
      wheelsRear: glowMats([0, 1, 2, 3, 4, 5, 6, 7].flatMap((i) => [`WheelRL_${i}`, `WheelRR_${i}`]), ACCENT),
      wheelsFront: glowMats([0, 1, 2, 3, 4, 5, 6, 7].flatMap((i) => [`WheelFL_${i}`, `WheelFR_${i}`]), ACCENT),
    };
    const clip = gltf.animations.find((a) => a.name === "Tray");
    const tr = clip && clip.tracks.find((t) => t.name.startsWith("Tray."));
    let trayMax = 45;
    if (tr) { const n = tr.values.length; trayMax = THREE.MathUtils.radToDeg(2 * Math.acos(Math.min(1, Math.abs(tr.values[n - 1])))); }

    // drag sideways to look around; it eases back after a few seconds
    let drag = null, lastTouch = 0;
    renderer.domElement.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, yaw }; renderer.domElement.setPointerCapture(e.pointerId); });
    renderer.domElement.addEventListener("pointermove", (e) => {
      if (!drag) return;
      yaw = drag.yaw - (e.clientX - drag.x) * 0.01; lastTouch = performance.now(); dirty = true;
    });
    renderer.domElement.addEventListener("pointerup", () => { drag = null; });

    if (fallback) fallback.style.display = "none";      // kept in the page: screens may still read it
    holder.appendChild(box);
    api.ready = true;

    let dirty = true, spin = 0, lastKey = "", raf = 0, prevT = performance.now(), lastDraw = 0;
    const zAxis = new THREE.Vector3(0, 0, 1), q = new THREE.Quaternion();
    const TAGS = { front_l: "FL", front_r: "FR", rear_l: "RL", rear_r: "RR" };
    const g = (k, d = 0) => (st ? st.get(k, d) : d);

    function pose(now) {
      const kmh = +g("mc.speed", 0) || 0;
      const dir = g("mc.direction", g("in.fnr", "forward")) === "reverse" ? -1 : 1;
      const dt = Math.min(0.2, (now - prevT) / 1000);
      prevT = now;
      spin = (spin + dir * (kmh / 3.6) / spec.rolling_r * dt) % (2 * Math.PI);
      const steer = -(+g("steer.angle", 0) || 0) / COLUMN_LOCK_DEG * spec.steer_max;
      const four = g("act.4wd") === "4wd";
      const diff = Math.max(0, Math.min(1, (+g("an.diff_pos", 0) || 0) / 100));
      const tray = Math.max(0, Math.min(1, (+g("act.tray_pct", 0) || 0) / 100));
      const brake = !!(g("in.brake") || g("mc.brake"));
      const lv = (k) => { const x = +g(k, 0) || 0; return x > 1 ? x / 255 : x; };
      const stateKey = [kmh > 0.2, steer.toFixed(3), four, diff.toFixed(2), tray.toFixed(2), brake,
        [1, 2, 3, 4].map((i) => lv(`light.front_${i}`)).join(), lv("light.interior"), !!g("light.rear"), !!g("light.head"), !!g("light.tail"),
        (+g("pi.imu.pitch", 0)).toFixed(0), (+g("pi.imu.roll", 0)).toFixed(0)].join("|");
      if (stateKey === lastKey && kmh <= 0.2 && !dirty) return false;
      lastKey = stateKey;
      for (const [wn, tag] of Object.entries(TAGS)) {
        const n = cornerNodes(spec.corners, wn, 0, spec.wheels.find((w) => w.name === wn).steer ? steer : 0);
        for (const [name, t] of Object.entries(n)) {
          const o = nodes[name];
          if (!o) continue;
          o.position.set(t[0], t[1], t[2]); o.quaternion.set(t[3], t[4], t[5], t[6]); o.scale.set(t[7], t[8], t[9]);
        }
        q.setFromAxisAngle(zAxis, -spin);
        for (let i = 0; i < 8; i++) {
          const o = nodes[`Wheel${tag}_${i}`];
          if (!o) break;
          o.quaternion.copy(q).multiply(wheelBase[o.name]);
        }
      }
      if (nodes.Tray) nodes.Tray.rotation.set(0, 0, THREE.MathUtils.degToRad(trayMax * tray));
      const set = (mats, k) => { for (const m of mats) m.emissiveIntensity = k; };
      glow.bar.forEach((mats, i) => set(mats, 3 * lv(`light.front_${i + 1}`)));
      set(glow.cab, 3 * lv("light.interior"));
      set(glow.flood, g("light.rear") ? 3 : 0);
      set(glow.head, g("light.head") ? 3 : 0);
      set(glow.tail, brake ? 3 : g("light.tail") ? 1 : 0);
      set(glow.rear, wheelGlow ? 0.5 : 0);
      set(glow.front, four && wheelGlow ? 0.5 : 0);
      set(glow.diff, four ? 0.25 + 0.75 * diff : 0);
      if (wheelGlow) {                                  // driven wheels glow, like the flat drawing
        set(glow.wheelsRear, 0.1);
        set(glow.wheelsFront, four ? 0.1 : 0);
      }
      tilt.rotation.set(THREE.MathUtils.degToRad(-(+g("pi.imu.roll", 0) || 0)), 0, THREE.MathUtils.degToRad(+g("pi.imu.pitch", 0) || 0));
      return true;
    }

    function frame(now) {
      raf = requestAnimationFrame(frame);
      if (document.hidden || !box.isConnected) return;
      if (now - lastDraw < 50) return;                 // 20 fps at most
      if (!drag && yaw && now - lastTouch > 4000) { yaw *= 0.9; if (Math.abs(yaw) < 0.01) yaw = 0; dirty = true; }
      const w = box.clientWidth, h = box.clientHeight;
      if (!w || !h) return;
      const cv = renderer.domElement;
      if (cv.width !== w || cv.height !== h) { renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); dirty = true; }
      const changed = pose(now);
      if (!changed && !dirty) return;
      if (dirty) placeCam();
      dirty = false;
      lastDraw = now;
      renderer.render(scene, camera);
    }
    raf = requestAnimationFrame(frame);
    api.dispose = () => { disposed = true; cancelAnimationFrame(raf); renderer.dispose(); box.remove(); if (fallback) fallback.style.display = ""; };
  }).catch((e) => { console.warn("3D Teryx not shown:", e.message); });

  api.dispose = () => { disposed = true; };
  return api;
}
