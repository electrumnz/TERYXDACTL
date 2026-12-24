"""Depth and surface-angle check against a 3D estimate of the photo.

    python tools/dashcheck/depth.py MOGE_DIR RENDERDIR OUTDIR

MOGE_DIR holds point_cloud.ply and resp.json from fal's microsoft/moge-3 run on the reference photo
(see run_moge.py). MoGe gives a 3D point for each photo pixel, true shape up to one overall scale.

Done this way (not the design thread's way):
  - the photo's points are moved into the model's frame by a best-fit rotation + scale + shift (Umeyama)
    on the screen picture's four corners only, and the fit's leftover error is reported
  - for every pixel both get "mm in front of the screen glass" and the surface's facing direction;
    the heat maps show the difference in mm and the difference in angle (degrees)
  - numbers per named zone (reference.json depth_zones_px)
MoGe is a model's guess at an AI picture: trust the broad shapes, not single millimetres.
"""
import json, os, sys
import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, "cad", "dash"))
import rex_sculpt as rx   # noqa: E402
import camfit             # noqa: E402


def read_ply(path):
    f = open(path, "rb"); h = b""
    while not h.endswith(b"end_header\n"):
        h += f.read(1)
    n = int([l for l in h.decode().split("\n") if l.startswith("element vertex")][0].split()[-1])
    a = np.frombuffer(f.read(n * 28), dtype=np.dtype([("p", "<f4", 3), ("n", "<f4", 3), ("c", "u1", 4)]))
    return a["p"].astype(np.float64)


def umeyama(src, dst):
    ms, md = src.mean(0), dst.mean(0)
    A, B = src - ms, dst - md
    U, S, Vt = np.linalg.svd(B.T @ A / len(src))
    D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt
    s = np.trace(np.diag(S) @ D) / (A ** 2).sum(1).mean()
    return s, R, md - s * R @ ms


def normals_of(X, sig=9):
    """Facing direction per pixel from a per-pixel 3D grid: holes filled from the nearest point, a blur that
    takes out the scale grain, then central differences."""
    bad = ~np.isfinite(X[..., 0])
    if bad.any():
        _, lab = cv2.distanceTransformWithLabels(bad.astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        gy, gx = np.nonzero(~bad)
        X = X.copy()
        X[bad] = X[gy, gx][lab[bad] - 1]
    Xb = np.stack([cv2.GaussianBlur(X[..., i].astype(np.float32), (0, 0), sig) for i in range(3)], -1)
    du = np.roll(Xb, -4, 1) - np.roll(Xb, 4, 1)
    dv = np.roll(Xb, -4, 0) - np.roll(Xb, 4, 0)
    n = np.cross(du, dv)
    return n / (np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9)


def main():
    md, rd, out = sys.argv[1:4]
    cfg = json.load(open(os.path.join(HERE, "reference.json")))
    W, H = cfg["image_size"]
    resp = json.load(open(os.path.join(md, "resp.json")))
    K = np.array(resp["intrinsics"]); fx, fy, cx, cy = K[0, 0] * W, K[1, 1] * H, K[0, 2] * W, K[1, 2] * H
    P = read_ply(os.path.join(md, "point_cloud.ply"))
    if np.median(P[:, 2]) < 0:
        P = P * [1, -1, -1]
    u = np.round(P[:, 0] / P[:, 2] * fx + cx).astype(int); v = np.round(P[:, 1] / P[:, 2] * fy + cy).astype(int)
    ok = (u >= 0) & (u < W) & (v >= 0) & (v < H)
    X = np.full((H, W, 3), np.nan); X[v[ok], u[ok]] = P[ok]
    # photo -> model frame, from the picture corners only
    pc = cfg["picture_corners_px"]
    src = []
    for k in ("tl", "tr", "br", "bl"):
        x, y = pc[k]; q = X[y - 2:y + 3, x - 2:x + 3].reshape(-1, 3); src.append(np.nanmedian(q, 0))
    src = np.array(src); dst = camfit.picture_corners_3d(*rx.PICTURE)
    s, R, t = umeyama(src, dst)
    res = np.linalg.norm((src * s) @ R.T + t - dst, axis=1)
    Xm_p = (X * s) @ R.T + t                                   # photo points in the model frame (mm)
    # model points per pixel from the render
    cam = json.load(open(os.path.join(rd, "cam.json"))); Rc = np.array(cam["R"]); eye = np.array(cam["eye"]); f = cam["f_px"]
    dep = cv2.imread(os.path.join(rd, "depth.png"), cv2.IMREAD_UNCHANGED)[:, :, 0].astype(np.float64) / 10.0
    yy, xx = np.mgrid[0:H, 0:W]
    ray = np.dstack([(xx - W / 2) / f, (yy - H / 2) / f, np.ones((H, W))]); ray /= np.linalg.norm(ray, axis=2, keepdims=True)
    Xm_m = eye + (ray * dep[..., None]) @ Rc
    hit = cv2.imread(os.path.join(rd, "classes.png")).astype(int).sum(-1) > 60     # background is (near) black in the class render
    Xm_m[~hit] = np.nan
    def proud(Xm):
        _, _, w = rx.scr_local(Xm[..., 0], Xm[..., 1], Xm[..., 2])
        return -w
    hp, hm = proud(Xm_p), proud(Xm_m)
    Np = normals_of(Xm_p)
    Nm = normals_of(np.where(np.isfinite(Xm_m), Xm_m, np.nan))
    Nm[~np.isfinite(Xm_m[..., 0])] = np.nan
    # point both the same way (towards the eye)
    for N, Xm in ((Np, Xm_p), (Nm, Xm_m)):
        flip = (np.nan_to_num(((eye - Xm) * N).sum(-1)) < 0)
        N[flip] *= -1
    ang = np.degrees(np.arccos(np.clip((Np * Nm).sum(-1), -1, 1)))
    both = np.isfinite(hp) & np.isfinite(hm)
    ang[~both] = np.nan
    diff = np.where(both, hm - hp, np.nan)
    ref = cv2.imread(cfg["image"]); grey = cv2.cvtColor(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    ign = np.zeros((H, W), bool)
    w_ = cfg["wheel"]; m = np.zeros((H, W), np.uint8)
    cv2.polylines(m, [np.int32(w_["rim_centreline_px"]).reshape(-1, 1, 2)], False, 1, w_["rim_width_px"])
    for a, b in w_["spokes_px"]:
        cv2.line(m, tuple(a), tuple(b), 1, w_["spoke_width_px"])
    cv2.circle(m, tuple(w_["hub_px"]), w_["hub_r_px"], 1, -1); ign |= m > 0
    pic = np.zeros((H, W), np.uint8); cv2.fillPoly(pic, [np.int32(cfg["bezel_px"]).reshape(-1, 1, 2)], 1)
    show = both & ~ign & (pic == 0)
    def lab(im, txt):
        im = im.copy(); cv2.rectangle(im, (0, 0), (W, 40), (0, 0, 0), -1)
        cv2.putText(im, txt, (12, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2); return im
    # mm heat map
    t_ = np.clip(np.nan_to_num(diff) / 30.0, -1, 1)
    hm_img = np.zeros_like(ref); hm_img[..., 2] = np.clip(t_, 0, 1) * 255; hm_img[..., 0] = np.clip(-t_, 0, 1) * 255; hm_img[..., 1] = (1 - np.abs(t_)) * 120
    A = grey // 3; A[show] = cv2.addWeighted(grey, 0.35, hm_img, 0.8, 0)[show]
    # angle heat map
    ta = np.clip(np.nan_to_num(ang) / 40.0, 0, 1)
    an = cv2.applyColorMap((ta * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    B = grey // 3; B[show] = cv2.addWeighted(grey, 0.3, an, 0.85, 0)[show]
    zones = {}
    for nm, poly in cfg["depth_zones_px"].items():
        if nm.startswith("_"):
            continue
        z = np.zeros((H, W), np.uint8); cv2.fillPoly(z, [np.int32(poly).reshape(-1, 1, 2)], 1)
        k = (z > 0) & show
        if k.sum() < 30:
            continue
        zones[nm] = dict(photo_mm=round(float(np.median(hp[k]))), model_mm=round(float(np.median(hm[k]))),
                         model_minus_photo_mm=round(float(np.median(diff[k]))), angle_off_deg=round(float(np.median(ang[k]))))
        for who, N in (("photo", Np), ("model", Nm)):
            nmean = np.nanmean(N[k], 0); nmean /= np.linalg.norm(nmean)
            zones[nm][f"{who}_faces"] = (f"{np.degrees(np.arcsin(nmean[1])):.0f} deg up, "
                                         f"{np.degrees(np.arctan2(nmean[2], -nmean[0])):.0f} deg to the passenger side")
        for img in (A, B):
            cv2.polylines(img, [np.int32(poly).reshape(-1, 1, 2)], True, (255, 255, 255), 1)
        x0, y0 = np.int32(poly).min(0)
        cv2.putText(A, f"{zones[nm]['model_minus_photo_mm']:+d}", (int(x0), int(y0) - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
        cv2.putText(B, f"{zones[nm]['angle_off_deg']}deg", (int(x0), int(y0) - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
    A = lab(A, "Depth: model minus photo, mm in front of the screen glass. red = model stands out too far, blue = not far enough (full at 30 mm)")
    B = lab(B, "Surface angle: how many degrees the model's surface faces away from the photo's (black 0, yellow 40+)")
    cv2.imwrite(os.path.join(out, "10_depth_mm.jpg"), A, [cv2.IMWRITE_JPEG_QUALITY, 88])
    cv2.imwrite(os.path.join(out, "10_depth_angle.jpg"), B, [cv2.IMWRITE_JPEG_QUALITY, 88])
    def col(a):
        t2 = np.clip((np.nan_to_num(a, nan=-999) + 120) / 220.0, 0, 1)
        im = cv2.applyColorMap((t2 * 255).astype(np.uint8), cv2.COLORMAP_TURBO); im[~np.isfinite(a)] = 25; return im
    side = np.hstack([lab(col(np.where(show | (pic > 0), hp, np.nan)), "photo (MoGe): mm in front of the glass, -120 blue .. +100 red"),
                      lab(col(np.where(show | (pic > 0), hm, np.nan)), "model, same scale")])
    cv2.imwrite(os.path.join(out, "10_depth_side_by_side.jpg"), side, [cv2.IMWRITE_JPEG_QUALITY, 85])
    rep = dict(moge_focal_px=round(fx), our_focal_px=round(f), corner_fit_mm=[round(float(r), 1) for r in res], scale=float(s), zones=zones)
    json.dump(rep, open(os.path.join(out, "depth.json"), "w"), indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
