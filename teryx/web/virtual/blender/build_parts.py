"""Build the Teryx as separate parts in Blender: a .blend to work in and a GLB for the web.

    pip install bpy==5.2.4 pyyaml          # Blender as a Python module (Python 3.13)
    python -m teryx model                  # first: places the motor (fit check)
    python teryx/web/virtual/blender/build_parts.py [--blend out.blend] [--glb out.glb]
                                           [--scan whole.glb] [--motor-scan motor_sq.glb]

Default GLB: dash/web/model/data/teryx-parts.glb (the /model/ viewer). With --blend
it also saves a .blend: open it in Blender, scrub the timeline (or pick the
"Articulate", "Steer" and "Tray" strips in the NLA editor) to see the suspension
work, grab the Motor object to try it somewhere else. --scan / --motor-scan
add Sam's scans as see-through ghosts (only in the .blend, never in the repo).

Every part is its own object, named and tagged with a `layer` custom property
(exported to glTF extras) that the viewer uses for its layer toggles:
body, chassis, suspension, wheels, drivetrain, motor, added, lights, bay.

Sizes and positions all come from config/teryx-model.yaml, the motor's place
and the suspension movement from teryx/model3d.py, the bodywork from
build_teryx.py. Everything is drawn here from scratch (MIT, no third-party
meshes).
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)


def _arg(flag, default=None):
    if flag in sys.argv:
        i = sys.argv.index(flag)
        return sys.argv[i + 1]
    return default


GLB_OUT = _arg("--glb", os.path.join(ROOT, "dash", "web", "model", "data", "teryx-parts.glb"))
BLEND_OUT = _arg("--blend")
SCAN = _arg("--scan")
MOTOR_SCAN = _arg("--motor-scan")
# build_teryx reads sys.argv for its own output path: hide ours from it
_saved_argv = sys.argv
sys.argv = [sys.argv[0]]
import build_teryx as BT  # noqa: E402  (builds the bodywork pieces into the scene)
import motor_unit as MUB  # noqa: E402  (the motor and transfer case, one object per part)
sys.argv = _saved_argv

import bpy  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Matrix, Quaternion, Vector  # noqa: E402

from teryx import model3d as M3  # noqa: E402

BV = BT.BV
coll = bpy.context.scene.collection
MATS = BT.MATS
R = M3.build()
MODEL = R["model"]
FIT = M3.fit_json(R)


def mat(name, rgb, metal=0.0, rough=0.5, emit=None, alpha=1.0):
    m = BT.mat(name, rgb, metal, rough)
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1)
        bsdf.inputs["Emission Strength"].default_value = 2.0
    if alpha < 1:
        bsdf.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
    return m


mat("Steel", (0.025, 0.027, 0.03), 0.6, 0.45)
mat("MotorAlloy", (0.62, 0.64, 0.66), 0.9, 0.35)
mat("GearCase", (0.28, 0.29, 0.30), 0.55, 0.6)
mat("Shock", (0.75, 0.6, 0.2), 0.9, 0.3)
mat("SpringRed", (0.5, 0.02, 0.02), 0.4, 0.35)
mat("NewPart", (0.95, 0.42, 0.05), 0.3, 0.4)
mat("Mount", (0.10, 0.35, 0.85), 0.3, 0.45)   # planned SHS mount beams
mat("Rust", (0.35, 0.17, 0.09), 0.2, 0.8)
mat("WhitePlastic", (0.8, 0.8, 0.78), 0.0, 0.5)       # motor end cover
mat("Added", (0.9, 0.45, 0.08), 0.1, 0.5)
mat("Battery", (0.08, 0.2, 0.42), 0.2, 0.5)
mat("LightLens", (0.16, 0.16, 0.17), 0.5, 0.12)     # dark lens: the dash and sim light it up
mat("Copper", (0.7, 0.35, 0.15), 0.9, 0.3)
mat("Bay", (1.0, 0.1, 0.1), 0.0, 0.6, alpha=0.25)

OBJS = {}


# ------------------------------------------------------------------ mesh pieces (all in sim coords)
def S2B():
    return BT.SIM_TO_BL()


def _xf(bm, m4):
    bm.transform(S2B() @ m4)
    return bm


def p_box(size, pos, rot=(0, 0, 0), r=0.006):
    bm = BT.rbox(size[0], size[1], size[2], r, 2 if r else 1)
    return BT.bm_xform(bm, pos, rot)


def _aim(a, b):
    """matrix putting a unit-length sim-y cylinder from a to b"""
    a, b = Vector(a), Vector(b)
    d = b - a
    q = Vector((0, 1, 0)).rotation_difference(d.normalized())
    return Matrix.Translation((a + b) / 2) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((1, d.length, 1, 1))


def p_cyl(a, b, r, seg=16, r2=None):
    bm = BT.cyl(r, 1.0, seg, r2)
    return _xf(bm, _aim(a, b))


def p_ball(pos, r, seg=10):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(4, seg // 2), radius=r)
    return _xf(bm, Matrix.Translation(pos))


def p_sweep(pts, r, sides=8, closed=False):
    """tube along a polyline (sim points), parallel-transport frames"""
    P = [Vector(p) for p in pts]
    bm = bmesh.new()
    rings = []
    t_prev = (P[1] - P[0]).normalized()
    n = t_prev.orthogonal().normalized()
    for i, p in enumerate(P):
        if i == 0:
            t = (P[1] - P[0]).normalized()
        elif i == len(P) - 1:
            t = (P[-1] - P[-2]).normalized()
        else:
            t = ((P[i + 1] - P[i]).normalized() + (P[i] - P[i - 1]).normalized()).normalized()
        q = t_prev.rotation_difference(t)
        n = (q @ n).normalized()
        t_prev = t
        b = t.cross(n)
        ring = []
        for k in range(sides):
            a = 2 * math.pi * k / sides
            ring.append(bm.verts.new(p + (n * math.cos(a) + b * math.sin(a)) * r))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(sides):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % sides], rings[i + 1][(k + 1) % sides], rings[i + 1][k]))
    if not closed:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
    bm.normal_update()
    return _xf(bm, Matrix.Identity(4))


def p_helix(a, b, r, turns, wire, steps_per_turn=14):
    a, b = Vector(a), Vector(b)
    pts = []
    n = int(turns * steps_per_turn)
    for i in range(n + 1):
        t = i / n
        ang = 2 * math.pi * turns * t
        pts.append((r * math.cos(ang), t - 0.5, r * math.sin(ang)))   # centred like BT.cyl
    bm = p_sweep_local(pts, wire, 6)
    return _xf(bm, _aim(a, b))


def p_sweep_local(pts, r, sides):
    """like p_sweep but leaves the mesh in sim coords (caller transforms)"""
    bm = p_sweep(pts, r, sides)
    bm.transform(S2B().inverted())
    return bm


def part(name, layer, pieces, pivot=(0, 0, 0), parent=None):
    """join (bmesh in Blender world coords, material name) pieces into one object, origin at pivot (sim)"""
    big = bmesh.new()
    mats = []
    me = bpy.data.meshes.new(name)
    for bm, mname in pieces:
        if mname not in mats:
            mats.append(mname)
        tmp = bpy.data.meshes.new("tmp")
        bm.to_mesh(tmp)
        bm.free()
        for f in tmp.polygons:
            f.material_index = mats.index(mname)
        big.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    big.transform(Matrix.Translation(-BV(*pivot)))
    for f in big.faces:
        f.smooth = True
    for e in big.edges:                                # keep flat ends flat: no shading round hard corners
        if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(48):
            e.smooth = False
    big.to_mesh(me)
    big.free()
    for mname in mats:
        me.materials.append(MATS[mname])
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ob.location = BV(*pivot)
    ob["layer"] = layer
    if parent is not None:
        set_parent(ob, parent)
    OBJS[name] = ob
    return ob


def set_parent(ob, parent):
    w = ob.matrix_world.copy()
    ob.parent = parent
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = parent.matrix_world.inverted() @ w


# ------------------------------------------------------------------ bodywork from build_teryx, one object per PART
def merge_group(objs, prefix, layer, pivot=None):
    """build_teryx tags every object with the real-world part it belongs to (ob["part"]); each part stays its own
    object here, named <group>_<part> (Body_FrontClip, Tray_Tailgate, WheelF_Tyre ...), with the part's own layer
    and where its shape comes from (ob["src"]: scan / not in scan)."""
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    by_part = {}
    for ob in objs:
        pname = ob.get("part") or ob.active_material.name
        if pname.startswith(prefix) and len(pname) > len(prefix):
            pname = pname[len(prefix):]                       # WheelFTyre -> WheelF_Tyre
        by_part.setdefault((pname, ob.active_material.name), []).append(ob)
    out = []
    for (pname, mname), obs in by_part.items():
        big = bmesh.new()
        for ob in obs:
            me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
            tmp = bmesh.new()
            tmp.from_mesh(me)
            tmp.transform(ob.matrix_world)
            tmp.to_mesh(me)
            tmp.free()
            big.from_mesh(me)
            bpy.data.meshes.remove(me)
        bmesh.ops.remove_doubles(big, verts=big.verts, dist=1e-6)
        for f in big.faces:
            f.smooth = True
        for e in big.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(48):
                e.smooth = False
        name = f"{prefix}_{pname}"
        if sum(1 for k in by_part if k[0] == pname) > 1:      # a part in two materials (seat: vinyl + panel)
            name += "_" + mname
        me = bpy.data.meshes.new(name)
        if pivot is not None:
            big.transform(Matrix.Translation(-BV(*pivot)))
        big.to_mesh(me)
        big.free()
        me.materials.append(MATS[mname])
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        if pivot is not None:
            ob.location = BV(*pivot)
        ob["layer"] = obs[0].get("part_layer") or layer
        ob["src"] = obs[0].get("src") or "scan"
        OBJS[name] = ob
        out.append(ob)
    for ob in objs:
        bpy.data.objects.remove(ob, do_unlink=True)
    return out


body_objs = merge_group(BT.PARTS["Body"], "Body", "body")
tray_parts = merge_group(BT.PARTS["Tray"], "Tray", "body", pivot=BT.P0)
wheel_f_parts = merge_group(BT.PARTS["WheelF"], "WheelF", "wheels")
wheel_r_parts = merge_group(BT.PARTS["WheelR"], "WheelR", "wheels")
# tray: one empty on the hinge so it tips as one
tray = bpy.data.objects.new("Tray", None)
coll.objects.link(tray)
tray.location = BV(*BT.P0)
tray["layer"] = "body"
for ob in tray_parts:
    ob.parent = tray
    ob.location = (0, 0, 0)
OBJS["Tray"] = tray


# ------------------------------------------------------------------ chassis (drawn from guesses, see the YAML)
def frame():
    pcs = []
    S = "Steel"
    for s in (-1, 1):
        z = 0.36 * s
        pcs.append((p_box((2.7, 0.045, 0.045), (-0.1, 0.34, z)), S))                      # lower rail
        pcs.append((p_cyl((1.25, 0.34, z), (1.45, 0.42, 0.24 * s), 0.02), S))             # nose
        pcs.append((p_sweep([(-0.62, 0.40, 0.62 * s), (-0.62, 0.58, 0.64 * s), (0.5, 0.58, 0.64 * s),
                             (0.55, 0.44, 0.6 * s)], 0.016), S))                           # cab side / sill
        for x in (-0.62, 0.45):
            pcs.append((p_cyl((x, 0.34, z), (x, 0.40, 0.62 * s), 0.016), S))
        pcs.append((p_sweep([(-1.45, 0.34, z), (-1.45, 0.62, 0.45 * s), (-0.62, 0.62, 0.45 * s),
                             (-0.62, 0.34, z)], 0.017), S))                                # rear subframe
        pcs.append((p_sweep([(1.25, 0.34, z), (1.3, 0.62, 0.3 * s), (0.55, 0.62, 0.3 * s),
                             (0.45, 0.40, z)], 0.016), S))                                 # front subframe
        for end in ("front", "rear"):
            c = MODEL["suspension"][end]
            top = c["shock_top"]
            top = [top[0], top[1], top[2] * s]
            x = c["x"]
            pcs.append((p_cyl((x + 0.12 * math.copysign(1, x), 0.34, z), top, 0.016), S))  # shock tower leg
            pcs.append((p_cyl((x - 0.12 * math.copysign(1, x), 0.34, z), top, 0.016), S))
            pcs.append((p_box((0.05, 0.03, 0.06), top), S))
            for key in ("lower_in_f", "lower_in_r", "upper_in_f", "upper_in_r"):
                p = c[key]
                pcs.append((p_box((0.035, 0.05, 0.05), (p[0], p[1], p[2] * s)), S))          # arm brackets
            # upper arm brackets need something to hang off
            for key in ("upper_in_f", "upper_in_r"):
                p = c[key]
                pcs.append((p_cyl((p[0], 0.34, z), (p[0], p[1], p[2] * s), 0.014), S))
    for x in (1.25, 1.1, 0.6, 0.07, -0.63, -1.2, -1.45):
        pcs.append((p_box((0.045, 0.045, 0.72), (x, 0.34 if x != 0.07 else 0.40, 0)), S))
    pcs.append((p_box((1.5, 0.01, 0.62), (-0.15, 0.30, 0), r=0.0), "DarkAlloy"))          # skid plate
    return part("Frame", "chassis", pcs)


frame()


# ------------------------------------------------------------------ suspension, wheels, half shafts (animated)
CORNERS = R["corners"]


def ms(p, s):
    return [p[0], p[1], p[2] * s]


def build_corner(end, s):
    c = CORNERS[end]
    tag = ("F" if end == "front" else "R") + ("L" if s < 0 else "R")
    lir, lif, lo = ms(c.lir, s), ms(c.lif, s), ms(c.lo0, s)
    uir, uif, uo = ms(c.uir, s), ms(c.uif, s), ms(c.uo0, s)
    S = "Steel"
    low = part(f"LowerArm{tag}", "suspension",
               [(p_sweep([lif, lo, lir], 0.016), S), (p_ball(lo, 0.025), "DarkAlloy"),
                (p_cyl(lerp3(lif, lir, -0.08), lerp3(lif, lir, 0.02), 0.022), S),
                (p_cyl(lerp3(lif, lir, 0.98), lerp3(lif, lir, 1.08), 0.022), S),
                (p_box((0.06, 0.02, 0.06), ms(c.shock_low0, s)), S)], pivot=lir)
    up = part(f"UpperArm{tag}", "suspension",
              [(p_sweep([uif, uo, uir], 0.014), S), (p_ball(uo, 0.02), "DarkAlloy")], pivot=uir)
    w0 = ms(c.w0, s)
    spin_out = 1 if s > 0 else -1
    hub_in = [w0[0], w0[1], w0[2] - spin_out * 0.10]
    kn = part(f"Knuckle{tag}", "suspension",
              [(p_cyl(lo, uo, 0.03), "DarkAlloy"),
               (p_cyl(hub_in, [w0[0], w0[1], w0[2] - spin_out * 0.03], 0.055), "DarkAlloy"),
               (p_cyl([w0[0], w0[1], w0[2] - spin_out * 0.06], [w0[0], w0[1], w0[2] - spin_out * 0.05], 0.09), "Chrome")]
              + ([(p_box((0.12, 0.025, 0.025), [lo[0] - 0.08, lo[1] + 0.12, lo[2] - spin_out * 0.02]), "DarkAlloy")]
                 if end == "front" else []), pivot=lo)
    src = wheel_f_parts if end == "front" else wheel_r_parts
    wheels = []
    for i, ob in enumerate(src):
        w = bpy.data.objects.new(f"Wheel{tag}_{i}", ob.data)
        coll.objects.link(w)
        w["layer"] = "wheels"
        w.parent = kn
        w.location = BV(*w0) - BV(*lo)
        if s < 0:
            w.rotation_euler = (0, 0, math.pi)        # outer face toward -z
        wheels.append(w)
        OBJS[w.name] = w
    # shock: body hangs off the top mount, rod + spring follow the arm
    top = ms(c.shock_top, s)
    slow = ms(c.shock_low0, s)
    L0 = M3.norm(M3.sub(top, slow))
    body_len = 0.55 * L0
    sh = part(f"Shock{tag}", "suspension",
              [(p_cyl((0, 0, 0), (0, -body_len, 0), 0.026), "Shock"), (p_ball((0, 0, 0), 0.02), "Shock")])
    rod = part(f"ShockRod{tag}", "suspension",
               [(p_cyl((0, 0, 0), (0, 0.95 * L0, 0), 0.009), "Chrome"), (p_ball((0, 0, 0), 0.018), "Shock")])
    spring = part(f"Spring{tag}", "suspension", [(p_helix((0, -0.12 * L0, 0), (0, -0.92 * L0, 0), 0.045, 7, 0.008),
                                                  "SpringRed")])
    # half shaft from the diff to the hub
    fin = MODEL["drivetrain"]["front_final" if end == "front" else "rear_final"]["pos"]
    inner = [fin[0], fin[1], 0.13 * s]
    hs = part(f"HalfShaft{tag}", "drivetrain",
              [(p_cyl((0, 0, 0), (0, 1, 0), 0.018), "DarkAlloy"), (p_ball((0, 0, 0), 0.04), "Rubber"),
               (p_ball((0, 1, 0), 0.042), "Rubber")])
    return {"c": c, "s": s, "tag": tag, "low": low, "up": up, "kn": kn, "shock": sh, "rod": rod, "spring": spring,
            "L0": L0, "half": hs, "inner": inner, "lir": lir, "uir": uir, "lo0": lo, "w0": w0}


def lerp3(a, b, t):
    return [a[i] + (b[i] - a[i]) * t for i in range(3)]


def pose_corner(k, theta, steer=0.0):
    """put one corner's objects where model3d.corner_nodes says (the web uses the same numbers)"""
    nodes = M3.corner_nodes(MODEL, k["c"], k["s"], theta, steer)
    objs = {"LowerArm": k["low"], "UpperArm": k["up"], "Knuckle": k["kn"], "Shock": k["shock"],
            "Spring": k["spring"], "ShockRod": k["rod"], "HalfShaft": k["half"]}
    for name, ob in objs.items():
        pos, q, sc = nodes[name]
        ob.rotation_mode = "QUATERNION"
        ob.location = BV(*pos)
        ob.rotation_quaternion = Quaternion((q[3], *BV(q[0], q[1], q[2])))
        ob.scale = (sc[0], sc[2], sc[1])          # sim (x, y, z) -> Blender (x, z, y) for scale


corner_rigs = [build_corner(end, s) for end in ("front", "rear") for s in (-1, 1)]
for ob in wheel_f_parts + wheel_r_parts:          # the copies on the knuckles are the real ones
    bpy.data.objects.remove(ob, do_unlink=True)
for k in corner_rigs:
    pose_corner(k, 0.0)


# ------------------------------------------------------------------ drivetrain
DT = MODEL["drivetrain"]


def ujoint(at, r, mat_name="DarkAlloy"):
    return [(p_box((0.03, 2 * r, 0.03), at, r=0.004), mat_name), (p_box((0.03, 0.03, 2 * r), at, r=0.004), mat_name)]


ff, fr = DT["front_final"], DT["rear_final"]
part("FinalFront", "drivetrain", [(p_box((0.20, 0.18, 0.24), ff["pos"], r=0.04), "GearCase"),
                                  (p_cyl(ff["pos"], ff["input"], 0.04), "GearCase")])
part("FinalRear", "drivetrain", [(p_box((0.22, 0.22, 0.26), fr["pos"], r=0.04), "GearCase"),
                                 (p_cyl(fr["pos"], fr["input"], 0.045), "GearCase"),
                                 (p_cyl([fr["pos"][0] + 0.05, fr["pos"][1] + 0.14, -0.08],
                                        [fr["pos"][0] + 0.05, fr["pos"][1] + 0.14, -0.22], 0.022), "Chrome")])
stub = DT["rear_stub"]
fp = DT["front_prop"]
CUSTOM_SHAFTS = bool(DT.get("custom_shafts"))
REAR_END, FRONT_END = M3.shaft_ends(DT)
if CUSTOM_SHAFTS:
    # Sam (21 Dec 2026): all the shafts are custom-made. Nothing stock is left but the knuckle at each final's
    # input; the new shaft (the Coupler below) runs from the gearbox to there.
    part("PropRear", "drivetrain", ujoint(fr["input"], stub["joint_r"]))
    part("PropFront", "drivetrain", ujoint(ff["input"], fp["joint_r"]))
else:
    part("PropRear", "drivetrain", [(p_cyl(fr["input"], stub["end"], stub["tube_r"]), "DarkAlloy")]
         + ujoint(fr["input"], stub["joint_r"]) + ujoint(stub["end"], stub["joint_r"]))
    part("PropFront", "drivetrain", [(p_cyl(ff["input"], fp["end"], fp["tube_r"]), "DarkAlloy")]
         + ujoint(ff["input"], fp["joint_r"]) + ujoint(fp["end"], fp["joint_r"]))
mfit = FIT["motor_unit"]
if "out_rear" in mfit:
    # each coupler: a straight yoke out of the box, a U-joint, then the shaft angling off to the Kawasaki yoke
    _jr = MODEL["motor_unit"].get("output_joint", {}).get("r", 0.04)
    for _n, _o, _j, _e in (("CouplerRear", mfit["out_rear"], mfit.get("joint_rear", mfit["out_rear"]), REAR_END),
                           ("CouplerFront", mfit["out_front"], mfit.get("joint_front", mfit["out_front"]), FRONT_END)):
        _pcs = [(p_cyl(_j, _e, stub["tube_r"] if CUSTOM_SHAFTS else 0.02), "NewPart")]
        if _j != _o:
            _pcs += [(p_cyl(_o, _j, 0.022), "NewPart")] + ujoint(_j, _jr)
        part(_n, "drivetrain", _pcs)


# ------------------------------------------------------------------ the motor unit, in its own frame
MU = MODEL["motor_unit"]


def _in_poly(y, z, yz):
    n, inside = len(yz), False
    for i in range(n):
        (y0, z0), (y1, z1) = yz[i], yz[(i + 1) % n]
        if (z0 > z) != (z1 > z) and y < y0 + (y1 - y0) * (z - z0) / (z1 - z0):
            inside = not inside
    return inside


def case_reach(mu, x0, x1, centre, ang):
    """how far the traced case reaches out from centre (y, z) along ang (rad, 0 = +z), between depths x0 and x1"""
    gb = mu["gearbox"]
    polys = [pr["yz"] for pr in gb.get("cover_prisms", []) + gb.get("case_prisms", [])
             if pr["x"][0] < x1 - 1e-4 and pr["x"][1] > x0 + 1e-4]
    reach, rr = 0.0, 0.0
    while rr < 0.16:
        y, z = centre[0] + rr * math.sin(ang), centre[1] + rr * math.cos(ang)
        if any(_in_poly(y, z, yz) for yz in polys):
            reach = rr
        rr += 0.001
    return reach


def p_ring_plate(loc_xf, x_face, side, thick, centre, r_in, box, span, seg=40, y_min=None, hug=None, slot=None):
    """flat plate in the motor frame: the ring between a hole of r_in round centre (y, z) and the box
    (y0, y1, z0, z1), over the angle span (deg, 0 = +z, 90 = +y), from x_face out to x_face + side*thick.
    y_min (sim): pull the outer edge in so no part of the plate hangs below it.
    slot (deg): the hole is a U instead, 2*r_in wide with straight sides, open to the box edge that way; span is
    worked out from it and the outline handed back is the plate's true closed shape"""
    cy, cz = centre
    y0, y1, z0, z1 = box
    slot_degs = []
    if slot is not None:
        d = math.radians(slot)
        ends = []
        for sgn in (1, -1):                                 # where each straight side of the U meets the edge of the box
            py, pz_ = cy + sgn * r_in * math.cos(d), cz - sgn * r_in * math.sin(d)
            dy, dz = math.sin(d), math.cos(d)
            us = []
            if dy > 1e-6: us.append((y1 - py) / dy)
            if dy < -1e-6: us.append((y0 - py) / dy)
            if dz > 1e-6: us.append((z1 - pz_) / dz)
            if dz < -1e-6: us.append((z0 - pz_) / dz)
            u = min(us)
            ends.append(math.degrees(math.atan2(py + u * dy - cy, pz_ + u * dz - cz)))
        a_hi = slot + (ends[0] - slot) % 360.0              # the side at slot + 90
        a_lo = slot - (slot - ends[1]) % 360.0              # the side at slot - 90
        span = [a_hi + 0.4, a_lo + 360.0 - 0.4]
        slot_degs = [slot + 90.0, slot + 270.0]             # where the straight sides run into the round end
    a0, a1 = span
    full = (a1 - a0) >= 359.9
    n = seg if full else max(6, int(seg * (a1 - a0) / 360))
    degs = [a0 + (a1 - a0) * i / n for i in range(n if full else n + 1)]
    for sd in slot_degs:
        sd = a0 + (sd - a0) % 360.0
        if a0 < sd < a1 and all(abs(sd - d_) > 0.5 for d_ in degs):
            degs.append(sd)
    for yc_, zc_ in ((y0, z0), (y0, z1), (y1, z0), (y1, z1)):      # an exact point at each corner of the box
        a = a0 + (math.degrees(math.atan2(yc_ - cy, zc_ - cz)) - a0) % 360.0
        if a < a1 - 0.5 and all(abs(a - d) > 0.5 for d in degs) and (full or a > a0 + 0.5):
            degs.append(a)
    angs = [math.radians(d) for d in sorted(degs)]
    inner, outer = [], []
    for a in angs:
        dy, dz = math.sin(a), math.cos(a)
        ts = []
        if dy > 1e-6: ts.append((y1 - cy) / dy)
        if dy < -1e-6: ts.append((y0 - cy) / dy)
        if dz > 1e-6: ts.append((z1 - cz) / dz)
        if dz < -1e-6: ts.append((z0 - cz) / dz)
        ri = r_in
        if hug is not None:                                 # inner edge follows the case, 3 mm clear of it
            ri = max(r_in, max(hug(a + d) for d in (-0.05, 0.0, 0.05)) + 0.003)
        t = max(min(ts), ri + 0.005)
        if slot is not None:
            rel = abs((math.degrees(a) - slot + 180.0) % 360.0 - 180.0)
            if rel < 90.0 - 1e-6:                           # on a straight side of the U
                ri = r_in / max(math.sin(math.radians(rel)), 1e-6)
            t = max(min(ts), ri + 0.0002)
        if y_min is not None:
            while t > ri + 0.01 and (loc_xf @ Vector((x_face, cy + t * dy, cz + t * dz))).y < y_min:
                t -= 0.002
        inner.append((cy + ri * dy, cz + ri * dz))
        outer.append((cy + t * dy, cz + t * dz))
    bm = bmesh.new()
    xs = (x_face, x_face + side * thick)
    vi = [[bm.verts.new((x, y, z)) for (y, z) in inner] for x in xs]
    vo = [[bm.verts.new((x, y, z)) for (y, z) in outer] for x in xs]
    m = len(angs)
    rng = range(m) if full else range(m - 1)
    for i in rng:
        j = (i + 1) % m
        bm.faces.new((vi[0][i], vo[0][i], vo[0][j], vi[0][j]))
        bm.faces.new((vi[1][j], vo[1][j], vo[1][i], vi[1][i]))
        bm.faces.new((vo[0][i], vo[1][i], vo[1][j], vo[0][j]))
        bm.faces.new((vi[0][j], vi[1][j], vi[1][i], vi[0][i]))
    if not full:
        for i in (0, m - 1):
            bm.faces.new((vi[0][i], vi[1][i], vo[1][i], vo[0][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if slot is not None:
        return _xf(bm, loc_xf), list(outer) + list(reversed(inner)), list(inner)
    return _xf(bm, loc_xf), list(outer), list(inner)


def unit_matrix(roll=None):
    """local motor-unit frame -> vehicle (sim), proper rotation (left side = box upside down).
    roll=0 gives the same place without the turn round the output shaft"""
    m = mfit
    f = M3.unit_frame(m["dir"], m["side"], m["roll"] if roll is None else roll, m["x_face"], m["axis_y"])
    o = Vector(f([0, 0, 0]))
    cols = [Vector(f(e)) - o for e in ([1, 0, 0], [0, 1, 0], [0, 0, 1])]
    rot = Matrix((cols[0], cols[1], cols[2])).transposed()
    if rot.determinant() < 0:
        rot = Matrix((cols[0], -cols[1], cols[2])).transposed()
    return Matrix.Translation(o) @ rot.to_4x4()


MW = S2B() @ unit_matrix() @ S2B().inverted()
assert MUB.M2B == S2B()
for _n, (_rgb, _metal, _rough) in MUB.MATS.items():
    if _n not in MATS:
        mat(_n, _rgb, _metal, _rough)
_mparts = MUB.build(MU)                                # each part built at the local origin, then placed
motor = part("Motor", "motor", _mparts.pop("Motor"))   # the reduction box / transfer case
motor.matrix_world = MW
for _n, _pcs in _mparts.items():
    _o = part(_n, "motor", _pcs)
    _o.matrix_world = MW
    set_parent(_o, motor)
motor["mass_kg"] = M3.v(MU["mass"])
motor["note"] = ("Shinegle 7.5 kW AC motor + reduction box, drawn from scratch to sizes measured off its scan, one piece per part. Placed by the fit check: "
                 + M3.option_name(R["best"]) + ". See docs/motor-fit.md")
# mounts: plates on the real mount holes, bolted to three SHS beams that run straight across the bay from one
# chassis rail to the other (no welding, no side members). Beams A and B pass under the motor (Sam, 18 Dec 2026).
MT = MODEL["mounts"]
UM = unit_matrix()
U0 = unit_matrix(roll=0)                          # same place, not turned: plates are squared up to the vehicle in this frame
assert UM.to_3x3().determinant() > 0, "mounts are only drawn for a unit that sits the right way up"
U0I = U0.inverted()
O_Y = (UM @ Vector((0, 0, 0))).y                  # height of the output shaft
CH = MT["chassis"]
mpcs, beam_pcs, fix_pcs, rail_bolts, cuts, nbolts, mount_log = [], [], [], [], [], [0], []
BEAM, BTOP, PACK = MT["beam"]["size"], MT["beam"]["top"], MT["packer"]
RAIL_Z, RAIL_W = CH["rail_z"], CH["rail_w"]       # centre line and width of each chassis rail
IN_Z = RAIL_Z - RAIL_W / 2                        # inside faces of the chassis rails
OUT_Z = RAIL_Z + RAIL_W / 2
END_GAP = CH["end_gap"]                           # air between a beam's end and the rail
CT, CL = CH["cleat"]                              # angle cleat: thickness, leg
ENDS = CH.get("ends", {"left": "top", "right": "top"})                      # how each rail takes a fixing: its top, or its inside face
STRIP = CH.get("strip", 0.010)                    # tapped strip inside a dropped beam's end
STRAP = MT.get("strap")                           # a bought strap (Bowmac B85) in place of a cut plate at a beam end
TEE = MT.get("tee")                               # a bought flat T bracket (Bowmac B38) at the beam ends it fits
nb12 = [0]                                        # M12 bolts, in the straps' and T brackets' own holes
TIE = MT.get("tie_plate")                         # one long plate over the rail and every beam end on one side
TIE_ON = bool(TIE) and ENDS.get(TIE["side"]) == "top" and all(abs(v.get("drop", 0)) < 1e-6 for v in MT["beams"].values())


def prime(y, z):
    """(y, z) in the motor frame -> the same point in the frame that is not turned (y up, z across)"""
    q = U0I @ (UM @ Vector((0, y, z)))
    return q.y, q.z


A_OFF = math.atan2(*prime(0, 1))                  # an angle in the motor frame + A_OFF = the angle squared up to the vehicle


def flat(pcs, x0, x1, y0, y1, z0, z1, m="NewPart", r=0.001):
    x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1)); z0, z1 = sorted((z0, z1))
    pcs.append((p_box((x1 - x0, y1 - y0, z1 - z0), ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), r=r), m))


def p_tri(a, b, c, z0, z1):
    """flat triangular plate: corners a, b, c as (x, y), between z0 and z1"""
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, z0)) for x, y in (a, b, c)]
    hi = [bm.verts.new((x, y, z1)) for x, y in (a, b, c)]
    bm.faces.new(lo)
    bm.faces.new(hi[::-1])
    for i in range(3):
        j = (i + 1) % 3
        bm.faces.new((lo[j], lo[i], hi[i], hi[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _xf(bm, Matrix.Identity(4))


def side_bolt(pcs, x, y, z0, z1):
    """M10 sideways: head at z0, nut at z1"""
    nbolts[0] += 1
    d = math.copysign(1, z1 - z0)
    pcs.append((p_cyl((x, y, z0 - d * 0.0064), (x, y, z1 + d * 0.011), 0.005, 8), "DarkAlloy"))
    pcs.append((p_cyl((x, y, z0 - d * 0.0064), (x, y, z0), 0.009, 6), "DarkAlloy"))
    pcs.append((p_cyl((x, y, z1), (x, y, z1 + d * 0.008), 0.009, 6), "DarkAlloy"))


def long_bolt(pcs, x0, x1, y, z):
    """M10 fore and aft: head at x0, nut at x1"""
    nbolts[0] += 1
    d = math.copysign(1, x1 - x0)
    pcs.append((p_cyl((x0 - d * 0.0064, y, z), (x1 + d * 0.011, y, z), 0.005, 8), "DarkAlloy"))
    pcs.append((p_cyl((x0 - d * 0.0064, y, z), (x0, y, z), 0.009, 6), "DarkAlloy"))
    pcs.append((p_cyl((x1, y, z), (x1 + d * 0.008, y, z), 0.009, 6), "DarkAlloy"))


def _edge_gap(y, z, poly):
    """distance from (y, z) to the nearest edge of a closed outline"""
    best = 9.0
    for i in range(len(poly)):
        (ay, az), (by, bz) = poly[i], poly[(i + 1) % len(poly)]
        dy, dz = by - ay, bz - az
        t = max(0.0, min(1.0, ((y - ay) * dy + (z - az) * dz) / (dy * dy + dz * dz + 1e-12)))
        best = min(best, math.hypot(y - ay - t * dy, z - az - t * dz))
    return best


def lap_spots(pi, y_abs, n_max=3, gap=0.045, hole_clear=0.025, edge=0.014, avoid=(), avoid_clear=0.016):
    """where the lap bolts go along a plate's bottom strip, at height y_abs: inside the plate, clear of its
    edges and of the motor's own bolts. Returns positions across (z, squared-up frame)."""
    yq = y_abs - O_Y
    ok, z = [], pi["box"][2]
    while z <= pi["box"][3]:
        if (_in_poly(yq, z, pi["outline"]) and _edge_gap(yq, z, pi["outline"]) >= edge
                and not (pi["full"] and (_in_poly(yq, z, pi["inner"]) or _edge_gap(yq, z, pi["inner"]) < 0.010))
                and all(math.hypot(yq - hy, z - hz) >= hole_clear for hy, hz in pi["holes_p"])
                and all(abs(z - az) >= avoid_clear for az in avoid)):       # bolts that come down through the beam
            ok.append(round(z, 4))
        z += 0.001
    if not ok:
        return []
    picks = [ok[0], ok[-1]] if ok[-1] - ok[0] >= gap else [ok[len(ok) // 2]]
    while len(picks) < n_max:
        free = [q for q in ok if min(abs(q - p_) for p_ in picks) >= gap]
        if not free:
            break
        picks.append(max(free, key=lambda q: min(abs(q - p_) for p_ in picks)))
    return sorted(picks)


def squared_plate(key, pl, holes, x_face, face, th, bottom=None):
    """a ring plate round a shaft, squared up to the vehicle: covers the holes plus pl["pad"], and runs straight
    down to `bottom` (a height in the vehicle) when it has to reach a beam. holes: name -> (x, y, z), motor frame"""
    c = prime(*pl["centre"])
    hp = {k: prime(v[1], v[2]) for k, v in holes.items()}
    used = {k: q for k, q in hp.items() if abs(q[1] - c[1]) <= pl.get("reach", 9.0)}
    up, zm, zp = pl["pad"]
    box = [min(q[0] for q in used.values()) - up, max(q[0] for q in used.values()) + up,
           min(q[1] for q in used.values()) - zm, max(q[1] for q in used.values()) + zp]
    if bottom is not None:
        box[0] = bottom - O_Y
    span = [pl["span"][0] + math.degrees(A_OFF), pl["span"][1] + math.degrees(A_OFF)]
    px0, px1 = sorted((x_face, x_face + face * th))
    bm, outline, inner = p_ring_plate(U0, x_face, face, th, c, pl["r_in"], box, span,
                                      hug=lambda a, cm=pl["centre"]: case_reach(MU, px0, px1, cm, a - A_OFF))
    x_in, x_out = (UM @ Vector((x_face, 0, 0))).x, (UM @ Vector((x_face + face * th, 0, 0))).x
    if span[1] - span[0] < 359.9:                                            # a part ring: its edge runs out, round and back along the inside
        outline = outline + inner[::-1]
    return bm, dict(key=key, pl=pl, c=c, box=box, outline=outline, inner=inner, full=span[1] - span[0] >= 359.9,
                    holes_p=list(hp.values()), used=used, th=th, x_in=x_in, x_out=x_out,
                    out=math.copysign(1, x_out - x_in), z_lo=min((U0 @ Vector((0, 0, box[2]))).z, (U0 @ Vector((0, 0, box[3]))).z),
                    z_hi=max((U0 @ Vector((0, 0, box[2]))).z, (U0 @ Vector((0, 0, box[3]))).z))


BEAMS = {b["name"]: b for b in M3.mount_beams(MODEL)}
for b in BEAMS.values():                                                     # where each beam sits in the vehicle
    b["xb"] = (UM @ Vector(((b["x0"] + b["x1"]) / 2, 0, 0))).x
    b["bd"] = MT["beams"][b["name"]]
plate_beam = {b["plate"]: b for b in BEAMS.values()}

plate_info = {}
holes_of = {}
for key, pl in MT["plates"].items():
    holes = {k: v for k, v in MU["mount_holes"][key].items() if k != "face"}
    face = MU["mount_holes"][key]["face"]
    th = pl.get("thick", MT["plate"]["thick"])
    hx = sum(v[0] for v in holes.values()) / len(holes)
    bottom = None
    if key in plate_beam:                                                    # down to the bottom of its beam
        bottom = plate_beam[key]["top"] - BEAM + 0.002
    elif pl.get("lug"):                                                      # down to the top of the side member
        bottom = BTOP + 0.001
    bm, pi = squared_plate(key, pl, holes, hx, face, th, bottom)
    mpcs.append((bm, "NewPart"))
    hr = MU["mount_holes"]["sizes"][key]["hole_r"]
    hv, top = [], hx + face * th
    for k, v in holes.items():                                               # bolts: shank in the hole, head on the plate
        if k not in pi["used"]:
            mount_log.append(f"plate {key} hole {k}: left empty (outside the plate)")
            continue
        mpcs.append((p_cyl(UM @ Vector((v[0] - face * 0.012, v[1], v[2])), UM @ Vector((top, v[1], v[2])), hr * 0.95, 10), "DarkAlloy"))
        mpcs.append((p_cyl(UM @ Vector((top, v[1], v[2])), UM @ Vector((top + face * hr * 1.3, v[1], v[2])), hr * 1.7, 6), "DarkAlloy"))
        edge = _edge_gap(*pi["used"][k], pi["outline"])
        mount_log.append(f"plate {key} hole {k}: {edge * 1000:.0f} mm of plate outside it" + ("" if edge >= 0.010 else "  ** TOO CLOSE TO THE EDGE **"))
        hv.append(UM @ Vector((top, v[1], v[2])))
    pi["holes"] = hv
    holes_of[key] = [k for k in holes]
    plate_info[key] = pi
    mount_log.append(f"plate {key}: {(pi['box'][3] - pi['box'][2]) * 1000:.0f} wide x {(pi['box'][1] - pi['box'][0]) * 1000:.0f} tall x {th * 1000:.0f} mm")

# plate F: the spare E hole(s) straight onto the front beam (C), with a spacer at the hole
FP = MT.get("front_plate")
xf = None
FRONT = None                                      # plate F on a chassis cross member instead of a beam of ours
if FP:
    fwd = (UM.to_3x3() @ Vector((-1, 0, 0))).x                               # which way the far face looks along the vehicle
    th = FP["thick"]
    fc = prime(*FP["centre"])
    fh = {hk: prime(*MU["mount_holes"]["extra"][hk]["at"][1:]) for hk in FP["holes"]}
    y0 = (BTOP - BEAM + 0.002) - O_Y                                         # plate bottom level with the bottom of the beam
    y1 = max(q[0] for q in fh.values()) + FP["pad_up"]
    to_unit = (S2B() @ U0).inverted()
    cover_x = 0.0                                                            # how far the built case stands out under the plate (motor frame)
    for _n in ("Motor", "GearCover", "GearFasteners"):
        _o = bpy.data.objects[_n]
        for _v in _o.data.vertices:
            q = to_unit @ (_o.matrix_world @ _v.co)
            if (y0 < q.y < y1 and min(fc[1] - FP["half_w"], min(h_[1] for h_ in fh.values()) - FP.get("pad_z", 0.02)) < q.z
                    < max(fc[1] + FP["half_w"], max(h_[1] for h_ in fh.values()) + FP.get("pad_z", 0.02))
                    and math.hypot(q.y - fc[0], q.z - fc[1]) > FP["r_in"]):
                cover_x = min(cover_x, q.x)
    back_x = cover_x - FP["gap"]                                             # motor frame: the plate's face nearest the case
    if FP.get("flat_on"):
        # Sam (19 Dec 2026): "Plate f hole 1, cut out u shape to clear output shaft so hole 1 is flat to plate."
        # The plate's back face sits on that hole's boss, and the U cut has to clear everything on the case that
        # stands further out than the boss (the raised ring round the output).
        back_x = MU["mount_holes"]["extra"][FP["flat_on"]]["at"][0]
        r_need, proud = 0.0, 0.0                                              # what stands further out than that boss, under the plate
        _za = min(fc[1] - FP["half_w"], min(h_[1] for h_ in fh.values()) - FP.get("pad_z", 0.02))
        _zb = max(fc[1] + FP["half_w"], max(h_[1] for h_ in fh.values()) + FP.get("pad_z", 0.02))
        for _n in ("Motor", "GearCover", "GearFasteners"):
            _o = bpy.data.objects[_n]
            for _v in _o.data.vertices:
                q = to_unit @ (_o.matrix_world @ _v.co)
                if q.x < back_x - 0.0003 and y0 < q.y < y1 and _za < q.z < _zb:
                    r_ = math.hypot(q.y - fc[0], q.z - fc[1])
                    r_need = max(r_need, r_)
                    if r_ > FP["r_in"] - 0.001:
                        proud = max(proud, back_x - q.x)
        if proud > 0:
            mount_log.append(f"** PLATE F CANNOT SIT FLAT ON {FP['flat_on']}: the case stands {1000 * proud:.1f} mm proud of that boss "
                             f"outside the U cut (out to r {1000 * r_need:.1f} mm, U cut is r {1000 * FP['r_in']:.1f})")
        else:
            mount_log.append(f"plate F sits flat on {FP['flat_on']}: the raised ring round the output reaches r {1000 * r_need:.0f} mm, U cut is r {1000 * FP['r_in']:.0f}")
    pz = FP.get("pad_z", 0.02)
    fbox = [y0, y1, min(fc[1] - FP["half_w"], min(q[1] for q in fh.values()) - pz),
            max(fc[1] + FP["half_w"], max(q[1] for q in fh.values()) + pz)]
    f_slot = None
    if FP.get("slot"):                                                       # a U cut open to one side instead of a closed hole
        zs_ = (U0.to_3x3() @ Vector((0, 0, 1))).z                            # which way the plate's own z looks across the vehicle
        f_slot = {"right": 0.0 if zs_ > 0 else 180.0, "left": 180.0 if zs_ > 0 else 0.0, "up": 90.0, "down": 270.0}[FP["slot"]]
    bm, outline, inner = p_ring_plate(U0, back_x, -1, th, fc, FP["r_in"], fbox, [0, 360], slot=f_slot)
    mpcs.append((bm, "NewPart"))
    x_in, x_out = (UM @ Vector((back_x, 0, 0))).x, (UM @ Vector((back_x - th, 0, 0))).x
    xf = x_out + fwd * BEAM / 2                                              # the beam sits hard against the plate
    fhv = []
    for hk in FP["holes"]:
        hv = MU["mount_holes"]["extra"][hk]["at"]
        hs = MU["mount_holes"]["sizes"][hk]
        sp = hv[0] - back_x                                                  # spacer between the boss and the plate
        if sp > 0.0005:
            mpcs.append((p_cyl(UM @ Vector((hv[0], hv[1], hv[2])), UM @ Vector((back_x, hv[1], hv[2])), hs["boss_r"], 16), "Mount"))
        mpcs.append((p_cyl(UM @ Vector((hv[0] + min(0.012, hs.get("depth", 0.012) - 0.001), hv[1], hv[2])), UM @ Vector((back_x - th, hv[1], hv[2])), hs["hole_r"] * 0.95, 10), "DarkAlloy"))
        mpcs.append((p_cyl(UM @ Vector((back_x - th, hv[1], hv[2])), UM @ Vector((back_x - th - hs["hole_r"] * 1.3, hv[1], hv[2])), hs["hole_r"] * 1.7, 6), "DarkAlloy"))
        fhv.append(UM @ Vector((back_x - th, hv[1], hv[2])))
        mount_log.append(f"plate F hole {hk}: {_edge_gap(*fh[hk], outline) * 1000:.0f} mm of plate outside it, spacer {sp * 1000:.0f} mm long")
    mount_log.append(f"plate F: {(fbox[3] - fbox[2]) * 1000:.0f} wide x {(fbox[1] - fbox[0]) * 1000:.0f} tall x {th * 1000:.0f} mm"
                     + (f", U cut {FP['r_in'] * 2000:.0f} wide open to the {FP['slot']}: {(fbox[1] - fc[0] - FP['r_in']) * 1000:.0f} mm of plate above it, {(fc[0] - FP['r_in'] - fbox[0]) * 1000:.0f} mm below" if f_slot is not None else ""))
    zs = sorted(((U0 @ Vector((0, 0, fbox[2]))).z, (U0 @ Vector((0, 0, fbox[3]))).z))
    plate_info["F"] = dict(key="F", box=fbox, outline=outline, inner=inner, full=f_slot is None, holes_p=list(fh.values()), holes=fhv,
                           th=th, x_in=x_in, x_out=x_out, out=math.copysign(1, x_out - x_in), z_lo=zs[0], z_hi=zs[1])
    if FP.get("member"):
        # Sam (19 Dec 2026): the bay is 500 front to back, so a front beam of ours does not fit. Plate F bolts
        # straight to the back face of the chassis cross member at the front of the bay: bolts right through
        # the plate and the member, head behind the plate, nut on the member's front face.
        cm = next(o for o in MODEL["bay"]["obstacles"] if o["id"] == FP["member"])
        cx0, cx1 = cm["centre"][0] - cm["size"][0] / 2, cm["centre"][0] + cm["size"][0] / 2
        near_f, far_f = (cx0, cx1) if fwd > 0 else (cx1, cx0)                # the member's face at the plate, and its far face
        off = (near_f - x_out) * fwd
        if abs(off) > 0.0015:
            mount_log.append(f"** PLATE F IS {abs(off) * 1000:.0f} MM {'SHORT OF' if off > 0 else 'INSIDE'} THE {FP['member']} MEMBER: set its centre x to {x_out + fwd * cm['size'][0] / 2:.4f} **")
        ycm, ytop_cm = cm["centre"][1], cm["centre"][1] + cm["size"][1] / 2
        if y0 + O_Y > ycm - 0.012:
            mount_log.append(f"** PLATE F DOES NOT REACH FAR ENOUGH DOWN THE {FP['member']} MEMBER TO BOLT TO IT **")
        low = 9.0                                                            # lowest thing on the case that stands in front of the plate, over the member
        for _n in ("Motor", "GearCover", "GearFasteners"):
            _o = bpy.data.objects[_n]
            for _v in _o.data.vertices:
                q = to_unit @ (_o.matrix_world @ _v.co)
                if back_x - th - cm["size"][0] < q.x < back_x - th - 0.0003 and fbox[2] - 0.02 < q.z < fbox[3] + 0.02:
                    low = min(low, q.y + O_Y)
        spots = lap_spots(plate_info["F"], ycm, n_max=3)
        lap_zs = [(U0 @ Vector((0, 0, zq))).z for zq in spots]
        for lz in lap_zs:
            nbolts[0] += 1
            rail_bolts.append((p_cyl((x_in - fwd * 0.0064, ycm, lz), (far_f + fwd * 0.011, ycm, lz), 0.005, 8), "DarkAlloy"))
            rail_bolts.append((p_cyl((x_in - fwd * 0.0064, ycm, lz), (x_in, ycm, lz), 0.009, 6), "DarkAlloy"))
            rail_bolts.append((p_cyl((far_f, ycm, lz), (far_f + fwd * 0.008, ycm, lz), 0.009, 6), "DarkAlloy"))
            near = min(math.hypot(h.y - ycm, h.z - lz) for h in fhv)
            mount_log.append(f"plate F bolt to the {FP['member']} member at z {lz * 1000:.0f}: {near * 1000:.0f} mm from the nearest motor bolt")
        if len(spots) < 2:
            mount_log.append(f"plate F: ** ONLY {len(spots)} BOLT(S) FIT TO THE {FP['member']} MEMBER **")
        FRONT = dict(on=FP["member"], x0=cx0, x1=cx1, top=ytop_cm, bottom=cm["centre"][1] - cm["size"][1] / 2, y=ycm, width=cm["size"][0],
                     lap_z=lap_zs, lap_spots=list(spots), lap_y=ycm - O_Y, bolt_len=abs(far_f - x_in) + 0.0064 + 0.011,
                     ring_over=(low - ytop_cm) if low < 9 else None, what=cm.get("what", FP["member"]))
        mount_log.append(f"plate F: bolts flat to the back face of the {cm.get('what', FP['member'])}, {len(spots)} x M10 right through plate and member (bolts about {FRONT['bolt_len'] * 1000:.0f} mm long)"
                         + (f"; the ring round the output passes {(low - ytop_cm) * 1000:.0f} mm over the member's top" if low < 9 else ""))
        if low < 9 and low - ytop_cm < 0.002:
            mount_log.append(f"** THE RING ROUND THE OUTPUT SITS {(ytop_cm - low) * 1000:.0f} MM INTO THE TOP OF THE {FP['member']} MEMBER **")
    else:
        BEAMS[FP["beam"]] = dict(name=FP["beam"], plate="F", top=BTOP, xb=xf, bd=dict(lap="tapped", note="front beam"))

# the beams: each runs straight across from one chassis rail to the other.
# A is behind plate P over packers, bolts through the beam, packer and plate with a nut.
# B is under the end bell with plate M flat on its back face, bolts right through beam and plate.
# C is the front beam, hard against plate F, bolts through the beam and the plate with a nut.
LEN = 2 * (IN_Z - END_GAP)
lap_ends = []                                                                # x of the bolt head ends that stand proud of the mount, fore and aft
GUS = MT.get("gusset")
CLEAT_X = {-1: [], 1: []}                                                    # where the L brackets' sideways rail bolts ended up
RAILTOP_X = {-1: [], 1: []}                                                  # bolts down into a rail top that the L brackets' sideways bolts must miss
for pi_ in plate_info.values():
    lug_ = (pi_.get("pl") or {}).get("lug") or {}
    if lug_.get("bracket") == "gusset" and GUS:
        fd_ = -1 if lug_.get("foot") == "back" else 1                       # which way the foot points from the plate
        RAILTOP_X[lug_["side"]] += [(pi_["x_out"] if fd_ > 0 else pi_["x_in"]) + fd_ * pi_["out"] * (GUS["leg"] - h_) for h_ in GUS["holes"]]
for name in sorted(BEAMS):
    b = BEAMS[name]
    bd, pi = b["bd"], plate_info[b["plate"]]
    xb, ytop = b["xb"], b["top"]
    yl = ytop - BEAM / 2
    beam_pcs.append((p_box((BEAM, BEAM, LEN), (xb, yl, 0), r=0.003), "Mount"))
    cuts.append((f"Beam {name} (plate {b['plate']})", LEN))
    lap = bd.get("lap", "back")
    down = []                                                                # bolts that will come down through this beam, in the plate's own z
    if TEE and name in TEE["beams"] and not TIE_ON:
        z00, z01 = (U0 @ Vector((0, 0, 0))).z, (U0 @ Vector((0, 0, 1))).z
        for sg_ in (-1, 1):
            if ENDS["left" if sg_ < 0 else "right"] == "top":
                down += [(sg_ * (RAIL_Z + TEE["width"] / 2 - TEE["height"] + h_) - z00) / (z01 - z00) for h_ in TEE["holes"]]
    spots = lap_spots(pi, yl, n_max=3, avoid=down)
    b["lap_z"] = [(U0 @ Vector((0, 0, zq))).z for zq in spots]
    b["lap_spots"], b["lap_y"] = list(spots), yl
    side = math.copysign(1, xb - pi["x_out"]) if lap != "front" else -pi["out"]   # which way the beam lies from the plate
    for lz in b["lap_z"]:
        if lap == "front" and MT.get("lap_head", "plate") == "plate":       # head behind the plate, nut on the beam's free face:
            long_bolt(mpcs, pi["x_out"], xb + side * BEAM / 2, yl, lz)       # only a 6.4 mm head stands behind the plate, for a short bay
            lap_ends += [(pi["x_out"] - side * 0.0064, lz, f"plate {b['plate']} bolt head")]
        elif lap == "front":                                                 # in from the beam's free face, nut behind the plate:
            long_bolt(mpcs, xb + side * BEAM / 2, pi["x_out"], yl, lz)       # needs no room behind the plate to get the bolt in
            lap_ends += [(pi["x_out"] - side * 0.011, lz, f"plate {b['plate']} bolt end")]
        else:                                                                # through the beam (and a packer) and the plate, nut on the plate's far side
            far = xb + side * BEAM / 2
            near_face = xb - side * BEAM / 2
            stop = pi["x_in"] if side == pi["out"] else pi["x_out"]          # the far face of the plate from the beam
            nbolts[0] += 1
            mpcs.append((p_cyl((far + side * 0.0064, yl, lz), (stop - side * 0.011, yl, lz), 0.005, 8), "DarkAlloy"))
            mpcs.append((p_cyl((far + side * 0.0064, yl, lz), (far, yl, lz), 0.009, 6), "DarkAlloy"))
            mpcs.append((p_cyl((stop, yl, lz), (stop - side * 0.008, yl, lz), 0.009, 6), "DarkAlloy"))               # nut on the plate's far side
            lap_ends += [(far + side * 0.0064, lz, f"plate {b['plate']} bolt head on beam {name}")]
            face_x = pi["x_out"] if side == pi["out"] else pi["x_in"]        # the plate's face on the beam's side
            if abs(near_face - face_x) > 0.002:
                mpcs.append((p_cyl((face_x, yl, lz), (near_face, yl, lz), 0.014, 16), "NewPart"))                      # packer
        near = min(math.hypot(h.y - yl, h.z - lz) for h in pi["holes"])
        mount_log.append(f"beam {name} bolt at z {lz * 1000:.0f}: {near * 1000:.0f} mm from the nearest motor bolt")
    if lap == "back" and abs((xb - side * BEAM / 2) - (pi["x_out"] if side == pi["out"] else pi["x_in"])) < 0.002:
        # Sam (23 Dec 2026): "why is plate p still spaced off of beam a? does it need to be?" The beam is hard
        # against its plate, so each motor bolt head that the beam covers sits in a hole drilled in the beam's
        # near wall (drawn as a dark disc on that face).
        pr = MT.get("pocket_d", 0.025) / 2
        nf = xb - side * BEAM / 2
        b["pockets"] = []
        for hk, h in zip([k_ for k_ in holes_of[b["plate"]] if k_ in pi["used"]], pi["holes"]):
            if abs(h.y - yl) < BEAM / 2 + 0.008:
                beam_pcs.append((p_cyl((nf - side * 0.0006, h.y, h.z), (nf + side * 0.0004, h.y, h.z), pr, 24), "DarkAlloy"))
                gap_ = min(abs(h.z - lz) for lz in b["lap_z"]) - pr - 0.0055
                b["pockets"].append(dict(hole=hk, z=h.z, y=h.y, d=2 * pr, from_left_end=h.z + LEN / 2, down=ytop - h.y, metal=gap_))
                mount_log.append(f"beam {name}: {2 * pr * 1000:.0f} mm hole in its {'front' if side < 0 else 'back'} wall for the head of {hk}, "
                                 f"{(h.z + LEN / 2) * 1000:.0f} from the driver's end, {(ytop - h.y) * 1000:.0f} down from the top, "
                                 f"{gap_ * 1000:.0f} mm of wall to the nearest beam bolt hole")
    if len(spots) < 2:
        mount_log.append(f"beam {name}: ** ONLY {len(spots)} BOLT(S) FIT IN PLATE {b['plate']} **")
    mount_log.append(f"beam {name}: {LEN * 1000:.0f} mm long, rail to rail, top {ytop * 1000:.0f} mm up"
                     + (f" ({bd['drop'] * 1000:.0f} mm lower than the rail tops, to pass under the rear shaft)" if bd.get("drop") else ""))
    y0, y1 = ytop - BEAM + 0.002, ytop - 0.002
    drop = BTOP - ytop
    for sg in (-1, 1):
        end = "left" if sg < 0 else "right"
        if ENDS[end] == "top":
            # this rail's top is free: a flat plate lies across the beam end and the rail, two bolts down at the
            # beam, two down into the top of the rail. A beam level with the rails takes its bolts right through
            # (crush tubes, heads underneath). A beam that sits lower gets a packer the height of the step, and
            # its bolts stop in a tapped strip slid inside the tube, so nothing hangs under the beam.
            sw, sl, st = CH["top_plate"]                                     # width along the vehicle, run along the beam, thickness
            tie = TIE_ON and TIE["side"] == end                               # this end sits under the one long plate
            if TEE and name in TEE["beams"] and not tie and drop <= 1e-6:
                # a bought flat T bracket, used as it comes: its head lies along the rail top with its holes on the
                # rail's centre line, its stem lies along the top of the beam. M12 in its own holes: down into the
                # rail top through the head, right through the beam at the stem's two holes.
                tw, tl, th_, tt = TEE["width"], TEE["head"], TEE["height"], TEE["thick"]
                br = TEE["bolt_r"]
                z_out, z_in, z_stem = RAIL_Z + tw / 2, RAIL_Z - tw / 2, RAIL_Z + tw / 2 - th_
                flat(fix_pcs, xb - tl / 2, xb + tl / 2, BTOP, BTOP + tt, sg * z_in, sg * z_out, m="NewPart", r=0.0005)        # head
                pz = (pi["z_lo"], pi["z_hi"]) if sg > 0 else (-pi["z_hi"], -pi["z_lo"])       # the plate on this beam, seen from this side
                foul = pz[1] > z_stem + 0.001 and pz[0] < z_in                                # the plate stands beside the stem's end
                if foul:
                    # the stem is wider than the beam: cut its corner back level with the beam's face where the plate stands
                    pf = -side if lap != "front" else pi["out"]                               # the beam face the plate is on
                    z_n = min(pz[1] + 0.005, z_in)
                    xa, xc = sorted((xb - pf * tw / 2, xb + pf * BEAM / 2))
                    flat(fix_pcs, xa, xc, BTOP, BTOP + tt, sg * z_stem, sg * z_n, m="NewPart", r=0.0005)                      # stem end, corner cut off
                    flat(fix_pcs, xb - tw / 2, xb + tw / 2, BTOP, BTOP + tt, sg * z_n, sg * z_in, m="NewPart", r=0.0005)      # rest of the stem
                    b["nick"] = ((tw - BEAM) / 2, z_n - z_stem)
                else:
                    flat(fix_pcs, xb - tw / 2, xb + tw / 2, BTOP, BTOP + tt, sg * z_stem, sg * z_in, m="NewPart", r=0.0005)   # stem
                nrail = 0
                for e_ in (-1, 1):
                    for h_ in TEE["holes"]:
                        hx = xb + e_ * (tl / 2 - h_)
                        over = [ob_["what"] for ob_ in MODEL["bay"]["obstacles"] if ob_["id"].startswith("cross")
                                and abs(hx - ob_["centre"][0]) < ob_["size"][0] / 2 + 0.008 and ob_["centre"][1] + ob_["size"][1] / 2 > BTOP - 0.03]
                        if over:
                            mount_log.append(f"beam {name}, {end} end: T bracket hole at x {hx * 1000:.0f} left empty (over where the {over[0]} joins the rail)")
                            continue
                        nb12[0] += 1
                        nrail += 1
                        rail_bolts.append((p_cyl((hx, BTOP - 0.02, sg * RAIL_Z), (hx, BTOP + tt + 0.0075, sg * RAIL_Z), br, 8), "DarkAlloy"))
                        rail_bolts.append((p_cyl((hx, BTOP + tt, sg * RAIL_Z), (hx, BTOP + tt + 0.0075, sg * RAIL_Z), br * 1.75, 6), "DarkAlloy"))
                use = [z for z in (z_stem + h_ for h_ in TEE["holes"]) if all(abs(sg * z - lz) > br + 0.005 + 0.004 for lz in b["lap_z"])]
                for z in use:
                    nb12[0] += 1
                    # head underneath (7.5 mm, stays above the bottom of the rails for the skid plate), nut on top
                    fix_pcs.append((p_cyl((xb, BTOP - BEAM - 0.0075, sg * z), (xb, BTOP + tt + 0.013, sg * z), br, 8), "DarkAlloy"))
                    fix_pcs.append((p_cyl((xb, BTOP - BEAM - 0.0075, sg * z), (xb, BTOP - BEAM, sg * z), br * 1.75, 6), "DarkAlloy"))
                    fix_pcs.append((p_cyl((xb, BTOP + tt, sg * z), (xb, BTOP + tt + 0.010, sg * z), br * 1.75, 6), "DarkAlloy"))
                b["ntee"] = b.get("ntee", 0) + 1
                b["tee_x"] = (xb - tl / 2, xb + tl / 2)
                mount_log.append(f"beam {name}, {end} end: {TEE['name']} T bracket, head x {(xb - tl / 2) * 1000:.0f}..{(xb + tl / 2) * 1000:.0f} with {nrail} bolts into the rail top, "
                                 f"stem in to z {z_stem * 1000:.0f} with {len(use)} bolts through the beam, {(z_out - OUT_Z) * 1000:.0f} mm past the rail's outside face"
                                 + (f"; stem corner cut back {b['nick'][0] * 1000:.1f} x {b['nick'][1] * 1000:.0f} mm where plate {b['plate']} stands" if foul else ""))
                continue
            if STRAP and not tie and drop <= 1e-6:
                # a bought strap, used as it comes: it lies along the top of the beam and out over the rail, its end
                # hole on the rail's centre line. One M12 down into the rail top, two M12 right through the beam in
                # the strap's own holes (the two furthest apart that miss the plate's bolts through the beam).
                kw, kl, kt = STRAP["size"]
                br = STRAP["bolt_r"]
                z_end = RAIL_Z + STRAP["holes"][0]                            # the strap's outer end
                hz = [z_end - h for h in STRAP["holes"][1:]]                  # the holes over the beam
                z_in, trim = z_end - kl, 0.0
                keep = STRAP.get("shaft_clear", 0)
                if keep and z_in < keep and any(z - STRAP["holes"][0] >= keep for z in hz):
                    # the whole strap would reach the shaft line: cut its inner end back, one end distance past
                    # the innermost hole that stays
                    hz = [z for z in hz if z - STRAP["holes"][0] >= keep]
                    z_in = min(hz) - STRAP["holes"][0]
                    trim = z_in - (z_end - kl)
                b["strap_trim"] = trim
                flat(fix_pcs, xb - kw / 2, xb + kw / 2, BTOP, BTOP + kt, sg * z_in, sg * z_end, m="NewPart", r=0.0005)
                ok_ = [z for z in hz if z < IN_Z - END_GAP - 0.012 and all(abs(sg * z - lz) > br + 0.005 + 0.004 for lz in b["lap_z"])]
                use = [ok_[0], ok_[-1]] if len(ok_) > 1 else ok_
                for z in use:
                    nb12[0] += 1
                    # head underneath (7.5 mm, stays above the bottom of the rails for the skid plate), nut on top
                    fix_pcs.append((p_cyl((xb, BTOP - BEAM - 0.0075, sg * z), (xb, BTOP + kt + 0.013, sg * z), br, 8), "DarkAlloy"))
                    fix_pcs.append((p_cyl((xb, BTOP - BEAM - 0.0075, sg * z), (xb, BTOP - BEAM, sg * z), br * 1.75, 6), "DarkAlloy"))
                    fix_pcs.append((p_cyl((xb, BTOP + kt, sg * z), (xb, BTOP + kt + 0.010, sg * z), br * 1.75, 6), "DarkAlloy"))
                nb12[0] += 1
                rail_bolts.append((p_cyl((xb, BTOP - 0.02, sg * RAIL_Z), (xb, BTOP + kt + 0.0075, sg * RAIL_Z), br, 8), "DarkAlloy"))
                rail_bolts.append((p_cyl((xb, BTOP + kt, sg * RAIL_Z), (xb, BTOP + kt + 0.0075, sg * RAIL_Z), br * 1.75, 6), "DarkAlloy"))
                b["nstrap"] = b.get("nstrap", 0) + 1
                near_ = min((abs(sg * z - lz) for z in use for lz in b["lap_z"]), default=9)
                mount_log.append(f"beam {name}, {end} end: {STRAP['name']} strap, z {z_in * 1000:.0f}..{z_end * 1000:.0f}{f" ({trim * 1000:.0f} mm cut off its inner end, {z_in * 1000:.0f} mm short of the shaft line)" if trim else ""}, beam bolts at z {', '.join(f'{z * 1000:.0f}' for z in use)}"
                                 f" ({len(hz) - len(use)} hole(s) left empty), {near_ * 1000:.0f} mm from the nearest bolt through the beam, {(z_end - OUT_Z) * 1000:.0f} mm past the rail's outside face"
                                 + ("" if len(use) > 1 else "  ** ONLY %d STRAP HOLE(S) USABLE ON THE BEAM **" % len(use)))
                continue
            if tie:
                sl = TIE["width"] - (OUT_Z - 0.002 - IN_Z)                    # how far the long plate runs in along the beam
                b["tied"] = True
            else:
                flat(fix_pcs, xb - sw / 2, xb + sw / 2, BTOP, BTOP + st, sg * (IN_Z - sl), sg * (OUT_Z - 0.002), m="NewPart")
            if drop > 1e-6:
                flat(fix_pcs, xb - BEAM / 2, xb + BEAM / 2, ytop, BTOP, sg * (IN_Z - sl), sg * (IN_Z - END_GAP), m="NewPart", r=0.0005)
                flat(fix_pcs, xb - 0.02, xb + 0.02, ytop - 0.003 - STRIP, ytop - 0.003, sg * (IN_Z - sl), sg * (IN_Z - END_GAP), m="Mount", r=0.0005)
                b["npacker"] = b.get("npacker", 0) + 1
            for dz in (0.028, sl - (TIE["inner"] if tie else 0.022)):
                zb = sg * (IN_Z - dz)
                nbolts[0] += 1
                foot = ytop - 0.003 - STRIP - 0.002 if drop > 1e-6 else BTOP - BEAM - 0.0064
                fix_pcs.append((p_cyl((xb, foot, zb), (xb, BTOP + st + (0.0064 if drop > 1e-6 else 0.012), zb), 0.005, 8), "DarkAlloy"))
                if drop <= 1e-6:
                    fix_pcs.append((p_cyl((xb, BTOP - BEAM - 0.0064, zb), (xb, BTOP - BEAM, zb), 0.009, 6), "DarkAlloy"))
                fix_pcs.append((p_cyl((xb, BTOP + st, zb), (xb, BTOP + st + (0.0064 if drop > 1e-6 else 0.008), zb), 0.009, 6), "DarkAlloy"))
            for dx in (-sw / 2 + 0.015, sw / 2 - 0.015):
                nbolts[0] += 1
                rail_bolts.append((p_cyl((xb + dx, BTOP - 0.02, sg * RAIL_Z), (xb + dx, BTOP + st + 0.0064, sg * RAIL_Z), 0.005, 8), "DarkAlloy"))
                rail_bolts.append((p_cyl((xb + dx, BTOP + st, sg * RAIL_Z), (xb + dx, BTOP + st + 0.0064, sg * RAIL_Z), 0.009, 6), "DarkAlloy"))
            if not tie:
                b["nplate"] = b.get("nplate", 0) + 1
            continue
        # this rail's top is taken (the battery tray sits on it): an angle cleat in each corner between the beam
        # and the rail's inside face, one bolt through the beam and both cleats, one bolt from each cleat sideways
        # through the rail. The beam's height is free to set on the vehicle.
        faces = []
        for f in (-1, 1):                                                    # which faces of the beam are free at this end
            plate_side = -side if lap != "front" else pi["out"]              # the face the plate lies on
            hit = f == plate_side and pi["z_lo"] - 0.004 < sg * (IN_Z - CL) * 1.0 and sg * (IN_Z - CL) < pi["z_hi"] + 0.004
            hit = hit or (f == plate_side and pi["z_lo"] - 0.004 < sg * IN_Z < pi["z_hi"] + 0.004)
            xl0, xl1 = sorted((xb + f * BEAM / 2, xb + f * (BEAM / 2 + CL)))     # where this cleat's leg lies along the rail
            for ob_ in MODEL["bay"]["obstacles"]:                                # a cross member of the chassis in the way of it
                if (ob_["id"].startswith("cross") and xl0 < ob_["centre"][0] + ob_["size"][0] / 2 + 0.003
                        and xl1 > ob_["centre"][0] - ob_["size"][0] / 2 - 0.003
                        and y0 < ob_["centre"][1] + ob_["size"][1] / 2 and y1 > ob_["centre"][1] - ob_["size"][1] / 2):
                    hit = True
                    mount_log.append(f"beam {name}, {end} end: no room for a cleat on the {'front' if f > 0 else 'back'} face ({ob_['what']} is {abs((ob_['centre'][0] - f * ob_['size'][0] / 2) - (xb + f * BEAM / 2)) * 1000:.0f} mm away)")
            if not hit:
                faces.append(f)
        for f in faces:
            xf_ = xb + f * BEAM / 2
            flat(fix_pcs, xf_, xf_ + f * CT, y0, y1, sg * (IN_Z - CL), sg * IN_Z, m="Mount", r=0.0005)        # leg on the beam
            flat(fix_pcs, xf_, xf_ + f * CL, y0, y1, sg * (IN_Z - CT), sg * IN_Z, m="Mount", r=0.0005)        # leg on the rail
            sx = xf_ + f * (CT + (CL - CT) / 2)
            near_ = [x_ for x_ in RAILTOP_X[sg] if abs(x_ - sx) < 0.022]
            if near_:                                                        # a bolt comes down through the rail top right here
                opts = [xf_ + f * o_ for o_ in (CT + 0.010, CL - 0.012)]     # as far along the leg as a hole can go, either way
                sx = max(opts, key=lambda x_: min(abs(x_ - n_) for n_ in near_))
                mount_log.append(f"beam {name}, {end} end: L bracket rail bolt on the {'front' if f > 0 else 'back'} face moved along its leg, "
                                 f"{min(abs(sx - n_) for n_ in near_) * 1000:.0f} mm from the gusseted bracket's bolt down into the rail")
            side_bolt(rail_bolts, sx, yl, sg * (IN_Z - CT), sg * OUT_Z)
            CLEAT_X[sg].append((sx, name))
            b["ncleat"] = b.get("ncleat", 0) + 1
        zb = sg * (IN_Z - CT - (CL - CT) / 2 - 0.004)                        # one bolt through the beam and the cleat(s) on it
        x_a = xb - (BEAM / 2 + (CT if -1 in faces else 0))
        x_b = xb + (BEAM / 2 + (CT if 1 in faces else 0))
        if faces == [-1]:                                                    # one cleat, on the back face: head on the bare front face,
            long_bolt(fix_pcs, x_b, x_a, yl, zb)                             # nut on the cleat (a head stands out less than a nut and thread)
            lap_ends += [(x_b + 0.0064, zb, f"L bracket bolt head on beam {name}")]
        else:
            long_bolt(fix_pcs, x_a, x_b, yl, zb)
            lap_ends += [(x_a - 0.0064, zb, f"L bracket bolt head on beam {name}")]
            if 1 not in faces:
                lap_ends += [(x_b + 0.011, zb, f"L bracket nut on beam {name}")]
        if len(faces) < 2:
            mount_log.append(f"beam {name}, {end} end: only {len(faces)} cleat fits")
tie_len = 0.0
if TIE_ON and any(b.get("tied") for b in BEAMS.values()):
    # the one long plate: lies on the rail top and on every beam, from just behind the rearmost beam to just ahead
    # of the front one, its outside edge along the outside of the rail
    sg = -1 if TIE["side"] == "left" else 1
    xs_ = [b["xb"] for b in BEAMS.values() if b.get("tied")]
    tx0, tx1 = min(xs_) - BEAM / 2 - TIE["over"], max(xs_) + BEAM / 2 + TIE["over"]
    tz_out, tz_in = OUT_Z - 0.002, OUT_Z - 0.002 - TIE["width"]
    st = CH["top_plate"][2]
    flat(fix_pcs, tx0, tx1, BTOP, BTOP + st, sg * tz_in, sg * tz_out, m="NewPart")
    tie_len = tx1 - tx0
    cuts.append((f"Tie plate along the {'passenger' if sg > 0 else 'driver'}'s side rail, {round(st * 1000)} mm, {round(TIE['width'] * 1000)} wide", tie_len))
    mount_log.append(f"tie plate: {tie_len * 1000:.0f} x {TIE['width'] * 1000:.0f} mm, x {tx0 * 1000:.0f}..{tx1 * 1000:.0f}, z {sg * tz_in * 1000:.0f}..{sg * tz_out * 1000:.0f}, "
                     f"{(tz_in - max(pi['z_hi'] if sg > 0 else -pi['z_lo'] for pi in plate_info.values())) * 1000:.0f} mm clear of the nearest mount plate")
    if BAR_W_ := MT["plate"].get("bar_w"):
        if TIE["width"] > BAR_W_ + 5e-4:
            mount_log.append(f"tie plate: ** {TIE['width'] * 1000:.0f} mm IS WIDER THAN THE {BAR_W_ * 1000:.0f} mm BAR **")
elif TIE:
    mount_log.append("tie plate: ** NOT DRAWN: it needs a rail whose top is free and every beam level with the rail tops **")
ncleat = sum(b.get("ncleat", 0) for b in BEAMS.values())
nplate = sum(b.get("nplate", 0) for b in BEAMS.values())
nstrap = sum(b.get("nstrap", 0) for b in BEAMS.values())
ntee = sum(b.get("ntee", 0) for b in BEAMS.values())
if ntee:
    cuts.append((f"{TEE['name']} T brackets, {round(TEE['width'] * 1000)} wide x {TEE['thick'] * 1000:g} thick, used as bought ({ntee} off)", TEE["head"]))
    if TEE.get("have") and ntee > TEE["have"]:
        mount_log.append(f"T brackets: ** {ntee} NEEDED, ONLY {TEE['have']} IN HAND **")
    tx_ = sorted(b["tee_x"] for b in BEAMS.values() if b.get("tee_x"))
    for (a0, a1), (b0, b1) in zip(tx_, tx_[1:]):
        mount_log.append(f"T brackets: {(b0 - a1) * 1000:.0f} mm between two heads along the rail" + ("  ** HEADS OVERLAP **" if b0 < a1 + 0.002 else ""))
    for b_ in BEAMS.values():                                                # a strap beam next to a T head
        if b_.get("nstrap"):
            for a0, a1 in tx_:
                g_ = max(a0 - (b_["xb"] + STRAP["size"][0] / 2), (b_["xb"] - STRAP["size"][0] / 2) - a1)
                if g_ < 0.0005:
                    mount_log.append(f"beam {b_['name']}: ** ITS STRAP RUNS INTO A T BRACKET HEAD **")
                elif g_ < 0.005:                                             # bought sizes: they sit end to edge, dress one if they touch
                    b_["strap_tee_gap"] = g_
                    mount_log.append(f"beam {b_['name']}: its strap sits {g_ * 1000:.1f} mm from the T bracket's head along the rail")
if nstrap:
    cuts.append((f"{STRAP['name']} straps, {round(STRAP['size'][0] * 1000)} wide x {STRAP['size'][2] * 1000:g} thick, {'inner end cut back' if any(b_.get('strap_trim') for b_ in BEAMS.values()) else 'used as bought'} ({nstrap} off" + (f", {STRAP['have'] - nstrap} spare)" if STRAP.get("have") else ")"),
                 STRAP["size"][1] - max(b_.get("strap_trim", 0) for b_ in BEAMS.values())))
    if STRAP.get("have") and nstrap > STRAP["have"]:
        mount_log.append(f"straps: ** {nstrap} NEEDED, ONLY {STRAP['have']} IN HAND **")
npacker = sum(b.get("npacker", 0) for b in BEAMS.values())
if nplate:
    cuts.append((f"Top plates, 6 mm, {round(CH['top_plate'][0] * 1000)} wide ({nplate} off)", CH["top_plate"][1] + RAIL_W + END_GAP - 0.002))
if npacker:
    cuts.append((f"Packer, 50 wide x {round(max(BTOP - b['top'] for b in BEAMS.values()) * 1000)} thick ({npacker} off)", CH["top_plate"][1] - END_GAP))
    cuts.append((f"Tapped strip inside the tube, 40 x {round(STRIP * 1000)} flat, two M10 threads ({npacker} off)", CH["top_plate"][1] - END_GAP))
if ncleat:
    cuts.append((f"Angle cleats, 40 x 40 x 4 ({ncleat} off)", BEAM - 0.004))
SIDE_END = [k for k in ("left", "right") if ENDS[k] != "top"]
TOP_END = [k for k in ("left", "right") if ENDS[k] == "top"]

# plate E reaches the chassis rail itself: no beam can pass under the E ears, because the gearbox hangs there.
# Where the rail's top is free a lug on the plate passes over the rail and an angle cleat sits on the rail against
# it. Where the top is taken (battery tray) the lug stops at the rail's inside face and a length of the same
# angle stands upright in the corner: one leg bolted to the lug, the other bolted sideways through the rail.
for key, pi in list(plate_info.items()):
    lug = (pi.get("pl") or {}).get("lug")
    if not lug:
        continue
    sg = lug["side"]
    end = "left" if sg < 0 else "right"
    edge_z = pi["z_lo"] if sg < 0 else pi["z_hi"]
    if lug.get("bracket") == "gusset":
        # Sam (23 Dec 2026): "for plate E, could i connect it to top of chassis rail with one of these? angle bracket
        # with gusset?" The plate grows a wing out over the rail. A bought gusseted angle bracket stands on the rail
        # top (on the battery tray, which Sam will drill): foot along the rail, upright flat against the wing.
        fd = -1 if lug.get("foot") == "back" else 1                          # foot towards the plate's free face, or back past its motor face
        o, t, leg, hw, br = fd * pi["out"], GUS["thick"], GUS["leg"], GUS["width"] / 2, GUS["bolt_r"]
        near_x, far_x = (pi["x_out"], pi["x_in"]) if fd > 0 else (pi["x_in"], pi["x_out"])   # plate faces: the bracket's, the other
        yb, zc = BTOP + lug.get("tray", 0.0), sg * RAIL_Z                   # underside of the foot; the strap's centre line
        wy0, wy1 = yb + 0.001, O_Y + pi["box"][1]                            # wing: off the tray, up to the plate's top edge
        flat(mpcs, pi["x_in"], pi["x_out"], wy0, wy1, edge_z, sg * OUT_Z, r=0.0005)
        xu = near_x                                                          # the upright's outside face lies on the plate
        flat(fix_pcs, xu, xu + o * t, yb, yb + leg, zc - hw, zc + hw, r=0.0005)          # upright
        flat(fix_pcs, xu, xu + o * leg, yb, yb + t, zc - hw, zc + hw, r=0.0005)          # foot
        gz = zc + sg * (hw - t)                                              # gusset along the strap's outer edge
        web = GUS["web"]
        fix_pcs.append((p_tri((xu + o * t, yb + t), (xu + o * (t + web), yb + t), (xu + o * t, yb + t + web), gz, gz + sg * t), "NewPart"))
        holes_y = [yb + leg - h_ for h_ in GUS["holes"]]                     # upright to wing: head in front, nut behind the wing
        for hy in holes_y:
            nb12[0] += 1
            fix_pcs.append((p_cyl((xu + o * (t + 0.0075), hy, zc), (far_x - o * 0.013, hy, zc), br, 8), "DarkAlloy"))
            fix_pcs.append((p_cyl((xu + o * (t + 0.0075), hy, zc), (xu + o * t, hy, zc), br * 1.75, 6), "DarkAlloy"))
            fix_pcs.append((p_cyl((far_x, hy, zc), (far_x - o * 0.010, hy, zc), br * 1.75, 6), "DarkAlloy"))
        foot_x = [xu + o * (leg - h_) for h_ in GUS["holes"]]                # foot down through the tray into the rail top
        for hx_ in foot_x:
            nb12[0] += 1
            rail_bolts.append((p_cyl((hx_, BTOP - 0.02, zc), (hx_, yb + t + 0.0075, zc), br, 8), "DarkAlloy"))
            rail_bolts.append((p_cyl((hx_, yb + t, zc), (hx_, yb + t + 0.0075, zc), br * 1.75, 6), "DarkAlloy"))
        end_x = xu + o * leg
        gap_ = min((abs((ob_["centre"][0] - o * ob_["size"][0] / 2) - end_x) for ob_ in MODEL["bay"]["obstacles"]
                    if ob_["id"].startswith("cross") and (ob_["centre"][0] - end_x) * o > 0), default=9.0)
        pi["wing"] = dict(z_edge=edge_z, z_out=sg * OUT_Z, y0=wy0, y1=wy1, holes=[[hy, zc] for hy in holes_y], hole_r=br + 0.0005,
                          foot_x=foot_x, foot=[min(xu, end_x), max(xu, end_x)], z=[zc - hw, zc + hw], tray=lug.get("tray", 0.0), name=GUS["name"],
                          leg=leg, width=GUS["width"], thick=t, to_cross=gap_, foot_dir="front" if o > 0 else "back", upright_x=xu)
        near_c = sorted(CLEAT_X[sg], key=lambda q: min(abs(q[0] - x_) for x_ in foot_x))[:2]
        pi["wing"]["cleat_gaps"] = sorted(min(abs(q[0] - x_) for x_ in foot_x) * 1000 for q in near_c)
        mount_log.append(f"plate {key}: nearest L bracket rail bolts to the foot bolts: "
                         + ", ".join(f"beam {q[1]} {min(abs(q[0] - x_) for x_ in foot_x) * 1000:.0f} mm" for q in near_c))
        cuts.append((f"{GUS['name']} gusseted angle bracket, {leg * 1000:.0f} x {leg * 1000:.0f} x {GUS['width'] * 1000:.0f}, as bought", leg))
        mount_log.append(f"plate {key}: wing {abs(sg * OUT_Z - edge_z) * 1000:.0f} mm wide out over the {end} chassis rail, bolted to a {GUS['name']} gusseted angle "
                         f"bracket on the rail top; foot points {'forward' if o > 0 else 'back'}, its end {gap_ * 1000:.0f} mm from the cross member ahead of it; "
                         f"foot bolts at x {', '.join(f'{x_ * 1000:.0f}' for x_ in foot_x)}")
        continue
    ct, cl = lug["cleat"]                                                    # cleat thickness, leg
    back = pi["x_in"]                                                        # cleat on the motor side of the plate
    if ENDS[end] == "top":
        flat(mpcs, pi["x_in"], pi["x_out"], BTOP + 0.001, BTOP + lug["h"], edge_z, sg * (OUT_Z - 0.002), r=0.0005)
        cz0, cz1 = sg * (IN_Z + 0.002), sg * (OUT_Z - 0.002)
        flat(mpcs, back, back - pi["out"] * ct, BTOP, BTOP + cl, cz0, cz1, m="Mount", r=0.0005)
        flat(mpcs, back, back - pi["out"] * cl, BTOP, BTOP + ct, cz0, cz1, m="Mount", r=0.0005)
        for cz in (sg * (IN_Z + 0.012), sg * (OUT_Z - 0.012)):               # cleat to plate
            nbolts[0] += 1
            mpcs.append((p_cyl((pi["x_out"] + pi["out"] * 0.0064, BTOP + cl * 0.6, cz), (back - pi["out"] * (ct + 0.008), BTOP + cl * 0.6, cz), 0.004, 8), "DarkAlloy"))
            mpcs.append((p_cyl((pi["x_out"] + pi["out"] * 0.0064, BTOP + cl * 0.6, cz), (pi["x_out"], BTOP + cl * 0.6, cz), 0.0075, 6), "DarkAlloy"))
        bx = back - pi["out"] * (ct + (cl - ct) / 2)                         # cleat down into the chassis rail
        nbolts[0] += 1
        rail_bolts.append((p_cyl((bx, BTOP - 0.02, sg * RAIL_Z), (bx, BTOP + ct + 0.0064, sg * RAIL_Z), 0.005, 8), "DarkAlloy"))
        rail_bolts.append((p_cyl((bx, BTOP + ct, sg * RAIL_Z), (bx, BTOP + ct + 0.0064, sg * RAIL_Z), 0.009, 6), "DarkAlloy"))
        mount_log.append(f"plate {key}: lug {abs(sg * OUT_Z - edge_z) * 1000:.0f} mm long out over the {end} chassis rail")
    else:
        flat(mpcs, pi["x_in"], pi["x_out"], BTOP + 0.001, BTOP + lug["h"], edge_z, sg * (IN_Z - 0.002), r=0.0005)
        ylo, yhi = BTOP - lug.get("down", 0.05), BTOP + lug["h"]
        flat(mpcs, back, back - pi["out"] * ct, ylo, yhi, sg * (IN_Z - cl), sg * (IN_Z - 0.001), m="Mount", r=0.0005)     # leg on the lug
        flat(mpcs, back, back - pi["out"] * cl, ylo, yhi, sg * (IN_Z - ct), sg * (IN_Z - 0.001), m="Mount", r=0.0005)     # leg on the rail
        cz = sg * (IN_Z - ct - (cl - ct) / 2)
        for cy in (BTOP + lug["h"] * 0.28, BTOP + lug["h"] * 0.76):          # cleat to lug, above the rail top
            nbolts[0] += 1
            mpcs.append((p_cyl((pi["x_out"] + pi["out"] * 0.0064, cy, cz), (back - pi["out"] * (ct + 0.008), cy, cz), 0.004, 8), "DarkAlloy"))
            mpcs.append((p_cyl((pi["x_out"] + pi["out"] * 0.0064, cy, cz), (pi["x_out"], cy, cz), 0.0075, 6), "DarkAlloy"))
        side_bolt(rail_bolts, back - pi["out"] * (ct + (cl - ct) / 2), BTOP - lug.get("down", 0.05) / 2 - 0.003, sg * (IN_Z - ct), sg * OUT_Z)
        cuts.append(("Angle for plate E, 40 x 40 x 4, upright", yhi - ylo))
        mount_log.append(f"plate {key}: lug {abs(sg * IN_Z - edge_z) * 1000:.0f} mm long to the inside face of the {end} chassis rail, upright angle {round((yhi - ylo) * 1000)} mm")
BAR_W = MT["plate"].get("bar_w")
for key, pi in plate_info.items():
    w_, h_ = pi["box"][3] - pi["box"][2], pi["box"][1] - pi["box"][0]
    cuts.append((f"Plate {key}, {round(pi['th'] * 1000)} mm, {round(min(w_, h_) * 1000)} wide", max(w_, h_)))
    if BAR_W and min(w_, h_) > BAR_W + 5e-4:
        mount_log.append(f"plate {key}: ** {min(w_, h_) * 1000:.0f} mm IS WIDER THAN THE {BAR_W * 1000:.0f} mm BAR **")
x_all = [b["xb"] for b in BEAMS.values()]
# how much room the mount takes front to back, against the chassis cross members (which may kink out and back)
_zb = IN_Z - END_GAP
_pts = [(b["xb"] + f_ * BEAM / 2, sg_ * _zb, f"beam {b['name']}") for b in BEAMS.values() for f_ in (-1, 1) for sg_ in (-1, 1)]
_pts += [(pi_[k_], pi_[zk_], f"plate {pk_}") for pk_, pi_ in plate_info.items() for k_ in ("x_in", "x_out") for zk_ in ("z_lo", "z_hi")]
_xs = [q[0] for q in _pts]
_ob = {o["id"]: o for o in MODEL["bay"]["obstacles"]}
SPAN = dict(steel=(min(_xs), max(_xs)), bolts=(min(_xs + [q[0] for q in lap_ends]), max(_xs + [q[0] for q in lap_ends])))
if "cross_front" in _ob and "cross_rear" in _ob and FRONT is None:
    _cf, _cr = _ob["cross_front"], _ob["cross_rear"]
    _ff, _rf = _cf["centre"][0] - _cf["size"][0] / 2, _cr["centre"][0] + _cr["size"][0] / 2     # inside faces at the rails
    SPAN["gap"] = (_rf, _ff)
    SPAN["bow"] = (_cr.get("bow", 0.0), _cf.get("bow", 0.0))
    _y0, _y1 = _cf["centre"][1] - _cf["size"][1] / 2, _cf["centre"][1] + _cf["size"][1] / 2
    _all = _pts + lap_ends
    _fr = min(((_ff + M3.cross_offset(_cf, q[1])) - q[0], q[2], q[1]) for q in _all)
    _bk = min((q[0] - (_rf + M3.cross_offset(_cr, q[1])), q[2], q[1]) for q in _all)
    SPAN["tight"] = dict(front=_fr, back=_bk)
    _need, _have = SPAN["bolts"][1] - SPAN["bolts"][0], _ff - _rf
    mount_log.append(f"front to back: steel {(SPAN['steel'][1] - SPAN['steel'][0]) * 1000:.0f} mm, with bolt heads {_need * 1000:.0f} mm, {_have * 1000:.0f} mm between the cross members at the rails"
                     + ("".join(f", {n_} one kinked {abs(c_.get('bow', 0)) * 1000:.0f} mm out at the middle"
                                 for n_, c_ in (("back", _cr), ("front", _cf)) if c_.get("bow"))))
    for _nm, _t in (("front", _fr), ("back", _bk)):
        mount_log.append(f"tightest spot at the {_nm} cross member: {_t[1]}, {abs(_t[2]) * 1000:.0f} mm {'left' if _t[2] < 0 else 'right'} of the centre line, {_t[0] * 1000:.1f} mm clear"
                         + ("  ** TOUCHES **" if _t[0] < 0.0005 else ""))
part("MotorMount", "motor", mpcs)
part("MotorMountBeams", "motor", beam_pcs)
fixings = part("MotorMountFixings", "motor", fix_pcs)
part("MotorMountRailBolts", "motor", rail_bolts)
fixings["note"] = ("Motor mount, all bolted, no welding and no side members: %s beams in 50 x 50 x 3 SHS run straight across the bay from one chassis rail to the other. Cut list: " % {2: "two", 3: "three"}.get(len(BEAMS), str(len(BEAMS)))
                   + "; ".join(f"{n} {round(l * 1000)} mm" for n, l in cuts)
                   + ". Driver's side (left): the battery tray sits on the rail, so every beam end there has two 40 x 40 x 4 angle cleats, one M10 through the beam and one from each cleat sideways through the rail."
                   + (" Passenger side (right): the rail top is free, so ONE %d mm plate, %d wide and %d long, lies along the rail over all three beam ends. It ties the beams into one frame and leaves a shelf beside the motor. Two M10 8.8 down through each beam and two down into the top of the rail beside each beam." % (round(CH["top_plate"][2] * 1000), round(TIE["width"] * 1000), round(tie_len * 1000)) if tie_len
                      else " Passenger side (right): the rail top is free, so the beam ends take bought galvanised brackets as they come, M12 in their own holes. Beam %s: a %s flat T bracket (%d wide x %g thick), head along the rail top bolted down into it, stem along the top of the beam with two bolts right through; one corner of the stem's end is cut back level with the beam where the plate stands. Beams %s: a %s strap (%d wide x %d long x %g thick) along the top of the beam and out over the rail, one bolt into the rail top and two right through the beam; where a whole strap would reach the shafts on the centre line, its inner end is cut back. Bolts through the beams go in from underneath, heads down and nuts on top, so nothing hangs below the rails." % (
                          " and ".join(k for k, v in BEAMS.items() if v.get("ntee")), TEE["name"], round(TEE["width"] * 1000), TEE["thick"] * 1000,
                          " and ".join(k for k, v in BEAMS.items() if v.get("nstrap")), STRAP["name"], round(STRAP["size"][0] * 1000), round(STRAP["size"][1] * 1000), STRAP["size"][2] * 1000) if ntee and nstrap
                      else " Passenger side (right): the rail top is free, so one %s strap (%d wide x %d long x %g thick, galvanised, as bought) lies along the top of each beam and out over the rail. One M12 down into the top of the rail through the strap's end hole, two M12 right through the beam in the strap's own holes, heads underneath and nuts on top." % (STRAP["name"], round(STRAP["size"][0] * 1000), round(STRAP["size"][1] * 1000), STRAP["size"][2] * 1000) if nstrap
                      else " Passenger side (right): the rail top is free, so a 6 mm plate lies across each beam end and the rail, two M10 8.8 down at the beam and two down into the top of the rail.")
                   + (" Beam B sits %d mm lower so it passes under the rear shaft: its passenger end has a packer under the plate and its bolts stop in a tapped strip inside the tube." % round(MT["beams"]["B"].get("drop", 0) * 1000) if npacker else " All three beams are flush with the rail tops.")
                   + " Plates are %d mm, cut from %d wide bar; lap bolts go right through with a nut." % (round(MT["plate"]["thick"] * 1000), round((BAR_W or 0) * 1000))
                   + " %d M10 bolts in all." % nbolts[0] + (" %d M12 bolts in the bought brackets." % nb12[0] if nb12[0] else "")
                   + " Beams A and B pass under the motor. Plate P bolts flat to the front of beam A"
                   + (" over %d mm packers" % round(PACK * 1000) if PACK > 0.002 else ", hard against it, with holes in the beam's front wall for the two motor bolt heads it covers")
                   + "; plate M hangs behind beam B and bolts flat to its back face."
                   + ((" Plate F picks up %s and bolts flat to the back of %s. " % (" and ".join(FP["holes"]), ("the chassis " + FRONT["what"] + " (no front beam: the bay is too short for one)") if FRONT else "the front beam C")
                       + ("It sits flat on %s's boss, its U cut clearing the raised ring round the output, with a spacer at the other hole." % FP["flat_on"]
                          if FP.get("flat_on") else "There is a spacer at each hole.")) if FP else "")
                   + (" Plate E reaches out over the left chassis rail and bolts to the upright of a bought gusseted angle bracket that stands on the rail top."
                      if any(pi_.get("wing") for pi_ in plate_info.values()) else
                      " Plate E reaches out to the inside face of the left chassis rail; an upright length of angle bolts it sideways through the rail.")
                   + " The motor is turned up %g degrees round the output shaft%s. Bay sizes other than the rail section are still guesses." % (mfit["roll"], ", which puts holes %s level" % " and ".join(MU["level_holes"]) if MU.get("level_holes") else " so it clears beams A and B"))
print("MOUNTS", fixings["note"])
if os.environ.get("TERYX_MOUNT_JSON"):
    # everything tools/model/mount_drawings.py needs to draw the plates and the layout, in the squared-up frame
    # each plate is drawn in: y up from the output shaft's centre, z across (see frame.z_axis for which way)
    import json as _json

    def _pl(k_, pi_):
        names = dict(pi_["used"]) if "used" in pi_ else dict(zip(FP["holes"], pi_["holes_p"]))
        size_key = {n_: (n_ if k_ == "F" else k_) for n_ in names}
        bm_ = next((b_ for b_ in BEAMS.values() if b_["plate"] == k_), None)
        return dict(thick=pi_["th"], box=list(pi_["box"]), outline=[list(q) for q in pi_["outline"]], inner=[list(q) for q in pi_["inner"]],
                    full=bool(pi_["full"]), centre=list(pi_["c"]) if "c" in pi_ else list(prime(*FP["centre"])),
                    r_in=(pi_["pl"]["r_in"] if "pl" in pi_ else FP["r_in"]), slot=(FP.get("slot") if k_ == "F" else None),
                    holes={n_: dict(at=list(q), hole_r=MU["mount_holes"]["sizes"][size_key[n_]]["hole_r"]) for n_, q in names.items()},
                    x_in=pi_["x_in"], x_out=pi_["x_out"], z_lo=pi_["z_lo"], z_hi=pi_["z_hi"],
                    beam=(bm_["name"] if bm_ else "member" if k_ == "F" and FRONT else None),
                    lap=(bm_["bd"].get("lap") if bm_ else "member" if k_ == "F" and FRONT else None),
                    lap_spots=(bm_.get("lap_spots", []) if bm_ else FRONT["lap_spots"] if k_ == "F" and FRONT else []),
                    lap_y=((bm_["lap_y"] - O_Y) if bm_ and "lap_y" in bm_ else FRONT["lap_y"] if k_ == "F" and FRONT else None),
                    lug=(pi_.get("pl") or {}).get("lug"), wing=pi_.get("wing"))
    _json.dump(dict(frame=dict(x_axis=list(U0.to_3x3() @ Vector((1, 0, 0))), y_axis=list(U0.to_3x3() @ Vector((0, 1, 0))), z_axis=list(U0.to_3x3() @ Vector((0, 0, 1))),
                               origin=list(U0 @ Vector((0, 0, 0))), O_Y=O_Y),
                    fit={k_: mfit[k_] for k_ in ("dir", "side", "roll", "x_face", "axis_y") if k_ in mfit},
                    shafts=dict(custom=CUSTOM_SHAFTS, tube=2 * DT["rear_stub"]["tube_r"],
                                **{k_: mfit[k_] for k_ in ("len_rear", "len_front", "ang_rear", "ang_front", "shaft_gap") if k_ in mfit}),
                    btop=BTOP, beam=BEAM, beam_len=LEN, span=SPAN, rail=dict(z=RAIL_Z, w=RAIL_W, in_z=IN_Z, out_z=OUT_Z), ends=ENDS,
                    packer=MT.get("packer"), strap=STRAP, tee=TEE, front=FRONT,
                    bay={o["id"]: dict(x0=o["centre"][0] - o["size"][0] / 2, x1=o["centre"][0] + o["size"][0] / 2, top=o["centre"][1] + o["size"][1] / 2,
                                          bow=o.get("bow", 0.0), bow_half=o.get("bow_half", 0.0))
                         for o in MODEL["bay"]["obstacles"] if o["id"].startswith("cross_")},
                    beams={k_: dict(xb=b_["xb"], top=b_["top"], plate=b_["plate"], lap=b_["bd"].get("lap"), lap_z=b_.get("lap_z", []),
                                    lap_y=b_.get("lap_y"), pockets=b_.get("pockets"), strap_tee_gap=b_.get("strap_tee_gap"), nick=b_.get("nick"), ntee=b_.get("ntee", 0), nstrap=b_.get("nstrap", 0), strap_trim=b_.get("strap_trim", 0), ncleat=b_.get("ncleat", 0))
                           for k_, b_ in BEAMS.items()},
                    plates={k_: _pl(k_, pi_) for k_, pi_ in plate_info.items()},
                    motor_axis=list(UM @ Vector((0, 0, MU["shaft_centres"] if "shaft_centres" in MU else 0.1597))),
                    bolts=dict(m10=nbolts[0], m12=nb12[0]), cuts=[[n_, l_] for n_, l_ in cuts], log=list(mount_log)),
               open(os.environ["TERYX_MOUNT_JSON"], "w"), indent=1)
print("MOUNTS beams at x", {k: round(b["xb"], 3) for k, b in BEAMS.items()}, "span x %.3f..%.3f" % (min(x_all) - BEAM / 2, max(x_all) + BEAM / 2))
for ln in mount_log:
    print("MOUNT", ln)


# ------------------------------------------------------------------ our added parts and lights
for p in MODEL["parts"]:
    shape = p.get("shape")
    if not shape:
        continue
    layer = p.get("layer", "added")
    m_name = {"battery_pack": "Battery", "winch": "DarkAlloy"}.get(p["id"], "LightLens" if layer == "lights" else "Added")
    if shape == "box":
        pcs = [(p_box(p["size"], p["pos"], r=0.008), m_name)]
        if layer == "lights":
            pcs.append((p_box((p["size"][0] * 0.6, p["size"][1] * 1.15, p["size"][2] * 1.02),
                              [p["pos"][0] - p["size"][0] * 0.3, p["pos"][1], p["pos"][2]], r=0.004), "Plastic"))
    elif shape == "cyl":
        ax = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[p["axis"]]
        a = [p["pos"][i] - ax[i] * p["len"] / 2 for i in range(3)]
        b = [p["pos"][i] + ax[i] * p["len"] / 2 for i in range(3)]
        pcs = [(p_cyl(a, b, p["r"], 20), m_name)]
    elif shape == "tube":
        pcs = [(p_cyl(p["from"], p["to"], p["r"], 16), m_name)]
    name = "".join(w.capitalize() for w in p["id"].split("_"))
    ob = part(name, layer, pcs)
    ob["mass_kg"] = p["mass"]
    if p.get("note"):
        ob["note"] = p["note"]

# bay limits as see-through boxes (off by default in the viewer)
bay_pcs = []
for ob in MODEL["bay"]["obstacles"]:
    for z0_, z1_, d0_, d1_ in (M3.cross_pieces(ob) if ob["id"].startswith("cross") else [(ob["centre"][2] - ob["size"][2] / 2, ob["centre"][2] + ob["size"][2] / 2, 0.0, 0.0)]):
        bm_ = p_box((ob["size"][0], ob["size"][1], z1_ - z0_), (ob["centre"][0], ob["centre"][1], (z0_ + z1_) / 2), r=0.0)
        if d0_ or d1_:                                                       # a kinked member: shear this piece along x
            for v_ in bm_.verts:
                v_.co.x += d0_ + (d1_ - d0_) * ((-v_.co.y) - z0_) / (z1_ - z0_)
        bay_pcs.append((bm_, "Bay"))
part("BayLimits", "bay", bay_pcs)


# ------------------------------------------------------------------ animation: suspension, steering, tray
scene = bpy.context.scene
FPS = 30
scene.render.fps = FPS


def key_corner(k, frame):
    for ob in (k["low"], k["up"], k["kn"], k["shock"], k["rod"], k["spring"], k["half"]):
        ob.keyframe_insert("rotation_quaternion", frame=frame)
        ob.keyframe_insert("location", frame=frame)
        ob.keyframe_insert("scale", frame=frame)


def push_track(objs, name):
    for ob in objs:
        ad = ob.animation_data
        if not ad or not ad.action:
            continue
        act = ad.action
        act.name = f"{name}_{ob.name}"
        tr = ad.nla_tracks.new()
        tr.name = name
        st = tr.strips.new(name, int(act.frame_range[0]), act)
        st.name = name
        ad.action = None


anim_objs = [ob for k in corner_rigs for ob in (k["low"], k["up"], k["kn"], k["shock"], k["rod"], k["spring"], k["half"])]
N = 96
# 1) articulate: diagonal corners up while the others drop, then the other way, then all up/down
for f in range(N + 1):
    t = f / N
    for k in corner_rigs:
        c = k["c"]
        diag = 1 if (k["tag"] in ("FL", "RR")) else -1
        if t < 0.66:
            u = math.sin(2 * math.pi * t / 0.66) * diag
        else:
            u = math.sin(2 * math.pi * (t - 0.66) / 0.34)
        travel = u * (c.bump if u > 0 else c.droop)
        pose_corner(k, c.theta_for_travel(travel))
        key_corner(k, f + 1)
push_track(anim_objs, "Articulate")
# 2) steer lock to lock at ride height
for f in range(N + 1):
    st = math.sin(2 * math.pi * f / N)
    for k in corner_rigs:
        c = k["c"]
        pose_corner(k, 0.0, st * c.steer_max if c.steer_max else 0.0)
        key_corner(k, f + 1)
push_track(anim_objs, "Steer")
# 3) tray up and down (about 45 degrees at the hinge)
for f, a in ((1, 0.0), (40, 45.0), (60, 45.0), (97, 0.0)):
    tray.rotation_euler = (0, -math.radians(a), 0)
    tray.keyframe_insert("rotation_euler", frame=f)
push_track([tray], "Tray")
for k in corner_rigs:
    pose_corner(k, 0.0)
tray.rotation_euler = (0, 0, 0)
scene.frame_start, scene.frame_end = 1, N + 1


# ------------------------------------------------------------------ ghosts of the scans (only in the .blend)
def ghost(path, name, parent=None, matrix=None):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    gm = mat(f"{name}Ghost", (0.6, 0.8, 1.0), 0, 0.8, alpha=0.35)
    for o in new:
        if o.type == "MESH":
            o.name = name
            o["layer"] = "scan"
            o.display_type = "SOLID"
            if parent is not None:
                o.parent = parent
                o.matrix_parent_inverse = Matrix.Identity(4)
                o.matrix_basis = matrix or Matrix.Identity(4)
            o.data.materials.clear()
            o.data.materials.append(gm)
    return new


for ob in list(bpy.data.objects):
    if ob.get("layer") is None and ob.type != "EMPTY":
        bpy.data.objects.remove(ob, do_unlink=True)

if BLEND_OUT:
    if SCAN and os.path.exists(SCAN):
        ghost(SCAN, "ScanWholeTeryx")
    if MOTOR_SCAN and os.path.exists(MOTOR_SCAN):
        # the motor scan must already be in the motor frame (tools/scan/motor_square.py: turned and shifted only)
        ghost(MOTOR_SCAN, "ScanMotor", parent=motor)
    os.makedirs(os.path.dirname(os.path.abspath(BLEND_OUT)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(BLEND_OUT))
    print("wrote", BLEND_OUT)
    # scans never go in the GLB
    for o in list(bpy.data.objects):
        if o.get("layer") == "scan":
            bpy.data.objects.remove(o, do_unlink=True)

# ------------------------------------------------------------------ export
# leftovers from build_teryx (boolean cutters and the like) have no layer: drop them
for ob in list(bpy.data.objects):
    if ob.get("layer") is None:
        bpy.data.objects.remove(ob, do_unlink=True)
os.makedirs(os.path.dirname(os.path.abspath(GLB_OUT)), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=os.path.abspath(GLB_OUT), export_format="GLB", use_selection=False,
                          export_apply=True, export_texcoords=False, export_normals=True,
                          export_materials="EXPORT", export_yup=True, export_extras=True,
                          export_animations=True, export_animation_mode="NLA_TRACKS",
                          export_force_sampling=True, export_optimize_animation_size=True)
print("wrote", GLB_OUT, os.path.getsize(GLB_OUT), "bytes,", len(coll.objects), "objects")
