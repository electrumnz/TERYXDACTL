"""Build the Teryx as separate parts in Blender: a .blend to work in and a GLB for the web.

    pip install bpy==5.2.4 pyyaml          # Blender as a Python module (Python 3.13)
    python -m teryx model                  # first: places the motor (fit check)
    python teryx/web/virtual/blender/build_parts.py [--blend out.blend] [--glb out.glb]
                                           [--scan whole.glb] [--motor-scan motor_local.glb]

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
mat("GearCase", (0.55, 0.56, 0.57), 0.8, 0.5)
mat("Shock", (0.75, 0.6, 0.2), 0.9, 0.3)
mat("SpringRed", (0.5, 0.02, 0.02), 0.4, 0.35)
mat("NewPart", (0.95, 0.42, 0.05), 0.3, 0.4)
mat("Mount", (0.10, 0.35, 0.85), 0.3, 0.45)   # planned SHS mount beams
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


# ------------------------------------------------------------------ bodywork from build_teryx, one object per material
def merge_group(objs, prefix, layer, pivot=None):
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    by_mat = {}
    for ob in objs:
        by_mat.setdefault(ob.active_material.name, []).append(ob)
    out = []
    for mname, obs in by_mat.items():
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
        name = f"{prefix}_{mname}"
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
        ob["layer"] = layer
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


def motor_unit():
    gb, can, ob = MU["gearbox"], MU["can"], MU["output_boss"]
    pcs = []
    x0, x1 = gb["x0"], gb["x1"]
    lobes = [(lb[0], lb[1], lb[2], *(lb[3:5] if len(lb) > 4 else (x0, x1))) for lb in gb["lobes"]]
    for zc, yc, r, lx0, lx1 in lobes:
        pcs.append((p_cyl((lx0, yc, zc), (lx1, yc, zc), r, 28), "GearCase"))
    for (z0, y0, r0, a0, a1), (z1, y1, r1, b0, b1) in zip(lobes, lobes[1:]):     # web between lobes
        h = 2 * min(r0, r1) * 0.85
        wx0, wx1 = min(a0, b0) + 0.02, min(a1, b1)
        pcs.append((p_box((wx1 - wx0, h, z1 - z0), ((wx0 + wx1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), r=0.01), "GearCase"))
    cv = gb.get("cover")
    if cv:                                                                   # cover over the motor shaft end
        pcs.append((p_cyl((cv["x0"], 0, can["z"]), (cv["x1"], 0, can["z"]), cv["r"], 24), "GearCase"))
    for zc, yc, r, lx0, lx1 in lobes:                                        # bolt bosses round the joint line
        xm = (lx0 + lx1) / 2
        for a in (0.6, 2.2, 3.6, 5.2):
            pcs.append((p_cyl((xm - 0.008, yc + (r + 0.008) * math.sin(a), zc + (r + 0.008) * math.cos(a)),
                              (xm + 0.008, yc + (r + 0.008) * math.sin(a), zc + (r + 0.008) * math.cos(a)), 0.011, 8),
                        "GearCase"))
    for xa, xb in ((-ob["len"], 0.0), (x1, x1 + ob["len"])):                 # output bosses, both faces
        pcs.append((p_cyl((xa, 0, 0), (xb, 0, 0), ob["r"], 24), "MotorAlloy"))
        xm = xa if xa < 0 else xb
        pcs.append((p_cyl((xm - 0.001, 0, 0), (xm + 0.001, 0, 0), 0.0125, 16), "Rubber"))
    for holes in MU.get("mount_holes", {}).values():                         # machined pads round the mount holes
        if not isinstance(holes, dict):
            continue
        face = holes["face"]
        for k, hv in holes.items():
            if k == "face":
                continue
            hx, hy, hz = hv
            pcs.append((p_cyl((hx - face * 0.012, hy, hz), (hx, hy, hz), 0.017, 16), "MotorAlloy"))
            pcs.append((p_cyl((hx - face * 0.0005, hy, hz), (hx + face * 0.0005, hy, hz), 0.006, 10), "Rubber"))
    cx0 = can.get("x0", x1)
    cx1 = cx0 + can["len"]
    pcs.append((p_cyl((cx0, 0, can["z"]), (cx1, 0, can["z"]), can["r"] * 0.93, 32), "MotorAlloy"))
    for i in range(28):                                                      # cooling fins
        a = 2 * math.pi * i / 28
        y, z = math.sin(a) * can["r"] * 0.965, can["z"] + math.cos(a) * can["r"] * 0.965
        pcs.append((p_box((can["len"] - 0.02, 0.007, 0.007), ((cx0 + cx1) / 2, y, z), rot=(a, 0, 0), r=0.0), "MotorAlloy"))
    pcs.append((p_cyl((cx0, 0, can["z"]), (cx0 + 0.02, 0, can["z"]), can["r"], 32), "MotorAlloy"))   # front bell
    tf = MU.get("tail_flange")
    if tf:                                                                   # square cast end bell
        pcs.append((p_box((tf["x1"] - tf["x0"], tf["size"], tf["size"]), ((tf["x0"] + tf["x1"]) / 2, 0, can["z"]), r=0.012),
                    "MotorAlloy"))
        cx1 = tf["x1"]
    else:
        pcs.append((p_cyl((cx1 - 0.024, 0, can["z"]), (cx1, 0, can["z"]), can["r"], 32), "MotorAlloy"))
    pcs.append((p_cyl((cx1, 0, can["z"]), (cx1 + MU["end_cap"]["len"], 0, can["z"]), MU["end_cap"]["r"]), "Copper"))
    tp = MU["terminals"]["pos"]
    pcs.append((p_box((0.09, 0.03, 0.06), (tp[0], can["r"] + 0.005, can["z"]), r=0.004), "Plastic"))
    for i in range(3):
        pcs.append((p_cyl((tp[0] - 0.03 + 0.03 * i, can["r"] + 0.02, can["z"]),
                          (tp[0] - 0.03 + 0.03 * i, can["r"] + 0.045, can["z"]), 0.007), "Copper"))
    return pcs


def p_ring_plate(loc_xf, x_face, side, thick, centre, r_in, box, span, seg=40, y_min=None):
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
        t = max(min(ts), r_in + 0.005)
        if y_min is not None:
            while t > r_in + 0.01 and (loc_xf @ Vector((x_face, cy + t * dy, cz + t * dz))).y < y_min:
                t -= 0.002
        inner.append((cy + r_in * dy, cz + r_in * dz))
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


MOTOR_PARTS = os.path.join(HERE, "assets", "motor-scan-parts.glb")   # tools/scan/motor_parts.py


def motor_from_scan(path, mw):
    """the real motor, one object per part, cut from its scan; Motor is the gearbox, the rest hang off it"""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    parts = {}
    for o in new:
        if o.type != "MESH":
            continue
        name = o.name.split(".")[0]
        o.parent = None
        o.matrix_world = mw @ o.matrix_world
        o["layer"] = "motor"
        parts[name] = o
    for o in new:
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    gb = parts.pop("MotorGearbox")
    gb.name = "Motor"
    gb["note_part"] = "reduction box / transfer case (scan)"
    for name, o in parts.items():
        o.name = name
        set_parent(o, gb)
        OBJS[name] = o
    OBJS["Motor"] = gb
    return gb


if os.path.exists(MOTOR_PARTS):
    motor = motor_from_scan(MOTOR_PARTS, S2B() @ unit_matrix() @ S2B().inverted())
else:                                                 # fall back to the drawn stand-in
    motor = part("Motor", "motor", motor_unit())      # built at the local origin
motor["mass_kg"] = M3.v(MU["mass"])
motor["note"] = ("Shinegle 7.5 kW AC motor + reduction box, cut from its scan, one piece per part. Placed by the fit check: "
                 + M3.option_name(R["best"]) + ". See docs/motor-fit.md")
mw = S2B() @ unit_matrix() @ S2B().inverted()
if not os.path.exists(MOTOR_PARTS):
    motor.matrix_world = mw
# mounts: three plates on the real mount holes, each with a tab straight down onto its own SHS beam
MT = MODEL["mounts"]
UM = unit_matrix()
mpcs, beam_pcs = [], []
BEAM, BTOP, BUSH = MT["beam"]["size"], MT["beam"]["top"], MT["bush_h"]
RAIL_IN = 0.335                                   # inside faces of the lower rails
case_pts = [UM @ Vector(p) for p, _ in M3.unit_samples(MU, 0.02)]
for key, pl in MT["plates"].items():
    holes = MU["mount_holes"][key]
    face = holes["face"]
    hx = sum(v[0] for k, v in holes.items() if k != "face") / (len(holes) - 1)
    bm, outline = p_ring_plate(UM, hx, face, MT["plate"]["thick"], pl["centre"], pl["r_in"], pl["box"], pl["span"],
                               y_min=BTOP + BUSH)
    mpcs.append((bm, "NewPart"))
    for k, v in holes.items():                                               # bolts
        if k == "face":
            continue
        a = UM @ Vector((v[0] - face * 0.012, v[1], v[2]))
        b = UM @ Vector((v[0] + face * (MT["plate"]["thick"] + 0.012), v[1], v[2]))
        mpcs.append((p_cyl(a, b, 0.007, 10), "DarkAlloy"))
    pts = [UM @ Vector((hx + face * MT["plate"]["thick"] / 2, y, z)) for y, z in outline]
    xb = sum(p.x for p in pts) / len(pts)
    # where the tab drops: the plate's lowest point that is clear of the case beside it
    near = [q for q in case_pts if abs(q.x - xb) < 0.06]
    zmin, zmax = min(q.z for q in near), max(q.z for q in near)
    if pl["beam"] == "B":                                                    # full-width beam under the end bell
        tp = min(pts, key=lambda p: p.y)
        z0, z1 = -RAIL_IN, RAIL_IN
    else:                                                                    # stub off the rail on the open side
        outside = [p for p in pts if p.z < zmin - 0.015 or p.z > zmax + 0.015]
        tp = min(outside or pts, key=lambda p: p.y)
        if tp.z > 0:
            z0, z1 = zmax + 0.02, RAIL_IN
        else:
            z0, z1 = -RAIL_IN, zmin - 0.02
    beam_pcs.append((p_box((BEAM, BEAM, z1 - z0), (xb, BTOP - BEAM / 2, (z0 + z1) / 2), r=0.003), "Mount"))
    for zz in (z0, z1):
        if abs(abs(zz) - RAIL_IN) < 1e-6:                                    # bolted end plate on the rail
            beam_pcs.append((p_box((0.10, 0.08, 0.008), (xb, BTOP - BEAM / 2 + 0.01, zz - math.copysign(0.004, zz)), r=0.002), "Mount"))
    tz = max(min(tp.z, z1 - 0.03), z0 + 0.03)
    top = tp.y + 0.02
    bot = BTOP + BUSH
    if top > bot:
        mpcs.append((p_box((MT["plate"]["thick"], top - bot, 0.08), (tp.x, (top + bot) / 2, tz), r=0.002), "NewPart"))
    mpcs.append((p_cyl((xb, BTOP, tz), (xb, BTOP + BUSH, tz), 0.022, 16), "Rubber"))
part("MotorMount", "motor", mpcs)
part("MotorMountBeams", "motor", beam_pcs)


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
        # the motor scan is already in the motor unit's own frame (tools/scan/motor_align.py)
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
                          export_apply=True, export_texcoords=True, export_normals=True,
                          export_image_format="JPEG", export_jpeg_quality=85,
                          export_materials="EXPORT", export_yup=True, export_extras=True,
                          export_animations=True, export_animation_mode="NLA_TRACKS",
                          export_force_sampling=True, export_optimize_animation_size=True)
print("wrote", GLB_OUT, os.path.getsize(GLB_OUT), "bytes,", len(coll.objects), "objects")
