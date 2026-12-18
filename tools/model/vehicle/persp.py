"""Quick perspective look at drawn parts (seconds, no Blender): grey or part-coloured shading from any eye point, to
hold beside one of Sam's photos while a part is being shaped. Vehicle frame: x forward, y up, z right, metres.

  python3.13 persp.py out.png ex ey ez tx ty tz fov_deg [--colour] [--w 1200] Part [Part ...]

Part names match by prefix (FrontClip, Headlight ...). Faces whose normals differ by more than 40 degrees from the
smooth vertex normal are shaded flat, so sharp creases stay sharp the way Blender's sharp edges draw them."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from mesalib import *
import trimesh
from PIL import Image


def render(out, eye, tgt, fov, names, colour=False, W=1200, aspect=0.72):
    parts = [p for p in load_parts(None) if any(p[0].startswith(n) for n in names)]
    V = np.vstack([p[1] for p in parts]); n0 = np.cumsum([0] + [len(p[1]) for p in parts])
    F = np.vstack([p[2] + o for p, o in zip(parts, n0)]); fc = np.vstack([np.tile(np.array(p[3][:3], float), (len(p[2]), 1)) for p in parts])
    m = trimesh.Trimesh(V, F, process=False); ri = trimesh.ray.ray_pyembree.RayMeshIntersector(m)
    eye = np.array(eye, float); f = np.array(tgt, float) - eye; f /= np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r); u = np.cross(r, f)
    H = int(W * aspect); t = np.tan(np.radians(fov) / 2)
    ii, jj = np.meshgrid((np.arange(W) + 0.5) / W * 2 - 1, 1 - (np.arange(H) + 0.5) / H * 2)
    D = f + ii[..., None] * t * r + jj[..., None] * t * aspect * u; D = (D / np.linalg.norm(D, axis=2)[..., None]).reshape(-1, 3)
    tri, ray, loc = ri.intersects_id(np.tile(eye, (len(D), 1)), D, multiple_hits=False, return_locations=True)
    fn = m.face_normals[tri]; vn = m.vertex_normals[m.faces[tri]]
    b = trimesh.triangles.points_to_barycentric(m.triangles[tri], loc); sn = np.einsum("ij,ijk->ik", b, vn); sn /= np.linalg.norm(sn, axis=1)[:, None] + 1e-12
    n = np.where((np.einsum("ij,ij->i", sn, fn) > np.cos(np.radians(40)))[:, None], sn, fn)
    n = n * np.where(np.einsum("ij,ij->i", n, D[ray]) > 0, -1.0, 1.0)[:, None]
    L1 = -f * 0.35 + u * 0.80 + r * 0.45; L1 /= np.linalg.norm(L1); L2 = -f * 0.6 - r * 0.7 + u * 0.2; L2 /= np.linalg.norm(L2)
    sh = 0.10 + 0.75 * np.clip(n @ L1, 0, 1) + 0.22 * np.clip(n @ L2, 0, 1)
    img = np.zeros((H * W, 3)); img[ray] = (fc[tri] if colour else 215.0) * sh[:, None]
    Image.fromarray(img.reshape(H, W, 3).clip(0, 255).astype(np.uint8)).save(out); print("wrote", out)


if __name__ == "__main__":
    a = sys.argv[1:]; colour = "--colour" in a
    if colour: a.remove("--colour")
    W = 1200
    if "--w" in a: i = a.index("--w"); W = int(a[i + 1]); del a[i:i + 2]
    render(a[0], list(map(float, a[1:4])), list(map(float, a[4:7])), float(a[7]), a[8:], colour, W)
