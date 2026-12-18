// Teryx driving physics (dash/web/js/vehicle3d/physics.js). Run by tests/test_physics_js.py,
// or: node tests/js/physics.test.mjs
import assert from "node:assert/strict";
import fs from "node:fs";
import { Teryx, Terrain, cornerNodes, COURSES } from "../../dash/web/js/vehicle3d/physics.js";

const here = new URL(".", import.meta.url);
const spec = JSON.parse(fs.readFileSync(new URL("../../dash/web/model/data/vehicle.json", here)));
const fit = JSON.parse(fs.readFileSync(new URL("../../dash/web/model/data/fit.json", here)));

function run(car, input, seconds) {
  car.input = input;
  for (let i = 0; i < seconds * 60; i++) car.step(1 / 60);
  return car.state();
}

// Sits at ride height on flat ground and stays still.
{
  const car = new Teryx(spec, new Terrain("flat"));
  const s = run(car, {}, 3);
  for (const w of Object.values(s.wheels)) assert.ok(Math.abs(w.travel) < 0.012, `settles near ride height: ${w.travel}`);
  assert.ok(Math.abs(s.speedKmh) < 0.2);
  assert.ok(Math.abs(s.pitchDeg) < 1 && Math.abs(s.rollDeg) < 1);
}

// Top speed matches the gearing worked out in Python (motor max rpm through box and final drive).
{
  const car = new Teryx(spec, new Terrain("flat"));
  run(car, {}, 1);
  const s = run(car, { throttle: 1, dir: 1 }, 8);
  const ratio = spec.motor.box_ratio;
  const want = fit.gearing.find((g) => g.ratio === ratio)?.top_kmh;
  if (want) assert.ok(Math.abs(s.speedKmh - want) / want < 0.1, `top speed ${s.speedKmh} vs ${want}`);
  assert.ok(s.pos[0] > 10, "it went forwards");
  // and the brakes stop it
  const b = run(car, { brake: 1, dir: 1 }, 3);
  assert.ok(Math.abs(b.speedKmh) < 0.3, `stopped: ${b.speedKmh}`);
}

// Reverse goes backwards.
{
  const car = new Teryx(spec, new Terrain("flat"));
  run(car, {}, 1);
  const s = run(car, { throttle: 0.3, dir: -1 }, 2);
  assert.ok(s.pos[0] < -0.5 && s.speedKmh < -1, "backwards");
}

// Steering left turns it left (heading toward -z) and the body leans out of the turn.
{
  const car = new Teryx(spec, new Terrain("flat"));
  run(car, {}, 1);
  run(car, { throttle: 0.5, dir: 1 }, 2);
  const s = run(car, { throttle: 0.3, dir: 1, steer: 0.7 }, 1.5);
  assert.ok(s.pos[2] < -0.3, `turned left: z ${s.pos[2]}`);
  assert.ok(s.wheels.front_r.travel > s.wheels.front_l.travel, "outside (right) corner squats in a left turn");
}

// One side on mud in 4WD: an open front diff spins a wheel, locking it stops the spinning.
{
  const spinFrames = (diff) => {
    const car = new Teryx(spec, new Terrain("mud"));
    run(car, {}, 1);
    car.input = { throttle: 0.4, dir: 1, fourwd: true, diff };
    let n = 0;
    for (let i = 0; i < 60 * 6; i++) { car.step(1 / 60); n += Object.values(car.state().wheels).filter((w) => w.spinning).length; }
    return n;
  };
  const open = spinFrames(0), locked = spinFrames(1);
  assert.ok(open > 50 && locked < open / 5, `open ${open} vs locked ${locked}`);
}

// Every course runs without blowing up, and the twister really twists the suspension.
for (const kind of Object.keys(COURSES)) {
  const car = new Teryx(spec, new Terrain(kind));
  run(car, {}, 1);
  car.input = { throttle: 0.25, dir: 1, fourwd: true, diff: 1 };
  let maxTravel = 0;
  for (let i = 0; i < 60 * 8; i++) {
    car.step(1 / 60);
    const s = car.state();
    for (const v of [...s.pos, ...s.q]) assert.ok(Number.isFinite(v), `${kind}: finite`);
    for (const w of Object.values(s.wheels)) maxTravel = Math.max(maxTravel, Math.abs(w.travel));
  }
  const s = car.state();
  assert.ok(s.upright > 0.7, `${kind}: stays on its wheels`);
  assert.ok(s.pos[0] > 3, `${kind}: gets along the course (${s.pos[0].toFixed(1)} m)`);
  if (kind === "twist") assert.ok(maxTravel > 0.06, `twister moves the wheels ${maxTravel}`);
}

// The pose table: at ride height and straight ahead the knuckle sits on its static ball joint.
{
  const n = cornerNodes(spec.corners, "front_r", 0, 0);
  assert.ok(n.KnuckleFR && n.LowerArmFR && n.HalfShaftFR);
  const c = spec.corners.FR;
  const mid = c.nodes[Math.floor(c.travel.length / 2)][Math.floor(c.steer.length / 2)].KnuckleFR;
  // the table's middle row is 0 travel only if it's symmetric; just check we land between rows
  assert.ok(Math.abs(n.KnuckleFR[1] - mid[1]) < 0.05);
  const up = cornerNodes(spec.corners, "front_r", 0.08, 0), down = cornerNodes(spec.corners, "front_r", -0.1, 0);
  assert.ok(up.KnuckleFR[1] > down.KnuckleFR[1] + 0.15, "knuckle rises with travel");
}
console.log("physics ok");
