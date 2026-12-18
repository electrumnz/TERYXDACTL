// Teryx 3D model viewer (/model/ on the online site).
//
// Shows whatever the parts and physics build last published in data/:
//   data/manifest.json   what to load and how to group it (every key but "glb" is optional)
//   data/<glb>           the model, metres, Y up, x forward, origin on the ground
//   data/<physics>.json  optional recorded runs to replay
// Until data/manifest.json exists it shows the current bodywork (teryx.glb).
// The manifest format is written up in docs/model-viewer.md.
import * as THREE from "three";
import { OrbitControls } from "../vendor/three/OrbitControls.js";
import { GLTFLoader } from "../vendor/three/GLTFLoader.js";
import { RoomEnvironment } from "../vendor/three/RoomEnvironment.js";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const LITE = params.has("lite") || /aarch64|armv7|armv8|Raspbian|Raspberry/i.test(navigator.userAgent);

const FALLBACK = {
  title: "Teryx bodywork",
  note: "This is the current bodywork model. The full parts model (chassis, suspension, motor and the rest), "
    + "the motor test-fit and the physics runs show here as soon as the parts build publishes them.",
  glb: "teryx.glb",
  assemble: "bodywork",
};

// teryx.glb holds the body, the tray (origin on its hinge) and one front and one rear wheel.
// The local /virtual page puts them together in code; do the same here (sizes from teryx-model.js DIMS).
function assembleBodywork(sc) {
  const tray = sc.getObjectByName("Tray"), wf = sc.getObjectByName("WheelF"), wr = sc.getObjectByName("WheelR");
  if (tray) tray.position.set(-1.47, 0.69, 0);
  if (!wf || !wr) return;
  const wheels = new THREE.Group();
  wheels.name = "Wheels";
  for (const [x, s] of [[0.965, -1], [0.965, 1], [-0.965, -1], [-0.965, 1]]) {
    const front = x > 0;
    const w = (front ? wf : wr).clone();
    w.name = `Wheel ${front ? "front" : "rear"} ${s < 0 ? "left" : "right"}`;
    const g = new THREE.Group();
    g.position.set(x, 0.33, s * (front ? 1.22 : 1.24) / 2);
    w.position.set(0, 0, 0);
    g.scale.z = s;        // outer face points away from the Teryx
    g.add(w);
    wheels.add(g);
  }
  sc.remove(wf, wr);
  sc.add(wheels);
}

// ------------------------------------------------------------------ scene
const renderer = new THREE.WebGLRenderer({ antialias: !LITE, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(devicePixelRatio, LITE ? 1 : 2));
renderer.shadowMap.enabled = !LITE;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
$("view").appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x1a1712);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
// softer fill and a stronger sun: with more fill the red washed out to salmon pink (Sam, 16 Dec)
scene.environmentIntensity = 0.35;
renderer.toneMappingExposure = 0.9;
scene.add(new THREE.HemisphereLight(0xdfe8ff, 0x3a2f22, 0.35));
const sun = new THREE.DirectionalLight(0xfff1dd, 2.6);
sun.position.set(6, 10, 4);
sun.castShadow = !LITE;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.02;
Object.assign(sun.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, near: 1, far: 30 });
scene.add(sun);

const ground = new THREE.Mesh(new THREE.CircleGeometry(12, 64), new THREE.MeshStandardMaterial({ color: 0x2a251d, roughness: 1 }));
ground.rotation.x = -Math.PI / 2;
ground.receiveShadow = true;
scene.add(ground);
const grid = new THREE.GridHelper(10, 20, 0x5a4e3c, 0x3a3226);   // 0.5 m squares
grid.position.y = 0.002;
scene.add(grid);

const camera = new THREE.PerspectiveCamera(40, 1, 0.02, 200);
camera.position.set(4.5, 2.4, 3.8);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.target.set(0, 0.8, 0);
controls.minDistance = 0.3;
controls.maxDistance = 25;
controls.screenSpacePanning = true;

// With the side panel showing, slide the picture left so the Teryx sits in the clear part of the screen.
function resize() {
  const w = innerWidth, h = innerHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  const panel = document.getElementById("panel");
  const side = w > 640 && panel ? panel.offsetWidth + 10 : 0;
  if (side) camera.setViewOffset(w, h, side / 2, 0, w, h);
  else camera.clearViewOffset();
  camera.updateProjectionMatrix();
}
addEventListener("resize", resize);
resize();

// ------------------------------------------------------------------ state
const root = new THREE.Group();
scene.add(root);
let model = null;            // the loaded scene
let layers = [];             // [{id,label,on,meshes:[]}]
const meshLayer = new Map(); // mesh -> layer
let xray = false;
let selected = null;         // mesh
let focusNode = null;        // node the motor fit points at (kept solid in see-through)
const mixer = new THREE.AnimationMixer(root);
let clips = [];              // [{label, clip, action}]
let current = null;          // clip entry being played
let playing = false;

function msg(text) { $("msg").textContent = text || ""; $("msg").hidden = !text; }

// ------------------------------------------------------------------ loading
async function getJSON(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

async function load() {
  let man, base;
  try {
    man = await getJSON("data/manifest.json");
    base = new URL("data/", location.href);
  } catch {
    man = FALLBACK;
    base = new URL("./", location.href);
  }
  $("title").textContent = man.title || "Teryx 3D model";
  $("sub").textContent = man.built ? `Built ${man.built}` : (man === FALLBACK ? "Bodywork only for now" : "");
  $("note").textContent = man.note || "";
  $("built").textContent = man.built ? `Model built ${man.built}.` : "";
  document.title = `${man.title || "Teryx"} | 3D model`;

  msg("Loading the model");
  const loader = new GLTFLoader();
  const gltf = await new Promise((res, rej) => loader.load(new URL(man.glb, base).href, res,
    (e) => { if (e.total) msg(`Loading the model ${Math.round((e.loaded / e.total) * 100)}%`); }, rej));
  model = gltf.scene;
  if (man.assemble === "bodywork") assembleBodywork(model);
  root.add(model);
  model.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = o.receiveShadow = !LITE;
    // own copies so see-through and highlight don't spill onto other parts sharing a material
    o.material = Array.isArray(o.material) ? o.material.map(prep) : prep(o.material);
  });

  setupLayers(man.layers);
  setupFit(man.fit);
  await setupClips(gltf.animations, man.physics, base);
  frameAll("iso");
  msg("");
}

function prep(m) {
  const c = m.clone();
  c.userData.base = { opacity: c.opacity, transparent: c.transparent, depthWrite: c.depthWrite,
    emissive: c.emissive ? c.emissive.clone() : null };
  return c;
}

// ------------------------------------------------------------------ layers
function setupLayers(spec) {
  const meshes = [];
  model.traverse((o) => { if (o.isMesh) meshes.push(o); });
  if (Array.isArray(spec) && spec.length) {
    layers = spec.map((l) => ({ id: String(l.id), label: l.label || l.id, sub: l.note || "",
      on: l.on !== false, nodes: (l.nodes || []).map(String), meshes: [] }));
  } else {
    // no layer list: each top-level part is its own toggle
    layers = model.children.map((c, i) => ({ id: c.name || `part${i}`, label: pretty(c.name || `Part ${i + 1}`),
      on: true, nodes: [c.name], meshes: [] }));
  }
  const other = { id: "_other", label: "Everything else", on: true, nodes: [], meshes: [] };
  for (const m of meshes) {
    const l = layerFor(m) || other;
    l.meshes.push(m);
    meshLayer.set(m, l);
  }
  if (other.meshes.length) layers.push(other);
  layers = layers.filter((l) => l.meshes.length);

  const ul = $("layers");
  ul.innerHTML = "";
  for (const l of layers) {
    const li = document.createElement("li");
    li.innerHTML = `<i class="sw"></i><span><b></b><small></small></span>`;
    li.querySelector("b").textContent = l.label;
    li.querySelector("small").textContent = l.sub || `${l.meshes.length} piece${l.meshes.length === 1 ? "" : "s"}`;
    li.onclick = () => { l.on = !l.on; applyLayers(); };
    l.li = li;
    ul.appendChild(li);
  }
  applyLayers();
}

// A mesh belongs to a layer if it or a parent has the Blender custom property "layer" (glTF extras),
// or is listed by name in the layer's "nodes", or its (or a parent's) name starts with the layer id.
function layerFor(mesh) {
  const byId = new Map(layers.map((l) => [l.id.toLowerCase(), l]));
  for (let o = mesh; o && o !== root; o = o.parent) {
    const tag = o.userData && o.userData.layer;
    if (tag && byId.has(String(tag).toLowerCase())) return byId.get(String(tag).toLowerCase());
  }
  for (let o = mesh; o && o !== root; o = o.parent) {
    for (const l of layers) if (o.name && l.nodes.includes(o.name)) return l;
  }
  for (let o = mesh; o && o !== root; o = o.parent) {
    const n = (o.name || "").toLowerCase();
    for (const l of layers) if (n && n.startsWith(l.id.toLowerCase())) return l;
  }
  return null;
}

function applyLayers() {
  for (const l of layers) {
    for (const m of l.meshes) m.visible = l.on;
    l.li.classList.toggle("on", l.on);
  }
  applyLook();
}

function setAll(on) { for (const l of layers) l.on = on; applyLayers(); }
$("all-on").onclick = () => setAll(true);
$("all-off").onclick = () => setAll(false);
$("xray").onclick = () => { xray = !xray; $("xray").setAttribute("aria-pressed", String(xray)); applyLook(); };

function isInside(mesh, node) {
  for (let o = mesh; o; o = o.parent) if (o === node) return true;
  return false;
}

// see-through fades everything except the picked part and the motor-fit focus
function applyLook() {
  if (!model) return;
  model.traverse((o) => {
    if (!o.isMesh) return;
    const keep = (selected && o === selected) || (focusNode && isInside(o, focusNode));
    for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
      const b = m.userData.base;
      const fade = xray && !keep;
      m.transparent = fade ? true : b.transparent;
      m.opacity = fade ? Math.min(b.opacity, 0.18) : b.opacity;
      m.depthWrite = fade ? false : b.depthWrite;
      if (m.emissive && b.emissive) m.emissive.copy(o === selected ? new THREE.Color(0x7a3300) : b.emissive);
      m.needsUpdate = true;
    }
  });
}

// ------------------------------------------------------------------ motor fit
function setupFit(fit) {
  const ul = $("fit");
  ul.innerHTML = "";
  const items = (fit && fit.items) || [];
  $("fit-none").hidden = items.length > 0 || !!(fit && fit.focus);
  focusNode = fit && fit.focus ? model.getObjectByName(fit.focus) : null;
  if (fit && fit.focus) {
    const li = document.createElement("li");
    li.innerHTML = `<span><b></b><small>Zoom to it and fade the rest</small></span>`;
    li.querySelector("b").textContent = `Show ${pretty(fit.focus)}`;
    li.onclick = () => { focusNode = model.getObjectByName(fit.focus); if (!xray) $("xray").click(); else applyLook(); frameNode(focusNode); };
    ul.appendChild(li);
  }
  for (const it of items) {
    const li = document.createElement("li");
    li.className = it.ok === false ? "bad" : it.ok === true ? "ok" : "";
    li.innerHTML = `<span><b></b><small></small></span><span class="val"></span>`;
    li.querySelector("b").textContent = it.label || "";
    li.querySelector("small").textContent = it.note || (it.ok === false ? "Does not fit" : it.ok === true ? "Fits" : "");
    li.querySelector(".val").textContent = it.value != null ? String(it.value) : "";
    li.onclick = () => {
      const n = it.focus && model.getObjectByName(it.focus);
      if (n) { focusNode = n; applyLook(); frameNode(n); }
    };
    ul.appendChild(li);
  }
}

// ------------------------------------------------------------------ clips and physics
async function setupClips(anims, physics, base) {
  clips = (anims || []).map((c) => ({ label: c.name || "Animation", clip: c }));
  const runs = typeof physics === "string" ? [{ file: physics }] : Array.isArray(physics) ? physics : [];
  for (const run of runs) {
    try {
      const data = await getJSON(new URL(run.file || run, base).href);
      const clip = physicsClip(data, run.label || data.label || "Physics run");
      if (clip) clips.push({ label: clip.name, clip, note: data.note || run.note || "" });
    } catch (e) { console.warn("physics run not loaded", e); }
  }
  const ul = $("clips");
  ul.innerHTML = "";
  $("clips-none").hidden = clips.length > 0;
  for (const c of clips) {
    c.action = mixer.clipAction(c.clip, model);
    const li = document.createElement("li");
    li.innerHTML = `<span><b></b><small></small></span>`;
    li.querySelector("b").textContent = c.label;
    li.querySelector("small").textContent = c.note || `${c.clip.duration.toFixed(2)} s`;
    li.onclick = () => pick(c);
    c.li = li;
    ul.appendChild(li);
  }
  if (clips.length) pick(clips[0], false);
}

// physics.json: {"dt":0.02,"nodes":["Body","WheelFL"],"frames":[[x,y,z,qx,qy,qz,qw, ...7 per node], ...]}
function physicsClip(d, label) {
  if (!d || !Array.isArray(d.nodes) || !Array.isArray(d.frames) || !d.frames.length) return null;
  const dt = d.dt || 0.02;
  const times = d.frames.map((_, i) => i * dt);
  const tracks = [];
  d.nodes.forEach((name, n) => {
    if (!model.getObjectByName(name)) return;
    const p = [], q = [];
    for (const f of d.frames) {
      p.push(f[n * 7], f[n * 7 + 1], f[n * 7 + 2]);
      q.push(f[n * 7 + 3], f[n * 7 + 4], f[n * 7 + 5], f[n * 7 + 6]);
    }
    tracks.push(new THREE.VectorKeyframeTrack(`${name}.position`, times, p));
    tracks.push(new THREE.QuaternionKeyframeTrack(`${name}.quaternion`, times, q));
  });
  return tracks.length ? new THREE.AnimationClip(label, -1, tracks) : null;
}

function pick(c, start = true) {
  if (current && current !== c) current.action.stop();
  current = c;
  for (const x of clips) x.li.classList.toggle("sel", x === c);
  c.action.reset();
  c.action.setLoop($("loop").classList.contains("on") ? THREE.LoopRepeat : THREE.LoopOnce, Infinity);
  c.action.clampWhenFinished = true;
  c.action.play();
  $("player").hidden = false;
  setPlaying(start);
}

function setPlaying(on) {
  playing = on;
  if (current) current.action.paused = !on;
  $("play").textContent = on ? "Pause" : "Play";
  $("play").classList.toggle("on", on);
}
$("play").onclick = () => {
  if (!current) return;
  if (!playing && !current.action.isRunning() && current.action.time >= current.clip.duration - 1e-3) current.action.reset().play();
  setPlaying(!playing);
};
$("loop").onclick = () => {
  const on = !$("loop").classList.contains("on");
  $("loop").classList.toggle("on", on);
  $("loop").setAttribute("aria-pressed", String(on));
  if (current) current.action.setLoop(on ? THREE.LoopRepeat : THREE.LoopOnce, Infinity);
};
$("speed").onchange = () => { mixer.timeScale = +$("speed").value; };
$("scrub").oninput = () => {
  if (!current) return;
  setPlaying(false);
  current.action.enabled = true;
  current.action.play();
  current.action.time = (+$("scrub").value / 1000) * current.clip.duration;
  mixer.update(0);
};

// ------------------------------------------------------------------ camera
const VIEWS = {
  iso: new THREE.Vector3(1, 0.55, 0.85),
  side: new THREE.Vector3(0, 0.12, 1),
  front: new THREE.Vector3(1, 0.15, 0),
  rear: new THREE.Vector3(-1, 0.25, 0),
  top: new THREE.Vector3(0.001, 1, 0),
};
let view = "iso";

function frameBox(box, dir) {
  if (box.isEmpty()) return;
  const size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
  const r = Math.max(size.length() / 2, 0.15);
  const fov = THREE.MathUtils.degToRad(camera.fov);
  const fit = Math.min(1, camera.aspect);      // narrow screens need more distance
  const dist = (r / Math.sin(fov / 2)) / fit;
  controls.target.copy(centre);
  camera.position.copy(centre).addScaledVector(dir.clone().normalize(), dist);
  camera.near = Math.max(0.01, dist / 200);
  camera.updateProjectionMatrix();
  controls.update();
}
function visibleBox(node) {
  const box = new THREE.Box3();
  node.updateWorldMatrix(true, true);
  node.traverse((o) => { if (o.isMesh && o.visible) box.expandByObject(o); });
  return box.isEmpty() ? new THREE.Box3().setFromObject(node) : box;
}
function frameAll(v) {
  view = v || view;
  document.querySelectorAll(".views button").forEach((b) => b.classList.toggle("on", b.dataset.cam === view));
  if (model) frameBox(visibleBox(model), VIEWS[view]);
}
function frameNode(n) {
  if (!n) return;
  const dir = camera.position.clone().sub(controls.target);
  frameBox(visibleBox(n), dir.lengthSq() > 0 ? dir : VIEWS.iso);
}
document.querySelectorAll(".views button").forEach((b) => { b.onclick = () => frameAll(b.dataset.cam); });

// ------------------------------------------------------------------ tap a part
const ray = new THREE.Raycaster();
let down = null;
renderer.domElement.addEventListener("pointerdown", (e) => { down = { x: e.clientX, y: e.clientY }; });
renderer.domElement.addEventListener("pointerup", (e) => {
  if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6 || !model) return;
  const p = new THREE.Vector2((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
  ray.setFromCamera(p, camera);
  const hit = ray.intersectObject(model, true).find((h) => h.object.visible && !(xray && h.object.material.opacity < 0.5 && h.object !== selected));
  select(hit ? hit.object : null);
});

function select(mesh) {
  selected = selected === mesh ? null : mesh;
  applyLook();
  const box = $("pick");
  if (!selected) { box.hidden = true; return; }
  // name the part: the nearest named node, plus its top-level group and any notes from Blender
  let part = selected;
  while (part && !part.name && part.parent) part = part.parent;
  let top = selected;
  while (top.parent && top.parent !== model) top = top.parent;
  const l = meshLayer.get(selected);
  const ud = { ...(top.userData || {}), ...(part.userData || {}) };
  const bits = [];
  if (l && l.id !== "_other") bits.push(l.label);
  if (top !== part && top.name && pretty(top.name) !== (l && l.label)) bits.push(pretty(top.name));
  if (ud.mass_kg != null) bits.push(`${ud.mass_kg} kg`);
  if (ud.note) bits.push(String(ud.note));
  box.innerHTML = "<b></b><small></small>";
  box.querySelector("b").textContent = pretty(part.name || "Part");
  box.querySelector("small").textContent = bits.join(" · ");
  box.hidden = false;
}

function pretty(name) {
  return String(name).replace(/[_.]+/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/\s+\d{3}$/, "").trim();
}

// ------------------------------------------------------------------ panel
document.querySelectorAll(".tabs button").forEach((b) => {
  b.onclick = () => {
    document.querySelectorAll(".tabs button").forEach((x) => x.classList.toggle("on", x === b));
    document.querySelectorAll(".pane").forEach((p) => p.classList.toggle("on", p.dataset.pane === b.dataset.tab));
    $("panel").classList.remove("min");
  };
});
$("grab").onclick = () => $("panel").classList.toggle("min");
if (innerWidth <= 640) $("panel").classList.add("min");

// ------------------------------------------------------------------ loop
const clock = new THREE.Clock();
renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), 0.1);
  mixer.update(dt);
  if (current) {
    const t = current.action.time, d = current.clip.duration || 1;
    $("time").textContent = `${t.toFixed(2)} s of ${d.toFixed(2)} s`;
    if (playing) $("scrub").value = String(Math.round((t / d) * 1000));
    if (playing && !current.action.isRunning() && !current.action.paused && !$("loop").classList.contains("on")) setPlaying(false);
  }
  controls.update();
  renderer.render(scene, camera);
});

window.teryxModel = { scene, camera, controls, get layers() { return layers; }, get clips() { return clips; }, frameAll, select };

load().catch((e) => { console.error(e); msg(`Could not load the model: ${e.message}`); });
