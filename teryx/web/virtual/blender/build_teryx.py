"""Build the virtual Teryx bodywork in Blender and export teryx.glb.

    pip install bpy==5.2.4            # Blender as a Python module (Python 3.13)
    python teryx/web/virtual/blender/build_teryx.py [out.glb]

Or from a normal Blender install:
    blender --background --python teryx/web/virtual/blender/build_teryx.py

Rebuilt from scratch on 7 Dec 2026 as smooth lofted panels, shaped against Sam's 3D scan and
photos of his own Teryx (used only as a reference, never copied in). It models a 2013 Teryx 750 two seater to the spec-sheet sizes
(length 2954, width 1486, height 1925, wheelbase 1930 mm; 26x8-12 front and
26x10-12 rear tyres; bed 1123 x 831 x 282 mm). Everything is drawn here from
scratch, no third-party meshes, so it's MIT like the rest of the repo.

Only the bodywork is in the GLB: body shell, cage, seats, dash, bed and
wheels. The moving mechanical bits (drivetrain, suspension, winch, light
bars and their beams) stay in teryx-model.js, which also swaps each GLB
material for its own material by name, so paint, see-through and the lights
keep working.

Coordinates: we work in the sim's frame (x forward, y up, z right, metres)
and convert to Blender's z-up here. The glTF exporter converts back.

Output nodes:  Body, Tray (pivot at -1.47, 0.84, 0), WheelF, WheelR
(wheels are centred on their axle, outer face toward +z).
"""
import math
import os
import sys

import bpy  # noqa: I001  (bpy must load before bmesh)
import bmesh
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = next((a for a in sys.argv[1:] if a.endswith(".glb")), os.path.join(HERE, "..", "teryx.glb"))

FX, RX = 0.965, -0.965
TRACK_F, TRACK_R = 1.22, 1.24
WHEEL_R, RIM_R = 0.33, 0.155


def BV(x, y, z):
    """sim (x fwd, y up, z right) -> Blender (x fwd, y left, z up)"""
    return Vector((x, -z, y))


def SIM_TO_BL():
    return Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


# ------------------------------------------------------------------ setup
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
coll = scene.collection

MATS = {}


def mat(name, rgb, metal=0.0, rough=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    MATS[name] = m
    return m


# Names matter: teryx-model.js swaps these for its own materials.
# Paint: red, sampled off the 3D scan of the real Teryx (docs/teryx-scan.md)
mat("Paint", (0.351, 0.013, 0.019), 0.0, 0.42)      # coloured plastic, not metal paint
mat("Plastic", (0.02, 0.02, 0.022), 0, 0.75)
mat("PlasticGrey", (0.06, 0.065, 0.07), 0, 0.7)
mat("Cage", (0.012, 0.013, 0.014), 0.55, 0.4)
mat("Frame", (0.03, 0.035, 0.04), 0.5, 0.5)
mat("Seat", (0.025, 0.027, 0.03), 0, 0.9)
mat("SeatPanel", (0.06, 0.065, 0.07), 0, 0.95)
mat("Bed", (0.02, 0.022, 0.024), 0, 0.8)
mat("Rubber", (0.01, 0.01, 0.01), 0, 0.95)
mat("Alloy", (0.5, 0.52, 0.55), 0.85, 0.3)
mat("DarkAlloy", (0.06, 0.07, 0.08), 0.8, 0.35)
mat("Chrome", (0.8, 0.8, 0.8), 1.0, 0.15)
mat("Glass", (0.02, 0.025, 0.03), 0.0, 0.05)
MATS["Glass"].node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.22
try:
    MATS["Glass"].surface_render_method = "BLENDED"
except AttributeError:
    MATS["Glass"].blend_method = "BLEND"
mat("WheelSteel", (0.012, 0.012, 0.013), 0.55, 0.42)
mat("HeadLens", (0.6, 0.6, 0.6), 0.4, 0.1)
mat("TailLens", (0.3, 0.0, 0.0), 0.0, 0.2)

PARTS = {"Body": [], "Tray": [], "WheelF": [], "WheelR": []}


def link(name, bm, material, group="Body", subsurf=0, mods=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ob.data.materials.append(MATS[material])
    for f in me.polygons:
        f.use_smooth = True
    for m in mods or []:
        m(ob)
    if subsurf:
        s = ob.modifiers.new("sub", "SUBSURF")
        s.levels = s.render_levels = subsurf
    PARTS[group].append(ob)
    return ob


def bm_xform(bm, pos=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), order="XYZ"):
    """transform a bmesh built in sim coords: scale, rotate (sim euler), move, then to Blender"""
    from mathutils import Euler
    m = Matrix.Diagonal((*scale, 1))
    m = Euler(rot, order).to_matrix().to_4x4() @ m
    m = Matrix.Translation(pos) @ m
    bm.transform(SIM_TO_BL() @ m)
    return bm


def rbox(w, h, d, r=0.02, seg=3):
    """rounded box in sim axes: w along x, h along y, d along z, centred"""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(w, h, d), verts=bm.verts)
    if r > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(r, w / 2.05, h / 2.05, d / 2.05),
                        segments=seg, profile=0.5, affect="EDGES", clamp_overlap=True)
    return bm


def add_box(name, w, h, d, material, pos, rot=(0, 0, 0), r=0.02, seg=3, group="Body", order="XYZ"):
    bm = rbox(w, h, d, r, seg)
    bm_xform(bm, pos, rot, order=order)
    return link(name, bm, material, group)


def cyl(r, depth, seg=24, r2=None, cap=True):
    """cylinder along sim y, centred"""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=seg, radius1=r,
                          radius2=r if r2 is None else r2, depth=depth)
    # create_cone builds along z; turn it to sim y (which after BV is Blender z) - nothing to do,
    # because bm_xform maps sim y -> Blender z. So express it in sim coords: rotate z->y.
    bm.transform(Matrix.Rotation(-math.pi / 2, 4, "X"))
    return bm


def lathe(profile, seg=48):
    """spin [(radius, axial)] around the sim z axis (wheel axle)"""
    bm = bmesh.new()
    verts = [bm.verts.new((r, 0, a)) for r, a in profile]
    edges = [bm.edges.new((verts[i], verts[i + 1])) for i in range(len(verts) - 1)]
    bmesh.ops.spin(bm, geom=verts + edges, cent=(0, 0, 0), axis=(0, 0, 1), dvec=(0, 0, 0),
                   angle=2 * math.pi, steps=seg, use_merge=True, use_duplicate=False)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def fillet(pts, rad):
    """polyline with rounded corners, sampled"""
    P = [Vector(p) for p in pts]
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a, b, c = P[i - 1], P[i], P[i + 1]
        d1, d2 = a - b, c - b
        r = min(rad, d1.length * 0.45, d2.length * 0.45)
        p1, p2 = b + d1.normalized() * r, b + d2.normalized() * r
        for k in range(9):
            t = k / 8
            out.append((1 - t) ** 2 * p1 + 2 * (1 - t) * t * b + t * t * p2)
    out.append(P[-1])
    return out


def tube(name, pts, r, material="Cage", bend=0.12, group="Body", sides=10):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = r
    cu.bevel_resolution = max(1, sides // 4 - 1)
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    pp = fillet(pts, bend)
    sp.points.add(len(pp) - 1)
    for i, p in enumerate(pp):
        sp.points[i].co = (*BV(*p), 1)
    ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    ob.data.materials.append(MATS[material])
    PARTS[group].append(ob)
    return ob


def rod(name, a, b, r, material="Cage", group="Body", seg=10):
    return tube(name, [a, b], r, material, 0, group, seg)


def loft(rings, close_front=True):
    """rings: list of lists of sim points, same length each; quads between rings"""
    bm = bmesh.new()
    vr = [[bm.verts.new(BV(*p)) for p in ring] for ring in rings]
    for a, b in zip(vr, vr[1:]):
        for i in range(len(a) - 1):
            bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
    if close_front:
        bm.faces.new(vr[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def boolean_cut(ob, cutter_bm, name="cut"):
    me = bpy.data.meshes.new(name)
    cutter_bm.to_mesh(me)
    cutter_bm.free()
    c = bpy.data.objects.new(name, me)
    coll.objects.link(c)
    c.hide_render = True
    m = ob.modifiers.new("bool", "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.solver = "FLOAT"     # EXACT drops the whole open shell
    m.object = c
    return c


CUTTERS = []


def arch_cutter(cx, cy, r, z0, z1):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=48, radius1=r, radius2=r, depth=z1 - z0)
    # along Blender z -> needs to be along sim z (Blender -y)
    bm.transform(Matrix.Translation(BV(cx, cy, (z0 + z1) / 2)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    return bm


# ------------------------------------------------------------------ panel helpers
def arch_liner(cx, name, z_in, z_out, r=0.54, a0=0.3, cy=0.33, a1=None):
    bm = bmesh.new()
    n = 28
    a_start, a_end = a0, math.pi - (a0 if a1 is None else a1)
    rows = []
    for zz in (z_in, z_out):
        rows.append([bm.verts.new(BV(cx + math.cos(a_start + (a_end - a_start) * i / n) * r,
                                     cy + math.sin(a_start + (a_end - a_start) * i / n) * r, zz)) for i in range(n + 1)])
    for i in range(n):
        bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
    inner = [bm.verts.new(BV(cx + math.cos(a_start + (a_end - a_start) * i / n) * (r + 0.1),
                             cy + math.sin(a_start + (a_end - a_start) * i / n) * (r + 0.1), z_in)) for i in range(n + 1)]
    for i in range(n):
        bm.faces.new((rows[0][i], inner[i], inner[i + 1], rows[0][i + 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = link(name, bm, "Plastic")
    so = ob.modifiers.new("solid", "SOLIDIFY")
    so.thickness = 0.006
    return ob


def flare(cx, z, name, r=0.53, a0=0.35, width=0.07, thick=0.03, cy=0.33, group="Body", material="Plastic", a1=None):
    """plastic lip around the arch edge"""
    bm = bmesh.new()
    n = 36
    s = 1 if z > 0 else -1
    prof = [(-0.004, 0.0), (0.0, thick * 0.7), (width * 0.5, thick), (width, thick * 0.4), (width, 0.0)]
    rows = []
    for i in range(n + 1):
        a = a0 + (math.pi - a0 - (a0 if a1 is None else a1)) * i / n
        c, sn = math.cos(a), math.sin(a)
        rows.append([bm.verts.new(BV(cx + c * (r + ro), cy + sn * (r + ro), z + s * (zo - width * 0.5))) for zo, ro in prof])
    for i in range(n):
        for j in range(len(prof) - 1):
            bm.faces.new((rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm, material, group)


def extrude_profile(name, pts, z0, z1, material, bevel=0.02, group="Body"):
    bm = bmesh.new()
    a = [bm.verts.new(BV(x, y, z0)) for x, y in pts]
    b = [bm.verts.new(BV(x, y, z1)) for x, y in pts]
    n = len(pts)
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=3, profile=0.5, affect="EDGES", clamp_overlap=True)
    return link(name, bm, material, group)


# ------------------------------------------------------------------ front body: bonnet, guards, headlights, bumper
# Rebuilt 7 Dec 2026 from scratch, shaped against Sam's 3D scan and photos of his own Teryx
# (kept out of the repo). Every panel is a smooth surface lofted through cross-sections and then
# subdivided, like a real moulded plastic panel, not boxes. Heights off the scan: bonnet 1.11 m
# at the cowl falling to 0.90 at the nose, guards 0.74 m out from the middle, arch top ~0.87 m.

def grid(rows, cap_end=False, cap_start=False):
    """quads through rows of sim points (all rows the same length); open surface"""
    bm = bmesh.new()
    vr = [[bm.verts.new(BV(*p)) for p in row] for row in rows]
    for a, b in zip(vr, vr[1:]):
        for i in range(len(a) - 1):
            bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
    if cap_end:
        bm.faces.new(vr[-1])
    if cap_start:
        bm.faces.new(list(reversed(vr[0])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def shell(name, bm, material, thick=0.01, sub=2, group="Body"):
    ob = link(name, bm, material, group, subsurf=sub)
    so = ob.modifiers.new("solid", "SOLIDIFY")
    so.thickness = thick
    so.offset = -1
    # subdivide after the thickness so the panel edges come out rounded
    ob.modifiers.move(ob.modifiers.find("solid"), 0)
    return ob


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


ARCH_FC, ARCH_FR = 0.33, 0.54          # front arch centre height and radius (top of the opening ~0.87)


def arch_bottom(x, cx, floor_back, floor_front, r=ARCH_FR, cy=ARCH_FC):
    """the lowest a guard skirt comes at x: round over the wheel, flat in front and behind"""
    dx = x - cx
    base = floor_front if dx > 0 else floor_back
    if abs(dx) >= r:
        return base
    return max(base, cy + math.sqrt(r * r - dx * dx))


# ---- bonnet: a wide crowned panel with two raised ribs that spread apart toward the nose
BON = [  # x, centre height, rib z, edge z
    (0.56, 1.112, 0.110, 0.400),
    (0.66, 1.104, 0.122, 0.402),
    (0.78, 1.088, 0.138, 0.402),
    (0.90, 1.064, 0.154, 0.398),
    (1.02, 1.030, 0.172, 0.390),
    (1.12, 0.992, 0.188, 0.378),
    (1.20, 0.950, 0.200, 0.362),
    (1.255, 0.905, 0.208, 0.344),
]


def bonnet_half(hc, zr, ze, rib=0.022, drop=0.0, notch=0.0):
    he = hc - 0.05
    pts = [(0.0, hc), (zr - 0.075, hc - 0.006), (zr - 0.035, hc - 0.008), (zr - 0.012, hc + rib * 0.8),
           (zr + 0.012, hc + rib), (zr + 0.04, hc - 0.004), (zr + 0.09, hc - 0.016), (ze - 0.09, he + 0.012),
           (ze - 0.03, he), (ze - 0.004, he - 0.022), (ze, he - 0.06)]
    out = []
    for z, y in pts:
        # the nose: the lip curls down; across the middle it stops short (the notch over the grille)
        d = drop * (1 - notch * (1 - smooth((z - 0.2) / 0.06)))
        out.append((z, y - d))
    return out


rows = []
for x, hc, zr, ze in BON + [(1.285, 0.875, 0.21, 0.335), (1.305, 0.85, 0.21, 0.33), (1.312, 0.85, 0.21, 0.33)]:
    i = len(rows)
    drop = {8: 0.02, 9: 0.08, 10: 0.13}.get(i, 0.0)
    rib = 0.022 * (1 - smooth((x - 1.15) / 0.15))
    hp = bonnet_half(hc, zr, ze, rib, drop, notch=1.0 if i >= 9 else 0.0)
    rows.append([(x, y, -z) for z, y in reversed(hp[1:])] + [(x, y, z) for z, y in hp])
shell("bonnet", grid(rows), "Paint", 0.012)

# ---- front guards: wide, wrap down over the wheel, front corner folds in to the headlight
W = 0.742


def guard_section(x, s, closing=0.0):
    """one cross-section of the right (s=1) or left (s=-1) guard, inside edge to the skirt"""
    k = min(range(len(BON)), key=lambda i: abs(BON[i][0] - x))
    hc, ze = BON[k][1], BON[k][3]
    if x > BON[-1][0]:
        hc, ze = BON[-1][1] - (x - BON[-1][0]) * 1.4, BON[-1][3]
    top = hc - 0.04                                  # guard top sits a touch under the bonnet edge
    yb = arch_bottom(x, FX, 0.50, 0.62)
    w = lerp(W, ze + 0.12, closing)                  # the nose pulls in toward the headlight
    zin = ze - 0.012
    pts = [(zin, top - 0.06), (ze + 0.02, top), (lerp(ze + 0.1, w - 0.08, 0.5), top + 0.012), (w - 0.07, top),
           (w - 0.02, top - 0.035), (w, top - 0.1), (w + 0.004, lerp(top - 0.1, yb, 0.5)), (w - 0.008, yb + 0.03),
           (w - 0.03, yb)]
    return [(x, y, s * z) for z, y in pts]


GX = [0.50, 0.56, 0.64, 0.74, 0.84, 0.94, 1.04, 1.13, 1.20, 1.26, 1.30, 1.325]
for s in (-1, 1):
    rws = [guard_section(x, s, closing=smooth((x - 1.18) / 0.16)) for x in GX]
    if s < 0:
        rws = [list(reversed(r)) for r in rws]
    g = shell(f"guard{s}", grid(rws, cap_end=True), "Paint", 0.012)
    # three swept grooves pressed into the front corner (photos)
    for i in range(3):
        x0, y0 = 1.06 + i * 0.07, 0.96 - i * 0.025
        tube(f"groove{s}{i}", [(x0, y0, s * 0.58), (x0 + 0.1, y0 - 0.09, s * 0.70)], 0.007, "Paint", bend=0)
    # inner wheel-well liner, black, follows the arch
    n = 26
    a0, a1 = 0.98, math.pi - 0.95
    ring_o = [(FX + math.cos(a0 + (a1 - a0) * j / n) * (ARCH_FR - 0.005), ARCH_FC + math.sin(a0 + (a1 - a0) * j / n) * (ARCH_FR - 0.005)) for j in range(n + 1)]
    lb = grid([[(px, py, s * 0.40) for px, py in ring_o], [(px, py, s * (W - 0.02)) for px, py in ring_o]])
    link(f"linerF{s}", lb, "Plastic")
    # black arch trim along the guard's lower edge over the wheel
    flare(FX, s * (W + 0.004), f"flareF{s}", r=ARCH_FR - 0.01, a0=0.98, a1=0.95, width=0.035, thick=0.016, cy=ARCH_FC)

# ---- headlights: a black pod in the gap between bonnet and guard, round projector, chrome ring
for s in (-1, 1):
    pod = rbox(0.12, 0.13, 0.13, 0.035, 3)
    bm_xform(pod, (1.24, 0.875, s * 0.392), (0, -s * 0.5, 0.1), order="YXZ")
    link(f"headPod{s}", pod, "Plastic", subsurf=1)
    bm = lathe([(0.0, 0.028), (0.04, 0.024), (0.046, 0.012), (0.05, 0.0)], 28)    # lens, faces +z
    bm.transform(Matrix.Rotation(math.pi / 2, 4, "Y"))
    bm_xform(bm, (1.285, 0.885, s * 0.40), (0, -s * 0.45, 0.1), order="YXZ")
    link(f"headLens{s}", bm, "HeadLens")
    bm = lathe([(0.05, -0.004), (0.056, 0.008), (0.06, 0.0)], 28)
    bm.transform(Matrix.Rotation(math.pi / 2, 4, "Y"))
    bm_xform(bm, (1.285, 0.885, s * 0.40), (0, -s * 0.45, 0.1), order="YXZ")
    link(f"headRing{s}", bm, "Chrome")

# ---- grille behind the notch in the bonnet nose: black mesh with slats (Sam's light bars sit in the gaps)
add_box("grilleBlock", 0.1, 0.2, 0.62, "Plastic", (1.255, 0.755, 0), r=0.025)
for i in range(4):
    add_box(f"slat{i}", 0.03, 0.012, 0.58, "PlasticGrey", (1.31, 0.68 + i * 0.05, 0), r=0.005, seg=1)

# ---- the big black front bumper: one rounded moulding that wraps the nose, with a recess and a skid lip
bump_rows = []
for z in (-0.56, -0.53, -0.46, -0.3, 0.0, 0.3, 0.46, 0.53, 0.56):
    t = abs(z) / 0.56
    back = 1.14
    front = 1.41 - 0.07 * smooth((t - 0.6) / 0.4)
    top, bot = 0.665 - 0.02 * t, 0.36 + 0.03 * smooth((t - 0.5) / 0.5)
    ring = [(back, top), (front - 0.06, top + 0.004), (front - 0.01, top - 0.03), (front, top - 0.11),
            (front - 0.03, bot + 0.07), (front - 0.08, bot), (back + 0.02, bot)]
    bump_rows.append([(px, py, z) for px, py in ring])
bb = grid(bump_rows, cap_end=True, cap_start=True)
bump = link("bumper", bb, "Plastic", subsurf=2)
add_box("bumperRecess", 0.03, 0.08, 0.6, "PlasticGrey", (1.39, 0.5, 0), r=0.025)
add_box("bumperSkid", 0.2, 0.04, 0.72, "PlasticGrey", (1.3, 0.37, 0), rot=(0, 0, 0.2), r=0.015)
for s in (-1, 1):   # the tube ends of the bumper that poke out past the nose (photos)
    tube(f"bumperBar{s}", [(1.33, 0.6, s * 0.5), (1.33, 0.62, s * 0.66), (1.12, 0.64, s * 0.72)], 0.028, "Plastic", bend=0.1)

# ---- black side cowl between the front guard and the cab (vent in it)
for s in (-1, 1):
    extrude_profile(f"cowl{s}", [(0.42, 0.42), (0.58, 0.42), (0.62, 0.62), (0.6, 0.98), (0.5, 1.06), (0.44, 1.0)],
                    s * 0.62, s * 0.705, "Plastic", 0.025)
    add_box(f"cowlVent{s}", 0.1, 0.16, 0.012, "PlasticGrey", (0.53, 0.78, s * 0.708), r=0.006)
    for i in range(4):
        add_box(f"cowlSlat{s}{i}", 0.1, 0.008, 0.008, "Plastic", (0.53, 0.72 + i * 0.04, s * 0.715), r=0.002, seg=1)

# ---- under the windscreen: the black scuttle across the front of the cab
extrude_profile("scuttle", [(0.5, 1.06), (0.6, 1.1), (0.62, 1.13), (0.52, 1.14), (0.44, 1.1)], -0.64, 0.64, "Plastic", 0.015)


# ------------------------------------------------------------------ floor, sills, dash, steering
add_box("floor", 1.16, 0.035, 1.22, "Plastic", (0.0, 0.445, 0), r=0.01, seg=1)
for i in range(8):
    for s in (-1, 1):
        add_box(f"floorRib{i}{s}", 0.42, 0.012, 0.02, "PlasticGrey", (0.22, 0.468, s * (0.18 + i * 0.035)), r=0.004, seg=1)


for s in (-1, 1):
    # tall black lower side panel with a step up under the seat (from the side photo)
    extrude_profile(f"sill{s}", [(-0.6, 0.32), (0.48, 0.32), (0.55, 0.4), (0.54, 0.62), (0.3, 0.64), (0.06, 0.62),
                                 (-0.12, 0.72), (-0.6, 0.73)], s * 0.575, s * 0.665, "Plastic", 0.02)
extrude_profile("dash", [(0.3, 0.95), (0.36, 1.12), (0.46, 1.19), (0.56, 1.17), (0.6, 1.1), (0.56, 0.46),
                         (0.5, 0.46), (0.42, 0.8)], -0.63, 0.63, "Plastic", 0.03)
add_box("dashTop", 0.12, 0.025, 1.18, "PlasticGrey", (0.47, 1.19, 0), rot=(0, 0, -0.1), r=0.01)
add_box("glovebox", 0.05, 0.14, 0.34, "PlasticGrey", (0.34, 0.98, 0.3), rot=(0, 0, -0.45), r=0.02)
tube("grabBar", [(0.4, 1.12, 0.43), (0.33, 1.2, 0.43), (0.33, 1.2, 0.17), (0.4, 1.12, 0.17)], 0.014, bend=0.04)
# steering wheel on the driver's side (-z), column into the dash
SW = (0.2, 1.16, -0.3)
bm = bmesh.new()
bmesh.ops.create_circle(bm, cap_ends=False, segments=32, radius=0.17)
ring_pts = [v.co.copy() for v in bm.verts]
bm.free()
cu_pts = []
from mathutils import Euler
swm = Euler((0, math.pi / 2, 0.45), "YXZ").to_matrix()
for p in ring_pts + [ring_pts[0]]:
    q = swm @ Vector((p.x, p.y, 0))
    cu_pts.append((SW[0] + q.x, SW[1] + q.y, SW[2] + q.z))
tube("steerRim", cu_pts, 0.021, "Rubber", bend=0, sides=10)
for a in (math.pi / 2, math.pi / 2 + 2.2, math.pi / 2 - 2.2):
    q = swm @ Vector((math.cos(a) * 0.16, math.sin(a) * 0.16, 0))
    rod(f"spoke{a:.1f}", SW, (SW[0] + q.x, SW[1] + q.y, SW[2] + q.z), 0.012, "PlasticGrey")
bm = cyl(0.05, 0.05, 20)
bm.transform(Matrix.Rotation(math.pi / 2, 4, "Z"))
bm_xform(bm, SW, (0, 0, 0.45 - math.pi / 2))
link("hub", bm, "PlasticGrey")
rod("column", (SW[0] + 0.02, SW[1] - 0.02, SW[2]), (0.45, 1.0, SW[2]), 0.024, "Plastic")
for z, w in ((-0.36, 0.06), (-0.24, 0.09)):
    add_box(f"pedal{z}", 0.02, 0.1, w, "DarkAlloy", (0.47, 0.56, z), rot=(0, 0, 0.5), r=0.006)

# ------------------------------------------------------------------ seats
for z in (-0.3, 0.3):
    t = f"{z:+.1f}"
    add_box("seatBox" + t, 0.36, 0.26, 0.42, "Plastic", (-0.18, 0.59, z), r=0.02)
    seat = add_box("cushion" + t, 0.48, 0.1, 0.46, "Seat", (-0.16, 0.775, z), rot=(0, 0, 0.05), r=0.045, seg=4)
    add_box("cushionPanel" + t, 0.36, 0.03, 0.25, "SeatPanel", (-0.14, 0.83, z), rot=(0, 0, 0.05), r=0.012)
    for s in (-1, 1):
        add_box(f"bolster{t}{s}", 0.44, 0.09, 0.075, "Seat", (-0.16, 0.835, z + s * 0.2), rot=(s * 0.12, 0, 0.05), r=0.035, seg=4)
    add_box("back" + t, 0.1, 0.56, 0.46, "Seat", (-0.42, 1.08, z), rot=(0, 0, 0.16), r=0.045, seg=4)
    add_box("backPanel" + t, 0.03, 0.4, 0.25, "SeatPanel", (-0.368, 1.04, z), rot=(0, 0, 0.16), r=0.012)
    for s in (-1, 1):
        add_box(f"wing{t}{s}", 0.14, 0.44, 0.075, "Seat", (-0.385, 1.0, z + s * 0.205), rot=(-s * 0.18, 0, 0.16), r=0.035, seg=4)
    add_box("headrest" + t, 0.1, 0.18, 0.3, "Seat", (-0.49, 1.43, z), rot=(0, 0, 0.16), r=0.045, seg=4)
    # seat belt buckle and strap
    add_box("belt" + t, 0.01, 0.5, 0.05, "Plastic", (-0.36, 1.05, z - 0.17 if z < 0 else z + 0.17), rot=(0.5 if z < 0 else -0.5, 0, 0.16), r=0.003, seg=1)
add_box("console", 0.5, 0.2, 0.12, "PlasticGrey", (-0.12, 0.62, 0), r=0.03)

# ------------------------------------------------------------------ roll cage, roof, windscreen, mirrors
C = 0.024
for s_ in (-1, 1):
    # A-pillar straight up the windscreen edge to the roof, roof rail, then the upright B-pillar
    tube(f"cageSide{s_}", [(0.56, 1.08, s_ * 0.645), (0.09, 1.855, s_ * 0.625), (-0.56, 1.87, s_ * 0.625),
                           (-0.61, 1.74, s_ * 0.635), (-0.62, 0.62, s_ * 0.65)], C, bend=0.12)
    tube(f"hipBar{s_}", [(0.48, 0.97, s_ * 0.66), (0.28, 1.0, s_ * 0.69), (-0.1, 1.0, s_ * 0.7), (-0.58, 0.98, s_ * 0.66)], 0.016, bend=0.12)
    # X brace behind the seats (photos): corner to corner, crossing in the middle
    tube(f"brace{s_}", [(-0.61, 1.62, s_ * 0.6), (-0.63, 1.18, 0.0), (-0.63, 0.98, -s_ * 0.33)], 0.019, bend=0.15)
    add_box(f"cageFoot{s_}", 0.08, 0.04, 0.08, "Frame", (-0.62, 0.61, s_ * 0.65), r=0.008)
    add_box(f"aFoot{s_}", 0.08, 0.05, 0.07, "Frame", (0.56, 1.07, s_ * 0.645), r=0.01)
    # mirrors on the rear bars, looking forward past the cab (photos)
    rod(f"mirrorArm{s_}", (-0.6, 1.42, s_ * 0.55), (-0.5, 1.46, s_ * 0.5), 0.009, "Plastic")
    add_box(f"mirror{s_}", 0.035, 0.19, 0.13, "Plastic", (-0.49, 1.47, s_ * 0.49), r=0.02)
    add_box(f"mirrorGlass{s_}", 0.004, 0.16, 0.105, "Chrome", (-0.47, 1.47, s_ * 0.49), r=0.004, seg=1)
    # seat belt anchor straps down the B-pillar
    add_box(f"beltStrap{s_}", 0.008, 0.62, 0.045, "Plastic", (-0.59, 1.22, s_ * 0.57), rot=(0, 0, 0.05), r=0.003, seg=1)
rod("roofFront", (0.09, 1.855, -0.625), (0.09, 1.855, 0.625), C)
rod("roofRear", (-0.56, 1.87, -0.625), (-0.56, 1.87, 0.625), C)
rod("shoulderBar", (-0.61, 1.2, -0.64), (-0.61, 1.2, 0.64), 0.02)
# moulded black roof: thick rounded edge, a visor lip over the windscreen, raised ribs on top
roof_rows = []
for x in (-0.68, -0.64, -0.5, -0.2, 0.0, 0.12, 0.17, 0.19):
    t = smooth((x - 0.05) / 0.14)
    y = 1.905 + 0.012 * math.cos((x + 0.25) * 2.2) - 0.03 * t
    hw = 0.70 - 0.02 * t
    roof_rows.append([(x, y - 0.035, -hw), (x, y, -hw + 0.03), (x, y + 0.012, -hw + 0.12), (x, y + 0.016, 0),
                      (x, y + 0.012, hw - 0.12), (x, y, hw - 0.03), (x, y - 0.035, hw)])
shell("roof", grid(roof_rows, cap_end=True, cap_start=True), "Plastic", 0.03)
for i in (-2, -1, 1, 2):
    add_box(f"roofRib{i}", 0.62, 0.016, 0.05, "Plastic", (-0.25, 1.928, i * 0.2), r=0.008, seg=2)
# windscreen: one clear sheet in a black frame, from the scuttle up to the roof
ws_a, ws_b = Vector((0.555, 1.13, 0)), Vector((0.11, 1.835, 0))
ws_len = (ws_b - ws_a).length
ws_ang = math.atan2(ws_b.y - ws_a.y, ws_b.x - ws_a.x)
mid = (ws_a + ws_b) / 2
add_box("windscreen", ws_len, 0.008, 1.2, "Glass", (mid.x, mid.y, 0), rot=(0, 0, ws_ang), r=0.003, seg=1)
for zz in (-0.61, 0.61):
    add_box(f"wsFrame{zz}", ws_len, 0.03, 0.035, "Plastic", (mid.x, mid.y, zz), rot=(0, 0, ws_ang), r=0.008)
add_box("wsFrameLow", 0.05, 0.03, 1.24, "Plastic", (ws_a.x - 0.01, ws_a.y + 0.01, 0), rot=(0, 0, ws_ang), r=0.01)
add_box("wsFrameTop", 0.05, 0.03, 1.24, "Plastic", (ws_b.x + 0.01, ws_b.y - 0.01, 0), rot=(0, 0, ws_ang), r=0.01)
rod("wiper", (0.5, 1.2, 0.25), (0.39, 1.4, -0.15), 0.006, "Plastic")
add_box("rearViewMirror", 0.03, 0.06, 0.2, "Plastic", (0.12, 1.79, 0), r=0.015)

# ------------------------------------------------------------------ rear fenders, rear panel, bumper
for s in (-1, 1):
    arch_liner(RX, f"linerR{s}", s * 0.5, s * 0.72, r=0.45, a0=0.75)
    # rubber mud flaps hanging behind the rear wheels (photos)
    add_box(f"mudFlap{s}", 0.012, 0.36, 0.26, "Rubber", (-1.4, 0.36, s * 0.6), rot=(0, 0, -0.05), r=0.004, seg=1)
# black "Kawasaki" panel across the back, between the tail light pods
add_box("rearPanel", 0.06, 0.2, 0.9, "Plastic", (-1.47, 0.66, 0), r=0.02)
tube("rearBumper", [(-1.3, 0.42, -0.5), (-1.53, 0.42, -0.5), (-1.53, 0.42, 0.5), (-1.3, 0.42, 0.5)], 0.022, bend=0.08)
for s in (-1, 1):
    rod(f"rbUp{s}", (-1.52, 0.42, s * 0.3), (-1.45, 0.62, s * 0.3), 0.016)

# ------------------------------------------------------------------ cargo bed (Tray group, pivot at its back edge)
# The 3D scan of the real Teryx (docs/teryx-scan.md) puts the bed's top rail at
# about 0.99 m, so the floor (and the hinge) sit at 0.69 m. The tail lights and
# tailgate keep their real heights; TD shifts the parts that hang off the bed.
P0 = (-1.47, 0.69, 0)
TD = 0.15


def tb(name, w, h, d, material, x, y, z, rot=(0, 0, 0), r=0.015, seg=3):
    return add_box(name, w, h, d, material, (P0[0] + x, P0[1] + y, z), rot, r, seg, group="Tray")


BL, BW, BH = 0.86, 1.2, 0.3
tb("bedFloor", BL, 0.04, BW, "Bed", BL / 2, 0, 0, r=0.012)
for i in range(7):
    tb(f"bedRib{i}", BL - 0.1, 0.016, 0.035, "PlasticGrey", BL / 2, 0.026, -0.45 + i * 0.15, r=0.006, seg=2)
for s in (-1, 1):
    tb(f"bedSide{s}", BL, BH, 0.05, "Bed", BL / 2, BH / 2, s * (BW / 2 - 0.025))
    tb(f"bedRail{s}", BL + 0.06, 0.05, 0.17, "Paint", BL / 2 + 0.01, BH + 0.005, s * 0.635, r=0.02)
    for x in (0.12, BL / 2, BL - 0.1):
        tb(f"tie{s}{x:.2f}", 0.05, 0.03, 0.05, "PlasticGrey", x, BH + 0.035, s * 0.6, r=0.008)
    # Rear, checked against a straight-on photo: body-colour pods wrap the back
    # corners and carry round tail lights, low down beside the black panel.
    tb(f"tailPod{s}", 0.08, 0.44, 0.2, "Paint", -0.03, -0.08 + TD, s * 0.61, r=0.03)
    # tail lights: tall rectangles in a black bezel at the lower outside corners (photos)
    tb(f"tailBezel{s}", 0.025, 0.17, 0.11, "Plastic", -0.07, -0.13 + TD, s * 0.6, r=0.012)
    tb(f"tailLens{s}", 0.02, 0.14, 0.085, "TailLens", -0.08, -0.13 + TD, s * 0.6, r=0.01)
    tb(f"reflector{s}", 0.012, 0.04, 0.06, "TailLens", -0.075, 0.08 + TD, s * 0.6, r=0.008)


def bed_skin(z0, z1, name):
    """one side of the bed: top rail down to a skirt, the rear guard arch cut in"""
    # scan: top rail at 0.99, skirt down to 0.58, arch tight over the tyre
    cx, cy, r = RX, 0.33, 0.43
    yb = 0.58
    a = math.asin((yb - cy) / r)
    pts = [(-0.57, 0.99), (-1.5, 0.99), (-1.53, 0.7), (-1.5, yb)]
    xr = cx - math.cos(a) * r
    pts.append((xr, yb))
    n = 22
    for i in range(1, n):
        t = (math.pi - a) - (math.pi - 2 * a) * i / n
        pts.append((cx + math.cos(t) * r, cy + math.sin(t) * r))
    pts += [(cx + math.cos(a) * r, yb), (-0.57, yb)]
    extrude_profile(name, pts, z0, z1, "Paint", 0.02, group="Tray")


for s in (-1, 1):
    bed_skin(s * 0.585, s * 0.715, f"bedSkin{s}")
    flare(RX, s * 0.705, f"flareR{s}", r=0.43, a0=0.62, width=0.04, thick=0.018, group="Tray", material="Paint")
tb("tailSkin", 0.04, 0.06, 1.18, "Paint", -0.04, 0.28, 0, r=0.02)
# the tailgate's outer face is body colour with "Kawasaki" pressed in (scan)
tb("tailFace", 0.03, 0.36, 1.0, "Paint", -0.05, 0.12, 0, r=0.02)
tb("tailLip", 0.035, 0.03, 0.96, "Paint", -0.06, -0.04, 0, r=0.012)
tb("bedFront", 0.05, BH + 0.04, BW, "Bed", BL - 0.025, BH / 2 + 0.015, 0)
tb("tailgate", 0.05, BH - 0.02, BW - 0.14, "Bed", 0.03, BH / 2, 0)
for s in (-1, 1):   # two black latches near the top corners (scan)
    tb(f"tailgateLatch{s}", 0.025, 0.04, 0.12, "Plastic", -0.07, BH - 0.06, s * 0.36, r=0.01)
for s in (-1, 1):
    tb(f"bedHinge{s}", 0.06, 0.05, 0.08, "Frame", 0.0, -0.03, s * 0.4, r=0.008)

# ------------------------------------------------------------------ wheels (centred on the axle, outer face +z)
def build_wheel(group, width):
    R, rr, h = WHEEL_R, RIM_R, width / 2
    # tyre carcass with rounded shoulders and bulging sidewall
    prof = [(rr + 0.004, -h + 0.012), (rr + 0.03, -h - 0.004), (R - 0.08, -h - 0.016), (R - 0.04, -h - 0.01),
            (R - 0.016, -h + 0.008), (R - 0.006, -h + 0.03), (R - 0.004, -h + 0.06), (R - 0.004, h - 0.06),
            (R - 0.006, h - 0.03), (R - 0.016, h - 0.008), (R - 0.04, h + 0.01), (R - 0.08, h + 0.016),
            (rr + 0.03, h + 0.004), (rr + 0.004, h - 0.012)]
    bm = lathe(prof, 56)
    bm.transform(SIM_TO_BL())
    link(group + "Tyre", bm, "Rubber", group)
    # tread: staggered chevron lugs plus shoulder blocks
    N = 22
    for i in range(N):
        for side in (-1, 1):
            a = (i + (0.5 if side > 0 else 0)) / N * 2 * math.pi
            bm = rbox(0.032, 0.024, width * 0.4, 0.006, 2)
            bm.transform(Matrix.Rotation(side * 0.42, 4, "X"))       # chevron angle
            bm.transform(Matrix.Rotation(a, 4, "Z"))
            bm.transform(Matrix.Translation((math.cos(a) * (R + 0.006), math.sin(a) * (R + 0.006), side * width * 0.23)))
            bm.transform(SIM_TO_BL())
            link(f"{group}lug{i}{side}", bm, "Rubber", group)
            a2 = (i + 0.25 + (0.5 if side > 0 else 0)) / N * 2 * math.pi
            bm = rbox(0.036, 0.034, 0.04, 0.008, 2)
            bm.transform(Matrix.Rotation(a2, 4, "Z"))
            bm.transform(Matrix.Translation((math.cos(a2) * (R - 0.024), math.sin(a2) * (R - 0.024), side * (h - 0.002))))
            bm.transform(SIM_TO_BL())
            link(f"{group}shoulder{i}{side}", bm, "Rubber", group)
    # 12" black steel wheel like Sam's: barrel, rolled lip, dished centre with round vent holes,
    # raised hub with four nuts (photos)
    bm = lathe([(rr, -h + 0.02), (rr - 0.006, -h + 0.03), (rr - 0.006, h - 0.03), (rr, h - 0.02), (rr + 0.012, h - 0.012), (rr + 0.012, h - 0.004)], 48)
    bm.transform(SIM_TO_BL())
    link(group + "Barrel", bm, "WheelSteel", group)
    bm = lathe([(rr - 0.004, h - 0.02), (rr - 0.02, h - 0.03), (0.11, h - 0.05), (0.085, h - 0.04),
                (0.07, h - 0.022), (0.05, h - 0.016), (0.0, h - 0.016)], 48)
    bm.transform(SIM_TO_BL())
    link(group + "Face", bm, "WheelSteel", group)
    for k in range(8):           # vent holes: dark recessed discs round the dish
        a = k / 8 * 2 * math.pi
        bm = cyl(0.017, 0.006, 16)
        bm.transform(Matrix.Rotation(math.pi / 2, 4, "X"))
        bm.transform(Matrix.Translation((math.cos(a) * 0.118, math.sin(a) * 0.118, h - 0.038)))
        bm.transform(SIM_TO_BL())
        link(f"{group}vent{k}", bm, "Rubber", group)
    bm = lathe([(rr + 0.012, h - 0.004), (rr + 0.006, h + 0.002), (rr - 0.008, h - 0.004)], 48)
    bm.transform(SIM_TO_BL())
    link(group + "Lip", bm, "WheelSteel", group)
    bm = lathe([(0.036, h - 0.016), (0.03, h + 0.004), (0.0, h + 0.006)], 20)
    bm.transform(SIM_TO_BL())
    link(group + "Cap", bm, "DarkAlloy", group)
    for k in range(4):
        a = k / 4 * 2 * math.pi + 0.4
        bm = cyl(0.009, 0.022, 6)
        bm.transform(Matrix.Rotation(math.pi / 2, 4, "X"))
        bm.transform(Matrix.Translation((math.cos(a) * 0.052, math.sin(a) * 0.052, h - 0.008)))
        bm.transform(SIM_TO_BL())
        link(f"{group}nut{k}", bm, "Chrome", group)
    # dark disc inside so you can't see through the rim
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=24, radius=rr - 0.005)
    bm.transform(Matrix.Translation((0, 0, -0.01)))
    bm.transform(SIM_TO_BL())
    link(group + "Inner", bm, "Frame", group)


build_wheel("WheelF", 0.20)
build_wheel("WheelR", 0.25)

# ------------------------------------------------------------------ bake each group into one object
def bake_and_export(out):
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    OUT_OBJS = []
    for group, objs in PARTS.items():
        mats = []
        big = bmesh.new()
        for ob in objs:
            m = ob.active_material
            if m not in mats:
                mats.append(m)
            idx = mats.index(m)
            ev = ob.evaluated_get(dg)
            me = bpy.data.meshes.new_from_object(ev)
            tmp = bmesh.new()
            tmp.from_mesh(me)
            tmp.transform(ob.matrix_world)
            for f in tmp.faces:
                f.material_index = idx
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
        me = bpy.data.meshes.new(group)
        big.to_mesh(me)
        big.free()
        for m in mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(group, me)
        coll.objects.link(ob)
        if group == "Tray":   # put the origin on the hinge so the bed tips about it
            me.transform(Matrix.Translation(-BV(*P0)))
            ob.location = BV(*P0)
        OUT_OBJS.append(ob)
        print(f"{group}: {len(me.polygons)} faces, {len(mats)} materials")

    for ob in list(coll.objects):
        ob.select_set(ob in OUT_OBJS)
    bpy.context.view_layer.objects.active = OUT_OBJS[0]
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(out), export_format="GLB", use_selection=True,
                              export_apply=True, export_texcoords=False, export_normals=True,
                              export_materials="EXPORT", export_yup=True, export_extras=False)
    print("wrote", os.path.abspath(out), os.path.getsize(out), "bytes")


# build_parts.py imports this file for the bodywork pieces and does its own export.
if __name__ == "__main__":
    bake_and_export(OUT)
