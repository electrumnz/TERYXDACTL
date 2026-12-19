// Printed T. rex dash viewer: one look at a time, sat in the body model. Frame: metres, x forward, y up, z right.
import * as THREE from "three";
import { OrbitControls } from "../vendor/three/OrbitControls.js";
import { GLTFLoader } from "../vendor/three/GLTFLoader.js";
import { RoomEnvironment } from "../vendor/three/RoomEnvironment.js";

const STOCK = new Set(["Body_Dash", "Body_DashCubby", "Body_GaugePod", "Body_GaugeScreen", "Body_DashIgnition",
  "Body_DashSwitches", "Body_DashKnob", "Screen", "PiBox", "ControlBox"]);
const CAMS = {          // eye, target
  cab: [[-0.55, 1.40, 0.0], [0.42, 1.0, 0.0]],
  driver: [[-0.33, 1.25, -0.36], [0.40, 1.0, 0.03]],
  side: [[0.0, 1.25, 0.95], [0.45, 0.98, 0.0]],
  out: [[-1.6, 2.2, 1.6], [0.40, 0.95, 0.0]],
};

const el = document.getElementById("view");
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
el.appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x1a2633);
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
const sun = new THREE.DirectionalLight(0xffffff, 1.6); sun.position.set(3, 4, 2); scene.add(sun);
const camera = new THREE.PerspectiveCamera(60, 1, 0.02, 50);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

function setCam(name) {
  let [eye, tgt] = CAMS[name];
  if (innerWidth < innerHeight && name !== "out") {      // phone upright: a little further back, still in front of the cage brace
    const d = eye.map((v, i) => v - tgt[i]);
    eye = tgt.map((v, i) => v + d[i] * 1.12);
  }
  camera.position.set(...eye); controls.target.set(...tgt); controls.update();
  document.querySelectorAll("[data-cam]").forEach(b => b.classList.toggle("on", b.dataset.cam === name));
}

const loader = new GLTFLoader();
let car = null, look = null;
loader.load("../model/data/teryx-parts.glb", g => {
  car = g.scene;
  car.traverse(o => {
    if (STOCK.has(o.name)) o.visible = false;
    if (/^Eps/.test(o.name) && o.material) o.material = new THREE.MeshStandardMaterial({ color: 0x111111, roughness: 0.5 });
  });
  scene.add(car);
}, undefined, () => loader.load("../model/teryx.glb", g => { car = g.scene; scene.add(car); }));

function setLook(name) {
  document.querySelectorAll("[data-look]").forEach(b => b.classList.toggle("on", b.dataset.look === name));
  loader.load(`${name}.glb`, g => {
    if (look) scene.remove(look);
    look = g.scene; scene.add(look);
  });
}

document.querySelectorAll("[data-look]").forEach(b => b.onclick = () => setLook(b.dataset.look));
document.querySelectorAll("[data-cam]").forEach(b => b.onclick = () => setCam(b.dataset.cam));
document.getElementById("car").onclick = e => {
  if (!car) return;
  car.visible = !car.visible; e.target.classList.toggle("on", car.visible);
};

function resize() {
  const w = innerWidth, h = innerHeight;
  renderer.setSize(w, h); camera.aspect = w / h; camera.fov = w < h ? 95 : 55; camera.updateProjectionMatrix();
}
addEventListener("resize", resize); resize();
setCam("cab"); setLook("jaws");
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
