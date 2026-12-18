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
part("PropRear", "drivetrain", [(p_cyl(fr["input"], stub["end"], stub["tube_r"]), "DarkAlloy")]
     + ujoint(fr["input"], stub["joint_r"]) + ujoint(stub["end"], stub["joint_r"]))
fp = DT["front_prop"]
part("PropFront", "drivetrain", [(p_cyl(ff["input"], fp["end"], fp["tube_r"]), "DarkAlloy")]
     + ujoint(ff["input"], fp["joint_r"]) + ujoint(fp["end"], fp["joint_r"]))
mfit = FIT["motor_unit"]
if "out_rear" in mfit:
    part("CouplerRear", "drivetrain", [(p_cyl(mfit["out_rear"], stub["end"], 0.02), "NewPart")])
    part("CouplerFront", "drivetrain", [(p_cyl(mfit["out_front"], fp["end"], 0.02), "NewPart")])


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


def p_ring_plate(loc_xf, x_face, side, thick, centre, r_in, box, span, seg=40, y_min=None, hug=None):
    """flat plate in the motor frame: the ring between a hole of r_in round centre (y, z) and the box
    (y0, y1, z0, z1), over the angle span (deg, 0 = +z, 90 = +y), from x_face out to x_face + side*thick.
    y_min (sim): pull the outer edge in so no part of the plate hangs below it"""
    cy, cz = centre
    y0, y1, z0, z1 = box
    a0, a1 = span
    full = (a1 - a0) >= 359.9
    n = seg if full else max(6, int(seg * (a1 - a0) / 360))
    angs = [math.radians(a0 + (a1 - a0) * i / n) for i in range(n if full else n + 1)]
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
    return _xf(bm, loc_xf), [(y, z) for (y, z) in outer]


def unit_matrix():
    """local motor-unit frame -> vehicle (sim), proper rotation (left side = box upside down)"""
    m = mfit
    f = M3.unit_frame(m["dir"], m["side"], m["roll"], m["x_face"], m["axis_y"])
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
# mounts: three plates on the real mount holes, each on its own SHS beam, and the beams bolted into a
# rectangular cradle that drops into the bay as one piece (no welding: gusset plates and through bolts)
MT = MODEL["mounts"]
UM = unit_matrix()
CR = MT["cradle"]
mpcs, beam_pcs, cradle_pcs, cuts, nbolts, mount_log = [], [], [], [], [0], []
BEAM, BTOP, PACK = MT["beam"]["size"], MT["beam"]["top"], MT["packer"]
SIDE_Z = CR["side_z"]                             # centre line of each side member
IN_Z = SIDE_Z - BEAM / 2                          # inside faces of the side members
OUT_Z = SIDE_Z + BEAM / 2
GT, RAIL_Z = CR["gusset"], CR["rail_z"]
LEG_S, LEG_C = CR["corner"]                       # joint plate: run along the side member, run along the cross member


def flat(pcs, x0, x1, y0, y1, z0, z1, m="NewPart", r=0.001):
    x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1)); z0, z1 = sorted((z0, z1))
    pcs.append((p_box((x1 - x0, y1 - y0, z1 - z0), ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), r=r), m))


def through_bolt(x, z):
    """M10 down through a tube and its joint plates: head underneath, nut on top"""
    nbolts[0] += 1
    cradle_pcs.append((p_cyl((x, BTOP - BEAM - GT - 0.0064, z), (x, BTOP + GT + 0.012, z), 0.005, 8), "DarkAlloy"))
    cradle_pcs.append((p_cyl((x, BTOP - BEAM - GT - 0.0064, z), (x, BTOP - BEAM - GT, z), 0.009, 6), "DarkAlloy"))
    cradle_pcs.append((p_cyl((x, BTOP + GT, z), (x, BTOP + GT + 0.008, z), 0.009, 6), "DarkAlloy"))


def joint(end, inw, sgn, cross=True, to_rail=False, under=True, along=None):
    """bolted joint on a side member (sgn = side). L-shaped plates, one on top and one underneath: one leg runs
    along the side member from `end` inwards, the other along the cross member. The top plate can carry on
    outwards over the chassis rail, which is how the cradle is fixed to the chassis."""
    x1 = end + inw * (along or LEG_S)
    xc = end + inw * BEAM / 2
    for top in ((True, False) if under else (True,)):
        y0 = BTOP if top else BTOP - BEAM - GT
        zo = sgn * ((RAIL_Z + 0.02) if (top and to_rail) else OUT_Z)
        flat(cradle_pcs, end, x1, y0, y0 + GT, sgn * IN_Z, zo)
        if cross:
            flat(cradle_pcs, end, end + inw * BEAM, y0, y0 + GT, sgn * (IN_Z - LEG_C), sgn * IN_Z)
    through_bolt(xc, sgn * SIDE_Z)
    through_bolt(end + inw * ((along or LEG_S) - 0.03), sgn * SIDE_Z)
    if cross:
        for dz in (0.03, LEG_C - 0.025):
            through_bolt(xc, sgn * (IN_Z - dz))
    if to_rail:                                                              # one bolt down into the chassis rail
        bx = end + inw * (along or LEG_S) / 2
        cradle_pcs.append((p_cyl((bx, BTOP + GT, sgn * RAIL_Z), (bx, BTOP + GT + 0.0064, sgn * RAIL_Z), 0.009, 6), "DarkAlloy"))
        cradle_pcs.append((p_cyl((bx, BTOP + GT - 0.0005, sgn * RAIL_Z), (bx, BTOP + GT + 0.001, sgn * RAIL_Z), 0.011, 16), "DarkAlloy"))


def _edge_gap(y, z, poly):
    """distance from (y, z) to the nearest edge of a closed outline"""
    best = 9.0
    for i in range(len(poly)):
        (ay, az), (by, bz) = poly[i], poly[(i + 1) % len(poly)]
        dy, dz = by - ay, bz - az
        t = max(0.0, min(1.0, ((y - ay) * dy + (z - az) * dz) / (dy * dy + dz * dz + 1e-12)))
        best = min(best, math.hypot(y - ay - t * dy, z - az - t * dz))
    return best


plate_info = {}
for key, pl in MT["plates"].items():
    holes = MU["mount_holes"][key]
    face = holes["face"]
    th = pl.get("thick", MT["plate"]["thick"])
    hx = sum(v[0] for k, v in holes.items() if k != "face") / (len(holes) - 1)
    px0, px1 = sorted((hx, hx + face * th))
    bm, outline = p_ring_plate(UM, hx, face, th, pl["centre"], pl["r_in"], pl["box"], pl["span"],
                               hug=lambda a, c=pl["centre"]: case_reach(MU, px0, px1, c, a))
    mpcs.append((bm, "NewPart"))
    hr = MU["mount_holes"]["sizes"][key]["hole_r"]
    hv = []
    for k, v in holes.items():                                               # bolts: shank in the hole, head on the plate
        if k == "face":
            continue
        top = hx + face * th
        mpcs.append((p_cyl(UM @ Vector((v[0] - face * 0.012, v[1], v[2])), UM @ Vector((top, v[1], v[2])), hr * 0.95, 10), "DarkAlloy"))
        mpcs.append((p_cyl(UM @ Vector((top, v[1], v[2])), UM @ Vector((top + face * hr * 1.3, v[1], v[2])), hr * 1.7, 6), "DarkAlloy"))
        edge = _edge_gap(v[1], v[2], outline)
        ring = math.hypot(v[1] - pl["centre"][0], v[2] - pl["centre"][1])
        if not pl.get("lug"):
            mount_log.append(f"plate {key} hole {k}: {edge * 1000:.0f} mm of plate outside it" + ("" if edge >= 0.010 else "  ** TOO CLOSE TO THE EDGE **"))
        hv.append(UM @ Vector((top, v[1], v[2])))
    x_in, x_out = (UM @ Vector((hx, 0, 0))).x, (UM @ Vector((hx + face * th, 0, 0))).x
    plate_info[key] = dict(x_in=x_in, x_out=x_out, out=math.copysign(1, x_out - x_in), holes=hv, pl=pl, outline=outline, th=th)

# beams A and B: stubs off a side member, right behind their plate. The plate's bottom edge bolts flat to the
# beam's face over packers (so the beam clears the heads of the motor bolts), with bolts into holes tapped in the plate.
beam_x = {}
for name, bd in MT["beams"].items():
    pi = plate_info[bd["plate"]]
    sg = bd["side"]
    xb = pi["x_out"] + pi["out"] * (PACK + BEAM / 2)
    beam_x[name] = xb
    z0, z1 = sorted((sg * IN_Z, bd["end_z"]))
    beam_pcs.append((p_box((BEAM, BEAM, z1 - z0), (xb, BTOP - BEAM / 2, (z0 + z1) / 2), r=0.003), "Mount"))
    cuts.append((f"Beam {name} (bolts to plate {bd['plate']})", z1 - z0))
    far = xb + pi["out"] * BEAM / 2
    yl = BTOP - BEAM / 2
    for lz in bd["lap_z"]:
        mpcs.append((p_cyl((far + pi["out"] * 0.0064, yl, lz), (pi["x_in"], yl, lz), 0.005, 8), "DarkAlloy"))          # M10 through the beam into the plate
        mpcs.append((p_cyl((far + pi["out"] * 0.0064, yl, lz), (far, yl, lz), 0.009, 6), "DarkAlloy"))
        mpcs.append((p_cyl((pi["x_out"], yl, lz), (xb - pi["out"] * BEAM / 2, yl, lz), 0.014, 16), "NewPart"))         # packer
        near = min(math.hypot(h.y - yl, h.z - lz) for h in pi["holes"])
        loc = UM.inverted() @ Vector((pi["x_in"], yl, lz))
        inside = _in_poly(loc.y, loc.z, pi["outline"]) and math.hypot(loc.y - pi["pl"]["centre"][0], loc.z - pi["pl"]["centre"][1]) > pi["pl"]["r_in"] + 0.008
        mount_log.append(f"beam {name} bolt at z {lz * 1000:.0f}: {near * 1000:.0f} mm from the nearest motor hole, " + ("in the plate" if inside else "** NOT IN THE PLATE **")
                         + ("" if near >= 0.025 else "  ** TOO CLOSE **"))

# plate E reaches the left side member itself: a lug on the plate passes over the member, and an angle cleat
# (40 x 40 x 4) sits on the member against the plate
for key, pi in plate_info.items():
    lug = pi["pl"].get("lug")
    if not lug:
        continue
    sg = lug["side"]
    edge_z = (UM @ Vector((0, 0, pi["pl"]["box"][3] if sg < 0 else pi["pl"]["box"][2]))).z
    flat(mpcs, pi["x_in"], pi["x_out"], BTOP + 0.001, BTOP + lug["h"], edge_z, sg * (OUT_Z + 0.005), r=0.0005)
    ct, cl = lug["cleat"]                                                    # cleat thickness, leg
    back = pi["x_in"]                                                        # cleat on the motor side of the plate, clear of the corner joint
    cz0, cz1 = sg * (IN_Z - 0.012), sg * (OUT_Z + 0.005)
    flat(mpcs, back, back - pi["out"] * ct, BTOP, BTOP + cl, cz0, cz1, m="Mount", r=0.0005)
    flat(mpcs, back, back - pi["out"] * cl, BTOP, BTOP + ct, cz0, cz1, m="Mount", r=0.0005)
    for cz in (sg * (IN_Z + 0.006), sg * (OUT_Z - 0.008)):                   # cleat to plate
        mpcs.append((p_cyl((pi["x_out"] + pi["out"] * 0.0064, BTOP + cl * 0.6, cz), (back - pi["out"] * (ct + 0.008), BTOP + cl * 0.6, cz), 0.004, 8), "DarkAlloy"))
        mpcs.append((p_cyl((pi["x_out"] + pi["out"] * 0.0064, BTOP + cl * 0.6, cz), (pi["x_out"], BTOP + cl * 0.6, cz), 0.0075, 6), "DarkAlloy"))
    bx = back - pi["out"] * (ct + (cl - ct) / 2)                             # cleat down through the side member
    nbolts[0] += 1
    mpcs.append((p_cyl((bx, BTOP - BEAM - 0.0064, sg * SIDE_Z), (bx, BTOP + ct + 0.012, sg * SIDE_Z), 0.005, 8), "DarkAlloy"))
    mpcs.append((p_cyl((bx, BTOP + ct, sg * SIDE_Z), (bx, BTOP + ct + 0.008, sg * SIDE_Z), 0.009, 6), "DarkAlloy"))
    for k, h in zip([k for k in MU["mount_holes"][key] if k != "face"], pi["holes"]):
        mount_log.append(f"plate {key} hole {k}: {_edge_gap(*(lambda q: (q.y, q.z))(UM.inverted() @ h), pi['outline']) * 1000:.0f} mm of plate outside it")

# the cradle: two side members and a front cross member. It is open at the back, because the rear shaft runs
# through where a rear cross member would go. Beam B closes most of it on the motor side.
xf = CR["front_x"]
FP = MT.get("front_plate")
if FP:                                                                       # plate F: spare E hole(s) straight onto the front cross member
    o_v = UM @ Vector((0, 0, 0))
    fwd = (UM.to_3x3() @ Vector((-1, 0, 0))).x                               # which way the far face looks along the vehicle
    th = FP["thick"]
    y0 = (BTOP - BEAM + 0.005) - o_v.y                                       # plate bottom just above the bottom of the cross member
    to_unit = (S2B() @ UM).inverted()
    cover_x = 0.0                                                            # how far the built case stands out under the plate (motor frame)
    for _n in ("Motor", "GearCover", "GearFasteners"):
        _o = bpy.data.objects[_n]
        for _v in _o.data.vertices:
            q = to_unit @ (_o.matrix_world @ _v.co)
            if (y0 < q.y < FP["top"] and abs(q.z) < FP["half_w"]
                    and math.hypot(q.y - FP["centre"][0], q.z - FP["centre"][1]) > FP["r_in"]):
                cover_x = min(cover_x, q.x)
    back_x = cover_x - FP["gap"]                                             # motor frame: the plate's face nearest the case
    bm, outline = p_ring_plate(UM, back_x, -1, th, FP["centre"], FP["r_in"], [y0, FP["top"], -FP["half_w"], FP["half_w"]], [0, 360])
    mpcs.append((bm, "NewPart"))
    x_in, x_out = (UM @ Vector((back_x, 0, 0))).x, (UM @ Vector((back_x - th, 0, 0))).x
    xf = x_out + fwd * BEAM / 2                                              # the cross member sits hard against the plate
    for hk in FP["holes"]:
        hv = MU["mount_holes"]["extra"][hk]["at"]
        hs = MU["mount_holes"]["sizes"][hk]
        sp = hv[0] - back_x                                                  # spacer between the boss and the plate
        mpcs.append((p_cyl(UM @ Vector((hv[0], hv[1], hv[2])), UM @ Vector((back_x, hv[1], hv[2])), hs["boss_r"], 16), "Mount"))
        mpcs.append((p_cyl(UM @ Vector((hv[0] + 0.012, hv[1], hv[2])), UM @ Vector((back_x - th, hv[1], hv[2])), hs["hole_r"] * 0.95, 10), "DarkAlloy"))
        mpcs.append((p_cyl(UM @ Vector((back_x - th, hv[1], hv[2])), UM @ Vector((back_x - th - hs["hole_r"] * 1.3, hv[1], hv[2])), hs["hole_r"] * 1.7, 6), "DarkAlloy"))
        mount_log.append(f"plate F hole {hk}: {_edge_gap(hv[1], hv[2], outline) * 1000:.0f} mm of plate outside it, spacer {sp * 1000:.0f} mm long")
    yl = BTOP - BEAM / 2
    far = xf + fwd * BEAM / 2
    for lz in FP["lap_z"]:                                                   # M10 through the cross member into holes tapped in the plate
        mpcs.append((p_cyl((far + fwd * 0.0064, yl, lz), (x_in, yl, lz), 0.005, 8), "DarkAlloy"))
        mpcs.append((p_cyl((far + fwd * 0.0064, yl, lz), (far, yl, lz), 0.009, 6), "DarkAlloy"))
        loc = UM.inverted() @ Vector((x_in, yl, lz))
        inside = _in_poly(loc.y, loc.z, outline) and math.hypot(loc.y - FP["centre"][0], loc.z - FP["centre"][1]) > FP["r_in"] + 0.008
        mount_log.append(f"front cross member bolt at z {lz * 1000:.0f}: " + ("in plate F" if inside else "** NOT IN PLATE F **"))
x_hi = xf + BEAM / 2
x_lo = min(beam_x.values()) - BEAM / 2
for sgn in (-1, 1):
    cradle_pcs.append((p_box((x_hi - x_lo, BEAM, BEAM), ((x_lo + x_hi) / 2, BTOP - BEAM / 2, sgn * SIDE_Z), r=0.003), "Mount"))
    joint(x_hi, -1, sgn, cross=True, to_rail=True)                           # front corners, with the front cross member
    rear_beam = [n for n, bd in MT["beams"].items() if bd["side"] == sgn and abs(beam_x[n] - BEAM / 2 - x_lo) < 1e-6]
    joint(x_lo, 1, sgn, cross=bool(rear_beam), to_rail=True, under=bool(rear_beam))
cradle_pcs.append((p_box((BEAM, BEAM, 2 * IN_Z), (xf, BTOP - BEAM / 2, 0), r=0.003), "Mount"))
for name, bd in MT["beams"].items():                                         # a beam part way along a side member: T joint
    if abs(beam_x[name] - BEAM / 2 - x_lo) < 1e-6:
        continue
    sg, xb = bd["side"], beam_x[name]
    for y0 in (BTOP, BTOP - BEAM - GT):
        flat(cradle_pcs, xb - LEG_S / 2, xb + LEG_S / 2, y0, y0 + GT, sg * IN_Z, sg * OUT_Z)
        flat(cradle_pcs, xb - BEAM / 2, xb + BEAM / 2, y0, y0 + GT, sg * (IN_Z - LEG_C), sg * IN_Z)
    for dx in (-LEG_S / 2 + 0.02, LEG_S / 2 - 0.02):
        through_bolt(xb + dx, sg * SIDE_Z)
    for dz in (0.03, LEG_C - 0.025):
        through_bolt(xb, sg * (IN_Z - dz))
cuts = [("Side member, left and right (2 off)", x_hi - x_lo), ("Front cross member", 2 * IN_Z)] + cuts
part("MotorMount", "motor", mpcs)
part("MotorMountBeams", "motor", beam_pcs)
cradle = part("MotorCradle", "motor", cradle_pcs)
cradle["note"] = ("Bolt-together drop-in cradle, 50 x 50 x 3 SHS, outside %d x %d mm, open at the back for the rear shaft. Cut list: "
                  % (round((x_hi - x_lo) * 1000), round(2 * OUT_Z * 1000))
                  + "; ".join(f"{n} {round(l * 1000)} mm" for n, l in cuts)
                  + ". Every joint: 6 mm L or T plates top and bottom (legs %d and %d mm), M10 8.8 through bolts with crush tubes, %d in all."
                  % (round(LEG_S * 1000), round(LEG_C * 1000), nbolts[0])
                  + " The four corner top plates reach over the chassis rails and bolt down to them."
                  + " Plates P and M bolt flat to beams A and B over 10 mm packers; plate E sits on the left side member with an angle cleat."
                  + (" Plate F on the spare E hole bolts flat to the back of the front cross member, with a spacer at the hole." if FP else "")
                  + " Bay sizes are still guesses.")
print("CRADLE", cradle["note"])
print("CRADLE x %.3f..%.3f, beams" % (x_lo, x_hi), {k: round(v, 3) for k, v in beam_x.items()}, "front", xf)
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

# ------------------------------------------------------------------ seats up on the battery box
# Sam (18 Dec 2026): the battery box sits between the seats on top of their supports and the seats go on top of it.
# Lift every seat piece (cushion, back, belt) by the box's height over the supports; a riser frame carries the
# outboard half of each seat, which overhangs the box. The risers stand on the seat supports and come up level with
# the rubber pad on the box lid.
LIFT = M3.seat_lift(MODEL)
if LIFT > 0:
    for name, ob in list(OBJS.items()):
        if name.startswith(("Body_SeatL", "Body_SeatR", "Body_SeatBelt")):
            ob.location.z += LIFT                # Blender z is our y (up)
    # the box takes the console's place and sits between the seat supports: drop the console and cut the seat
    # supports back to the box sides (5 mm clear)
    box = next(p for p in MODEL["parts"] if p["id"] == MODEL["seats"]["sit_on"])
    half_w = box["size"][2] / 2 + 0.005
    if "Body_Console" in OBJS:
        bpy.data.objects.remove(OBJS.pop("Body_Console"), do_unlink=True)
    for nm, s in (("Body_SeatBaseL", -1), ("Body_SeatBaseR", 1)):
        ob = OBJS.get(nm)
        if ob is None:
            continue
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        # sim z = -Blender y; keep the outboard side of the plane |z| = half_w
        cut = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-6,
                                     plane_co=(0, -s * half_w, 0), plane_no=(0, s, 0), clear_inner=False, clear_outer=True)
        edges = [e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if edges:
            bmesh.ops.edgeloop_fill(bm, edges=edges)
        bm.to_mesh(ob.data)
        bm.free()
    RS = MODEL["seats"]["riser"]
    t, (z0, z1), (x0, x1) = RS["tube"], RS["z"], RS["x"]
    y0 = M3.v(MODEL["seats"]["base_top"])
    y1 = y0 + LIFT
    rpcs = []
    for s in (-1, 1):
        zs = [s * (z0 + t / 2), s * (z1 - t / 2)]
        for zz in zs:
            for xx in (x0 + t / 2, x1 - t / 2):
                rpcs.append((p_box((t, LIFT - 2 * t, t), (xx, (y0 + y1) / 2, zz), r=0.002), "Steel"))      # posts
            for yy in (y0 + t / 2, y1 - t / 2):
                rpcs.append((p_box((x1 - x0, t, t), ((x0 + x1) / 2, yy, zz), r=0.002), "Steel"))         # rails fore-aft
        for xx in (x0 + t / 2, x1 - t / 2):
            rpcs.append((p_box((t, t, z1 - z0 - 2 * t), (xx, y1 - t / 2, s * (z0 + z1) / 2), r=0.002), "Steel"))  # top cross bars
    riser = part("SeatRisers", "added", rpcs)
    riser["note"] = ("Guessed riser frames, 25 mm SHS, that carry the outboard half of each seat %d mm up level with "
                     "the top of the battery box. The box depth is a guess until Sam measures it." % round(LIFT * 1000))
    print("SEATS lifted %.3f m onto the battery box" % LIFT)

# bay limits as see-through boxes (off by default in the viewer)
bay_pcs = [(p_box(ob["size"], ob["centre"], r=0.0), "Bay") for ob in MODEL["bay"]["obstacles"]]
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
