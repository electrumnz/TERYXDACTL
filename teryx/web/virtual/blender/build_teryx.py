"""Build the virtual Teryx bodywork in Blender and export teryx.glb.

    pip install bpy==5.2.4            # Blender as a Python module (Python 3.13)
    python teryx/web/virtual/blender/build_teryx.py [out.glb]

Or from a normal Blender install:
    blender --background --python teryx/web/virtual/blender/build_teryx.py

Rebuilt from scratch on 7 Dec 2026 as smooth lofted panels, shaped against Sam's 3D scan and
photos of his own Teryx (used only as a reference, never copied in). Second pass 8 Dec 2026:
the red front is one moulding checked side by side with the photos, moulded seats, real side steps.
It models a 2013 Teryx 750 two seater to the spec-sheet sizes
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
mat("Paint", (0.45, 0.026, 0.02), 0.0, 0.45)      # matte orange-red, as in the photos      # coloured plastic, not metal paint
mat("Plastic", (0.02, 0.02, 0.022), 0, 0.75)
mat("PlasticGrey", (0.06, 0.065, 0.07), 0, 0.7)
mat("TrimGrey", (0.32, 0.33, 0.34), 0.1, 0.5)   # the silver-grey cowl trim beside the A-pillar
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


def loft_closed(sections, sub=2, name="loft", material="Seat", group="Body"):
    """quads between closed rings (lists of sim points), the two ends pulled in and capped"""
    def shrink(ring, k):
        c = [sum(p[i] for p in ring) / len(ring) for i in range(3)]
        return [tuple(c[i] + (p[i] - c[i]) * k for i in range(3)) for p in ring]
    rings = [shrink(sections[0], 0.55)] + sections + [shrink(sections[-1], 0.55)]
    bm = bmesh.new()
    vr = [[bm.verts.new(BV(*p)) for p in r] for r in rings]
    n = len(vr[0])
    for a_, b_ in zip(vr, vr[1:]):
        for i in range(n):
            bm.faces.new((a_[i], a_[(i + 1) % n], b_[(i + 1) % n], b_[i]))
    bm.faces.new(list(reversed(vr[0])))
    bm.faces.new(vr[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link(name, bm, material, group, subsurf=sub)


def mirror_loop(half):
    """half loop from the bottom/back centre round the right side to the top/front centre -> full ring"""
    return half + [(-z, y) for z, y in reversed(half[1:-1])]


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


# ---- the red front clip: bonnet and both guards are ONE moulding on the real Teryx (photos), so it
# is built here as one surface. Third pass 9 Dec 2026 after an audit against the scan and photos:
#   top:   TWO LEVELS. A raised bonnet plateau (with a chamfered centre spine whose edges close in
#          toward the nose) stands about 0.1 m above wide, lower guard decks; between them a steep
#          wall carries the headlight pocket. Scan: plateau 0.98 m out to |z| 0.42 at x = 1.0, deck
#          0.87-0.90; plateau 0.94 out to |z| 0.35 at x = 1.15, deck 0.82-0.85.
#   front: the top rolls over into a front face; in the middle it stops short (the grille opening,
#          a trapezoid), either side it comes down onto the bumper as "fangs"
#   sides: tall flat walls with a near-straight lower edge well above the tyre, and a red leg down
#          behind the wheel
X0, XF = 0.56, 1.28                    # cowl edge, front edge of the top
W = 0.735                              # half width at the shoulder
FACE_BOT = 0.70                        # bottom of the fangs: sits on the bumper top
EDGE_F = 0.76                          # guard lower edge at the nose


def clip_tc(x):
    return max(0.0, min(1.0, (x - X0) / (XF - X0)))


def guard_edge(x):
    """lower edge of the red side wall: down to 0.45 behind the wheel, a ramp up, then near level"""
    if x < 0.62:
        return 0.45
    if x < 0.72:
        return lerp(0.45, 0.82, smooth((x - 0.62) / 0.1))
    return lerp(0.82, EDGE_F, smooth((x - 1.1) / 0.18))


def plateau_w(t):
    return lerp(0.52, 0.32, t ** 1.3)


def wall_drop(t):
    return lerp(0.09, 0.13, t)                     # scan: about 0.09 at x = 1.0, 0.11 at x = 1.15


def clip_yc(x):
    return 1.075 - 0.215 * clip_tc(x) ** 1.7       # centre line height (scan)


def clip_half(x):
    """the right half of the cross-section at x: (z, y) from the centre line out and down the side"""
    t = clip_tc(x)
    yc = clip_yc(x)
    zr = lerp(0.17, 0.08, t)                      # spine edges close in toward the nose
    rib = 0.015 * (1 - smooth((t - 0.8) / 0.2))   # and fade out just before it
    zp = plateau_w(t)
    d = wall_drop(t)
    w = W - 0.04 * smooth((x - 0.95) / 0.33)      # front corners round off in plan view
    zd = zp + 0.03                                # foot of the wall
    top = [(0.0, rib), (zr * 0.5, rib), (zr - 0.005, rib), (zr + 0.035, 0.0), (lerp(zr + 0.035, zp - 0.03, 0.5), -0.002),
           (zp - 0.03, -0.006), (zp - 0.008, -0.012), (zp + 0.012, -d + 0.012), (zd, -d),
           (lerp(zd, w, 0.35), -d - 0.006), (lerp(zd, w, 0.7), -d - 0.016), (w - 0.03, -d - 0.026),
           (w - 0.008, -d - 0.038), (w, -d - 0.06)]
    pts = [(z, yc + dy) for z, dy in top]
    ys = pts[-1][1]
    yb = min(guard_edge(x), ys - 0.06)
    side = [(w + 0.004, ys - 0.05), (w + 0.007, lerp(ys - 0.05, yb, 0.5)), (w + 0.004, yb)]
    return pts + side


CLIP_X = [0.50, 0.56, 0.62, 0.67, 0.72, 0.79, 0.88, 0.97, 1.06, 1.14, 1.21, 1.255, XF]
FACE = [(0.016, 0.10), (0.022, 0.32), (0.014, 0.62), (0.0, 0.86), (-0.012, 1.0)]   # (x step, how far down)
SPINE_COL, WALL_TOP, WALL_FOOT, SHOULDER_COL = 2, 6, 8, 13
NTOP, NBOT = 0.33, 0.42                # the grille opening is a trapezoid: narrow at the top


def corner_pull(x, z):
    """how far the outer front corner is pulled back (plan view rounding), metres"""
    return 0.09 * max(0.0, (z - 0.5) / (W - 0.5)) ** 2 * smooth((x - 0.98) / 0.3)


def face_bottom(z, y_top):
    lip = y_top - 0.05                            # a short lip over the grille opening
    if z <= NTOP:
        return lip
    if z < NBOT:                                  # slanted inner edge of the fang
        return min(lip, lerp(y_top, FACE_BOT, (z - NTOP) / (NBOT - NTOP)))
    return min(lerp(FACE_BOT, EDGE_F, smooth((z - 0.55) / 0.12)), y_top)


SIDE_PULL = [0.45, 0.7, 0.9]           # last three columns (the side wall, bottom up)


def clip_rows(s):
    rows = []
    for x in CLIP_X:
        half = clip_half(x)
        n = len(half)
        rows.append([(x - corner_pull(x, z) * (SIDE_PULL[n - 1 - k] if k >= n - 3 else 1.0), y, s * z)
                     for k, (z, y) in enumerate(half)])
    top = clip_half(XF)
    n = len(top)
    for dx, f in FACE:
        row = []
        for k, (z, y) in enumerate(top):
            yb = face_bottom(z, y) if y > EDGE_F or z < NBOT else y
            pull = corner_pull(XF, z) * (1 + 0.25 * f) * (SIDE_PULL[n - 1 - k] if k >= n - 3 else 1.0)
            row.append((XF + dx - pull, lerp(y, yb, f), s * z))
        rows.append(row)
    return rows


# one surface, left edge to right edge: mirror the right half across the centre line
L, R = clip_rows(-1), clip_rows(1)
rows = [list(reversed(lr[1:])) + rr for lr, rr in zip(L, R)]
bm = grid(rows)
ncol = len(rows[0])
mid = len(L[0]) - 1
crease = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
CREASE = {SPINE_COL: 0.6, WALL_TOP: 0.9, WALL_FOOT: 0.9, SHOULDER_COL: 0.75}
bm.verts.ensure_lookup_table()
for e in bm.edges:
    i0, i1 = e.verts[0].index, e.verts[1].index
    r0, c0, r1, c1 = i0 // ncol, i0 % ncol, i1 // ncol, i1 % ncol
    if c0 == c1 and abs(c0 - mid) in CREASE and max(r0, r1) <= len(CLIP_X) - 1:
        e[crease] = CREASE[abs(c0 - mid)]         # spine edges, the step wall and the shoulders stay crisp
    if r0 == r1 == len(CLIP_X) - 1 and abs(c0 - mid) < SHOULDER_COL - 2:
        e[crease] = 0.45                          # the roll from the top into the front face
clip_ob = shell("frontClip", bm, "Paint", 0.012)

# diagonal fins pressed into the outer guard decks (photos: four short strakes on each corner)
for s in (-1, 1):
    for i in range(4):
        x = 0.80 + i * 0.1
        half = clip_half(x)[:14]
        z = 0.63
        k = next(i for i in range(len(half) - 1) if half[i + 1][0] >= z)
        y = lerp(half[k][1], half[k + 1][1], (z - half[k][0]) / (half[k + 1][0] - half[k][0]))
        add_box(f"fin{s}{i}", 0.13, 0.008, 0.016, "Paint", (x, y + 0.002, s * z), rot=(0, s * 0.6, 0), r=0.004, seg=2)

# ---- headlights: a black pocket filling the front of the step wall between plateau and deck (big
# parallelogram from the side, a tall triangle from the front), with the round lamp sunk in it.
# Drawn on a flat sketch, then dropped onto the finished panel by ray casting so it hugs the wall.
from mathutils.bvhtree import BVHTree
_dg = bpy.context.evaluated_depsgraph_get()
_dg.update()
CLIP_BVH = BVHTree.FromObject(clip_ob, _dg)


def on_clip(x, y, s, lift=0.003, d=(-0.12, 0.0, -1.0)):
    """drop sketch point (x, y) onto the clip, looking in from outside; returns sim point and normal"""
    dv = Vector((d[0], d[1], s * d[2])).normalized()
    o = Vector((x, y, s * 1.2)) - dv * 0.2
    hit, n, _, _ = CLIP_BVH.ray_cast(BV(*o), BV(*dv))
    if hit is None:
        return None, None
    p, nn = Vector((hit.x, hit.z, -hit.y)), Vector((n.x, n.z, -n.y))
    return p + nn * lift, nn


def on_wall(x, y, s, lift=0.003):
    """straight in from the side onto the step wall; hits on the deck in front of it don't count"""
    p, nn = on_clip(x, y, s, lift, d=(0.0, 0.0, -1.0))
    if p is None or abs(p.z) > plateau_w(clip_tc(p.x)) + 0.06:
        return None, None
    return p, nn


for s in (-1, 1):
    rows = []
    for j in range(13):                      # front of the pocket (j=0) back to its tail
        u = j / 12
        x = lerp(1.24, 0.82, u)
        t = clip_tc(x)
        lo, hi = clip_yc(x) - wall_drop(t) + 0.022, clip_yc(x) - 0.02
        y0 = lerp(lo, hi, 0.7 * u ** 1.5)     # full height at the front, a sliver at the tail
        row = []
        for k in range(6):
            p, _ = on_wall(x, lerp(y0, hi, k / 5), s)
            row.append(tuple(p) if p else None)
        rows.append(row)
    rows = [r for r in rows if all(r)]
    if s < 0:
        rows = [list(reversed(r)) for r in rows]
    shell(f"headPocket{s}", grid(rows), "Plastic", 0.006, sub=1)
    # and its front: a dark triangle on the fang face between the bonnet and the guard deck
    rows = []
    for j in range(6):
        u = j / 5
        z = lerp(NTOP + 0.005, NBOT + 0.05, u)
        top = lerp(clip_yc(XF) - 0.03, FACE_BOT + 0.03, u ** 0.9)
        row = []
        for k in range(5):
            hit, _, _, _ = CLIP_BVH.ray_cast(BV(1.7, lerp(FACE_BOT + 0.012, top, k / 4), s * z), BV(-1.0, 0.0, 0.0))
            row.append((hit.x + 0.004, hit.z, -hit.y) if hit else None)
        rows.append(row)
    rows = [r for r in rows if all(r)]
    if len(rows) > 1:
        if s < 0:
            rows = [list(reversed(r)) for r in rows]
        shell(f"headPocketF{s}", grid(rows), "Plastic", 0.006, sub=1)
    x = 1.2
    p, nn = on_wall(x, clip_yc(x) - wall_drop(clip_tc(x)) * 0.55, s, lift=-0.004)
    axis = (nn + Vector((1.6, 0.0, 0.0))).normalized()          # mostly forward, a little out
    q = axis.to_track_quat("Z", "Y").to_matrix().to_4x4()
    for name, prof, mat_name in (("headLens", [(0.0, 0.02), (0.04, 0.016), (0.046, 0.006), (0.05, 0.0)], "HeadLens"),
                                 ("headRing", [(0.05, -0.004), (0.055, 0.006), (0.06, 0.0)], "Chrome")):
        bm = lathe(prof, 28)                  # built about sim +z: stand it on the lamp axis
        bm.transform(SIM_TO_BL() @ Matrix.Translation(p) @ q)
        link(f"{name}{s}", bm, mat_name)
    # inner wheel-well liner, black, under the guard's lower edge and down behind the wheel
    xs = [0.6 + i * 0.05 for i in range(12)]
    edge = [(x, min(guard_edge(x) + 0.01, clip_yc(x) - wall_drop(clip_tc(x)) - 0.08)) for x in xs]
    lb = grid([[(px, py, s * 0.40) for px, py in edge], [(px, py, s * (W - 0.03)) for px, py in edge]])
    link(f"linerF{s}", lb, "Plastic")

# ---- the grille opening: open on the real one (the frame shows through), so a dark box set well back
add_box("grilleBlock", 0.06, 0.14, 2 * NTOP - 0.04, "Rubber", (1.2, 0.76, 0), r=0.02)

# ---- the big black front bumper: one tall rounded moulding that wraps the nose (scan: about
# 0.37-0.72 m high): a plain band on top, a big dark opening in the middle, a skid lip underneath
bump_rows = []
for z in (-0.56, -0.53, -0.46, -0.3, 0.0, 0.3, 0.46, 0.53, 0.56):
    t = abs(z) / 0.56
    back = 1.14
    front = 1.41 - 0.07 * smooth((t - 0.6) / 0.4)
    top, bot = FACE_BOT + 0.01 - 0.02 * t, 0.36 + 0.03 * smooth((t - 0.5) / 0.5)
    ring = [(back, top), (front - 0.06, top + 0.004), (front - 0.01, top - 0.03), (front, top - 0.10),
            (front - 0.01, bot + 0.1), (front - 0.05, bot + 0.01), (back + 0.02, bot)]
    bump_rows.append([(px, py, z) for px, py in ring])
bb = grid(bump_rows, cap_end=True, cap_start=True)
bump = link("bumper", bb, "Plastic", subsurf=2)
add_box("bumperOpening", 0.03, 0.14, 0.6, "Rubber", (1.405, 0.5, 0), r=0.02)
add_box("bumperSkid", 0.2, 0.04, 0.72, "PlasticGrey", (1.3, 0.38, 0), rot=(0, 0, 0.2), r=0.015)
for s in (-1, 1):   # the tube ends of the bumper that poke out past the nose (photos)
    tube(f"bumperBar{s}", [(1.33, 0.6, s * 0.5), (1.33, 0.62, s * 0.66), (1.12, 0.65, s * 0.72)], 0.028, "Plastic", bend=0.1)

# ---- black side cowl between the front guard and the cab (vent in it)
for s in (-1, 1):
    extrude_profile(f"cowl{s}", [(0.42, 0.42), (0.58, 0.42), (0.62, 0.62), (0.6, 0.98), (0.5, 1.06), (0.44, 1.0)],
                    s * 0.62, s * 0.705, "Plastic", 0.025)
    add_box(f"cowlTrim{s}", 0.09, 0.26, 0.02, "TrimGrey", (0.47, 0.88, s * 0.712), rot=(0, 0, -0.25), r=0.03)

# ---- under the windscreen: the black scuttle across the front of the cab
extrude_profile("scuttle", [(0.5, 1.06), (0.6, 1.1), (0.62, 1.13), (0.52, 1.14), (0.44, 1.1)], -0.64, 0.64, "Plastic", 0.015)


# ------------------------------------------------------------------ floor, sills, dash, steering
add_box("floor", 1.16, 0.035, 1.22, "Plastic", (0.0, 0.445, 0), r=0.01, seg=1)
for i in range(8):
    for s in (-1, 1):
        add_box(f"floorRib{i}{s}", 0.42, 0.012, 0.02, "PlasticGrey", (0.22, 0.468, s * (0.18 + i * 0.035)), r=0.004, seg=1)


# Side steps (rebuilt 8 Dec 2026 from Sam's side photos): a low rounded rocker you step over, running from
# the kick panel behind the front wheel back to the seat base; the seat base side is a tall black moulding
# with a raked front edge, three raised ribs along it and a round hole high at the front.
for s in (-1, 1):
    # the rocker: a soft rounded beam, its top 0.42 m up, the outer face leaning in a little
    rings = []
    for x in (0.5, 0.44, 0.3, 0.1, -0.05, -0.12):
        half = [(0.0, 0.31), (0.035, 0.31), (0.045, 0.33), (0.04, 0.405), (0.028, 0.42), (0.0, 0.422)]
        ring = [(zz, yy) for zz, yy in half] + [(-zz, yy) for zz, yy in reversed(half[1:-1])]
        rings.append([(x, yy, s * (0.625 + zz)) for zz, yy in ring])
    loft_closed(rings, sub=2, name=f"rocker{s}", material="Plastic")
    # seat base side moulding, raked front edge
    extrude_profile(f"sill{s}", [(-0.62, 0.31), (-0.08, 0.31), (0.0, 0.40), (-0.05, 0.5), (-0.12, 0.70), (-0.2, 0.725),
                                 (-0.62, 0.735)], s * 0.585, s * 0.668, "Plastic", 0.025)
    for i, y in enumerate((0.47, 0.54, 0.61)):         # three raised ribs along it
        xf = -0.07 - (y - 0.45) * 0.42
        tube(f"sillRib{s}{i}", [(xf, y, s * 0.671), (-0.56, y + 0.004, s * 0.671)], 0.009, "Plastic", bend=0)
    bm = cyl(0.03, 0.012, 20)                          # round hole high at the front (dark insert)
    bm_xform(bm, (-0.13, 0.62, s * 0.668), (math.pi / 2, 0, 0))
    link(f"sillHole{s}", bm, "PlasticGrey")
extrude_profile("dash", [(0.3, 0.95), (0.36, 1.12), (0.46, 1.19), (0.56, 1.17), (0.6, 1.1), (0.56, 0.46),
                         (0.5, 0.46), (0.42, 0.8)], -0.63, 0.63, "Plastic", 0.03)
add_box("dashTop", 0.16, 0.025, 1.18, "Paint", (0.47, 1.19, 0), rot=(0, 0, -0.1), r=0.01)   # red top panel (photos)
add_box("gaugePod", 0.07, 0.09, 0.13, "PlasticGrey", (0.41, 1.15, 0.0), rot=(0, 0, -0.5), r=0.02)  # centre LCD pod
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
# Moulded bucket seats (rebuilt 8 Dec 2026). Sam's seats are out of the bay right now, so these follow
# the stock Teryx 750 two-seater buckets: a dished cushion with side bolsters and a rolled front edge,
# a high back with side wings, and a headrest moulded into the top. Each piece is a closed loft that is
# subdivided, so it comes out soft and rounded like foam under vinyl.


def seat_xf(pts, origin, tilt):
    """local (x fore-aft, y up, z across) -> sim, tilted back by `tilt` about the seat's own z axis"""
    ox, oy, oz = origin
    c, sn = math.cos(tilt), math.sin(tilt)
    return [(ox + x * c - y * sn, oy + x * sn + y * c, oz + z) for x, y, z in pts]


def cushion_ring(x, front):
    """cross-section of the cushion at depth x (local); front 0..1 rolls the front edge down"""
    hb = lerp(0.125, 0.10, front)                   # bolsters ease off toward the front
    k = 1 - 0.22 * front ** 3                       # waterfall front
    half = [(0.0, 0.0), (0.2, 0.0), (0.236, 0.02), (0.242, 0.07), (0.228, hb), (0.192, hb + 0.012),
            (0.152, 0.098), (0.1, 0.087), (0.0, 0.084)]
    return [(x, y * k, z) for z, y in mirror_loop(half)]


def back_ring(h):
    """cross-section of the backrest at height h (local), as (forward d, h, z)"""
    w = 0.232 if h < 0.44 else lerp(0.232, 0.15, smooth((h - 0.44) / 0.06)) if h < 0.53 else 0.15
    wing = 0.12 * (1 - smooth((h - 0.36) / 0.1)) * smooth((h + 0.02) / 0.12)   # side wings, mid height
    core = 0.085 if h < 0.53 else 0.075
    half = [(0.0, 0.0), (w - 0.03, 0.0), (w, 0.03), (w + 0.004, max(core, wing)), (w - 0.03, max(core, wing) + 0.008),
            (w - 0.07, core + 0.01), (w - 0.1, core), (0.0, core - 0.006)]
    return [(d, h, z) for z, d in mirror_loop(half)]


for z in (-0.3, 0.3):
    t = f"{z:+.1f}"
    add_box("seatBox" + t, 0.36, 0.26, 0.42, "Plastic", (-0.18, 0.59, z), r=0.02)
    # cushion: back edge at local x -0.24, front at +0.24; sits on the seat box, tipped back a touch
    stations = [(-0.24, 0.0), (-0.2, 0.0), (-0.1, 0.0), (0.0, 0.1), (0.1, 0.35), (0.18, 0.7), (0.23, 1.0)]
    rings = [seat_xf(cushion_ring(x, f), (-0.16, 0.725, z), 0.06) for x, f in stations]
    loft_closed(rings, name="cushion" + t)
    # a cloth insert down the middle of the cushion
    ins = [seat_xf([(x, y + 0.004, zz) for x, y, zz in
                    [(x, yy, zz) for zz, yy in mirror_loop([(0.0, 0.07), (0.1, 0.07), (0.13, 0.078), (0.13, 0.088), (0.1, 0.092), (0.0, 0.09)])]],
                   (-0.16, 0.725, z), 0.06) for x in (-0.18, -0.1, 0.0, 0.1, 0.16)]
    loft_closed(ins, sub=1, name="cushionPanel" + t, material="SeatPanel")
    # backrest with the headrest moulded in, leaning back 0.2 rad from its bottom at the cushion's back
    hs = [0.0, 0.04, 0.12, 0.24, 0.36, 0.44, 0.49, 0.53, 0.6, 0.66, 0.69]
    rings = [[(-0.445 + d * math.cos(0.2) - hh * math.sin(0.2), 0.76 + d * math.sin(0.2) + hh * math.cos(0.2), z + zz)
              for d, hh, zz in back_ring(h)] for h in hs]
    loft_closed(rings, name="back" + t)
    rings = [[(-0.445 + (d + 0.004) * math.cos(0.2) - hh * math.sin(0.2), 0.76 + (d + 0.004) * math.sin(0.2) + hh * math.cos(0.2), z + zz)
              for d, hh, zz in [(dd, h, zz) for zz, dd in mirror_loop([(0.0, 0.07), (0.1, 0.07), (0.12, 0.08), (0.12, 0.088), (0.1, 0.09), (0.0, 0.086)])]]
             for h in (0.08, 0.18, 0.3, 0.38)]
    loft_closed(rings, sub=1, name="backPanel" + t, material="SeatPanel")
    # seat belt strap from the B-pillar across the seat back
    add_box("belt" + t, 0.01, 0.5, 0.05, "Plastic", (-0.40, 1.05, z - 0.19 if z < 0 else z + 0.19), rot=(0.5 if z < 0 else -0.5, 0, 0.2), r=0.003, seg=1)
add_box("console", 0.5, 0.2, 0.12, "PlasticGrey", (-0.12, 0.62, 0), r=0.03)

# ------------------------------------------------------------------ roll cage, roof, windscreen, mirrors
C = 0.024
for s_ in (-1, 1):
    # A-pillar straight up the windscreen edge to the roof, roof rail, then the upright B-pillar
    tube(f"cageSide{s_}", [(0.56, 1.08, s_ * 0.645), (0.09, 1.855, s_ * 0.625), (-0.56, 1.87, s_ * 0.625),
                           (-0.61, 1.62, s_ * 0.635), (-0.62, 0.62, s_ * 0.65)], C, bend=0.2)
    # X brace behind the seats (photos): pillar to pillar, crossing in the middle on a gusset plate
    tube(f"brace{s_}", [(-0.61, 1.52, s_ * 0.60), (-0.63, 1.22, 0.0), (-0.62, 1.00, -s_ * 0.60)], 0.019, bend=0.15)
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
add_box("braceGusset", 0.012, 0.1, 0.1, "Cage", (-0.63, 1.22, 0), rot=(0.785, 0, 0), r=0.006, seg=1)
# moulded black roof: thick rounded edge, a visor lip over the windscreen, raised ribs on top
roof_rows = []
# scan: the roof runs x -0.78 to +0.13 and rolls down over the rear hoop to about 1.74
for x, drop in ((-0.78, 0.15), (-0.74, 0.09), (-0.62, 0.0), (-0.3, 0.0), (0.0, 0.0), (0.08, 0.0), (0.12, 0.0), (0.14, 0.0)):
    t = smooth((x - 0.0) / 0.14)
    y = 1.905 + 0.012 * math.cos((x + 0.3) * 2.2) - 0.03 * t - drop
    hw = 0.73 - 0.02 * t
    roof_rows.append([(x, y - 0.035, -hw), (x, y, -hw + 0.03), (x, y + 0.012, -hw + 0.12), (x, y + 0.016, 0),
                      (x, y + 0.012, hw - 0.12), (x, y, hw - 0.03), (x, y - 0.035, hw)])
shell("roof", grid(roof_rows, cap_end=True, cap_start=True), "Plastic", 0.03)
# moulded grid on top (photos): raised ribs fore-aft and across, leaving rows of square pockets
for i, zz in enumerate((-0.6, -0.36, -0.12, 0.12, 0.36, 0.6)):
    add_box(f"roofRib{i}", 0.72, 0.014, 0.03, "Plastic", (-0.28, 1.93, zz), r=0.006, seg=2)
for i, xx in enumerate((-0.6, -0.42, -0.24, -0.06, 0.08)):
    add_box(f"roofCross{i}", 0.03, 0.012, 1.24, "Plastic", (xx, 1.93, 0), r=0.006, seg=2)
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
lp = ws_a + (ws_b - ws_a).normalized() * 0.1
add_box("wsLowPanel", 0.2, 0.012, 1.2, "Plastic", (lp.x, lp.y, 0), rot=(0, 0, ws_ang), r=0.004, seg=1)   # black band under the glass
rod("wiper", (0.5, 1.2, 0.25), (0.39, 1.4, -0.15), 0.006, "Plastic")
add_box("rearViewMirror", 0.03, 0.06, 0.2, "Plastic", (0.12, 1.79, 0), r=0.015)

# ------------------------------------------------------------------ rear fenders, rear panel, bumper
for s in (-1, 1):
    arch_liner(RX, f"linerR{s}", s * 0.5, s * 0.72, r=0.45, a0=0.75)
    # rubber mud flaps hanging behind the rear wheels (photos)
    add_box(f"mudFlap{s}", 0.012, 0.52, 0.33, "Rubber", (-1.42, 0.31, s * 0.6), rot=(0, 0, -0.2), r=0.004, seg=1)
# no rear bumper on Sam's Teryx (photos): just a hitch receiver with a tow ball on the centre line
add_box("hitch", 0.22, 0.06, 0.06, "Frame", (-1.5, 0.35, 0), r=0.006)
add_box("hitchTongue", 0.1, 0.02, 0.07, "Frame", (-1.63, 0.38, 0), r=0.006)
bm = lathe([(0.0, 0.08), (0.025, 0.075), (0.025, 0.05), (0.012, 0.04), (0.012, 0.0), (0.0, 0.0)], 16)
bm.transform(Matrix.Rotation(-math.pi / 2, 4, "X"))
bm_xform(bm, (-1.65, 0.39, 0))
link("towBall", bm, "Chrome")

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
    tb(f"bedRail{s}", BL + 0.06, 0.05, 0.09, "Paint", BL / 2 + 0.01, BH + 0.005, s * 0.672, r=0.02)
    # Rear, checked against a straight-on photo: body-colour pods wrap the back
    # corners and carry round tail lights, low down beside the black panel.
    tb(f"tailPod{s}", 0.08, 0.44, 0.2, "Paint", -0.03, -0.08 + TD, s * 0.61, r=0.03)
    # tail lights: tall rectangles in a black bezel at the lower outside corners (photos)
    tb(f"tailLens{s}", 0.02, 0.10, 0.06, "TailLens", -0.075, -0.15 + TD, s * 0.6, r=0.01)   # small, low, no bezel


def bed_skin(z0, z1, name):
    """one side of the bed: top rail down to a skirt, the rear guard arch cut in"""
    # scan: top rail at 0.99, skirt down to 0.58, arch tight over the tyre
    # photos: the arch is flat-topped (about 0.76 m) with straight ramps either side, not a circle
    cx, top, yb = RX, 0.76, 0.58
    ramp = (top - yb) / math.tan(math.radians(40))
    pts = [(-0.57, 0.99), (-1.5, 0.99), (-1.53, 0.7), (-1.5, 0.5), (cx - 0.24 - ramp - 0.02, 0.5),
           (cx - 0.24 - ramp, yb), (cx - 0.24, top - 0.01), (cx - 0.2, top), (cx + 0.2, top), (cx + 0.24, top - 0.01),
           (cx + 0.24 + ramp, yb), (-0.57, yb)]
    extrude_profile(name, pts, z0, z1, "Paint", 0.02, group="Tray")


for s in (-1, 1):
    bed_skin(s * 0.585, s * 0.715, f"bedSkin{s}")
    # the fender bulge over the wheel: a soft band standing proud of the side below the flat top band
    rings = []
    for x in (-1.36, -1.3, -1.15, -0.95, -0.78, -0.66, -0.62):
        k = smooth((x + 1.36) / 0.12) * smooth((-0.62 - x) / 0.12)
        half = [(0.0, 0.78), (0.012 + 0.03 * k, 0.785), (0.016 + 0.035 * k, 0.815), (0.01 + 0.03 * k, 0.85), (0.0, 0.86)]
        ring = half + [(-0.01, yy) for _, yy in reversed(half[1:-1])]
        rings.append([(x, yy, s * (0.712 + zz)) for zz, yy in ring])
    loft_closed(rings, sub=2, name=f"bedFlare{s}", material="Paint", group="Tray")
tb("tailSkin", 0.04, 0.06, 1.18, "Paint", -0.04, 0.28, 0, r=0.02)
# the tailgate's outer face is body colour with "Kawasaki" pressed in (scan)
tb("tailFace", 0.03, 0.36, 1.0, "Paint", -0.05, 0.12, 0, r=0.02)
tb("tailLip", 0.035, 0.03, 0.96, "Paint", -0.06, -0.04, 0, r=0.012)
tb("bedFront", 0.05, BH + 0.04, BW, "Bed", BL - 0.025, BH / 2 + 0.015, 0)
tb("tailgate", 0.05, BH - 0.02, BW - 0.14, "Bed", 0.03, BH / 2, 0)
for s in (-1, 1):   # two black over-centre latches at the very ends of the gate (photos)
    tb(f"tailgateLatch{s}", 0.025, 0.03, 0.16, "Plastic", -0.07, BH - 0.06, s * 0.52, r=0.01)
for i, y in enumerate((-0.05, -0.01)):   # horizontal ribs low on the gate
    tb(f"tailRib{i}", 0.012, 0.014, 0.8, "Paint", -0.068, y + 0.0, 0, r=0.006, seg=2)
for s in (-1, 1):
    tb(f"bedHinge{s}", 0.06, 0.05, 0.08, "Frame", 0.0, -0.03, s * 0.4, r=0.008)

# ------------------------------------------------------------------ wheels (centred on the axle, outer face +z)
def build_wheel(group, width):
    R, rr, h = WHEEL_R - 0.018, RIM_R, width / 2      # lug tips land on the 26 in (0.33 m) radius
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


build_wheel("WheelF", 0.17)      # 26x8-12: the sidewall bulge adds ~0.03
build_wheel("WheelR", 0.22)      # 26x10-12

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
