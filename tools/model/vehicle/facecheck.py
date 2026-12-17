"""Inside-out face check on a shipped GLB: look at the whole model square-on from six sides and count, per
object, the pixels where the first face hit is turned away from the viewer. A face turned away shows black or
vanishes in the web viewer. Single-skin panels seen from behind (under a guard, inside the cab) are fine: the
table says which views each object fails in so they can be told apart.

  python3.13 facecheck.py teryx/web/virtual/teryx.glb [--px 0.004] [--min 1.0]
"""
import argparse, numpy as np, trimesh
from vlib import VIEWS

ap = argparse.ArgumentParser(); ap.add_argument("glb"); ap.add_argument("--px", type=float, default=0.004)
ap.add_argument("--min", type=float, default=1.0, help="only list objects with at least this % of seen pixels turned away")
a = ap.parse_args()

s = trimesh.load(a.glb, process=False)
names, Vs, Fs, owner, n0 = [], [], [], [], 0
for node in s.graph.nodes_geometry:
    M, g = s.graph[node]; m = s.geometry[g].copy(); m.apply_transform(M)
    names.append(node); Vs.append(m.vertices); Fs.append(m.faces + n0); owner.append(np.full(len(m.faces), len(names) - 1)); n0 += len(m.vertices)
mesh = trimesh.Trimesh(np.vstack(Vs), np.vstack(Fs), process=False); owner = np.concatenate(owner)
# the GLB is y up, x forward: same as the work frame
ri = trimesh.ray.ray_pyembree.RayMeshIntersector(mesh)
lo, hi = mesh.bounds; c = (lo + hi) / 2; ext = float((hi - lo).max()) + 0.2
seen = np.zeros((len(names), 6), int); away = np.zeros((len(names), 6), int)
for k, (v, (look, right, up)) in enumerate(VIEWS.items()):
    look, right, up = (np.array(x, float) for x in (look, right, up))
    n = int(ext / a.px); u = (np.arange(n) - n / 2 + 0.5) * a.px
    uu, vv = np.meshgrid(u, u)
    O = c - look * ext + uu.ravel()[:, None] * right + vv.ravel()[:, None] * up
    tri, ray = ri.intersects_id(O, np.tile(look, (len(O), 1)), multiple_hits=False)[:2]
    back = mesh.face_normals[tri] @ look > 0.05
    np.add.at(seen[:, k], owner[tri], 1); np.add.at(away[:, k], owner[tri[back]], 1)
tot = seen.sum(1); bad = away.sum(1)
print(f"{len(names)} objects, {len(mesh.faces)} triangles. Seen pixels turned away from the viewer: {100 * bad.sum() / max(tot.sum(), 1):.2f}% overall")
print(f"{'object':28s} {'seen px':>8s} {'away %':>7s}   by view (" + " ".join(VIEWS) + ")")
for i in np.argsort(-bad / np.maximum(tot, 1)):
    if tot[i] and 100 * bad[i] / tot[i] >= a.min:
        print(f"{names[i][:28]:28s} {tot[i]:8d} {100 * bad[i] / tot[i]:7.1f}   " + " ".join(f"{100 * away[i, k] / max(seen[i, k], 1):4.0f}" for k in range(6)))
