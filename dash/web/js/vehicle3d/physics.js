// Teryx driving physics: our own small vehicle model, no physics library (MIT, runs on the Pi).
//
// One rigid body (the sprung Teryx) on four wheels. Each wheel has a spring and damper along the
// body's up axis (rates from data/vehicle.json, which python -m teryx model works out from the
// YAML), a tyre that grips by slip (a simple Pacejka-style curve with a friction circle), and its
// own spin. The drivetrain is the real layout: motor -> reduction box -> through shaft to the rear
// final drive (rear wheels locked together) and, in 4WD, to the front final drive through a
// variable lock front diff (0 = open, 1 = locked, like Sam's lever). Brakes on all four.
//
// Frame: metres, x forward, y up, z right (the sim / glTF frame). Fixed small steps (1/400 s) so
// it behaves the same on a phone, a PC and the Pi.
//
//   import { Teryx, Terrain } from "./physics.js";
//   const car = new Teryx(vehicleJson, new Terrain("twist"));
//   car.input = { throttle: 0.5, brake: 0, steer: 0, dir: 1, fourwd: true, diff: 0.5 };
//   car.step(1 / 60);         // advance real time
//   car.state()               // pose, speed, wheel travel/spin/slip, motor rpm and torque

const G = 9.81;

// ------------------------------------------------------------------ tiny vector / quaternion kit
const v3 = (x = 0, y = 0, z = 0) => [x, y, z];
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const len = (a) => Math.hypot(a[0], a[1], a[2]);
const norm = (a) => { const l = len(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

// quaternions are [x, y, z, w]
function qrot(q, v) {
  const [x, y, z, w] = q;
  const tx = 2 * (y * v[2] - z * v[1]), ty = 2 * (z * v[0] - x * v[2]), tz = 2 * (x * v[1] - y * v[0]);
  return [v[0] + w * tx + (y * tz - z * ty), v[1] + w * ty + (z * tx - x * tz), v[2] + w * tz + (x * ty - y * tx)];
}
const qconj = (q) => [-q[0], -q[1], -q[2], q[3]];
function qmul(a, b) {
  return [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
    a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
}
function qnorm(q) { const l = Math.hypot(...q) || 1; return q.map((c) => c / l); }
export function qFromAxis(axis, ang) { const s = Math.sin(ang / 2), a = norm(axis); return [a[0] * s, a[1] * s, a[2] * s, Math.cos(ang / 2)]; }

// ------------------------------------------------------------------ ground
// A height function with a few made-up courses. Small, smooth, deterministic.
function hash(i, j) { const s = Math.sin(i * 127.1 + j * 311.7) * 43758.5453; return s - Math.floor(s); }
function smoothBump(d, r) { if (d >= r) return 0; const t = d / r; return (1 - t * t) * (1 - t * t); }

export const COURSES = {
  flat: { label: "Flat", mu: 0.8 },
  bumps: { label: "Bumpy track", mu: 0.75 },
  twist: { label: "Twister (diagonal holes)", mu: 0.7 },
  rocks: { label: "Rock garden", mu: 0.85 },
  hill: { label: "Hill (25%)", mu: 0.75 },
  mud: { label: "Slippery side (one side mud)", mu: 0.75 },
};

export class Terrain {
  constructor(kind = "flat") { this.kind = COURSES[kind] ? kind : "flat"; this.mu0 = COURSES[this.kind].mu; }
  height(x, z) {
    switch (this.kind) {
      case "bumps": return x > 3 ? 0.06 * Math.sin(x * 1.7) * Math.cos(z * 0.9) + 0.04 * Math.sin(x * 4.1 + z) : 0;
      case "twist": {
        // holes and humps 0.25 m deep/high, side to side, spaced so one corner drops while its diagonal climbs
        if (x < 4) return 0;
        const k = Math.floor((x - 4) / 2.2), cx = 4 + k * 2.2 + 1.1, side = k % 2 ? 1 : -1;
        const d1 = Math.hypot((x - cx) / 1.0, (z - side * 0.62) / 0.55);
        const d2 = Math.hypot((x - cx) / 1.0, (z + side * 0.62) / 0.55);
        return 0.28 * smoothBump(d1, 1) - 0.18 * smoothBump(d2, 1);
      }
      case "rocks": {
        if (x < 4) return 0;
        let h = 0;
        const i0 = Math.floor(x / 0.9), j0 = Math.floor(z / 0.9);
        for (let i = i0 - 1; i <= i0 + 1; i++) {
          for (let j = j0 - 1; j <= j0 + 1; j++) {
            const r = hash(i, j);
            if (r < 0.45) continue;
            const cx = (i + hash(j, i)) * 0.9, cz = (j + hash(i + 7, j)) * 0.9;
            h = Math.max(h, (0.1 + 0.22 * r) * smoothBump(Math.hypot(x - cx, z - cz), 0.35 + 0.3 * hash(i, j + 3)));
          }
        }
        return h;
      }
      case "hill": return x < 4 ? 0 : x < 6 ? 0.25 * (x - 4) ** 2 / 4 : 0.25 + 0.25 * (x - 6);
      default: return 0;
    }
  }
  mu(x, z) { return this.kind === "mud" && z < 0 && x > 3 ? 0.25 : this.mu0; }
  normal(x, z) {
    const e = 0.02;
    const dx = (this.height(x + e, z) - this.height(x - e, z)) / (2 * e);
    const dz = (this.height(x, z + e) - this.height(x, z - e)) / (2 * e);
    return norm([-dx, 1, -dz]);
  }
}

// ------------------------------------------------------------------ tyre curve
// force fraction for a slip: rises steeply, peaks near the slip that grips best, falls off a bit
const curve = (s, B, C = 1.6) => Math.sin(C * Math.atan(B * s));

// ------------------------------------------------------------------ the Teryx
export class Teryx {
  constructor(spec, terrain = new Terrain()) {
    this.spec = spec;
    this.terrain = terrain;
    this.dt = 1 / 400;
    this.m = spec.sprung_mass + spec.wheels.reduce((a, w) => a + w.unsprung, 0);
    this.cog = spec.cog;                        // body frame origin = the Teryx's own frame at rest
    const I = spec.inertia;
    this.I = [I[0], I[1], I[2]];
    this.Iw = 1.1;                              // one wheel + tyre + hub, kg m2 (guess)
    this.Jmotor = 0.025;                        // motor rotor, kg m2 (guess for a 7.5 kW AC motor)
    this.boxRatio = spec.motor.box_ratio;
    this.finalRatio = spec.final_ratio;
    this.brakeMax = 900;                        // Nm per wheel, full pedal (guess)
    this.input = { throttle: 0, brake: 0, steer: 0, dir: 1, fourwd: false, diff: 0, park: false };
    // static load per wheel so each spring holds its corner at ride height on level ground
    const wb = spec.wheels.find((w) => w.end === "front").x - spec.wheels.find((w) => w.end === "rear").x;
    const fx = spec.wheels.find((w) => w.end === "front").x;
    const frontShare = (spec.cog[0] - (fx - wb)) / wb;
    this.wheels = spec.wheels.map((w) => ({
      ...w,
      mount: [w.x, w.r, w.z],                   // wheel centre at ride height, body frame
      preload: this.m * G * (w.end === "front" ? frontShare : 1 - frontShare) / 2,   // massless wheels: all weight on the springs
      travel: 0, travelV: 0, spin: 0, omega: 0, contact: false, load: 0, slip: 0, slipAngle: 0, fx: 0, fy: 0,
      steerAng: 0,
    }));
    this.reset();
  }

  reset(x = 0, heading = 0) {
    const y0 = this.terrain.height(x, 0);
    this.pos = v3(x, y0 - 0.005, 0);            // body frame origin (on the ground at mid-wheelbase at rest)
    this.q = qFromAxis([0, 1, 0], heading);
    this.vel = v3();
    this.angVel = v3();                         // world frame
    for (const w of this.wheels) { w.travel = 0; w.travelV = 0; w.omega = 0; w.spin = 0; }
    this.diffDelta = 0;                         // front left/right speed difference (open diff DOF)
    this.t = 0;
    this.motorRpm = 0;
    this.motorTorque = 0;
  }

  toWorld(p) { return add(this.pos, qrot(this.q, p)); }
  // velocity of a world point fixed to the body
  pointVel(pw) { const r = sub(pw, this.toWorld(this.cog)); return add(this.vel, cross(this.angVel, r)); }

  motorTorqueAt(rpm, throttle) {
    const mot = this.spec.motor;
    const a = Math.abs(rpm);
    if (a >= mot.max_rpm) return 0;
    const tPeak = mot.peak_nm;
    // constant torque to base speed, then constant power (peak power about twice rated, typical for AC)
    const base = (2 * mot.rated_kw * 1000) / tPeak * 60 / (2 * Math.PI);
    const t = a < base ? tPeak : tPeak * base / a;
    return t * throttle;
  }

  step(realDt) {
    this.acc = Math.min((this.acc || 0) + realDt, 0.25);   // a tab that slept does not catch up forever
    while (this.acc >= this.dt) { this.substep(this.dt); this.acc -= this.dt; }
  }

  substep(dt) {
    const T = this.terrain, inp = this.input;
    const up = qrot(this.q, [0, 1, 0]), fwd = qrot(this.q, [1, 0, 0]);
    const cogW = this.toWorld(this.cog);
    let F = [0, -this.m * G, 0], Tq = v3();
    const r = this.spec.rolling_r;
    const steer = (inp.steer || 0) * this.spec.steer_max;
    // ---- suspension and contact: find each wheel's travel from the ground under it
    for (const w of this.wheels) {
      w.steerAng = w.steer ? steer : 0;
      const top = this.toWorld([w.x, w.r + w.bump, w.z]);           // wheel centre at full bump
      // how far the centre must slide down the body's down axis to sit on the ground
      let reach = 0;
      for (let k = 0; k < 4; k++) {
        const c = sub(top, mul(up, reach));
        reach += ((c[1] - w.r) - T.height(c[0], c[2])) / Math.max(0.3, up[1]);
      }
      const travel = w.bump - reach;                                   // past +bump = on the bump stop
      const old = w.travel;
      w.contact = travel > -w.droop;
      w.travel = Math.max(-w.droop, Math.min(w.bump, travel));
      w.travelV = (w.travel - old) / dt;
      const centre = sub(top, mul(up, w.bump - w.travel));
      const cp = [centre[0], T.height(centre[0], centre[2]), centre[2]];
      // spring + damper, bump stop past the end of travel
      let Fs = 0;
      if (w.contact) {
        Fs = w.preload + w.k * w.travel + w.c * w.travelV;
        if (travel > w.bump) Fs += 200000 * (travel - w.bump) + 4000 * Math.max(0, w.travelV);
        Fs = Math.max(0, Fs);
      }
      w.load = Fs;
      const nrm = T.normal(cp[0], cp[2]);
      // ---- tyre: slip along and across the wheel
      let fx = 0, fy = 0;
      const wheelFwd0 = qrot(qmul(this.q, qFromAxis([0, 1, 0], w.steerAng)), [1, 0, 0]);
      const wf = norm(sub(wheelFwd0, mul(nrm, dot(wheelFwd0, nrm))));
      const wl = cross(nrm, wf);                                       // points left
      if (w.contact && Fs > 0) {
        const vc = this.pointVel(cp);
        const vl = dot(vc, wf), vy = dot(vc, wl);
        const mu = T.mu(cp[0], cp[2]);
        const denom = Math.max(Math.abs(vl), 1.5);
        w.slip = (w.omega * r - vl) / denom;
        w.slipAngle = Math.atan2(vy, Math.max(Math.abs(vl), 1.0));
        fx = mu * Fs * curve(w.slip, 9);
        fy = -mu * Fs * curve(w.slipAngle * 1.0, 7);
        const tot = Math.hypot(fx, fy), cap = mu * Fs;
        if (tot > cap) { fx *= cap / tot; fy *= cap / tot; }
        // how hard fx pulls the wheel back toward rolling, per rad/s (for the stiff spin update)
        w.dfx = mu * Fs * 9 * 1.6 * r / denom;
      } else { w.slip = 0; w.slipAngle = 0; w.dfx = 0; }
      w.fx = fx; w.fy = fy;
      const f = add(add(mul(up, Fs), mul(wf, fx)), mul(wl, fy));
      F = add(F, f);
      Tq = add(Tq, cross(sub(cp, cogW), f));
      w.cp = cp;
    }
    // ---- drivetrain: motor -> box -> through shaft (rear locked; front carrier in 4WD)
    const G_ = this.boxRatio * this.finalRatio;
    const dir = inp.dir || 0;
    const [FL, FR, RL, RR] = this.wheelsByName();
    const rearW = (RL.omega + RR.omega) / 2;
    this.motorRpm = rearW * G_ * 60 / (2 * Math.PI);
    const throttle = inp.park ? 0 : Math.max(0, Math.min(1, inp.throttle || 0));
    let Tm = dir ? this.motorTorqueAt(this.motorRpm, throttle) * dir : 0;
    if (dir && Math.sign(this.motorRpm) === -dir && Math.abs(this.motorRpm) > 50) Tm = this.motorTorqueAt(0, throttle) * dir; // pushing against roll: regen-style hold
    this.motorTorque = Tm;
    const Tdrive = Tm * G_ * 0.9;                                      // at the wheels, in total
    const brake = inp.park ? 1 : Math.max(0, Math.min(1, inp.brake || 0));
    const Tb = brake * this.brakeMax;
    const Jdrv = this.Jmotor * G_ * G_;
    // one stiff semi-implicit update per group of wheels that turn together
    const fwd4 = !!inp.fourwd;
    const group = fwd4 ? [RL, RR, FL, FR] : [RL, RR];
    {
      let torque = Tdrive, J = Jdrv, d = 0;
      for (const w of group) { torque -= w.fx * r; J += this.Iw; d += w.dfx * r; }
      let om = (rearW + dt * (torque + d * rearW) / J) / (1 + dt * d / J);   // linearised tyre: stable at any step
      om = this.brakeTo(om, Tb * group.length, J, dt);
      // front open diff: carrier at the rear speed, left/right differ by diffDelta
      RL.omega = RR.omega = om;
      if (fwd4) {
        // the difference between front wheels: tyre torques push it, the lock clutch holds it
        const lock = Math.max(0, Math.min(1, inp.diff || 0));
        const tauDelta = (-FL.fx * r + FR.fx * r) / 2;
        const Jd = this.Iw / 2;
        const dk = (FL.dfx + FR.dfx) * r / 2;
        let dd = (this.diffDelta + dt * (tauDelta + dk * this.diffDelta) / Jd) / (1 + dt * dk / Jd);
        // lock clutch: up to lock * 1500 Nm to pull the two sides together
        const cap = lock * 1500;
        const needed = Math.abs(dd) * Jd / dt;
        dd = needed <= cap ? 0 : dd - Math.sign(dd) * cap * dt / Jd;
        if (lock >= 0.999) dd = 0;
        this.diffDelta = dd;
        FL.omega = om - dd; FR.omega = om + dd;
      }
    }
    if (!fwd4) {
      for (const w of [FL, FR]) {
        const om = (w.omega + dt * (-w.fx * r + w.dfx * r * w.omega) / this.Iw) / (1 + dt * w.dfx * r / this.Iw);
        w.omega = this.brakeTo(om, Tb, this.Iw, dt);
      }
    }
    for (const w of this.wheels) w.spin = (w.spin + w.omega * dt) % (2 * Math.PI);
    // ---- body
    F = add(F, mul(this.vel, -0.4 * len(this.vel)));                  // a little air drag
    this.vel = add(this.vel, mul(F, dt / this.m));
    // angular: torque into body frame, divide by inertia, back out
    const Tb_ = qrot(qconj(this.q), Tq);
    const wb_ = qrot(qconj(this.q), this.angVel);
    const Iw_ = [this.I[0] * wb_[0], this.I[1] * wb_[1], this.I[2] * wb_[2]];
    const gyro = cross(wb_, Iw_);
    const dw = [(Tb_[0] - gyro[0]) / this.I[0], (Tb_[1] - gyro[1]) / this.I[1], (Tb_[2] - gyro[2]) / this.I[2]];
    this.angVel = qrot(this.q, add(wb_, mul(dw, dt)));
    // move the cog, then put the frame origin back relative to it
    const cogNew = add(cogW, mul(this.vel, dt));
    const wl = len(this.angVel);
    if (wl > 1e-9) this.q = qnorm(qmul(qFromAxis(this.angVel, wl * dt), this.q));
    this.pos = sub(cogNew, qrot(this.q, this.cog));
    this.t += dt;
    this.speed = dot(this.vel, fwd);
  }

  brakeTo(om, Tb, J, dt) {
    if (Tb <= 0) return om;
    const dOm = Tb * dt / J;
    return Math.abs(om) <= dOm ? 0 : om - Math.sign(om) * dOm;
  }

  wheelsByName() {
    const by = Object.fromEntries(this.wheels.map((w) => [w.name, w]));
    return [by.front_l, by.front_r, by.rear_l, by.rear_r];
  }

  state() {
    const up = qrot(this.q, [0, 1, 0]), fwd = qrot(this.q, [1, 0, 0]);
    return {
      t: this.t, pos: this.pos, q: this.q,
      speedKmh: (this.speed || 0) * 3.6,
      pitchDeg: Math.asin(Math.max(-1, Math.min(1, fwd[1]))) * 180 / Math.PI,
      rollDeg: Math.asin(Math.max(-1, Math.min(1, -qrot(this.q, [0, 0, 1])[1]))) * 180 / Math.PI,
      upright: up[1],
      motorRpm: this.motorRpm, motorTorque: this.motorTorque,
      wheels: Object.fromEntries(this.wheels.map((w) => [w.name, {
        travel: w.travel, spin: w.spin, omega: w.omega, steer: w.steerAng, load: w.load, slip: w.slip,
        contact: w.contact, spinning: w.contact && Math.abs(w.slip) > 0.3,
      }])),
    };
  }
}

// ------------------------------------------------------------------ posing the GLB from a state
// vehicle.json has a table of node transforms per corner (travel x steer) worked out by
// teryx/model3d.py, the same numbers the Blender model uses. Blend between the nearest rows.
const TAGS = { front_l: "FL", front_r: "FR", rear_l: "RL", rear_r: "RR" };

function lerpArr(a, b, t) { return a.map((x, i) => x + (b[i] - x) * t); }
function slerp(a, b, t) {
  let d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
  const bb = d < 0 ? b.map((x) => -x) : b;
  d = Math.abs(d);
  if (d > 0.9995) return qnorm(lerpArr(a, bb, t));
  const th = Math.acos(d), s = Math.sin(th);
  const wa = Math.sin((1 - t) * th) / s, wb = Math.sin(t * th) / s;
  return a.map((x, i) => x * wa + bb[i] * wb);
}
function find(arr, v) {
  if (arr.length === 1) return [0, 0, 0];
  if (v <= arr[0]) return [0, 1, 0];
  for (let i = 0; i < arr.length - 1; i++) if (v <= arr[i + 1]) return [i, i + 1, (v - arr[i]) / (arr[i + 1] - arr[i])];
  return [arr.length - 2, arr.length - 1, 1];
}
const mix = (A, B, t) => {
  const out = {};
  for (const k of Object.keys(A)) {
    const a = A[k], b = B[k];
    out[k] = [...lerpArr(a.slice(0, 3), b.slice(0, 3), t), ...slerp(a.slice(3, 7), b.slice(3, 7), t), ...lerpArr(a.slice(7), b.slice(7), t)];
  }
  return out;
};

// {nodeName: [px,py,pz, qx,qy,qz,qw, sx,sy,sz]} for one corner
export function cornerNodes(corners, wheelName, travel, steer) {
  const c = corners[TAGS[wheelName]];
  const [i0, i1, ti] = find(c.travel, travel);
  const [j0, j1, tj] = find(c.steer, steer);
  const row = (i) => mix(c.nodes[i][j0], c.nodes[i][j1], tj);
  return mix(row(i0), row(i1), ti);
}
