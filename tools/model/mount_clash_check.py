"""Do the motor mounts cut through anything?

Loads the parts model and looks for places where the surfaces of the mount parts (MotorMount, MotorMountBeams,
MotorMountFixings, MotorMountRailBolts) cross the surfaces of the motor unit, the shafts, or the bay limits
(rails, skid, cross members). Parts that only rest against each other (a plate flat on its bosses, a cleat
against a chassis rail) are not clashes: the mount parts are shrunk by 1.5 mm all round before the test, so
only a real overlap counts. The rail bolts are meant to go through the chassis rails, so that pair is skipped.

    python3.13 tools/model/mount_clash_check.py [dash/web/model/data/teryx-parts.glb]

Add --gaps to list the tight spots (closest approach of each pair under 30 mm; vertex to surface, so a rough figure).
Add --selftest to prove the check works: it pushes a test bar through the motor can and must report it.

Prints one line per clash with where it is (vehicle frame: x forward, y up, z right, metres) and exits 1 if any.
"""
import sys

import bpy
import bmesh
import yaml
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = __file__.rsplit("/tools/", 1)[0]
glb = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1].endswith(".glb") else ROOT + "/dash/web/model/data/teryx-parts.glb"
MODEL = yaml.safe_load(open(ROOT + "/config/teryx-model.yaml"))
sys.path.insert(0, ROOT)
from teryx.model3d import cross_pieces  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
OURS = ("MotorMount", "MotorMountBeams", "MotorMountFixings", "MotorMountRailBolts")
MEANT = {("MotorMountRailBolts", "bay:rail_l"), ("MotorMountRailBolts", "bay:rail_r"), ("MotorMountRailBolts", "bay:cross_front")}     # bolts that go through the rails on purpose
THEIRS = ("Motor", "GearCover", "GearFasteners", "MotorFrontBell", "MotorCan", "MotorEndBell", "MotorEndCover", "MotorTerminals",
          "CouplerFront", "CouplerRear", "PropFront", "PropRear", "FinalRear")


def sim(v):
    return Vector((v.x, v.z, -v.y))


def tree(ob, shrink=0.0):
    """shrink: pull every surface in by this much first, so parts that only rest on each other no longer touch"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.normal_update()
    if shrink:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.normal_update()
        moves = []
        for v in bm.verts:                                        # move each corner back along every face direction that meets there
            dirs = []
            for f in v.link_faces:
                if f.calc_area() > 1e-10 and not any(f.normal.dot(d) > 0.87 for d in dirs):
                    dirs.append(f.normal.copy())
            moves.append(sum(dirs, Vector()) * shrink)
        for v, m in zip(bm.verts, moves):
            v.co -= m
        bm.normal_update()
    return bm, BVHTree.FromBMesh(bm, epsilon=0.0)


def box_tree(centre, size, pieces=None):
    """a box in sim axes as a Blender-space tree. pieces: (z0, z1, x shift at z0, x shift at z1) for a chassis
    cross member that kinks out and back (model3d.cross_pieces)."""
    bm = bmesh.new()
    for z0, z1, d0, d1 in pieces or [(centre[2] - size[2] / 2, centre[2] + size[2] / 2, 0.0, 0.0)]:
        vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        for v in vs:
            z = z0 + (v.co.y + 0.5) * (z1 - z0)
            v.co = Vector((centre[0] + v.co.x * size[0] + d0 + (d1 - d0) * (z - z0) / (z1 - z0), -z, centre[1] + v.co.z * size[1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.normal_update()
    return bm, BVHTree.FromBMesh(bm, epsilon=0.0)


objs = {o.name: o for o in bpy.context.scene.objects if o.type == "MESH"}
others = {n: tree(objs[n]) for n in THEIRS if n in objs}
for ob in MODEL["bay"]["obstacles"]:
    if ob["id"].startswith(("seat", "console")):
        continue                                                  # these come out for the lift
    others["bay:" + ob["id"]] = box_tree(ob["centre"], ob["size"], cross_pieces(ob) if ob["id"].startswith("cross") else None)

DEEP = 0.0015

ours = {n: tree(objs[n], shrink=DEEP) for n in OURS}
if "--selftest" in sys.argv:
    bb = [objs["MotorCan"].matrix_world @ Vector(c) for c in objs["MotorCan"].bound_box]
    c = sim(sum(bb, Vector()) / 8)
    ours = {"TestBar": box_tree((c.x, c.y - 0.08, c.z), (0.05, 0.05, 0.4))}

bad = 0
for n, (bm, t) in ours.items():
    bm.faces.ensure_lookup_table()
    for on, (obm, ot) in others.items():
        if (n, on) in MEANT:
            continue
        obm.faces.ensure_lookup_table()
        pts = []
        for i, j in t.overlap(ot):
            pts.append(sim(bm.faces[i].calc_center_median()))
        if pts:
            bad += 1
            lo = [min(p[i] for p in pts) for i in range(3)]
            hi = [max(p[i] for p in pts) for i in range(3)]
            print(f"CLASH {n} x {on}: {len(pts)} crossings, "
                  f"x {lo[0]:.3f}..{hi[0]:.3f}  y {lo[1]:.3f}..{hi[1]:.3f}  z {lo[2]:.3f}..{hi[2]:.3f}")
if "--gaps" in sys.argv:                                          # the tight spots: closest approach of each pair under 30 mm
    full = {n: tree(objs[n]) for n in OURS}
    for n, (bm, t) in full.items():
        for on, (obm, ot) in others.items():
            if (n, on) in MEANT:
                continue
            best = None
            for a, bt in ((bm, ot), (obm, t)):
                for v in a.verts:
                    hit = bt.find_nearest(v.co, 0.03)
                    if hit[0] is not None and (best is None or hit[3] < best[0]):
                        best = (hit[3], sim((v.co + hit[0]) / 2))
            if best and best[0] > 0.0005:
                print(f"GAP {n} to {on}: {best[0] * 1000:.0f} mm at x {best[1].x:.3f} y {best[1].y:.3f} z {best[1].z:.3f}")
print("mount clash check:", "no clashes" if not bad else f"{bad} clashing pairs")
if "--selftest" in sys.argv:
    print("selftest:", "PASS, the test bar through the motor can was caught" if bad else "FAIL, the test bar was missed")
    sys.exit(0 if bad else 1)
sys.exit(1 if bad else 0)
