"""Red-line misses as shifts ON THE DASH, in mm in the screen plane.

    python tools/dashcheck/lines_mm.py RENDERDIR OUTDIR

compare.py pairs every pixel of the photo's red line with the nearest pixel of the model's piping
(_line_pairs.npz). Both pixels are cast onto the model's own surface (depth render), and the two 3D points are
put in screen coordinates (rx.scr_local: across = + to the passenger, up = + up, out = + towards the cab).
The median difference per line is how far the model's piping has to move ON the model to land where the photo
shows it from the photo's eye. Pairs more than 40 px apart, and photo pixels where the model has no surface,
are left out. Writes lines_mm.json.
"""
import json, os, sys
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "cad", "dash"))
import rex_sculpt as rx  # noqa: E402

MAXPX = 40


def main():
    rd, out = sys.argv[1:3]
    z = np.load(os.path.join(out, "_line_pairs.npz"), allow_pickle=False)
    cam = json.load(open(os.path.join(rd, "cam.json"))); Rc = np.array(cam["R"]); eye = np.array(cam["eye"]); f = cam["f_px"]
    W, H = cam["size"]
    dep = cv2.imread(os.path.join(rd, "depth.png"), cv2.IMREAD_UNCHANGED)[:, :, 0].astype(np.float64) / 10.0
    body = cv2.imread(os.path.join(rd, "classes.png")).astype(int).sum(-1) > 60

    def at(px, py):
        px = np.clip(px.astype(int), 0, W - 1); py = np.clip(py.astype(int), 0, H - 1)
        r = np.column_stack([(px - W / 2) / f, (py - H / 2) / f, np.ones(len(px))]); r /= np.linalg.norm(r, axis=1, keepdims=True)
        P = eye + (r * dep[py, px][:, None]) @ Rc
        a, b, w = rx.scr_local(P[:, 0], P[:, 1], P[:, 2])
        return np.column_stack([a, b, -w]), body[py, px]

    pp, okp = at(z["xs"], z["ys"]); mp, okm = at(z["nx"], z["ny"])
    ok = okp & okm & (z["d"] <= MAXPX)
    res = {}
    for nm in sorted(set(z["seg"].tolist()) - {""}):
        k = ok & (z["seg"] == nm)
        if k.sum() < 10:
            continue
        d = np.median(pp[k] - mp[k], 0)            # move the model's line by this to reach the photo's
        res[nm] = dict(move_across_mm=round(float(d[0]), 1), move_up_mm=round(float(d[1]), 1), move_out_mm=round(float(d[2]), 1),
                       pairs=int(k.sum()), _note="+across = towards the passenger, +up = up, +out = towards the cab")
        print(f"{nm:45s} move across {d[0]:+6.1f}  up {d[1]:+6.1f}  out {d[2]:+6.1f} mm  ({k.sum()} px)")
    json.dump(res, open(os.path.join(out, "lines_mm.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
