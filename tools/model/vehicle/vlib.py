"""Shared bits for the vehicle scan work: load a textured GLB, square-on colour + depth views by ray casting."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import numpy as np, trimesh
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

def load(path):
    s = trimesh.load(path, process=False)
    g = list(s.geometry.values())[0] if hasattr(s, "geometry") else s
    T = s.graph[s.graph.nodes_geometry[0]][0] if hasattr(s, "graph") else np.eye(4)
    g = g.copy(); g.apply_transform(T)
    tex = None
    try:
        tex = np.asarray(g.visual.material.baseColorTexture.convert("RGB"))
    except Exception:
        pass
    uv = np.asarray(g.visual.uv) if hasattr(g.visual, "uv") and g.visual.uv is not None else None
    return g, uv, tex

class Caster:
    def __init__(self, mesh, uv=None, tex=None):
        self.m = mesh; self.uv = uv; self.tex = tex
        self.ri = trimesh.ray.ray_pyembree.RayMeshIntersector(mesh)
    def cast(self, O, D):
        """first hit for each ray: returns t (nan = miss), tri index, hit point"""
        tri, ray, loc = self.ri.intersects_id(O, D, multiple_hits=False, return_locations=True)
        t = np.full(len(O), np.nan); ti = np.full(len(O), -1); P = np.full((len(O), 3), np.nan)
        t[ray] = np.einsum("ij,ij->i", loc - O[ray], D[ray]); ti[ray] = tri; P[ray] = loc
        return t, ti, P
    def colour(self, ti, P):
        ok = ti >= 0; out = np.zeros((len(ti), 3), np.uint8)
        if self.tex is None or self.uv is None: 
            out[ok] = 160; return out
        f = self.m.faces[ti[ok]]; tri = self.m.vertices[f]
        b = trimesh.triangles.points_to_barycentric(tri, P[ok])
        uv = np.einsum("ij,ijk->ik", b, self.uv[f])
        H, W = self.tex.shape[:2]
        x = np.clip((uv[:, 0] % 1.0) * W, 0, W - 1).astype(int); y = np.clip((1 - (uv[:, 1] % 1.0)) * H, 0, H - 1).astype(int)
        out[ok] = self.tex[y, x]
        return out

# views in the sim frame: x forward, y up, z right. name: (look dir, image right, image up)
VIEWS = {
    "top":   ((0, -1, 0), (1, 0, 0), (0, 0, -1)),    # nose to the right, left side of vehicle at top
    "under": ((0, 1, 0), (1, 0, 0), (0, 0, 1)),
    "right": ((0, 0, -1), (1, 0, 0), (0, 1, 0)),     # seen from the right side, nose to the right
    "left":  ((0, 0, 1), (-1, 0, 0), (0, 1, 0)),     # seen from the left side, nose to the left
    "front": ((-1, 0, 0), (0, 0, -1), (0, 1, 0)),    # seen from the front, vehicle's right on image left
    "rear":  ((1, 0, 0), (0, 0, 1), (0, 1, 0)),
}

def ortho(c, view, centre, w, h, px, start=None, far=6.0):
    """square-on view. returns rgb (H,W,3), depth along look dir measured as the world coordinate on the look axis (nan miss), hit points"""
    look, right, up = (np.array(v, float) for v in (VIEWS[view] if isinstance(view, str) else view))
    W, H = int(round(w / px)), int(round(h / px))
    ii, jj = np.meshgrid(np.arange(W), np.arange(H))
    centre = np.array(centre, float)
    O = centre + ((ii.ravel() - W / 2 + 0.5) * px)[:, None] * right + ((H / 2 - jj.ravel() - 0.5) * px)[:, None] * up
    back = far if start is None else start
    O = O - look * back
    D = np.tile(look, (len(O), 1))
    t, ti, P = c.cast(O, D)
    rgb = c.colour(ti, P).reshape(H, W, 3)
    axis = np.argmax(np.abs(look))
    coord = P[:, axis].reshape(H, W)
    return rgb, coord, P.reshape(H, W, 3)
