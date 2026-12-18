"""Line a phone 3D scan of the Teryx up with the sim's frame and crop it.

    python tools/scan/align.py scan.glb teryx_scan.glb [--yaw DEG] [--centre X Z] [--ground Y]

The sim frame is x forward, y up, z right, metres, origin on the ground half
way between the axles (same as teryx-model.js and build_teryx.py). The
defaults are the numbers found for the 5 Dec 2026 Scaniverse scan; a new scan
needs new ones (eyeball them with render.mjs, top and side views). Scans stay
out of the repo: keep them in the project files. Needs trimesh (pip install
trimesh pillow).
"""
import argparse
import math

import numpy as np
import trimesh

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("out")
ap.add_argument("--yaw", type=float, default=56.08, help="heading of the scan's forward axis, degrees from +x towards +z")
ap.add_argument("--centre", type=float, nargs=2, default=(-0.222, 0.0436), help="rough middle of the vehicle in scan x z")
ap.add_argument("--shift", type=float, nargs=2, default=(0.392, -0.235), help="then move by this (x z) to land on mid-wheelbase")
ap.add_argument("--ground", type=float, default=0.12, help="scan y of the ground under the tyres")
ap.add_argument("--keep", type=float, nargs=2, default=(1.75, 0.95), help="crop half-length and half-width, metres")
a = ap.parse_args()

scene = trimesh.load(a.src)
mesh = list(scene.geometry.values())[0]
mesh.apply_transform(scene.graph[scene.graph.nodes_geometry[0]][0])
t = math.radians(a.yaw)
fx, fz = math.cos(t), math.sin(t)
v = mesh.vertices
x, z = v[:, 0] - a.centre[0], v[:, 2] - a.centre[1]
nx = x * fx + z * fz - a.shift[0]
nz = -x * fz + z * fx - a.shift[1]
ny = v[:, 1] - a.ground
mesh.vertices = np.c_[nx, ny, nz]
keep = (np.abs(nx) < a.keep[0]) & (np.abs(nz) < a.keep[1]) & (ny < 2.5)
mesh.update_faces(keep[mesh.faces].all(1))
mesh.remove_unreferenced_vertices()
print(len(mesh.faces), "faces, bounds", np.round(mesh.bounds, 3).tolist())
mesh.export(a.out)
