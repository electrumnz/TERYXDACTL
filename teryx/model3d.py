"""The Teryx parts model: suspension geometry, masses, and the motor fit check.

    python -m teryx model            check config/teryx-model.yaml, run the fit check,
                                     write docs/motor-fit.md and dash/web/model/data/*.json
    python -m teryx model --check    only check the files are up to date (what CI runs)

Plain Python on purpose (no numpy), so it runs on the Pi, in CI on every OS,
and in Pyodide for the /rig/ page.

Frame: metres, origin on the ground half way between the axles, x forward,
y up, z right. Hard points in the YAML are for the right side (+z).
"""
from __future__ import annotations

import json
import math
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_YAML = ROOT / "config" / "teryx-model.yaml"
DOC = ROOT / "docs" / "motor-fit.md"
DATA = ROOT / "dash" / "web" / "model" / "data"
G = 9.81


# ------------------------------------------------------------------ small vector kit
def add(a, b): return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
def sub(a, b): return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
def mul(a, k): return [a[0] * k, a[1] * k, a[2] * k]
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
def norm(a): return math.sqrt(dot(a, a))
def unit(a):
    n = norm(a)
    return [a[0] / n, a[1] / n, a[2] / n]
def lerp(a, b, t): return add(a, mul(sub(b, a), t))
def mirror(p): return [p[0], p[1], -p[2]]


def rotate(p, origin, axis, ang):
    """Rodrigues: turn point p about the line (origin, axis) by ang radians."""
    k = unit(axis)
    v = sub(p, origin)
    c, s = math.cos(ang), math.sin(ang)
    r = add(add(mul(v, c), mul(cross(k, v), s)), mul(k, dot(k, v) * (1 - c)))
    return add(origin, r)


def rot_vec(v, axis, ang):
    return rotate(v, [0, 0, 0], axis, ang)


def angle_between(a, b):
    c = max(-1.0, min(1.0, dot(unit(a), unit(b))))
    return math.degrees(math.acos(c))


def quat_from_to(a, b):
    """shortest-arc rotation taking direction a to direction b, as (axis, angle)"""
    a, b = unit(a), unit(b)
    ax = cross(a, b)
    s = norm(ax)
    if s < 1e-12:
        return [1, 0, 0], 0.0
    return mul(ax, 1 / s), math.atan2(s, dot(a, b))


def v(x):
    """value of a {v: .., src: ..} entry or a plain number"""
    return x["v"] if isinstance(x, dict) else x


# ------------------------------------------------------------------ load
def load(path: Path = MODEL_YAML) -> dict:
    import yaml
    return yaml.safe_load(path.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ suspension
class Corner:
    """One double-wishbone corner, right side; mirror for the left."""

    def __init__(self, cfg: dict, tyre: dict, track: float, end: str):
        self.end = end
        self.cfg = cfg
        self.lif, self.lir = cfg["lower_in_f"], cfg["lower_in_r"]
        self.uif, self.uir = cfg["upper_in_f"], cfg["upper_in_r"]
        self.lo0, self.uo0 = cfg["lower_out"], cfg["upper_out"]
        self.l_axis = sub(self.lif, self.lir)
        self.u_axis = sub(self.uif, self.uir)
        self.kp_len = norm(sub(self.uo0, self.lo0))
        self.w0 = [cfg["x"], tyre["r"], track / 2]
        self.tyre = tyre
        mid_in = lerp(self.lif, self.lir, 0.5)
        self.shock_low0 = lerp(mid_in, self.lo0, cfg["shock_arm"])
        self.shock_top = cfg["shock_top"]
        self.travel = v(cfg["travel"])
        self.bump = self.travel * cfg.get("bump_share", 0.45)
        self.droop = self.travel - self.bump
        self.steer_max = math.radians(v(cfg.get("steer_max_deg", 0)))
        self._theta_cache: dict = {}

    def _upper_for(self, lo):
        """upper arm angle that keeps the knuckle length, for a lower ball joint at lo"""
        def f(phi):
            return norm(sub(rotate(self.uo0, self.uir, self.u_axis, phi), lo)) - self.kp_len
        # walk out from 0 to bracket the root nearest ride height
        a, b = -0.02, 0.02
        while f(a) * f(b) > 0 and b < 1.5:
            a, b = a - 0.02, b + 0.02
        fa = f(a)
        for _ in range(60):
            m = (a + b) / 2
            fm = f(m)
            if fa * fm <= 0:
                b = m
            else:
                a, fa = m, fm
        return (a + b) / 2

    def pose(self, theta: float, steer: float = 0.0) -> dict:
        """Everything about the corner for a lower-arm angle theta (rad) and steer (rad, + = left turn)."""
        lo = rotate(self.lo0, self.lir, self.l_axis, theta)
        phi = self._upper_for(lo)
        uo = rotate(self.uo0, self.uir, self.u_axis, phi)
        kp0, kp = sub(self.uo0, self.lo0), sub(uo, lo)
        ax1, an1 = quat_from_to(kp0, kp)

        def knuckle(p):                      # move a point fixed to the knuckle
            q = rot_vec(sub(p, self.lo0), ax1, an1)
            if steer:
                q = rot_vec(q, kp, steer)
            return add(lo, q)

        w = knuckle(self.w0)
        spin = sub(knuckle(add(self.w0, [0, 0, 1])), w)
        s_low = rotate(self.shock_low0, self.lir, self.l_axis, theta)
        return {
            "theta": theta, "phi": phi, "lower_out": lo, "upper_out": uo,
            "wheel": w, "spin": unit(spin), "travel": w[1] - self.w0[1],
            "shock_low": s_low, "shock_len": norm(sub(self.shock_top, s_low)),
            "camber": math.degrees(math.asin(max(-1.0, min(1.0, unit(spin)[1])))),
        }

    def theta_for_travel(self, t: float) -> float:
        """lower-arm angle for a wheel travel t (m, + = bump)"""
        key = round(t, 6)
        if key in self._theta_cache:
            return self._theta_cache[key]
        # which way the arm turns for bump depends on the axis direction
        up = 1.0 if self.pose(0.05)["travel"] > 0 else -1.0
        a, b = -0.7, 0.7
        for _ in range(40):
            m = (a + b) / 2
            if self.pose(m * up)["travel"] < t:
                a = m
            else:
                b = m
        self._theta_cache[key] = (a + b) / 2 * up
        return self._theta_cache[key]

    def motion_ratio(self) -> float:
        """shock travel / wheel travel at ride height"""
        d = 0.005
        p1, p2 = self.pose(self.theta_for_travel(-d)), self.pose(self.theta_for_travel(d))
        return abs(p2["shock_len"] - p1["shock_len"]) / (2 * d)

    def sweep(self, n: int = 9) -> list[dict]:
        out = []
        for i in range(n):
            t = -self.droop + self.travel * i / (n - 1)
            out.append(self.pose(self.theta_for_travel(t)))
        return out


def corners(m: dict) -> dict:
    veh = m["vehicle"]
    return {
        "front": Corner(m["suspension"]["front"], veh["tyre_f"], v(veh["track_f"]), "front"),
        "rear": Corner(m["suspension"]["rear"], veh["tyre_r"], v(veh["track_r"]), "rear"),
    }


# ------------------------------------------------------------------ node transforms (glTF frame = sim frame)
def q_axis_angle(axis, ang):
    """quaternion [x, y, z, w] for a turn of ang about axis"""
    k = unit(axis)
    h = ang / 2
    sh = math.sin(h)
    return [k[0] * sh, k[1] * sh, k[2] * sh, math.cos(h)]


def q_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz]


def q_from_to(a, b):
    ax, an = quat_from_to(a, b)
    if an == 0.0:
        # opposite directions: any perpendicular axis
        if dot(unit(a), unit(b)) < 0:
            perp = cross(unit(a), [1, 0, 0]) if abs(unit(a)[0]) < 0.9 else cross(unit(a), [0, 1, 0])
            return q_axis_angle(perp, math.pi)
        return [0.0, 0.0, 0.0, 1.0]
    return q_axis_angle(ax, an)


CORNER_TAGS = (("front", -1, "FL"), ("front", 1, "FR"), ("rear", -1, "RL"), ("rear", 1, "RR"))


def corner_nodes(m: dict, c: Corner, s: int, theta: float, steer: float = 0.0) -> dict:
    """Where each moving node of one corner sits, as {name: (pos, quat[x,y,z,w], scale)} in the sim
    (= glTF) frame. s = -1 left / +1 right. steer: + turns the Teryx left (both sides)."""
    p = c.pose(theta, steer * s)
    ms_ = lambda q: [q[0], q[1], q[2] * s]     # noqa: E731  mirror a point to this side
    # a mirror flips handedness: a turn about axis a becomes a turn about mirror(a) the other way
    qa = lambda axis, ang: q_axis_angle(ms_(axis), ang * s)  # noqa: E731
    out = {}
    out["LowerArm"] = (ms_(c.lir), qa(c.l_axis, theta), [1, 1, 1])
    out["UpperArm"] = (ms_(c.uir), qa(c.u_axis, p["phi"]), [1, 1, 1])
    kp0, kp = sub(c.uo0, c.lo0), sub(p["upper_out"], p["lower_out"])
    ax1, an1 = quat_from_to(kp0, kp)
    q = qa(ax1, an1)
    if steer:
        q = q_mul(qa(kp, steer * s), q)
    out["Knuckle"] = (ms_(p["lower_out"]), q, [1, 1, 1])
    top, slow = ms_(c.shock_top), ms_(p["shock_low"])
    d = sub(slow, top)
    L0 = norm(sub(c.shock_top, c.shock_low0))
    out["Shock"] = (top, q_from_to([0, -1, 0], d), [1, 1, 1])
    out["Spring"] = (top, q_from_to([0, -1, 0], d), [1, norm(d) / L0, 1])
    out["ShockRod"] = (slow, q_from_to([0, 1, 0], mul(d, -1)), [1, 1, 1])
    fin = m["drivetrain"]["front_final" if c.end == "front" else "rear_final"]["pos"]
    inner = [fin[0], fin[1], 0.13 * s]
    w, spin = ms_(p["wheel"]), ms_(p["spin"])
    outer = sub(w, mul(spin, 0.10 * s))
    hv = sub(outer, inner)
    out["HalfShaft"] = (inner, q_from_to([0, 1, 0], hv), [1, norm(hv), 1])
    out["_wheel"] = (w, None, None)
    return out


def corner_table(m: dict, cs: dict, n_travel: int = 13, n_steer: int = 9) -> dict:
    """node transforms over travel (and steer at the front), for the web to look up and blend"""
    out = {}
    for end, s, tag in CORNER_TAGS:
        c = cs[end]
        travels = [-c.droop + c.travel * i / (n_travel - 1) for i in range(n_travel)]
        steers = [-c.steer_max + 2 * c.steer_max * j / (n_steer - 1) for j in range(n_steer)] if c.steer_max else [0.0]
        rows = []
        for t in travels:
            th = c.theta_for_travel(t)
            row = []
            for st in steers:
                nodes = corner_nodes(m, c, s, th, st)
                row.append({k + tag: [round(x, 4) for x in (v[0] + v[1] + v[2])]
                            for k, v in nodes.items() if not k.startswith("_")})
            rows.append(row)
        out[tag] = {"travel": [round(t, 4) for t in travels], "steer": [round(x, 4) for x in steers], "nodes": rows}
    return out


# ------------------------------------------------------------------ motor unit geometry
def unit_frame(dir_: int, side: int, roll_deg: float, x_face: float, axis_y: float):
    """Map motor-unit local coords to the vehicle. dir_ +1 = motor toward the front.
    side +1 = motor on the right. roll lifts the motor round the output shaft."""
    r = math.radians(roll_deg)

    def to_vehicle(p):
        lx, ly, lz = p
        # roll about the local x (output shaft): motor at +z goes up for +roll
        y2 = ly * math.cos(r) + lz * math.sin(r)
        z2 = -ly * math.sin(r) + lz * math.cos(r)
        return [x_face + dir_ * lx, axis_y + y2, side * z2]
    return to_vehicle


def unit_samples(mu: dict, step: float = 0.012) -> list[tuple[list, str]]:
    """points on the outside of the motor unit, in its local frame, with the bit they belong to"""
    pts = []
    gb = mu["gearbox"]
    can = mu["can"]

    def ring(x, r, yc, zc, what, n=None):
        n = n or max(12, int(2 * math.pi * r / step))
        for i in range(n):
            a = 2 * math.pi * i / n
            pts.append(([x, yc + r * math.sin(a), zc + r * math.cos(a)], what))

    prisms = gb.get("cover_prisms", []) + gb.get("case_prisms", [])
    if prisms:                                                   # the case as traced off the scan, level by level
        for pr in prisms:
            yz = pr["yz"]
            for x in pr["x"]:
                for i, (y, z) in enumerate(yz):
                    y1, z1 = yz[(i + 1) % len(yz)]
                    k = max(1, int(math.hypot(y1 - y, z1 - z) / step))
                    for j in range(k):
                        t = j / k
                        pts.append(([x, y + (y1 - y) * t, z + (z1 - z) * t], "gearbox"))
    else:
        for lobe in gb["lobes"]:
            zc, yc, r = lobe[:3]
            lx0, lx1 = (lobe[3], lobe[4]) if len(lobe) > 4 else (gb["x0"], gb["x1"])
            for x in (lx0, (lx0 + lx1) / 2, lx1):
                ring(x, r, yc, zc, "gearbox")
    fb = mu.get("front_bell")
    if fb:                                                       # round front bell and its four bolt lugs
        for x in (fb["x0"], fb["x2"]):
            ring(x, fb["r"], 0, can["z"], "motor front bell")
            for a in fb["lugs_deg"]:
                a = math.radians(a)
                ring(x, fb["lug_r"], fb["lug_d"] * math.sin(a), can["z"] + fb["lug_d"] * math.cos(a), "motor front bell", 8)
    x0 = can.get("x0", gb["x1"])
    x1 = x0 + can["len"]
    nx = max(2, int((x1 - x0) / step))
    for j in range(nx + 1):
        ring(x0 + (x1 - x0) * j / nx, can["r"], 0, can["z"], "motor can")
    tf = mu.get("tail_flange")
    if tf:                                                       # round end bell and its four ears
        for x in (tf["x0"], tf["x1"]):
            ring(x, tf["r"], 0, can["z"], "motor end bell")
            for a in tf.get("ears_deg", []):
                a = math.radians(a)
                ring(x, tf["ear_r"], tf["ear_d"] * math.sin(a), can["z"] + tf["ear_d"] * math.cos(a), "motor end bell", 8)
        x1 = tf["x1"]
    ec = mu.get("end_cap")
    if ec:
        x1 += ec["len"]
        ring(x1, ec["r"], 0, can["z"], "motor end cover")
    else:
        for rr in (can["r"] * 0.5, can["r"] * 0.9):
            ring(x1, rr, 0, can["z"], "motor can")
    ob = mu["output_boss"]
    oj = mu.get("output_joint")
    for xx, d in ((gb["x0"] - ob.get("len_far", ob["len"]), -1), (gb["x1"] + ob["len"], 1)):
        ring(xx, ob["r"], 0, 0, "output boss", 16)
        if oj:                                                   # the U-joint just outside the boss, as wide as it swings
            for dx in (-0.015, 0.015):
                ring(xx + d * (oj["offset"] + dx), oj["r"], 0, 0, "output knuckle", 16)
    return pts


def box_sdf(p, centre, size):
    q = [abs(p[i] - centre[i]) - size[i] / 2 for i in range(3)]
    outside = math.sqrt(sum(max(c, 0) ** 2 for c in q))
    inside = min(max(q[0], q[1], q[2]), 0)
    return outside + inside


def seg_point_dist(p, a, b):
    ab = sub(b, a)
    t = max(0.0, min(1.0, dot(sub(p, a), ab) / dot(ab, ab)))
    return norm(sub(p, add(a, mul(ab, t))))


def seg_seg_dist(a0, a1, b0, b1, n=40):
    return min(seg_point_dist(lerp(a0, a1, i / n), b0, b1) for i in range(n + 1))


# ------------------------------------------------------------------ fit check
def cross_offset(ob: dict, z: float) -> float:
    """How far a chassis cross member sits out along x at this z, for a member that kinks out and back
    (`bow` at its middle, straight again `bow_half` from the centre line). 0 for a straight one."""
    b, h = ob.get("bow", 0.0), ob.get("bow_half", 0.0)
    return b * max(0.0, 1.0 - abs(z - ob["centre"][2]) / h) if b and h else 0.0


def cross_pieces(ob: dict) -> list[tuple[float, float, float, float]]:
    """A cross member as straight pieces along z: (z0, z1, x shift at z0, x shift at z1)."""
    c, half = ob["centre"][2], ob["size"][2] / 2
    b, h = ob.get("bow", 0.0), ob.get("bow_half", 0.0)
    if not (b and h) or h >= half:
        return [(c - half, c + half, 0.0, 0.0)]
    return [(c - half, c - h, 0.0, 0.0), (c - h, c, 0.0, b), (c, c + h, b, 0.0), (c + h, c + half, 0.0, 0.0)]


def mount_beams(m: dict) -> list[dict]:
    """The mount beams that run rail to rail under the motor unit (Sam, 18 Dec 2026: "motor sits over both
    beam A and B"). Each: its span along the unit (local x0..x1) and the height of its top face."""
    mt, mu = m.get("mounts") or {}, m["motor_unit"]
    out = []
    for name, bd in (mt.get("beams") or {}).items():
        holes = mu["mount_holes"][bd["plate"]]
        xs = [h[0] for k, h in holes.items() if k != "face"]
        hx, face = sum(xs) / len(xs), holes["face"]
        th = mt["plates"][bd["plate"]].get("thick", mt["plate"]["thick"])
        size = mt["beam"]["size"]
        if bd.get("lap", "back") == "front":                      # beam on the motor's side of the plate, under the motor
            x1 = hx
            x0 = hx - face * size
        else:                                                     # beam behind the plate, over packers
            x0 = hx + face * (th + bd.get("packer", mt.get("packer", 0.0)))
            x1 = x0 + face * size
        x0, x1 = sorted((x0, x1))
        out.append({"name": name, "x0": x0, "x1": x1, "top": mt["beam"]["top"] - bd.get("drop", 0.0),
                    "size": size, "plate": bd["plate"], "gap": mt.get("beam_gap", 0.005)})
    return out


def shaft_ends(dt: dict) -> tuple:
    """Where the shaft from each gearbox output ends: the stock rear stub and front prop shaft ends, or with
    drivetrain.custom_shafts (Sam, 21 Dec 2026: "all the shafts will be custom-made") the inputs of the two
    finals themselves."""
    if dt.get("custom_shafts"):
        return dt["rear_final"]["input"], dt["front_final"]["input"]
    return dt["rear_stub"]["end"], dt["front_prop"]["end"]


def fit_option(m: dict, dir_: int, side: int, roll: float, near: dict | None = None,
               x_face: float | None = None, axis_y: float | None = None) -> dict:
    """Best place along x and height for one orientation, and what it gives.
    near: an earlier result; only look close to its place along x (used to fine-tune the roll).
    x_face: the place along x is fixed (motor_unit.place); only the height is searched."""
    mu, dt, bay = m["motor_unit"], m["drivetrain"], m["bay"]
    gb_t = mu["gearbox"]["x1"]
    rear_end, front_end = shaft_ends(dt)
    ok_ang, max_ang = dt["ujoint_good_deg"], dt["ujoint_max_deg"]
    samples = unit_samples(mu, 0.03)
    beams = mount_beams(m)
    over = [[b for b in beams if b["x0"] - 5e-4 <= p[0] <= b["x1"] + 5e-4] for p, _ in samples]
    best = None
    ys = [0.36 + 0.01 * i for i in range(15)]                      # output shaft height 0.36 .. 0.50
    xs = [rear_end[0] + 0.06 + 0.02 * i for i in range(35)]       # rearmost face position
    if near:
        xs = [near["x_rear_face"] + 0.02 * i for i in (-1, 0, 1)]
    if x_face is not None:
        xs = [x_face if dir_ > 0 else x_face - gb_t]
    if axis_y is not None:                                        # height pinned too: plates are already made for it
        ys = [axis_y]

    def evaluate(axis_y, x_r):
        # x_r is the rearmost gearbox face; work out the local origin face for this direction
        x_face = x_r if dir_ > 0 else x_r + gb_t
        f = unit_frame(dir_, side, roll, x_face, axis_y)
        out_r = f([0, 0, 0]) if dir_ > 0 else f([gb_t, 0, 0])
        out_f = f([gb_t, 0, 0]) if dir_ > 0 else f([0, 0, 0])
        ob = mu["output_boss"]                                    # boss sticks out further on the motor side
        far, near_ = ob.get("len_far", ob["len"]), ob["len"]
        out_r = add(out_r, [-(far if dir_ > 0 else near_), 0, 0])
        out_f = add(out_f, [near_ if dir_ > 0 else far, 0, 0])
        if out_f[0] >= front_end[0] - 0.08:
            return None
        # a U-joint at each output: the shaft runs straight out to the joint and only angles off from there
        jo = mu.get("output_joint", {}).get("offset", 0.0)
        jnt_r, jnt_f = add(out_r, [-jo, 0, 0]), add(out_f, [jo, 0, 0])
        # clearances to the bay, and to the mount beams that pass under the unit
        clear, worst, over_beam = 9.0, "", 9.0
        for (p, what), bs in zip(samples, over):
            q = f(p)
            for b in bs:
                over_beam = min(over_beam, q[1] - b["top"])
                if q[1] - b["top"] < b["gap"]:
                    return None
            for ob in bay["obstacles"]:
                d = box_sdf(q, ob["centre"], ob["size"])
                if d < clear:
                    clear, worst = d, f"{what} to {ob['what']}"
                    if clear < 0.0:
                        return None
        # shafts: from each output to the stub / prop end, angle off the output axis
        ang_r = angle_between(sub(rear_end, jnt_r), [-1, 0, 0])
        ang_f = angle_between(sub(front_end, jnt_f), [1, 0, 0])
        # the shaft that runs beside the motor can: gap to the can
        can = mu["can"]
        cx0 = can.get("x0", gb_t)
        cx1 = mu["tail_flange"]["x1"] if mu.get("tail_flange") else cx0 + can["len"]
        cx1 += mu.get("end_cap", {}).get("len", 0)
        c0, c1 = f([cx0, 0, can["z"]]), f([cx1, 0, can["z"]])
        # beside the can the shaft is a plain spinning tube; its U-joint is at the far end
        sh = dt["front_prop"] if dir_ > 0 else dt["rear_stub"]
        sh0, sh1 = (jnt_f, front_end) if dir_ > 0 else (jnt_r, rear_end)
        shaft_gap = min(seg_seg_dist(sh0, sh1, c0, c1, 20) - can["r"] - sh["tube_r"],
                        seg_point_dist(sh1, c0, c1) - can["r"] - sh["joint_r"])
        len_r = norm(sub(rear_end, jnt_r))                         # joint centre to joint centre
        len_f = norm(sub(front_end, jnt_f))
        low = min(f(p)[1] for p, _ in samples)
        # lowest shaft angles first (that is the outputs as low as they go), then the least roll (motor lowest)
        score = (clear < 0.01, shaft_gap < 0.01, max(ang_r, ang_f) > ok_ang,
                 round(max(ang_r, ang_f), 1), roll, -round(min(clear, shaft_gap), 3))
        res = {
            "dir": dir_, "side": side, "roll": roll, "x_rear_face": round(x_r, 3), "axis_y": round(axis_y, 3),
            "x_face": round(x_face, 3), "out_rear": [round(c, 3) for c in out_r], "out_front": [round(c, 3) for c in out_f],
            "joint_rear": [round(c, 3) for c in jnt_r], "joint_front": [round(c, 3) for c in jnt_f],
            "ang_rear": round(ang_r, 1), "ang_front": round(ang_f, 1),
            "len_rear": round(len_r, 3), "len_front": round(len_f, 3),
            "clear": round(clear, 3), "clear_what": worst, "shaft_gap": round(shaft_gap, 3),
            "lowest": round(low, 3), "score": score,
            "ok": max(ang_r, ang_f) <= max_ang and shaft_gap >= 0.01 and clear >= 0.01,
        }
        if beams:
            res["over_beams"] = round(over_beam, 3)
        return res

    for axis_y, x_r in product(ys, xs):
        cand = evaluate(axis_y, x_r)
        if cand and (best is None or cand["score"] < best["score"]):
            best = cand
    if best is not None and axis_y is None:                       # then creep down a millimetre at a time: outputs as low as they go
        y0 = best["axis_y"]
        for k in range(1, 10):
            cand = evaluate(round(y0 - 0.001 * k, 3), best["x_rear_face"])
            if cand and cand["score"] < best["score"]:
                best = cand
    if best is None:
        return {"dir": dir_, "side": side, "roll": roll, "ok": False, "none": True}
    return best


def level_roll(m: dict, dir_: int, side: int) -> float | None:
    """The turn round the output shaft that puts motor_unit.level_holes level with each other (Sam, 18 Dec 2026:
    "rotate motor more to get 1 and 7 horizontal"), to the nearest half degree. None if no holes are named."""
    names = m["motor_unit"].get("level_holes")
    if not names:
        return None
    a, b = (m["motor_unit"]["mount_holes"]["extra"][n]["at"] for n in names)

    def off(r):
        f = unit_frame(dir_, side, r, 0.0, 0.0)
        return abs(f(a)[1] - f(b)[1])
    return min((r / 2 for r in range(0, 121)), key=off)


def fit_all(m: dict) -> list[dict]:
    opts = [fit_option(m, d, s, r) for d, s, r in product((1, -1), (1, -1), (0, 20, 40))]
    # mirror-image options score the same; prefer the one with the box the right way up
    # (motor on the right when it points forward, on the left when it points back)
    key = lambda o: (not o["ok"], o.get("score", (True,) * 6), o["dir"] * o["side"] < 0)   # noqa: E731
    opts.sort(key=key)
    best = opts[0]
    place = m["motor_unit"].get("place")
    if place:
        # the layout is pinned (which way round, which side, where along x). The turn is either set by two holes
        # that have to sit level, or searched a degree at a time; the height is searched.
        d, sd = place["dir"], place["side"]
        lv = level_roll(m, d, sd)
        tries = [fit_option(m, d, sd, r, x_face=place.get("x_face"), axis_y=place.get("axis_y"))
                 for r in ([lv] if lv is not None else range(0, 41))]
        tries = [t for t in tries if not t.get("none")]
        if tries:
            pinned = min(tries, key=key)
            pinned["pinned"] = True
            if lv is not None:
                pinned["level_holes"] = list(m["motor_unit"]["level_holes"])
            opts = [pinned] + [o for o in opts if (o["dir"], o["side"]) != (d, sd)]
    elif best.get("ok") and mount_beams(m):
        # fine-tune the roll of the winner, a degree at a time: with beams under the motor the best roll is the
        # one that just lifts the motor over them while the outputs stay as low as the skid plate allows
        tries = [fit_option(m, best["dir"], best["side"], r, near=best)
                 for r in range(max(0, best["roll"] - 19), best["roll"] + 20) if r != best["roll"]]
        better = min([best] + [t for t in tries if not t.get("none")], key=key)
        opts[0] = better
    return opts


def option_name(o: dict) -> str:
    end = "towards the front" if o["dir"] > 0 else "towards the back"
    side = "passenger side (right)" if o["side"] > 0 else "driver side (left)"
    roll = f", rolled up {o['roll']:g} deg" if o["roll"] else ""
    return f"motor {end}, on the {side}{roll}"


def cv_angles(c: Corner, diff_z: float = 0.13, outer_in: float = 0.10) -> dict:
    """worst half-shaft (CV) angles over full travel and steering"""
    inner = [c.cfg["x"], c.w0[1], diff_z]
    worst_in = worst_out = 0.0
    steers = [0.0] if not c.steer_max else [-c.steer_max, 0.0, c.steer_max]
    for p in c.sweep(11):
        for s in steers:
            q = c.pose(p["theta"], s)
            outer = sub(q["wheel"], mul(q["spin"], outer_in))
            shaft = sub(outer, inner)
            worst_in = max(worst_in, angle_between(shaft, [0, 0, 1]))
            worst_out = max(worst_out, angle_between(shaft, q["spin"]))
    return {"inner": round(worst_in, 1), "outer": round(worst_out, 1)}


# ------------------------------------------------------------------ masses and springs
def masses(m: dict, motor_pos=None) -> dict:
    items = []
    for p in m["parts"]:
        pos = p.get("pos") or (lerp(p["from"], p["to"], 0.5) if "from" in p else None)
        if pos is None:
            raise ValueError(f"part {p['id']} has no position")
        items.append((p["id"], p["mass"], pos))
    items.append(("motor_unit", v(m["motor_unit"]["mass"]), motor_pos or [-0.3, 0.45, 0.07]))
    items.append(("people", m["vehicle"]["people"]["mass"], m["vehicle"]["people"]["pos"]))
    sprung = sum(i[1] for i in items)
    cog = [sum(i[1] * i[2][k] for i in items) / sprung for k in range(3)]
    uf, ur = v(m["unsprung"]["front"]), v(m["unsprung"]["rear"])
    wb = v(m["vehicle"]["wheelbase"])
    fx = m["suspension"]["front"]["x"]
    front_share = (cog[0] - (fx - wb)) / wb
    return {
        "sprung": round(sprung, 1), "unsprung_front": uf, "unsprung_rear": ur,
        "total": round(sprung + 2 * uf + 2 * ur, 1), "cog": [round(c, 3) for c in cog],
        "sprung_corner_front": round(sprung * front_share / 2, 1),
        "sprung_corner_rear": round(sprung * (1 - front_share) / 2, 1),
        "front_share": round(front_share, 3), "items": items,
    }


def springs(m: dict, cs: dict, ms: dict) -> dict:
    out = {}
    for end in ("front", "rear"):
        c, cfg = cs[end], m["suspension"][end]
        mass = ms[f"sprung_corner_{end}"]
        wheel_rate = mass * (2 * math.pi * cfg["ride_freq_hz"]) ** 2
        mr = c.motion_ratio()
        out[end] = {
            "corner_mass": mass, "wheel_rate_n_m": round(wheel_rate), "motion_ratio": round(mr, 3),
            "spring_rate_n_mm": round(wheel_rate / mr ** 2 / 1000, 1),
            "damping_n_s_m": round(2 * cfg["damping_ratio"] * math.sqrt(wheel_rate * mass)),
            "static_sag": round(mass * G / wheel_rate, 3),
            "travel": c.travel, "bump": round(c.bump, 3), "droop": round(c.droop, 3),
        }
    return out


def gearing(m: dict) -> list[dict]:
    mu, dt, veh = m["motor_unit"], m["drivetrain"], m["vehicle"]
    final = v(dt["rear_final"]["ratio"])
    r = v(veh["rolling_r"])
    mot = mu["motor"]
    rows = []
    for ratio in (6, 8, 10, 12):
        tot = ratio * final
        top = v(mot["max_rpm"]) / tot * 2 * math.pi * r / 60 * 3.6
        rated = v(mot["rated_rpm"]) / tot * 2 * math.pi * r / 60 * 3.6
        thrust = v(mot["peak_torque_nm"]) * tot * 0.88 / r
        rows.append({"ratio": ratio, "total": round(tot, 2), "top_kmh": round(top, 1),
                     "rated_kmh": round(rated, 1), "thrust_n": round(thrust)})
    return rows


# ------------------------------------------------------------------ outputs
def build(m: dict | None = None) -> dict:
    m = m or load()
    cs = corners(m)
    opts = fit_all(m)
    best = opts[0]
    f = unit_frame(best["dir"], best["side"], best["roll"], best["x_face"], best["axis_y"]) if not best.get("none") else None
    motor_cog = f([0.25, 0, 0.09]) if f else None
    ms = masses(m, motor_cog)
    sp = springs(m, cs, ms)
    cv = {end: cv_angles(c) for end, c in cs.items()}
    # how low the motor unit gets at full bump (body comes down by the bump travel)
    bump = min(cs["front"].bump, cs["rear"].bump)
    return {"model": m, "corners": cs, "options": opts, "best": best, "masses": ms,
            "springs": sp, "cv": cv, "gearing": gearing(m), "bump": bump}


def fit_json(r: dict) -> dict:
    """what the Blender script and the web viewer read"""
    b, cs = r["best"], r["corners"]
    corner_data = {}
    for end, c in cs.items():
        corner_data[end] = {
            "sweep": [{"travel": round(p["travel"], 4), "theta": round(p["theta"], 5), "phi": round(p["phi"], 5),
                       "wheel": [round(x, 4) for x in p["wheel"]], "shock_len": round(p["shock_len"], 4)}
                      for p in c.sweep(21)],
            "steer_max": round(c.steer_max, 4),
        }
    return {
        "frame": "metres; x forward, y up, z right; origin on the ground mid-wheelbase",
        "motor_unit": {k: b[k] for k in ("dir", "side", "roll", "x_face", "axis_y", "out_rear", "out_front", "joint_rear", "joint_front",
                                         "ang_rear", "ang_front", "len_rear", "len_front", "clear", "clear_what",
                                         "shaft_gap", "lowest", "ok") if k in b},
        "options": [{k: o[k] for k in o if k != "score"} | {"name": option_name(o)} for o in r["options"]],
        "masses": {k: val for k, val in r["masses"].items() if k != "items"},
        "springs": r["springs"], "cv": r["cv"], "gearing": r["gearing"], "corners": corner_data,
    }


def physics_json(r: dict) -> dict:
    """numbers for the web physics (dash/web/model/data/vehicle.json)"""
    m, ms, sp = r["model"], r["masses"], r["springs"]
    veh, mu, dt = m["vehicle"], m["motor_unit"], m["drivetrain"]
    I = [0.0, 0.0, 0.0]
    cog = ms["cog"]
    for _, mass, pos in ms["items"]:
        d = sub(pos, cog)
        I[0] += mass * (d[1] ** 2 + d[2] ** 2)
        I[1] += mass * (d[0] ** 2 + d[2] ** 2)
        I[2] += mass * (d[0] ** 2 + d[1] ** 2)
    # the lumped parts miss their own size; add a box of the body for the rest
    I = [round(I[0] * 1.4, 1), round(I[1] * 1.25, 1), round(I[2] * 1.25, 1)]
    wheels = []
    for end, x, tyre, track in (("front", m["suspension"]["front"]["x"], veh["tyre_f"], v(veh["track_f"])),
                                ("rear", m["suspension"]["rear"]["x"], veh["tyre_r"], v(veh["track_r"]))):
        for s in (-1, 1):
            wheels.append({"name": f"{end}_{'l' if s < 0 else 'r'}", "end": end, "x": x, "z": s * track / 2,
                           "r": tyre["r"], "w": tyre["w"], "steer": end == "front",
                           "k": sp[end]["wheel_rate_n_m"], "c": sp[end]["damping_n_s_m"],
                           "bump": sp[end]["bump"], "droop": sp[end]["droop"],
                           "unsprung": ms[f"unsprung_{end}"]})
    return {
        "sprung_mass": ms["sprung"], "cog": cog, "inertia": I, "wheels": wheels,
        "ride_y": veh["tyre_f"]["r"],
        "motor": {"peak_nm": v(mu["motor"]["peak_torque_nm"]), "rated_kw": v(mu["motor"]["rated_kw"]),
                  "max_rpm": v(mu["motor"]["max_rpm"]), "rated_rpm": v(mu["motor"]["rated_rpm"]),
                  "box_ratio": v(mu["ratio"])},
        "final_ratio": v(dt["rear_final"]["ratio"]), "steer_max": r["corners"]["front"].steer_max,
        "rolling_r": v(veh["rolling_r"]),
        "rear_locked": m["drivetrain"]["rear_final"].get("lock", "none") == "none",
        "corners": corner_table(m, r["corners"]),
        "note": "made by python -m teryx model from config/teryx-model.yaml; guesses are listed in docs/motor-fit.md",
    }


def manifest(r: dict) -> dict:
    b, dt = r["best"], r["model"]["drivetrain"]
    items = [
        {"label": "Motor unit clearance to the bay", "value": f"{b['clear'] * 1000:.0f} mm ({b['clear_what']})",
         "ok": b["clear"] >= 0.01, "focus": "Motor"},
        {"label": "Prop shaft gap to the motor can", "value": f"{b['shaft_gap'] * 1000:.0f} mm", "ok": b["shaft_gap"] >= 0.01,
         "focus": "Motor"},
        {"label": "Rear shaft angle at the output knuckle", "value": f"{b['ang_rear']} deg",
         "ok": b["ang_rear"] <= dt["ujoint_good_deg"], "focus": "PropRear"},
        {"label": "Front shaft angle at the output knuckle", "value": f"{b['ang_front']} deg",
         "ok": b["ang_front"] <= dt["ujoint_good_deg"], "focus": "PropFront"},
        *([{"label": "Motor over mount beams " + " and ".join(x["name"] for x in mount_beams(r["model"])),
            "value": f"{b['over_beams'] * 1000:.0f} mm of air", "ok": b["over_beams"] >= 0.005, "focus": "MotorMountBeams"}]
          if b.get("over_beams") is not None else []),
        {"label": "Lowest point of the motor unit", "value": f"{b['lowest'] * 1000:.0f} mm off the ground",
         "ok": b["lowest"] >= v(r["model"]["vehicle"]["ground_clearance"]), "focus": "Motor"},
        {"label": "Front CV angles (inner / outer), full travel + lock",
         "value": f"{r['cv']['front']['inner']} / {r['cv']['front']['outer']} deg",
         "ok": r["cv"]["front"]["inner"] <= dt["cv_limit_inner_deg"] and r["cv"]["front"]["outer"] <= dt["cv_limit_outer_deg"],
         "focus": "HalfShaftFR"},
        {"label": "Rear CV angles (inner / outer), full travel",
         "value": f"{r['cv']['rear']['inner']} / {r['cv']['rear']['outer']} deg",
         "ok": r["cv"]["rear"]["inner"] <= dt["cv_limit_inner_deg"] and r["cv"]["rear"]["outer"] <= dt["cv_limit_outer_deg"],
         "focus": "HalfShaftRR"},
    ]
    return {
        "title": "Teryx parts model", "glb": "teryx-parts.glb",
        "note": "Every part separate. Motor placed by the fit check (docs/motor-fit.md). Guesses are marked there.",
        "layers": [
            {"id": "body", "label": "Body", "on": True}, {"id": "chassis", "label": "Chassis", "on": True},
            {"id": "suspension", "label": "Suspension", "on": True}, {"id": "wheels", "label": "Wheels", "on": True},
            {"id": "drivetrain", "label": "Drivetrain", "on": True}, {"id": "motor", "label": "Motor", "on": True},
            {"id": "added", "label": "Our parts", "on": True}, {"id": "lights", "label": "Lights", "on": True},
            {"id": "bay", "label": "Bay limits", "on": False},
        ],
        "fit": {"focus": "Motor", "items": items},
    }


def mm(x): return f"{x * 1000:.0f} mm"


def doc(r: dict) -> str:
    m, b = r["model"], r["best"]
    L = []
    w = L.append
    w("# Fitting the motor: the parts model and fit check")
    w("")
    w("Made by `python -m teryx model` from `config/teryx-model.yaml`. Don't edit this file by hand:")
    w("change the YAML (put real measurements in it as they come) and run the command again.")
    w("The Blender model (`teryx/web/virtual/blender/build_parts.py`) and the /model/ viewer read the")
    w("same numbers, so the motor sits in the same place everywhere.")
    w("")
    w("## The Blender model")
    w("")
    w("`python teryx/web/virtual/blender/build_parts.py --blend teryx-parts.blend` (needs `pip install")
    w("bpy==5.2.4`) builds the Teryx as about 100 separate parts: frame, arms, knuckles, shocks and")
    w("springs, wheels, half shafts, diffs, prop shafts, the motor unit and its mount, the bodywork")
    w("(one piece per material), the tray on its hinge, and our parts (pack, controller, Pi box,")
    w("control box, screen, winch, EPS column, actuators, lights). Each has a `layer` property and,")
    w("for our parts, `mass_kg` and a note. Three animations: **Articulate** (each corner through its")
    w("full travel, diagonal twist then all up and down), **Steer** (lock to lock) and **Tray**. The")
    w("suspension moves on its real pivots, solved from the hard points, not just slid up and down.")
    w("It also writes `dash/web/model/data/teryx-parts.glb` for the [3D model page](https://electrumnz.github.io/TERYXDACTL/model/).")
    w("With `--scan` and `--motor-scan` it adds Sam's scans as see-through ghosts to the .blend only")
    w("(`tools/scan/motor_square.py` squares the motor scan up in the motor's own frame without bending it). The drawn motor")
    w("matches its scan to within 5 mm over about nine tenths of the faces you can see, and every mount hole sits on the scan's hole.")
    w("")
    w("## What the motor unit is")
    w("")
    w("Measured off Sam's scan of it (5 Dec 2026), squared up without bending it, and checked against the photos:")
    w("")
    mu = m["motor_unit"]
    w(f"- Finned AC motor can about {mm(2 * mu['can']['r'])} across and {mm(mu['can']['len'])} long, "
      f"with a round end bell {mm(2 * mu['tail_flange']['r'])} across.")
    w(f"- Reduction box on one end, about {mm(mu['gearbox']['x1'])} thick at the output and about 350 mm long, with the "
      f"**output shaft parallel to the motor, {mm(mu['can']['z'])} to one side, at the same height**.")
    w("- The output has a splined bore on **both faces** of the box (one beside the motor, one on the")
    w("  far face). So it can drive forwards and backwards at once, like a transfer case. That's how it")
    w("  fits a Teryx: rear face to the rear final drive, front face to the front prop shaft.")
    w("- Whole unit about 530 x 320 x 250 mm, about 40 kg (Shinegle listing).")
    w("- **Still to find out** (none of this shows in a scan): the spline size and count in the bores,")
    w("  the bolt holes on the feet, and the ratio. Turn the output one turn by hand and count the")
    w("  motor turns. Also check whether both outputs turn the same way at the same speed (a straight")
    w("  through shaft) or opposite ways (a diff inside).")
    w("")
    w("## Best place for it")
    w("")
    if b.get("none"):
        w("**No option fits with the numbers in the YAML.** Check the bay obstacles.")
    else:
        w(f"**{option_name(b)[0].upper() + option_name(b)[1:]}**, output shaft on the centre line, "
          f"{mm(b['axis_y'])} off the ground, rear face of the box at x = {b['x_rear_face']:.3f} m.")
        w("")
        w("| Check | Result | OK? |")
        w("|---|---|---|")
        for it in manifest(r)["fit"]["items"]:
            w(f"| {it['label']} | {it['value']} | {'yes' if it['ok'] else '**no**'} |")
        if m["drivetrain"].get("custom_shafts"):
            w(f"| Custom rear shaft, knuckle at the output to the rear final's input | {mm(b['len_rear'])} between joint centres | |")
            w(f"| Custom front shaft, knuckle at the output to the front final's input | {mm(b['len_front'])} between joint centres | |")
        else:
            w(f"| New rear coupler shaft, knuckle at the output to the rear stub's yoke | {mm(b['len_rear'])} between joint centres | |")
            w(f"| New front shaft, knuckle at the output to the front prop shaft's end | {mm(b['len_front'])} between joint centres | |")
    w("")
    w("Both outputs are splined bores, so both shafts need a male spline at the box end to match it,")
    w("and a yoke or spline at the other end to match the Kawasaki parts. A driveline shop can make")
    w("those once the splines are measured.")
    w("")
    w("### Every way round we tried")
    w("")
    w("For each one the script slides the unit along the bay and up and down to find its best spot.")
    w("Left and right come out the same while the bay is drawn the same both sides, so each is shown once.")
    w("The box can only sit feet down one way round for each end: motor on the right if it points")
    w("forward, on the left if it points back. The mirror image means the box upside down (check")
    w("the breather and drain plug before doing that).")
    w("")
    w("| Option | Fits? | Clearance | Shaft gap to can | Shaft angle rear / front | Lowest point |")
    w("|---|---|---|---|---|---|")
    shown = []
    for o in r["options"]:
        same = {k: o.get(k) for k in ("dir", "roll", "clear", "shaft_gap", "ang_rear", "ang_front", "lowest")}
        if same in shown:       # the bay is the same both sides, so skip the mirror image
            continue
        shown.append(same)
        if o.get("none"):
            w(f"| {option_name(o)} | no | | | | |")
            continue
        w(f"| {option_name(o)} | {'yes' if o['ok'] else 'no'} | {mm(o['clear'])} | {mm(o['shaft_gap'])} | "
          f"{o['ang_rear']} / {o['ang_front']} deg | {mm(o['lowest'])} |")
    w("")
    w("## Suspension and half shafts")
    w("")
    w("Both ends are double wishbones. The diffs are bolted to the frame, so the prop shafts don't move")
    w("with the suspension; only the half shafts do.")
    w("")
    w("| | Front | Rear |")
    w("|---|---|---|")
    sp = r["springs"]
    for key, label, fmt in (("travel", "Wheel travel", mm), ("bump", "  of which bump", mm), ("droop", "  of which droop", mm),
                            ("motion_ratio", "Shock motion ratio", lambda x: f"{x:.2f}"),
                            ("corner_mass", "Sprung mass per corner", lambda x: f"{x:.0f} kg"),
                            ("spring_rate_n_mm", "Spring rate it needs", lambda x: f"{x} N/mm"),
                            ("static_sag", "Static sag", mm)):
        w(f"| {label} | {fmt(sp['front'][key])} | {fmt(sp['rear'][key])} |")
    w(f"| Worst CV angle, inner / outer | {r['cv']['front']['inner']} / {r['cv']['front']['outer']} deg "
      f"(full travel and full lock) | {r['cv']['rear']['inner']} / {r['cv']['rear']['outer']} deg |")
    w("")
    ms = r["masses"]
    w(f"Weight with the motor where it's placed above and two people aboard: {ms['total']:.0f} kg, "
      f"{ms['front_share'] * 100:.0f}% on the front. Centre of gravity {mm(ms['cog'][1])} up.")
    w("")
    w("## Gearing")
    w("")
    w("Rear final drive 4.375:1 (Kawasaki). Shinegle sells the reduction box from 6:1 to 12:1 and we")
    w(f"don't know which this one is (the YAML guesses {v(mu['ratio']):g}:1). Speeds at "
      f"{v(mu['motor']['max_rpm'])} rpm (top) and {v(mu['motor']['rated_rpm'])} rpm (rated):")
    w("")
    w("| Box ratio | Overall | Top speed | Speed at rated rpm | Pull at the tyres (peak) |")
    w("|---|---|---|---|---|")
    for g in r["gearing"]:
        w(f"| {g['ratio']}:1 | {g['total']}:1 | {g['top_kmh']} km/h | {g['rated_kmh']} km/h | {g['thrust_n']} N |")
    w("")
    w("## Guesses to measure")
    w("")
    w("These set where the motor goes. Measure them on the Teryx, put them in `config/teryx-model.yaml`,")
    w("run `python -m teryx model`, and the fit, the Blender model and the viewer all update.")
    w("")
    if m["drivetrain"].get("custom_shafts"):
        w("1. **Rear final input**: how high its centre is, and left/right of centre (now")
        w(f"   {m['drivetrain']['rear_final']['input']}). The shafts are custom-made, so its place along the")
        w("   vehicle only sets the shaft length.")
        w(f"2. **Front final input**: same (now {m['drivetrain']['front_final']['input']}). Do both inputs")
        w("   point level, straight along the vehicle?")
    else:
        w("1. **Rear stub yoke centre**: how far forward of the rear axle, how high, and left/right of")
        w(f"   centre (now {m['drivetrain']['rear_stub']['end']}).")
        w(f"2. **Front prop shaft rear end**: same (now {m['drivetrain']['front_prop']['end']}). Is it a")
        w("   spline, a yoke or a U-joint at that end?")
    w("3. **Frame rails in the bay**: size and position of the lower rails and the cross members at the")
    w("   front and back of the seat bay, and the skid plate height.")
    w("4. **Seat bases**: how low they sit over the bay.")
    w("5. **Motor unit**: spline size, foot bolt holes, ratio (see above).")
    w("6. Suspension pick-up points are drawn to match the wheels and body in the scan, not measured.")
    w("")
    w("## Sources")
    w("")
    w("- Teryx 750 FI 4x4 service manual: final reduction 4.375 (35/8), transmission high 3.549, low")
    w("  5.536, primary 3.200 to 0.721. [lenmoto copy](https://files.lenmoto.ru/manuals/documents/1/3/14/144.pdf)")
    w("- Spec sheet (wheelbase, tracks, tyres, ground clearance, double A-arms):")
    w("  [totalmotorcycle](https://www.totalmotorcycle.com/ATV-Quad/2013ATVmodels/2013-Kawasaki-Teryx750FI4x4)")
    w("- Shinegle 7.5 kW 72 V AC motor (about 40 kg, 120 Nm peak, 3000/6000 rpm) and its 6:1 to 12:1")
    w("  boxes: [Alibaba listing](https://www.alibaba.com/product-detail/SHINEGLE-7-5KW-72V-AC-Motor_1600084919810.html),")
    w("  [E Smart Way](https://e-smartway.com/products/shinegle-15kw-96v-72v-60v-ac-motors-electric-motor-controller-axle-gearbox-vw-beetle-electric-conversion-kit-for-boat-utv-electric-vehicle)")
    w("- Motor unit and bay sizes: Sam's scans and photos, 5 Dec 2026 (not in the repo).")
    w("")
    return "\n".join(L)


def outputs(r: dict | None = None) -> dict[Path, str]:
    r = r or build()
    dump = lambda o: json.dumps(o, indent=1) + "\n"   # noqa: E731
    return {
        DOC: doc(r),
        DATA / "fit.json": dump(fit_json(r)),
        DATA / "vehicle.json": json.dumps(physics_json(r), separators=(",", ":")) + "\n",
        DATA / "manifest.json": dump(manifest(r)),
    }


def check_model(m: dict) -> list[str]:
    """problems with the YAML itself"""
    problems = []
    import yaml  # noqa: F401
    wiring_path = ROOT / "config" / "wiring.yaml"
    devices = set()
    if wiring_path.exists():
        import yaml as _y
        devices = set((_y.safe_load(wiring_path.read_text(encoding="utf-8")) or {}).get("devices", {}))
    seen = set()
    for p in m["parts"]:
        if p["id"] in seen:
            problems.append(f"part {p['id']} is listed twice")
        seen.add(p["id"])
        if "mass" not in p:
            problems.append(f"part {p['id']} has no mass")
        if p.get("wiring") and devices and p["wiring"] not in devices:
            problems.append(f"part {p['id']} names wiring device {p['wiring']}, which isn't in config/wiring.yaml")
    return problems


def main(check: bool = False) -> int:
    m = load()
    problems = check_model(m)
    for p in problems:
        print("PROBLEM:", p)
    r = build(m)
    outs = outputs(r)
    if check:
        stale = [p for p, t in outs.items() if not p.exists() or p.read_text(encoding="utf-8") != t]
        for p in stale:
            print(f"stale: {p.relative_to(ROOT)} (run python -m teryx model)")
        return 1 if (stale or problems) else 0
    for p, t in outs.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(t, encoding="utf-8", newline="\n")
        print("wrote", p.relative_to(ROOT))
    b = r["best"]
    print("best:", option_name(b), "| clear", b.get("clear"), "| shaft gap", b.get("shaft_gap"),
          "| U-joints", b.get("ang_rear"), b.get("ang_front"))
    return 1 if problems else 0
