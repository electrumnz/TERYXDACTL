"""Square the whole-vehicle phone scan up with the sim's frame, by a rigid turn and shift only.

    python3.13 tools/scan/vehicle_square.py 1-whole-teryx.glb /tmp/vb/whole_sq.glb

The sim frame is x forward, y up, z right, metres, origin on the ground half way between the axles. The older
tools/scan/align.py only turned the scan about the up axis, which left it leaning 3.2 degrees; every size taken
from that copy is a little out. This one is a full rigid transform (turn + shift, no stretch, no shear), so sizes
measured off the result are true to the scan.

How the numbers were found (5 Dec 2026 Scaniverse scan): the ground plane by RANSAC on the points under the tyres,
the centre plane by lining the left side depth map up with the mirrored right one, the axles by circle fits to the
four wheel rims. Checks: wheelbase comes out at 1.9298 m (Kawasaki's figure is 1.930), the ground is flat to
6.8 mm rms. A new scan needs new numbers. Scans stay out of the repo: keep them in the project files.
Needs trimesh (pip install trimesh pillow)."""
import sys

import numpy as np
import trimesh

A = np.array([[0.5419638637744048, 0.040266775880221754, 0.8394365712327113],
              [-0.062734935334858, 0.9980030146072011, -0.007369580956155151],
              [-0.8380569779264708, -0.04866795244460292, 0.543407703436012]])
T = np.array([-0.31638527482786033, -0.07325683920942892, 0.0640113873510456])


def square(src, out, crop=(1.9, 2.3, 1.05)):
    assert abs(np.linalg.det(A) - 1) < 1e-9 and np.allclose(A @ A.T, np.eye(3), atol=1e-9), "the turn must be rigid"
    s = trimesh.load(src, process=False)
    g = list(s.geometry.values())[0]
    g.apply_transform(s.graph[s.graph.nodes_geometry[0]][0])
    M = np.eye(4)
    M[:3, :3] = A
    M[:3, 3] = T
    g.apply_transform(M)
    v = g.vertices
    keep = (np.abs(v[:, 0]) < crop[0]) & (v[:, 1] < crop[1]) & (np.abs(v[:, 2]) < crop[2])
    g.update_faces(keep[g.faces].all(1))
    g.remove_unreferenced_vertices()
    g.export(out)
    print(f"wrote {out}: {len(g.faces)} triangles, bounds {g.bounds.round(3).tolist()}")


if __name__ == "__main__":
    square(sys.argv[1], sys.argv[2])
