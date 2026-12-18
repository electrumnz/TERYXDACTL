"""Cut the motor out of its scan and put it in the motor unit's own frame.

    pip install trimesh scipy
    python tools/scan/motor_align.py motor_scan.glb motor_local.glb [--turn 23] [--shift 0.19 -0.125 0.085]

The motor frame is the one in config/teryx-model.yaml (motor_unit): x along the
output shaft from the gearbox face away from the motor, y up as it sits on its
feet, z across with the motor at +z. build_parts.py --motor-scan hangs the
result on the Motor object as a see-through ghost, so you can check the drawn
motor against the real one. The scan stays out of the repo (it shows the yard).

How it works: fit the ground plane under the motor, keep what stands above it
in the biggest blob, turn it so the motor's axis runs along x (--turn, degrees,
found by eye from a top view), then shift it so the output shaft is the origin.

NOT FOR MEASURING: this lines the scan up with the sloping ground, which leans every face by 4 to 6
degrees. For sizes and hole positions use tools/scan/motor_square.py, which only turns and shifts the scan.
"""
import argparse
import math
import sys

import numpy as np
import trimesh
from scipy import ndimage


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("scan")
    ap.add_argument("out")
    ap.add_argument("--turn", type=float, default=23.0, help="degrees to turn about y so the motor lies along x")
    ap.add_argument("--pca-turn", type=float, default=100.15, help="first rough turn from the scan's main axis")
    ap.add_argument("--shift", type=float, nargs=3, default=[0.19, -0.125, 0.085])
    a = ap.parse_args(argv)
    m = trimesh.load(a.scan).to_geometry()
    v = m.vertices
    # ground plane from the lowest point in each 5 cm cell, refined a few times
    ij = np.floor(v[:, [0, 2]] / 0.05).astype(int)
    lowest = {}
    for k, key in enumerate(map(tuple, ij)):
        if key not in lowest or v[k, 1] < v[lowest[key], 1]:
            lowest[key] = k
    g = v[list(lowest.values())]
    for _ in range(5):
        A = np.c_[g[:, 0], g[:, 2], np.ones(len(g))]
        c = np.linalg.lstsq(A, g[:, 1], rcond=None)[0]
        r = g[:, 1] - A @ c
        g = g[np.abs(r) < max(0.01, 3 * np.std(r))]
    h = v[:, 1] - np.c_[v[:, 0], v[:, 2], np.ones(len(v))] @ c
    # the biggest blob standing more than 5 cm proud of the ground
    mn = v[:, [0, 2]].min(0)
    ij = np.floor((v[:, [0, 2]] - mn) / 0.01).astype(int)
    H = np.zeros(ij.max(0) + 1)
    np.maximum.at(H, (ij[:, 0], ij[:, 1]), h)
    lab, n = ndimage.label(ndimage.binary_closing(H > 0.05, iterations=2))
    big = 1 + int(np.argmax(ndimage.sum(H > 0.05, lab, range(1, n + 1))))
    region = ndimage.binary_dilation(lab == big, iterations=1)
    keep = region[ij[:, 0], ij[:, 1]] & (h > 0.012)
    faces = m.faces[keep[m.faces].all(1)]
    p = v[:, [0, 2]] - v[keep][:, [0, 2]].mean(0)
    t1 = math.radians(a.pca_turn)
    R1 = np.array([[math.cos(t1), math.sin(t1)], [-math.sin(t1), math.cos(t1)]])
    t2 = math.radians(a.turn)
    R2 = np.array([[math.cos(t2), -math.sin(t2)], [math.sin(t2), math.cos(t2)]])
    q = p @ R1.T @ R2.T
    out = np.c_[q[:, 0] + a.shift[0], h + a.shift[1], q[:, 1] + a.shift[2]]
    mesh = trimesh.Trimesh(out, faces, visual=m.visual, process=False)
    mesh.remove_unreferenced_vertices()
    mesh.export(a.out)
    b = mesh.bounds
    print(f"wrote {a.out}: {len(mesh.faces)} faces, x {b[0][0]:.3f}..{b[1][0]:.3f}, "
          f"y {b[0][1]:.3f}..{b[1][1]:.3f}, z {b[0][2]:.3f}..{b[1][2]:.3f}")


if __name__ == "__main__":
    sys.exit(main())
