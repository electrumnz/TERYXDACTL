"""Fit the reference photo's camera to the model, from the screen picture's four corners only.

The screen is the one thing the dash design is pinned to, so the camera is solved from it alone
(pose + focal length, principal point at the picture centre). Everything else in the render then
lands in true perspective: nothing else is warped or nudged to fit.
"""
import json, os, sys
import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "cad", "dash"))


def screen_frame():
    import rex_sculpt as rx
    Rs = np.column_stack([[0, 0, 1.0], rx.SCR_V, -rx.SCR_M])
    return Rs, np.asarray(rx.SCR_C, float)


def picture_corners_3d(pic_w, pic_h):
    """TL, TR, BR, BL of the lit picture, model frame (x fwd, y up, z right, mm)."""
    Rs, c = screen_frame()
    P = np.array([[-pic_w / 2, pic_h / 2, -0.4], [pic_w / 2, pic_h / 2, -0.4],
                  [pic_w / 2, -pic_h / 2, -0.4], [-pic_w / 2, -pic_h / 2, -0.4]])
    return P @ Rs.T + c


def fit(img_pts, obj_pts, size, focal_scale=1.0):
    """focal_scale != 1: solve as usual, then refit the pose with the focal length scaled (to see how much the
    answers lean on the focal length, which four corners only pin down to about +-15%)."""
    W, H = size
    best = None
    fs = np.geomspace(400, 12000, 400)
    if focal_scale != 1.0:
        f0 = fit(img_pts, obj_pts, size)["f_px"]
        fs = [f0 * focal_scale]
    for f in fs:
        K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]])
        ok, rv, tv = cv2.solvePnP(obj_pts, img_pts, K, None, flags=cv2.SOLVEPNP_IPPE)
        if not ok:
            continue
        pr, _ = cv2.projectPoints(obj_pts, rv, tv, K, None)
        err = np.sqrt(np.mean(np.sum((pr[:, 0] - img_pts) ** 2, 1)))
        if tv[2, 0] > 0 and (best is None or err < best[0]):
            best = (err, f, rv, tv)
    err, f, rv, tv = best
    R, _ = cv2.Rodrigues(rv)
    C = (-R.T @ tv).ravel()
    return dict(f_px=float(f), rms_px=float(err), R=R.tolist(), t=tv.ravel().tolist(), eye=C.tolist(),
                look=R[2].tolist(), size=[W, H])


if __name__ == "__main__":
    cfg = json.load(open(sys.argv[1]))
    pts = np.array([cfg["picture_corners_px"][k] for k in ("tl", "tr", "br", "bl")], float)
    obj = picture_corners_3d(*cfg["picture_mm"])
    cam = fit(pts, obj, cfg["image_size"])
    print(json.dumps(cam, indent=1))
