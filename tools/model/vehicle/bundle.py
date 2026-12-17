"""Pack the drawn vehicle parts into one file the Blender build reads (no scan needed after this step).

    python3.13 tools/model/vehicle/bundle.py [--work /tmp/vb] [--tol 0.0003]

The part scripts in this folder measure Sam's squared scan and write one .npz per part into <work>/parts.
This step thins each mesh (Blender's collapse decimate) as far as it will go while 99% of the original's
points stay within --tol metres of the thinned surface (a quarter of that for painted panels), names its material / group / layer, and writes
teryx/web/virtual/blender/vehicle_parts.npz.  That file holds only shapes drawn by the part scripts:
no scan mesh, no texture, no photo.
"""
import argparse
import json
import os
import sys

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--work", default=os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb"))
ap.add_argument("--tol", type=float, default=0.0003)
ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..",
                                              "teryx", "web", "virtual", "blender", "vehicle_parts.npz"))
a = ap.parse_args()

# part name (prefix) -> material, group, layer, where its shape comes from
RULES = [
    ("FrontClip", "Paint", "Body", "body", "scan"),
    ("CowlStrip", "Paint", "Body", "body", "scan"),
    ("HeadlightPockets", "Plastic", "Body", "body", "scan"),
    ("HeadLens", "HeadLens", "Body", "lights", "scan"),
    ("FrontBumper", "Plastic", "Body", "body", "scan"),
    ("NoseBackPanel", "Rubber", "Body", "body", "scan"),
    ("ArchLinerF", "Plastic", "Body", "body", "scan"),
    ("ArchLinerR", "Plastic", "Tray", "body", "scan"),
    ("KickPanel", "Plastic", "Body", "body", "scan"),
    ("SeatSideCover", "Plastic", "Body", "body", "scan"),
    ("Sill", "Plastic", "Body", "body", "scan"),
    ("FloorPan", "Plastic", "Body", "body", "scan"),
    ("DashCubby", "Rubber", "Body", "body", "scan"),
    ("DashIgnition", "Alloy", "Body", "body", "scan"),
    ("DashSwitches", "Plastic", "Body", "body", "scan"),
    ("DashKnob", "Plastic", "Body", "body", "scan"),
    ("Dash", "PlasticGrey", "Body", "body", "scan"),
    ("GaugePod", "Plastic", "Body", "body", "scan"),
    ("GaugeScreen", "TrimGrey", "Body", "body", "scan"),
    ("SteeringWheel", "Rubber", "Body", "body", "scan"),
    ("SteeringColumn", "Plastic", "Body", "body", "scan"),
    ("Cage", "Cage", "Body", "body", "scan"),
    ("HeadrestPads", "Seat", "Body", "body", "scan"),
    ("RoofKnob", "Alloy", "Body", "body", "photo"),
    ("Roof", "Plastic", "Body", "body", "scan + photo (pockets)"),
    ("WindscreenGlass", "Glass", "Body", "body", "scan"),
    ("WindscreenFrame", "Plastic", "Body", "body", "scan"),
    ("WindscreenLower", "Plastic", "Body", "body", "scan"),
    ("Wiper", "Plastic", "Body", "body", "photo"),
    ("RearViewMirror", "Plastic", "Body", "body", "photo"),
    ("Hitch", "Alloy", "Body", "body", "scan + photo (ball)"),
    ("BedSide", "Paint", "Tray", "body", "scan"),
    ("BedRail", "Paint", "Tray", "body", "scan"),
    ("TailgateLatches", "Plastic", "Tray", "body", "scan"),
    ("BedLatches", "Plastic", "Tray", "body", "scan"),
    ("Tailgate", "Paint", "Tray", "body", "scan"),
    ("TailLens", "TailLens", "Tray", "lights", "scan"),
    ("BedLiner", "Bed", "Tray", "body", "scan"),
    ("BedFloor", "Bed", "Tray", "body", "scan"),
    ("BedWheelBoxes", "Bed", "Tray", "body", "scan"),
    ("BedFrontWall", "Bed", "Tray", "body", "scan"),
    ("Mudflaps", "Rubber", "Tray", "body", "scan"),
    ("WheelFTyre", "Rubber", "WheelF", "wheels", "scan"), ("WheelRTyre", "Rubber", "WheelR", "wheels", "scan"),
    ("WheelFRim", "WheelSteel", "WheelF", "wheels", "scan"), ("WheelRRim", "WheelSteel", "WheelR", "wheels", "scan"),
    ("WheelFBack", "Rubber", "WheelF", "wheels", "scan"), ("WheelRBack", "Rubber", "WheelR", "wheels", "scan"),
    ("WheelFNuts", "Chrome", "WheelF", "wheels", "scan"), ("WheelRNuts", "Chrome", "WheelR", "wheels", "scan"),
    ("WheelFHub", "Hub", "WheelF", "wheels", "scan"), ("WheelRHub", "Hub", "WheelR", "wheels", "scan"),
]


def rule(name):
    for pre, *rest in RULES:
        if name.startswith(pre):
            return rest
    raise SystemExit(f"no rule for part {name}: add it to RULES")


def dist_to_mesh(P, v2, t2):
    """99th percentile distance from points P to a triangle mesh (exact closest point, needs rtree)"""
    import trimesh
    m = trimesh.Trimesh(v2.astype(float), t2, process=False)
    _, d, _ = trimesh.proximity.closest_point(m, P.astype(float))
    return float(np.percentile(d, 99))


def thin(V, T, tol):
    """collapse-decimate in Blender; keep the smallest mesh whose surface stays within tol of every original point"""
    import bpy  # noqa: I001  (bpy must load before bmesh)
    import bmesh
    from scipy.spatial import cKDTree
    if len(T) < 400:
        return V, T
    best = (V, T)
    for ratio in (0.8, 0.7, 0.6, 0.45, 0.33, 0.25, 0.18, 0.13, 0.09, 0.06, 0.04):
        me = bpy.data.meshes.new("t")
        me.from_pydata(V.tolist(), [], T.tolist())
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new("t", me)
        bpy.context.scene.collection.objects.link(ob)
        m = ob.modifiers.new("d", "DECIMATE")
        m.ratio = ratio
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        dm = ev.to_mesh()
        dm.calc_loop_triangles()
        v2 = np.array([v.co[:] for v in dm.vertices], np.float32)
        t2 = np.array([lt.vertices[:] for lt in dm.loop_triangles], np.int32)
        ev.to_mesh_clear()
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.meshes.remove(me)
        if len(t2) < 50:
            break
        if dist_to_mesh(V[:: max(1, len(V) // 4000)], v2, t2) > tol:
            break
        best = (v2, t2)
    return best


def face_out(parts):
    """Turn every face the right way out. parts: {name: (V, T)}, changed in place.
    Each connected piece is first given one consistent winding. A closed piece is turned so its volume is
    positive. An open skin is looked at with the other parts in place, square-on from 26 directions and (body
    only) from eye points in the cab and over the bed: it is flipped if more of what is seen of it faces away
    than toward the viewer. The wheels are stored in their own frame at the origin, so each axle's wheel is
    looked at on its own. Faces drawn twice back to back (thin discs meant to show from both sides) are left
    alone. Inside-out faces go black or vanish in the web viewer, so this runs on every bundle."""
    import trimesh
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    turned = {}
    scenes = {}
    for name in parts:
        scenes.setdefault(name[:6] if name.startswith("Wheel") else "body", []).append(name)
    for scene, names in scenes.items():
        pieces, allV, allT, n0, f0 = [], [], [], 0, 0     # pieces: (name, first face of the part, face ids, closed)
        for name in names:
            V, T = parts[name]
            _, inv = np.unique(np.round(V.astype(float), 5), axis=0, return_inverse=True)
            W = inv.reshape(-1)[T]
            _, fi, fc = np.unique(np.sort(W, axis=1), axis=0, return_inverse=True, return_counts=True)
            twice = fc[fi.reshape(-1)] > 1
            m = trimesh.Trimesh(V.astype(float), W, process=False)
            trimesh.repair.fix_winding(m)
            flipped = (np.asarray(m.faces) != W).any(axis=1) & ~twice      # faces fix_winding turned over
            T[flipped] = T[flipped][:, ::-1]
            m = trimesh.Trimesh(V.astype(float), inv.reshape(-1)[T], process=False)
            adj = m.face_adjacency
            nc, lab = connected_components(coo_matrix((np.ones(len(adj)), (adj[:, 0], adj[:, 1])), shape=(len(T), len(T))), directed=False)
            _, ei, ec = np.unique(np.sort(m.edges, axis=1), axis=0, return_inverse=True, return_counts=True)
            open_face = np.zeros(len(T), bool)
            open_face[np.repeat(np.arange(len(T)), 3)[ec[ei.reshape(-1)] != 2]] = True
            a_, b_, c_ = (V[T[:, k]].astype(float) for k in range(3))
            vol6 = np.einsum("ij,ij->i", a_, np.cross(b_, c_))
            for k in range(nc):
                ids = np.nonzero(lab == k)[0]
                if twice[ids].all():
                    continue
                closed = not open_face[ids].any()
                if closed and vol6[ids].sum() < 0:
                    T[ids] = T[ids][:, ::-1]
                    turned[name] = turned.get(name, 0) + len(ids)
                pieces.append((name, f0, ids, closed))
            allV.append(V.astype(float)); allT.append(T + n0); n0 += len(V); f0 += len(T)
        mesh = trimesh.Trimesh(np.vstack(allV), np.vstack(allT), process=False)
        ri = trimesh.ray.ray_pyembree.RayMeshIntersector(mesh)
        toward = np.zeros(len(mesh.faces)); away = np.zeros(len(mesh.faces))

        def look(O, D):
            tri, ray = ri.intersects_id(O, D, multiple_hits=False)[:2]
            d = np.einsum("ij,ij->i", mesh.face_normals[tri], D[ray])
            np.add.at(toward, tri[d < -0.05], 1); np.add.at(away, tri[d > 0.05], 1)

        lo, hi = mesh.bounds; c = (lo + hi) / 2; ext = float(np.linalg.norm(hi - lo)) + 0.2
        px = 0.006 if scene == "body" else 0.0015
        u = np.arange(-ext / 2, ext / 2, px); uu, vv = np.meshgrid(u, u)
        for d in np.ndindex(3, 3, 3):
            d = np.array(d, float) - 1
            if not d.any() or (scene != "body" and d[2] < 0):     # a wheel is only ever seen from its outer side and edge-on
                continue
            d = -d / np.linalg.norm(d) if scene != "body" else d / np.linalg.norm(d)
            r = np.cross(d, [0, 1, 0] if abs(d[1]) < 0.9 else [1, 0, 0]); r /= np.linalg.norm(r); up = np.cross(r, d)
            O = c - d * ext + uu.ravel()[:, None] * r + vv.ravel()[:, None] * up
            look(O, np.tile(d, (len(O), 1)))
        if scene == "body":
            g = np.random.default_rng(1).normal(size=(200000, 3)); g /= np.linalg.norm(g, axis=1, keepdims=True)
            for eye in ((-0.30, 1.22, -0.36), (-0.30, 1.22, 0.36), (-1.00, 1.00, 0.0), (0.25, 1.05, 0.0)):   # driver, passenger, over the bed, over the dash
                look(np.tile(np.array(eye, float), (len(g), 1)), g)
        for name, f0, ids, closed in pieces:
            if closed:
                continue
            if away[f0 + ids].sum() > toward[f0 + ids].sum():
                T = parts[name][1]
                T[ids] = T[ids][:, ::-1]
                turned[name] = turned.get(name, 0) + len(ids)
    print("faces turned right way out:", ", ".join(f"{k} {v}" for k, v in turned.items()) if turned else "none")


out, index, parts = {}, [], {}
pdir = os.path.join(a.work, "parts")
for fn in sorted(os.listdir(pdir)):
    if not fn.endswith(".npz"):
        continue
    name = fn[:-4]
    d = np.load(os.path.join(pdir, fn))
    mat, group, layer, src = rule(name)
    V, T = d["V"].astype(np.float32), d["T"].astype(np.int32)
    used, T = np.unique(T, return_inverse=True)      # drop points no triangle uses
    V, T = V[used], T.reshape(-1, 3).astype(np.int32)
    n0 = len(T)
    tol = a.tol / 4 if mat == "Paint" else a.tol   # shiny paint shows every long thin triangle as a streak: thin it far less
    V2, T2 = thin(V, T, tol)
    if len(T2) == len(T) and len(T) > 5000:      # a lumpy panel: allow twice the tolerance rather than ship it unthinned
        V2, T2 = thin(V, T, 2 * tol)
    V, T = V2, T2
    parts[name] = (V.astype(np.float32), T.astype(np.int32).copy())
    index.append(dict(name=name, material=mat, group=group, layer=layer, src=src, tris=int(len(T))))
    print(f"{name:20s} {n0:6d} -> {len(T):6d} triangles  {mat:12s} {group}")
face_out(parts)
for name, (V, T) in parts.items():
    out[name + "__V"], out[name + "__T"] = V, T
out["index"] = np.array(json.dumps(index))
np.savez_compressed(a.out, **out)
print("wrote", os.path.abspath(a.out), os.path.getsize(a.out), "bytes,", sum(i["tris"] for i in index), "triangles")
