"""Build the virtual Teryx bodywork in Blender and export teryx.glb.

    pip install bpy==5.2.4            # Blender as a Python module (Python 3.13)
    python teryx/web/virtual/blender/build_teryx.py [out.glb]

Or from a normal Blender install:
    blender --background --python teryx/web/virtual/blender/build_teryx.py

Rebuilt 17 Dec 2026 from Sam's 3D scan of his own Teryx, the same way the motor was done:
the whole-vehicle scan is squared with a rigid turn and shift only (tools/scan/vehicle_square.py),
then every part is REDRAWN as its own piece to sizes measured off that scan (tools/model/vehicle/:
one script per group of parts, README there). The scan mesh is never cut or imported; it is the
reference for sizes, and Sam's photos are used to check the look and to place the sharp details the
scan blurs. The drawn parts are packed into vehicle_parts.npz next to this file (shapes only: no
scan, no texture, no photo), which is all this build needs.

Not in the scan (the seats, seat base and engine cover were out when it was taken): seats, seat box
and belts. Those are still drawn here by hand to the stock shape and are tagged src = "not in scan".

Coordinates: we work in the sim's frame (x forward, y up, z right, metres, origin on the ground
half way between the axles) and convert to Blender's z-up here. The glTF exporter converts back.

Output nodes:  Body, Tray (pivot at -1.47, 0.69, 0), WheelF, WheelR
(wheels are centred on their axle, outer face toward +z).  build_parts.py imports this file and
keeps every part as its own object instead.
"""
import json
import math
import os
import sys

import bpy  # noqa: I001  (bpy must load before bmesh)
import bmesh
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = next((a for a in sys.argv[1:] if a.endswith(".glb")), os.path.join(HERE, "..", "teryx.glb"))
PARTS_FILE = os.path.join(HERE, "vehicle_parts.npz")

FX, RX = 0.965, -0.965                 # axle lines (wheelbase 1.930: scan 1.9298, spec 1.930)
P0 = (-1.47, 0.69, 0)                  # tray hinge line: the bed tips about this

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

mat("Hub", (0.11, 0.06, 0.04), 0.6, 0.7)            # rusty hub faces, as on Sam's wheels

PARTS = {"Body": [], "Tray": [], "WheelF": [], "WheelR": []}


def link(name, bm, material, group="Body", subsurf=0, mods=None, part=None, layer="body", src="scan"):
    """bmesh -> object in a group. `part` names the real-world part it belongs to (build_parts.py keeps one
    object per part); `src` says where its shape comes from."""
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
    ob["part"] = part or name
    ob["part_layer"] = layer
    ob["src"] = src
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


def add_box(name, w, h, d, material, pos, rot=(0, 0, 0), r=0.02, seg=3, group="Body", order="XYZ", **kw):
    bm = rbox(w, h, d, r, seg)
    bm_xform(bm, pos, rot, order=order)
    return link(name, bm, material, group, **kw)


def cyl(r, depth, seg=24, r2=None, cap=True):
    """cylinder along sim y, centred"""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=seg, radius1=r,
                          radius2=r if r2 is None else r2, depth=depth)
    # create_cone builds along z; turn it to sim y (which after BV is Blender z) - nothing to do,
    # because bm_xform maps sim y -> Blender z. So express it in sim coords: rotate z->y.
    bm.transform(Matrix.Rotation(-math.pi / 2, 4, "X"))
    return bm




def loft_closed(sections, sub=2, name="loft", material="Seat", group="Body", **kw):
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
    return link(name, bm, material, group, subsurf=sub, **kw)


def mirror_loop(half):
    """half loop from the bottom/back centre round the right side to the top/front centre -> full ring"""
    return half + [(-z, y) for z, y in reversed(half[1:-1])]



def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t

# ------------------------------------------------------------------ the parts drawn from the scan
def load_parts(path=PARTS_FILE):
    """every part in vehicle_parts.npz becomes its own object, in its group, with its material"""
    d = np.load(path)
    for it in json.loads(str(d["index"])):
        V, T = d[it["name"] + "__V"], d[it["name"] + "__T"]
        me = bpy.data.meshes.new(it["name"])
        me.from_pydata([tuple(BV(*map(float, v))) for v in V], [], T.tolist())
        bm = bmesh.new()
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        link(it["name"], bm, it["material"], it["group"], part=it["name"], layer=it["layer"], src=it["src"])


load_parts()

# ------------------------------------------------------------------ seats
# NOT IN THE SCAN: the seats, seat base and engine cover were out when Sam scanned it. These follow the
# stock Teryx 750 two-seater buckets: a dished cushion with side bolsters and a rolled front edge and a
# back with side wings. The headrests are separate pads on the cage X brace (those ARE in the scan). Each piece is a closed loft that is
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


NS = dict(src="not in scan")
for z in (-0.36, 0.36):
    t = "L" if z < 0 else "R"
    NS["part"] = "Seat" + t
    add_box("seatBox" + t, 0.36, 0.26, 0.42, "Plastic", (-0.18, 0.59, z), r=0.02, part="SeatBase" + t, src="not in scan")
    # cushion: back edge at local x -0.24, front at +0.24; sits on the seat box, tipped back a touch
    stations = [(-0.24, 0.0), (-0.2, 0.0), (-0.1, 0.0), (0.0, 0.1), (0.1, 0.35), (0.18, 0.7), (0.23, 1.0)]
    rings = [seat_xf(cushion_ring(x, f), (-0.16, 0.725, z), 0.06) for x, f in stations]
    loft_closed(rings, name="cushion" + t, **NS)
    # a cloth insert down the middle of the cushion
    ins = [seat_xf([(x, y + 0.004, zz) for x, y, zz in
                    [(x, yy, zz) for zz, yy in mirror_loop([(0.0, 0.07), (0.1, 0.07), (0.13, 0.078), (0.13, 0.088), (0.1, 0.092), (0.0, 0.09)])]],
                   (-0.16, 0.725, z), 0.06) for x in (-0.18, -0.1, 0.0, 0.1, 0.16)]
    loft_closed(ins, sub=1, name="cushionPanel" + t, material="SeatPanel", **NS)
    # backrest, leaning back 0.2 rad from its bottom at the cushion's back
    hs = [0.0, 0.04, 0.12, 0.24, 0.36, 0.44, 0.49, 0.52]
    rings = [[(-0.445 + d * math.cos(0.2) - hh * math.sin(0.2), 0.76 + d * math.sin(0.2) + hh * math.cos(0.2), z + zz)
              for d, hh, zz in back_ring(h)] for h in hs]
    loft_closed(rings, name="back" + t, **NS)
    rings = [[(-0.445 + (d + 0.004) * math.cos(0.2) - hh * math.sin(0.2), 0.76 + (d + 0.004) * math.sin(0.2) + hh * math.cos(0.2), z + zz)
              for d, hh, zz in [(dd, h, zz) for zz, dd in mirror_loop([(0.0, 0.07), (0.1, 0.07), (0.12, 0.08), (0.12, 0.088), (0.1, 0.09), (0.0, 0.086)])]]
             for h in (0.08, 0.18, 0.3, 0.38)]
    loft_closed(rings, sub=1, name="backPanel" + t, material="SeatPanel", **NS)
    # seat belt strap from the B-pillar across the seat back
    add_box("belt" + t, 0.01, 0.5, 0.05, "Plastic", (-0.40, 1.05, z - 0.19 if z < 0 else z + 0.19), rot=(0.5 if z < 0 else -0.5, 0, 0.2), r=0.003, seg=1, part="SeatBelt" + t, src="not in scan")
add_box("console", 0.5, 0.2, 0.12, "PlasticGrey", (-0.12, 0.62, 0), r=0.03, part="Console", src="not in scan")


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
