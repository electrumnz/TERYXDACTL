"""Crumple finder: chosen parts lit by a low raking light, seen straight on, with smooth shading like the viewer's.
Dents, slivers, torn edges and wavy walls that a flat-lit render hides show up at once.
usage: shade.py out.png view u0 u1 v0 v1 Part [Part ...]     view = right | left | rear | front | top   (u, v in metres)"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
sys.path.insert(0, HERE)
from mesalib import *
from PIL import Image
#        u axis, v axis (up on the picture), toward the eye
AX = {"right": ((1, 0, 0), (0, 1, 0), (0, 0, 1)), "left": ((-1, 0, 0), (0, 1, 0), (0, 0, -1)), "rear": ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
      "front": ((0, 0, -1), (0, 1, 0), (1, 0, 0)), "top": ((1, 0, 0), (0, 0, -1), (0, 1, 0))}
def shade(out, view, u0, u1, v0, v1, names, px=0.001, light=(-0.55, 0.45, 0.70)):
    a, b, n = (np.array(x, float) for x in AX[view]); parts = load_parts(names)
    V, T = join(*[(v, t) for _, v, t, _ in parts]); m = trimesh.Trimesh(V, T, process=False); m.merge_vertices()
    us = np.arange(u0, u1, px); vs = np.arange(v1, v0, -px); U, Vv = np.meshgrid(us, vs)
    O = U[..., None] * a + Vv[..., None] * b + 5.0 * n; O = O.reshape(-1, 3); D = np.tile(-n, (len(O), 1))
    loc, ri, ti = m.ray.intersects_location(O, D, multiple_hits=False)
    bc = trimesh.triangles.points_to_barycentric(m.triangles[ti], loc); nn = (m.vertex_normals[m.faces[ti]] * bc[..., None]).sum(1)
    nn /= np.linalg.norm(nn, axis=1)[:, None] + 1e-12; nn[(nn @ n) < 0] *= -1
    L = light[0] * a + light[1] * b + light[2] * n; L /= np.linalg.norm(L)
    img = np.zeros(len(O)); img[ri] = 0.12 + 0.88 * np.clip(nn @ L, 0, 1) ** 0.8
    Image.fromarray((255 * img.reshape(U.shape)).astype(np.uint8)).save(out); print("wrote", out, U.shape)
if __name__ == "__main__":
    shade(sys.argv[1], sys.argv[2], *map(float, sys.argv[3:7]), sys.argv[7:])
