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


def p_prism(yz, x0, x1, bevel=0.003):
    """a slab of the case: the (y, z) outline from x0 to x1, edges rounded (motor-frame coords)"""
    bm = bmesh.new()
    pts = [(y, z) for y, z in yz]
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    if area < 0:
        pts.reverse()
    v0 = [bm.verts.new((x0, y, z)) for y, z in pts]
    v1 = [bm.verts.new((x1, y, z)) for y, z in pts]
    n = len(pts)
    bm.faces.new(list(reversed(v0)))
    bm.faces.new(v1)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v0[i], v0[j], v1[j], v1[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel:
        caps = [e for e in bm.edges
                if all(abs(v.co.x - x0) < 1e-6 for v in e.verts) or all(abs(v.co.x - x1) < 1e-6 for v in e.verts)]
        bmesh.ops.bevel(bm, geom=caps, offset=bevel, segments=2, affect="EDGES", profile=0.5)
    ngons = [f for f in bm.faces if len(f.verts) > 4]                         # traced outlines are concave:
    bmesh.ops.triangulate(bm, faces=ngons, quad_method="BEAUTY", ngon_method="EAR_CLIP")   # cut caps properly
    return _xf(bm, Matrix.Identity(4))


def motor_unit():
    """the motor unit drawn from scratch, one list of pieces per real part (motor frame: x along the
    output from the far face, y up, z across with the motor at +z). Outlines and sizes measured off the
    scan, details placed from the photos: the scan is reference only, none of it is used as a mesh."""
    gb, can, ob = MU["gearbox"], MU["can"], MU["output_boss"]
    cz = can["z"]
    P = {k: [] for k in ("Motor", "MotorCan", "MotorEndBell", "MotorEndCover", "MotorTerminals")}
    case = P["Motor"]
    # --- reduction box / transfer case: the cast case built up from the traced slices
    holes = MU["mount_holes"]
    bosses = []                                                               # (name, (x, y, z), face, r, depth)
    for key, rr, depth in (("P", 0.021, 0.03), ("E", 0.02, 0.016)):
        for k, v in holes[key].items():
            if k != "face":
                bosses.append((k, v, holes[key]["face"], rr, depth))
    for k, v in holes.get("extra", {}).items():
        bosses.append((k, v["at"], v["face"], 0.018, 0.014))

    def notch(yz, x0, x1):
        """cut the slab outline back round any boss whose face it would bury, so the boss face shows"""
        dense = []                                                            # resample every 2 mm first
        for i, (y, z) in enumerate(yz):
            y2, z2 = yz[(i + 1) % len(yz)]
            n = max(1, int(math.hypot(y2 - y, z2 - z) / 0.002))
            dense += [(y + (y2 - y) * t / n, z + (z2 - z) * t / n) for t in range(n)]
        out = dense
        for _, (hx, hy, hz), face, rr, _d in bosses:
            if not ((x0 < hx - 0.002) if face < 0 else (x1 > hx + 0.002)):
                continue
            ay, az = min(((0.0, 0.0), (0.0, cz)), key=lambda c: math.hypot(hy - c[0], hz - c[1]))
            rh, th = math.hypot(hy - ay, hz - az), math.atan2(hy - ay, hz - az)
            need = rr + 0.006
            nxt = []
            for y, z in out:                                                  # pull in, radially about the axis
                r, t = math.hypot(y - ay, z - az), math.atan2(y - ay, z - az)
                dt = (t - th + math.pi) % (2 * math.pi) - math.pi
                off = rh * math.sin(abs(dt))
                if abs(dt) < math.pi / 2 and off < need:
                    rin = rh * math.cos(dt) - math.sqrt(need * need - off * off)
                    if r > rin:
                        r = max(rin, 0.02)
                        y, z = ay + r * math.sin(t), az + r * math.cos(t)
                nxt.append((y, z))
            out = nxt
        return out
    for sl in gb["slabs"]:
        case.append((p_prism(notch(sl["yz"], *sl["x"]), sl["x"][0], sl["x"][1]), "GearCase"))
    mid = gb["slabs"][2]                                                      # joint flange between the halves
    grown = [(y * 1.025, (z - 0.07) * 1.025 + 0.07) for y, z in mid["yz"]]
    case.append((p_prism(notch(grown, 0.0, 0.091), 0.083, 0.091, 0.002), "GearCase"))
    # far face output: machined ring with an O-ring line, then the hub and the splined bore
    case.append((p_cyl((-0.012, 0, 0), (0.0, 0, 0), 0.055, 40), "MotorAlloy"))
    case.append((p_cyl((-0.0125, 0, 0), (-0.012, 0, 0), 0.047, 40), "Rubber"))
    case.append((p_cyl((-0.013, 0, 0), (-0.0125, 0, 0), 0.044, 40), "MotorAlloy"))
    case.append((p_cyl((-0.016, 0, 0), (-0.013, 0, 0), 0.026, 28), "GearCase"))
    case.append((p_cyl((-0.0165, 0, 0), (-0.016, 0, 0), 0.0125, 16), "Steel"))
    # motor side output: raised rim round a dished face, big silver seal disc, white plastic bore cap
    x1 = gb["x1"]
    rim = [(0.10 * math.sin(2 * math.pi * j / 48), 0.10 * math.cos(2 * math.pi * j / 48)) for j in range(48)]
    case.append((p_prism(rim, x1 - 0.004, x1 + 0.006, 0.002), "GearCase"))
    case.append((p_cyl((x1 + 0.004, 0, 0), (x1 + 0.014, 0, 0), 0.05, 40), "MotorAlloy"))
    case.append((p_cyl((x1 + 0.014, 0, 0), (x1 + 0.02, 0, 0), 0.024, 24), "WhitePlastic"))
    case.append((p_cyl((x1 + 0.02, 0, 0), (x1 + 0.0205, 0, 0), 0.01, 16), "Steel"))
    for xr0, xr1 in ((0.0, 0.012), (gb["x1"] - 0.012, gb["x1"])):            # radial ribs round the output
        for i in range(10):
            a = 2 * math.pi * i / 10 + 0.2
            rm = 0.072
            case.append((p_box((xr1 - xr0, 0.045, 0.006), ((xr0 + xr1) / 2, rm * math.sin(a), rm * math.cos(a)),
                               rot=(a, 0, 0), r=0.001), "GearCase"))
    ff = gb["far_face"]
    ty, tz = ff["tag_plate"]["at"]
    case.append((p_cyl((0.012, ty, tz), (0.026, ty, tz), ff["tag_plate"]["r"], 32), "MotorAlloy"))
    by, bz = ff["bracket"]["at"]
    for i in range(3):                                                        # 3-armed bracket
        a = 2 * math.pi * i / 3 + 0.5
        case.append((p_box((0.005, 0.05, 0.012), (0.024, by + 0.02 * math.sin(a), bz + 0.02 * math.cos(a)),
                           rot=(a, 0, 0), r=0.002), "MotorAlloy"))
    case.append((p_cyl((0.022, by, bz), (0.028, by, bz), 0.012, 16), "MotorAlloy"))
    for y, z in ff["bolts"]:                                                  # case bolts
        case.append((p_cyl((0.012, y, z), (0.022, y, z), 0.008, 6), "Steel"))
    for y, z in ff["big_bolts"]:
        case.append((p_cyl((0.0, y, z), (0.014, y, z), 0.013, 6), "Steel"))
    circ = lambda yy, zz, rr, n=24: [(yy + rr * math.sin(2 * math.pi * j / n), zz + rr * math.cos(2 * math.pi * j / n)) for j in range(n)]
    for _k, (hx, hy, hz), face, rr, depth in bosses:                          # cast posts with FLAT machined tops
        back = hx - face * depth
        case.append((p_prism(circ(hy, hz, rr), min(back, hx - face * 0.0015), max(back, hx - face * 0.0015), 0.0015), "GearCase"))
        case.append((p_prism(circ(hy, hz, rr - 0.001), min(hx, hx - face * 0.0015), max(hx, hx - face * 0.0015), 0.0), "MotorAlloy"))
        case.append((p_prism(circ(hy, hz, 0.0055, 12), min(hx, hx + face * 0.0004), max(hx, hx + face * 0.0004), 0.0), "Steel"))
    # --- motor can: front bell, finned body, tie rods
    cx0 = can.get("x0", gb["x1"])
    tf = MU["tail_flange"]
    m = P["MotorCan"]
    m.append((p_cyl((cx0 - 0.005, 0, cz), (cx0 + 0.02, 0, cz), can["r"], 40), "MotorAlloy"))
    for i in range(4):
        a = math.pi / 4 + math.pi / 2 * i
        y, z = 0.1 * math.sin(a), cz + 0.1 * math.cos(a)
        m.append((p_cyl((cx0 - 0.008, y, z), (cx0 + 0.004, y, z), 0.008, 6), "Steel"))
    m.append((p_cyl((cx0 + 0.02, 0, cz), (tf["x0"], 0, cz), can["r"] * 0.86, 40), "MotorAlloy"))
    nf = 36
    for i in range(nf):                                                       # cooling fins
        a = 2 * math.pi * i / nf
        rr = can["r"] * 0.93
        m.append((p_box((tf["x0"] - cx0 - 0.03, 0.016, 0.0035), ((cx0 + 0.02 + tf["x0"]) / 2, rr * math.sin(a), cz + rr * math.cos(a)),
                        rot=(-a, 0, 0), r=0.0), "MotorAlloy"))
    for a in (0.8, 2.35, 3.9, 5.5):                                           # tie rods
        y, z = 0.112 * math.sin(a), cz + 0.112 * math.cos(a)
        m.append((p_cyl((cx0 + 0.015, y, z), (tf["x0"] + 0.005, y, z), 0.0045, 8), "Steel"))
    # --- square cast end bell with the M holes and vent slots
    e = P["MotorEndBell"]
    e.append((p_box((tf["x1"] - tf["x0"], tf["size"], tf["size"]), ((tf["x0"] + tf["x1"]) / 2, 0, cz), r=0.02), "MotorAlloy"))
    for i in range(4):                                                        # four arc vent slots round the cap
        a0 = math.pi / 2 * i + 0.2
        for j in range(10):
            a = a0 + 0.1 * j
            e.append((p_box((0.003, 0.005, 0.0075), (tf["x1"] + 0.0005, 0.063 * math.sin(a), cz + 0.063 * math.cos(a)),
                            rot=(-a, 0, 0), r=0.0), "Steel"))
    for k, v in holes["M"].items():
        if k == "face":
            continue
        _, hy, hz = v
        e.append((p_cyl((tf["x1"] - 0.001, hy, hz), (tf["x1"] + 0.001, hy, hz), 0.0055, 10), "Rubber"))
    # --- round end cover (rusty in the photos)
    ec = MU["end_cap"]
    c = P["MotorEndCover"]
    c.append((p_cyl((tf["x1"], 0, cz), (tf["x1"] + 0.006, 0, cz), ec["r"] + 0.012, 40), "MotorAlloy"))
    c.append((p_cyl((tf["x1"] + 0.006, 0, cz), (tf["x1"] + ec["len"], 0, cz), ec["r"], 40), "Rust"))
    # --- terminal box, cable glands and leads on top of the tail
    t = P["MotorTerminals"]
    top = tf["size"] / 2
    t.append((p_box((0.06, 0.03, 0.12), (tf["x0"] + 0.035, top + 0.015, cz), r=0.006), "Plastic"))
    for i in range(3):
        zz = cz - 0.04 + 0.04 * i
        t.append((p_cyl((tf["x0"] + 0.02, top + 0.03, zz), (tf["x0"] + 0.02, top + 0.05, zz), 0.011, 12), "Plastic"))
    t.append((p_sweep([(tf["x0"] + 0.02, top + 0.05, cz), (tf["x0"] - 0.02, top + 0.09, cz + 0.03),
                       (tf["x0"] - 0.08, top + 0.07, cz + 0.06), (tf["x0"] - 0.10, top + 0.03, cz + 0.09)], 0.004, 8), "Plastic"))
    t.append((p_sweep([(tf["x1"] - 0.01, top + 0.005, cz + 0.06), (tf["x1"] + 0.02, top - 0.02, cz + 0.08),
                       (tf["x1"] + 0.015, 0.0, cz + 0.06)], 0.0025, 6), "Plastic"))
    return P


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


MW = S2B() @ unit_matrix() @ S2B().inverted()
_mparts = motor_unit()                                 # each part built at the local origin, then placed
motor = part("Motor", "motor", _mparts.pop("Motor"))   # the reduction box / transfer case
motor.matrix_world = MW
for _n, _pcs in _mparts.items():
    _o = part(_n, "motor", _pcs)
    _o.matrix_world = MW
    set_parent(_o, motor)
motor["mass_kg"] = M3.v(MU["mass"])
motor["note"] = ("Shinegle 7.5 kW AC motor + reduction box, drawn from scratch to its scan and photos, one piece per part. Placed by the fit check: "
                 + M3.option_name(R["best"]) + ". See docs/motor-fit.md")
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
                          export_apply=True, export_texcoords=False, export_normals=True,
                          export_materials="EXPORT", export_yup=True, export_extras=True,
                          export_animations=True, export_animation_mode="NLA_TRACKS",
                          export_force_sampling=True, export_optimize_animation_size=True)
print("wrote", GLB_OUT, os.path.getsize(GLB_OUT), "bytes,", len(coll.objects), "objects")
