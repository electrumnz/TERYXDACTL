// Printed T. rex dash viewer: the sculpted dash sat in the body model. Frame: metres, x forward, y up, z right.
import * as THREE from "three";
import { OrbitControls } from "../vendor/three/OrbitControls.js";
import { GLTFLoader } from "../vendor/three/GLTFLoader.js";
import { RoomEnvironment } from "../vendor/three/RoomEnvironment.js";

const STOCK = new Set(["Body_Dash", "Body_DashCubby", "Body_GaugePod", "Body_GaugeScreen", "Body_DashIgnition",
  "Body_DashSwitches", "Body_DashKnob", "Screen", "PiBox", "ControlBox", "EpsColumn", "EpsMotor"]);
const CAMS = {          // eye, target
  cab: [[-0.56, 1.40, 0.0], [0.42, 0.985, 0.0]],
  driver: [[-0.33, 1.25, -0.36], [0.40, 1.0, 0.04]],
  close: [[0.05, 1.20, 0.30], [0.40, 1.02, 0.36]],
  out: [[-1.6, 2.2, 1.6], [0.40, 0.95, 0.0]],
};

const el = document.getElementById("view");
const note = document.getElementById("note");
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
el.appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x1a2633);
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(-3, 4, 2); scene.add(sun);
const camera = new THREE.PerspectiveCamera(60, 1, 0.02, 50);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

function setCam(name) {
  let [eye, tgt] = CAMS[name];
  if (innerWidth < innerHeight && name !== "out") {      // phone upright: a little further back
    const d = eye.map((v, i) => v - tgt[i]);
    eye = tgt.map((v, i) => v + d[i] * 1.12);
  }
  camera.position.set(...eye); controls.target.set(...tgt); controls.update();
  document.querySelectorAll("[data-cam]").forEach(b => b.classList.toggle("on", b.dataset.cam === name));
}

const loader = new GLTFLoader();
let car = null;
loader.load("../model/data/teryx-parts.glb", g => {
  car = g.scene;
  car.traverse(o => { if (STOCK.has(o.name)) o.visible = false; });
  scene.add(car);
}, undefined, () => {});
loader.load("rex.glb", g => {
  // the file is in millimetre-true metres already; just add it
  scene.add(g.scene);
  note.textContent = "Drag to look round, pinch to zoom. Leather panels, red piping and spikes are all real print shape. The leather wraps over the screen's frame, and the screen surround pulls out with the screen.";
}, undefined, () => { note.textContent = "The dash model did not load."; });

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
setCam("cab");
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
