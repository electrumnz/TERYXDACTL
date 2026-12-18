// The live 3D Teryx on the sim page. The parts model (../model/data/teryx-parts.glb) drives over a
// test course with our own physics (../js/vehicle3d/physics.js), fed by what the sim's Teryx is
// really doing: the Shinegle's throttle and direction after every interlock (key, park brake,
// HPD, E-stop, faults), the brake pedal, the steering column angle from the power steering model,
// and the 4WD, diff lock and tray actuator positions. Lights glow from the light outputs.
// It sends the slope back to the sim so the dash's speed feels hills too.
//
// The page script (rig.js) fires "teryx-rig-state" with each sim update and gives us
// window.teryxRigPanel(cmd) to set controls. ?no3d=1 leaves it off.
import * as THREE from "three";
import { OrbitControls } from "../vendor/three/OrbitControls.js";
import { GLTFLoader } from "../vendor/three/GLTFLoader.js";
import { Teryx, Terrain, COURSES, cornerNodes } from "../js/vehicle3d/physics.js";

const COLUMN_LOCK_DEG = 450;   // same guess as teryx/rig/models.py: 2.5 turns lock to lock
const TRAY_MAX_DEG = 45;       // used if the GLB has no Tray clip to read it from
const $ = (id) => document.getElementById(id);
const box = $("view3d");
const params = new URLSearchParams(location.search);

if (box && params.get("no3d") !== "1") start();

function start() {
  box.hidden = false;
  document.querySelector(".screen-wrap")?.classList.add("has3d");
  const canvasBox = $("v3-canvas"), hud = $("v3-hud"), courseSel = $("v3-course");
  for (const [k, c] of Object.entries(COURSES)) courseSel.insertAdjacentHTML("beforeend", `<option value="${k}">${c.label}</option>`);
  courseSel.value = params.get("course") && COURSES[params.get("course")] ? params.get("course") : "twist";

  // ---------------------------------------------------------------- three.js scene
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  canvasBox.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x1a1510);
  scene.fog = new THREE.Fog(0x1a1510, 14, 30);
  const camera = new THREE.PerspectiveCamera(40, 2, 0.1, 200);
  camera.position.set(-5, 2.6, 4);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.minDistance = 2;
  controls.maxDistance = 25;
  scene.add(new THREE.HemisphereLight(0xfff2e0, 0x3a2c1c, 0.6));   // low fill so the red stays red
  const sun = new THREE.DirectionalLight(0xffffff, 2.0);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, near: 1, far: 30 });
  scene.add(sun, sun.target);

  // ---------------------------------------------------------------- ground (follows the Teryx)
  const SIZE = 48, SEG = 192;
  const groundGeo = new THREE.PlaneGeometry(SIZE, SIZE, SEG, SEG);
  groundGeo.rotateX(-Math.PI / 2);
  groundGeo.setAttribute("color", new THREE.BufferAttribute(new Float32Array(groundGeo.attributes.position.count * 3), 3));
  const ground = new THREE.Mesh(groundGeo, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 }));
  ground.receiveShadow = true;
  scene.add(ground);
  const base = groundGeo.attributes.position.array.slice();
  let groundAt = null;
  function buildGround(terrain, cx, cz) {
    groundAt = [cx, cz];
    const p = groundGeo.attributes.position.array, col = groundGeo.attributes.color.array;
    const c = new THREE.Color();
    for (let i = 0; i < p.length; i += 3) {
      const x = base[i] + cx, z = base[i + 2] + cz;
      const h = terrain.height(x, z);
      p[i] = x; p[i + 1] = h; p[i + 2] = z;
      const mud = terrain.mu(x, z) < 0.4;
      const check = (Math.floor(x) + Math.floor(z)) & 1;      // 1 m squares so you can see it move
      c.setHex(mud ? 0x3b2a1a : 0x7a6a50).multiplyScalar((check ? 0.92 : 1) * (0.85 + Math.min(0.5, h * 1.2)));
      col[i] = c.r; col[i + 1] = c.g; col[i + 2] = c.b;
    }
    groundGeo.attributes.position.needsUpdate = true;
    groundGeo.attributes.color.needsUpdate = true;
    groundGeo.computeVertexNormals();
    groundGeo.computeBoundingSphere();
  }

  // ---------------------------------------------------------------- load the model + its data
  let spec = null, car = null, terrain = null, root = null, nodes = {}, wheelBase = {}, lamps = {}, trayMax = TRAY_MAX_DEG;
  let last = null;            // last sim message
  const setStatus = (t) => { hud.dataset.status = t; drawHud(); };
  setStatus("Loading the 3D model");
  Promise.all([
    fetch("../model/data/vehicle.json").then((r) => { if (!r.ok) throw new Error("vehicle.json " + r.status); return r.json(); }),
    new GLTFLoader().loadAsync("../model/data/teryx-parts.glb"),
  ]).then(([v, gltf]) => {
    spec = v;
    root = gltf.scene;
    root.traverse((o) => {
      if (o.name) nodes[o.name] = o;
      if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; }
    });
    for (const hide of ["BayLimits"]) if (nodes[hide]) nodes[hide].visible = false;
    // wheels sit under their knuckle; remember each one's rest pose so we can spin it
    for (const o of Object.values(nodes)) if (/^Wheel(FL|FR|RL|RR)_\d+$/.test(o.name)) wheelBase[o.name] = o.quaternion.clone();
    // tray: read how far the Tray clip tips it
    const clip = gltf.animations.find((a) => a.name === "Tray");
    const tr = clip && clip.tracks.find((t) => t.name.startsWith("Tray."));
    if (tr) {
      const n = tr.values.length, q = new THREE.Quaternion().fromArray(tr.values, n - 4);
      trayMax = THREE.MathUtils.radToDeg(2 * Math.acos(Math.min(1, Math.abs(q.w))));
    }
    // lamps: each gets its own copy of its material so it can glow on its own
    const LAMP_NODES = { LB1: ["LightBar1"], LB2: ["LightBar2"], LB3: ["LightBar3"], LB4: ["LightBar4"], LB_INT: ["LightInterior"],
      FLOOD_L: ["FloodL"], FLOOD_R: ["FloodR"], HEAD: ["Body_HeadLens"], TAIL: ["Tray_TailLens"] };
    for (const [dev, names] of Object.entries(LAMP_NODES)) {
      lamps[dev] = [];
      for (const nm of names) {
        nodes[nm]?.traverse((o) => {
          if (!o.isMesh) return;
          o.material = o.material.clone();
          o.material.emissive = new THREE.Color(dev === "TAIL" ? 0xff2010 : 0xfff4d8);
          o.material.emissiveIntensity = 0;
          lamps[dev].push(o.material);
        });
      }
    }
    scene.add(root);
    newCourse();
    setStatus("");
    requestAnimationFrame(frame);
  }).catch((e) => setStatus("The 3D model didn't load: " + e.message));

  function newCourse() {
    terrain = new Terrain(courseSel.value);
    car = new Teryx(spec, terrain);
    car.reset(0, 0);
    buildGround(terrain, 0, 0);
    lastGrade = null;
  }
  courseSel.addEventListener("change", () => spec && newCourse());
  $("v3-reset").addEventListener("click", () => spec && newCourse());
  let chase = true;
  const camBtn = $("v3-cam");
  camBtn.addEventListener("click", () => { chase = !chase; camBtn.classList.toggle("on", chase); });
  camBtn.classList.add("on");
  controls.addEventListener("start", () => { if (chase) { chase = false; camBtn.classList.remove("on"); } });

  // ---------------------------------------------------------------- the sim feeds the inputs
  window.addEventListener("teryx-rig-state", (ev) => { last = ev.detail; });
  function inputsFromSim() {
    const p = last && last.panel;
    if (!p) return { throttle: 0, brake: 0, steer: 0, dir: 0, fourwd: false, diff: 0, park: false };
    const sg = p.shinegle || {}, a = p.actuators || {};
    return {
      throttle: sg.throttle || 0,                                   // after the firmware's interlocks
      dir: sg.direction === "forward" ? 1 : sg.direction === "reverse" ? -1 : 0,
      brake: p.inputs.brake ? 1 : 0,
      park: !!p.inputs.park,
      steer: -(p.eps ? p.eps.angle_deg : 0) / COLUMN_LOCK_DEG,       // + column = right, + physics = left
      fourwd: (a.ACT_4WD || 0) > 0.5,
      diff: a.ACT_DIFF || 0,
    };
  }

  // the slope under the Teryx goes back to the sim (rate limited)
  let lastGrade = null, gradeT = 0;
  function sendGrade(st, now) {
    if (!window.teryxRigPanel || now - gradeT < 500) return;
    const g = Math.round(Math.tan(st.pitchDeg * Math.PI / 180) * 100);
    if (g === lastGrade) return;
    lastGrade = g; gradeT = now;
    window.teryxRigPanel({ grade: g });
  }

  // ---------------------------------------------------------------- per frame
  const TAG = { front_l: "FL", front_r: "FR", rear_l: "RL", rear_r: "RR" };
  const zAxis = new THREE.Vector3(0, 0, 1), tmpQ = new THREE.Quaternion(), carPos = new THREE.Vector3();
  let prev = performance.now(), visible = true, hudT = 0;
  new IntersectionObserver((e) => { visible = e[0].isIntersecting; }).observe(canvasBox);

  function pose(st) {
    root.position.fromArray(st.pos);
    root.quaternion.fromArray(st.q);
    for (const [wn, tag] of Object.entries(TAG)) {
      const w = st.wheels[wn];
      const n = cornerNodes(spec.corners, wn, w.travel, w.steer);
      for (const [name, t] of Object.entries(n)) {
        const o = nodes[name];
        if (!o) continue;
        o.position.set(t[0], t[1], t[2]);
        o.quaternion.set(t[3], t[4], t[5], t[6]);
        o.scale.set(t[7], t[8], t[9]);
      }
      tmpQ.setFromAxisAngle(zAxis, -w.spin);
      for (let i = 0; i < 8; i++) {
        const o = nodes[`Wheel${tag}_${i}`];
        if (!o) break;
        o.quaternion.copy(tmpQ).multiply(wheelBase[o.name]);
      }
    }
    const p = last && last.panel;
    if (nodes.Tray && p) nodes.Tray.rotation.set(0, 0, THREE.MathUtils.degToRad(trayMax * ((p.actuators || {}).ACT_TRAY || 0)));
    if (p) {
      const L = p.lights || {};
      const lv = (d) => Math.max(0, ...Object.values(L[d] || {}).map(Number).filter(Number.isFinite));
      const glow = { LB1: lv("LB1"), LB2: lv("LB2"), LB3: lv("LB3"), LB4: lv("LB4"), LB_INT: lv("LB_INT"),
        FLOOD_L: lv("FLOOD_L"), FLOOD_R: lv("FLOOD_R"), HEAD: Math.max(lv("HEAD_L"), lv("HEAD_R")), TAIL: Math.max(lv("TAIL_L"), lv("TAIL_R")) };
      for (const [dev, mats] of Object.entries(lamps)) for (const m of mats) m.emissiveIntensity = 3 * Math.min(1, glow[dev] || 0);
    }
  }

  function frame(now) {
    requestAnimationFrame(frame);
    const dt = Math.min(0.1, (now - prev) / 1000);
    prev = now;
    if (!car || document.hidden) return;
    car.input = inputsFromSim();
    car.step(dt);
    const st = car.state();
    if (st.upright < 0.2) { car.reset(st.pos[0] + 1, 0); setStatus("Rolled it. Put it back on its wheels."); setTimeout(() => setStatus(""), 3000); }
    if (Math.hypot(st.pos[0] - groundAt[0], st.pos[2] - groundAt[1]) > SIZE / 4) buildGround(terrain, Math.round(st.pos[0]), Math.round(st.pos[2]));
    sendGrade(st, now);
    if (!visible) return;
    pose(st);
    carPos.fromArray(st.pos);
    // the camera keeps its offset from the Teryx; chase mode swings it in behind
    const delta = carPos.clone().sub(controls.target);
    controls.target.add(delta);
    camera.position.add(delta);
    if (chase) {
      const back = new THREE.Vector3(-6, 2.4, 2.2).applyQuaternion(root.quaternion).add(carPos);
      back.y = Math.max(back.y, carPos.y + 1.4);
      camera.position.lerp(back, Math.min(1, dt * 2));
    }
    controls.target.y = carPos.y + 0.7;
    sun.position.set(carPos.x - 6, carPos.y + 12, carPos.z - 4);
    sun.target.position.copy(carPos);
    controls.update();
    resize();
    renderer.render(scene, camera);
    if (now - hudT > 150) { hudT = now; drawHud(st); }
  }

  function resize() {
    const w = canvasBox.clientWidth, h = canvasBox.clientHeight;
    if (renderer.domElement.width !== Math.round(w * renderer.getPixelRatio()) || renderer.domElement.height !== Math.round(h * renderer.getPixelRatio())) {
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    }
  }

  function drawHud(st) {
    if (hud.dataset.status) { hud.innerHTML = `<div class="v3-msg">${hud.dataset.status}</div>`; return; }
    if (!st) return;
    const inp = car.input;
    const spin = Object.entries(st.wheels).filter(([, w]) => w.spinning).map(([k]) => k.replace("_", " ").replace("front", "front").replace("rear", "rear"));
    const off = Object.entries(st.wheels).filter(([, w]) => !w.contact).map(([k]) => k.replace("_", " "));
    hud.innerHTML = `
      <div class="v3-big">${Math.abs(st.speedKmh).toFixed(0)}<small>km/h here</small></div>
      <div class="v3-tags">
        <span class="${inp.fourwd ? "on" : ""}">${inp.fourwd ? "4WD" : "2WD"}</span>
        <span class="${inp.diff > 0.05 ? "on" : ""}">Diff ${Math.round(inp.diff * 100)}%</span>
        <span>${inp.dir > 0 ? "F" : inp.dir < 0 ? "R" : "N"} ${Math.round(inp.throttle * 100)}%</span>
        ${inp.park ? '<span class="warn">Park brake</span>' : ""}
      </div>
      <div class="v3-small">Nose ${st.pitchDeg >= 0 ? "up" : "down"} ${Math.abs(st.pitchDeg).toFixed(0)}&deg;, lean ${Math.abs(st.rollDeg).toFixed(0)}&deg;
        &middot; motor ${Math.round(Math.abs(st.motorRpm))} rpm, ${Math.round(Math.abs(st.motorTorque))} Nm</div>
      ${spin.length ? `<div class="v3-small warn">Spinning: ${spin.join(", ")}</div>` : ""}
      ${off.length ? `<div class="v3-small">In the air: ${off.join(", ")}</div>` : ""}`;
  }
}
