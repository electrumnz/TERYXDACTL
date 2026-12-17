"""Square up the motor scan WITHOUT bending it, so sizes can be measured straight off it.

    python tools/scan/motor_square.py 5-motor-and-reduction-box.glb motor_sq.glb

The scan is only turned and shifted (a rigid move), never stretched. The result is in the motor frame
used by config/teryx-model.yaml (motor_unit): x along the shafts with 0 at the machined seal face on the
far side of the box, y up, z from the output shaft (z = 0) to the motor shaft.

Why this exists: tools/scan/motor_align.py lines the scan up with the ground it was scanned on. The
drive slopes, so that tool leans every face by 4 to 6 degrees and puts holes and depths out by several
millimetres. Use it only for a quick look, never for sizes.

The turn and shift below were worked out for Sam's scan 5 (5 Dec 2026) by fitting, on the mesh itself:
the fin tips of the motor can (shaft direction), the machined seal faces and end bell face (depths
along the shafts), and the two shaft centres (roll and origin). Shaft centres came out 159.7 mm apart.
The scan stays out of the repo; only this small matrix is kept.
"""
import sys

import numpy as np
import trimesh

A = np.array([[0.24324470875763618, -0.10086732536620184, 0.964706066289044],
              [-0.014447628964389397, 0.9940911635416585, 0.10758264072655657],
              [-0.9698573491388929, -0.040106623416348415, 0.24035012186270915]])
T = np.array([0.2893442992802321, -0.12955680918979262, 0.056752108212884705])


def main(src: str, out: str) -> None:
    assert abs(np.linalg.det(A) - 1) < 1e-6 and np.abs(A @ A.T - np.eye(3)).max() < 1e-6, "not a rigid move"
    mesh = trimesh.load(src).to_geometry()
    mesh.vertices = mesh.vertices @ A.T + T
    mesh.export(out)
    print("wrote", out, "bounds (m)", mesh.bounds.round(3).tolist())


if __name__ == "__main__":
    main(*sys.argv[1:3])
