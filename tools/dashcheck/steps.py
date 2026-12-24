"""Find hard steps in the dash's face that the photo doesn't have.

    python tools/dashcheck/steps.py MOGE_DIR RENDERDIR OUTDIR

Uses the same "mm proud of the glass plane" maps as depth.py (photo from MoGe, put into the model frame off the
screen's picture corners; model from the depth render). Wherever the model's surface changes by more than STEP mm
across GAP px (left-right or up-down) the view either sees a wall or a jump past an overhang. A step is flagged
when the photo changes by less than half of that at the same spot. Steps the photo can't judge (wheel, pillar,
outside the photo's dash) are flagged as "unjudged" in grey. Expected steps are left out: the screen hollow, the
speaker plates, spikes, the dash's own outline and the top band/red cap (read from the top stack instead).

Writes 14_steps.jpg (red = model step the photo doesn't have, grey = photo can't tell) and steps.json (clusters,
biggest first, with where they are and how big).
"""
import json, os, sys
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "cad", "dash"))
import depth as D  # noqa: E402
import camfit  # noqa: E402
import rex_sculpt as rx  # noqa: E402

STEP = 10.0     # mm
GAP = 12        # px


def fill(a, k=9):
    v = np.isfinite(a).astype(np.float32); z = np.nan_to_num(a).astype(np.float32)
    n = cv2.blur(v, (k, k))
    return np.where(n > 0.05, cv2.blur(z, (k, k)) / np.maximum(n, 1e-6), np.nan)


def main():
    md, rd, out = sys.argv[1:4]
    cfg = json.load(open(os.path.join(HERE, "reference.json")))
    W, H = cfg["image_size"]
    resp = json.load(open(os.path.join(md, "resp.json")))
    K = np.array(resp["intrinsics"]); fx, fy, cx, cy = K[0, 0] * W, K[1, 1] * H, K[0, 2] * W, K[1, 2] * H
    P = D.read_ply(os.path.join(md, "point_cloud.ply"))
    if np.median(P[:, 2]) < 0:
        P = P * [1, -1, -1]
    u = np.round(P[:, 0] / P[:, 2] * fx + cx).astype(int); v = np.round(P[:, 1] / P[:, 2] * fy + cy).astype(int)
    ok = (u >= 0) & (u < W) & (v >= 0) & (v < H)
    X = np.full((H, W, 3), np.nan); X[v[ok], u[ok]] = P[ok]
    pc = cfg["picture_corners_px"]
    src = np.array([np.nanmedian(X[pc[k][1] - 2:pc[k][1] + 3, pc[k][0] - 2:pc[k][0] + 3].reshape(-1, 3), 0) for k in ("tl", "tr", "br", "bl")])
    s, R, t = D.umeyama(src, camfit.picture_corners_3d(*rx.PICTURE))
    Xp = (X * s) @ R.T + t
    cam = json.load(open(os.path.join(rd, "cam.json"))); Rc = np.array(cam["R"]); eye = np.array(cam["eye"]); f = cam["f_px"]
    dep = cv2.imread(os.path.join(rd, "depth.png"), cv2.IMREAD_UNCHANGED)[:, :, 0].astype(np.float64) / 10.0
    yy, xx = np.mgrid[0:H, 0:W]
    ray = np.dstack([(xx - W / 2) / f, (yy - H / 2) / f, np.ones((H, W))]); ray /= np.linalg.norm(ray, axis=2, keepdims=True)
    Xm = eye + (ray * dep[..., None]) @ Rc
    cls = cv2.imread(os.path.join(rd, "classes.png"))[..., ::-1].astype(int)
    body = cls.sum(-1) > 60
    Xm[~body] = np.nan
    hp = fill(-rx.scr_local(Xp[..., 0], Xp[..., 1], Xp[..., 2])[2])
    hm = -rx.scr_local(Xm[..., 0], Xm[..., 1], Xm[..., 2])[2]
    # leave out: picture + bezel + screen hollow, speaker plates, teeth, and the dash's own outline
    def is_col(c, tol=40):
        return (np.abs(cls - np.array(c) * 255).max(-1) < tol)
    skip = is_col((1, 1, 1)) | is_col((0.5, 0.5, 0.5), 12) | is_col((1, 0.5, 0)) | is_col((1, 1, 0))
    skip = cv2.dilate(skip.astype(np.uint8), np.ones((25, 25), np.uint8)).astype(bool)
    # the hollow round the picture: inside the convex hull of the bezel, grown
    bz = np.int32(cfg["bezel_px"]); hull = np.zeros((H, W), np.uint8)
    cv2.fillConvexPoly(hull, cv2.convexHull(bz), 1); skip |= cv2.dilate(hull, np.ones((61, 61), np.uint8)).astype(bool)
    skip |= ~cv2.erode(body.astype(np.uint8), np.ones((2 * GAP + 9, 2 * GAP + 9), np.uint8)).astype(bool)
    # the top band and red cap are judged by the top-stack read (MoGe is unreliable on the glossy red strip):
    # leave out everything down to 70 px under the traced top edge
    top = np.int32(cfg["dash_outline_px"]["top"]); tb = np.zeros((H, W), np.uint8)
    cv2.fillPoly(tb, [np.vstack([[[top[0][0], 0]], top + [0, 70], [[top[-1][0], 0]]]).astype(np.int32)], 1)
    skip |= tb.astype(bool)
    # photo can't judge: wheel, ignore polygons, or no dash there
    blind = np.zeros((H, W), np.uint8)
    w_ = cfg["wheel"]
    cv2.polylines(blind, [np.int32(w_["rim_centreline_px"]).reshape(-1, 1, 2)], False, 1, w_["rim_width_px"] + 2 * GAP)
    for a, b in w_["spokes_px"]:
        cv2.line(blind, tuple(a), tuple(b), 1, w_["spoke_width_px"] + 2 * GAP)
    cv2.circle(blind, tuple(w_["hub_px"]), w_["hub_r_px"] + GAP, 1, -1)
    for poly in cfg.get("ignore_polys_px", {}).values():
        cv2.fillPoly(blind, [np.int32(poly)], 1)
    blind = blind.astype(bool) | ~np.isfinite(hp) | (np.abs(np.nan_to_num(hp, nan=999)) > 90)
    flag = np.zeros((H, W), bool); grey = np.zeros((H, W), bool); size = np.zeros((H, W))
    for dy, dx in ((0, GAP), (GAP, 0)):
        a = np.full((H, W), np.nan); b = np.full((H, W), np.nan)
        a[:H - dy, :W - dx] = hm[dy:, dx:]; b[:H - dy, :W - dx] = hp[dy:, dx:]
        dm = np.abs(a - hm); dp = np.abs(b - hp)
        st = np.nan_to_num(dm) > STEP
        st &= ~skip
        sh = np.zeros((H, W), bool); sh[:H - dy, :W - dx] = skip[dy:, dx:]; st &= ~sh
        bl = blind.copy(); bl[:H - dy, :W - dx] |= blind[dy:, dx:]
        f_ = st & ~bl & (np.nan_to_num(dp, nan=0) < 0.5 * np.nan_to_num(dm))
        flag |= f_; grey |= st & bl
        size = np.maximum(size, np.where(st, np.nan_to_num(dm), 0))
    ref = cv2.imread(cfg["image"]); img = (ref * 0.45).astype(np.uint8)
    img[grey & ~flag] = (150, 150, 150); img[flag] = (0, 0, 255)
    n, lab, stt, cen = cv2.connectedComponentsWithStats(cv2.dilate(flag.astype(np.uint8), np.ones((9, 9), np.uint8)))
    cl = []
    for i in range(1, n):
        m = (lab == i) & flag
        if m.sum() < 60:
            continue
        x, y, w, h = stt[i, :4]
        ys, xs = np.nonzero(m)
        pk = float(size[m].max())
        cl.append(dict(box_px=[int(x), int(y), int(x + w), int(y + h)], centre_px=[int(xs.mean()), int(ys.mean())], px=int(m.sum()),
                       biggest_step_mm=round(pk, 1), model_proud_mm=round(float(np.nanmedian(hm[m])), 1),
                       photo_proud_mm=round(float(np.nanmedian(hp[m])), 1)))
    parked = {k: v for k, v in cfg.get("parked_steps_px", {}).items() if not k.startswith("_")}
    for c in cl:
        x0, y0, x1, y1 = c["box_px"]
        for nm, (a, b, a2, b2) in parked.items():
            ov = max(0, min(x1, a2) - max(x0, a)) * max(0, min(y1, b2) - max(y0, b))
            if ov > 0.5 * (x1 - x0) * (y1 - y0):
                c["parked"] = nm
    for nm, (a, b, a2, b2) in parked.items():
        cv2.rectangle(img, (a, b), (a2, b2), (170, 170, 170), 1)
        cv2.putText(img, "parked", (a + 4, b2 + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
    cl.sort(key=lambda c: (("parked" in c), -c["biggest_step_mm"] * np.sqrt(c["px"])))
    for k, c in enumerate([c for c in cl if "parked" not in c][:12], 1):
        x0, y0, x1, y1 = c["box_px"]
        cv2.rectangle(img, (x0 - 4, y0 - 4), (x1 + 4, y1 + 4), (0, 255, 255), 1)
        cv2.putText(img, f"{k}: {c['biggest_step_mm']:.0f} mm", (x0, y0 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
    cv2.putText(img, f"red = model steps over {STEP:.0f} mm across {GAP} px that the photo doesn't have; grey = photo can't tell (wheel, edges)",
                (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.imwrite(os.path.join(out, "14_steps.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    json.dump(dict(step_mm=STEP, gap_px=GAP, clusters=cl), open(os.path.join(out, "steps.json"), "w"), indent=1)
    for k, c in enumerate(cl[:12], 1):
        print(k, c)


if __name__ == "__main__":
    main()
