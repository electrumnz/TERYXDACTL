"""Compare the dash render (render.py) with the reference photo and write the heat maps and a ranked list.

    python tools/dashcheck/compare.py tools/dashcheck/reference.json RENDERDIR OUTDIR

Checks, all in the reference's own pixels (camera solved from the screen picture's corners only):
  1 outline     top edge, passenger end and bottom edge of the dash
  2 red lines   every stretch of red piping (heat map: green on it, yellow near, red missed, blue extra)
  3 spikes      count, where the tips are, how tall
  4 speakers    ring centre and size, both sides
  5 shape       shading heat map: the render lit from the direction that best fits the photo, then where
                the light and dark of the surface still disagree (shows wrong slopes, missing bulges)
Pixel misses are also given in mm, using the render's depth at that spot.
"""
import json, os, sys
import numpy as np
import cv2
from scipy.optimize import linear_sum_assignment
from skimage.morphology import skeletonize

GREEN, YELLOW, RED, BLUE = (60, 220, 60), (0, 220, 255), (40, 40, 255), (255, 140, 40)
PAL = {"background": (0, 0, 0), "face": (0, 0, 255), "hood": (0, 255, 0), "chin": (128, 128, 255), "roll": (255, 0, 255),
       "under": (0, 255, 255), "piping": (255, 0, 0), "teeth": (255, 255, 0), "plate": (255, 128, 0),
       "picture": (255, 255, 255), "bezel": (128, 128, 128)}
NEAR, FAR = 10, 25          # px: "on the line" and "missed"


def P(a):
    return np.array(a, np.int32).reshape(-1, 1, 2)


def load(cfg, rd):
    ref = cv2.imread(cfg["image"])
    H, W = ref.shape[:2]
    c = cv2.cvtColor(cv2.imread(os.path.join(rd, "classes.png")), cv2.COLOR_BGR2RGB).astype(int)
    names = list(PAL)
    pal = np.array([PAL[n] for n in names])
    d = ((c[:, :, None, :] - pal[None, None]) ** 2).sum(-1)
    cls = np.argmin(d, -1)
    cl = {n: cls == i for i, n in enumerate(names)}
    nrm = cv2.cvtColor(cv2.imread(os.path.join(rd, "normals.png"), cv2.IMREAD_UNCHANGED), cv2.COLOR_BGR2RGB).astype(np.float32) / 65535.0 * 2 - 1
    dep = cv2.imread(os.path.join(rd, "depth.png"), cv2.IMREAD_UNCHANGED)[:, :, 0].astype(np.float32) / 10.0   # mm
    cam = json.load(open(os.path.join(rd, "cam.json")))
    return ref, cl, nrm, dep, cam, (W, H)


def ref_masks(cfg, size):
    W, H = size
    o = cfg["dash_outline_px"]
    poly = o["top"] + o["right"][1:] + o["bottom"][1:]
    dash = np.zeros((H, W), np.uint8)
    cv2.fillPoly(dash, [P([[-50, poly[0][1]]] + poly + [[-50, poly[-1][1]]])], 1)
    wheel = np.zeros((H, W), np.uint8)
    w = cfg["wheel"]
    cv2.polylines(wheel, [P(w["rim_centreline_px"])], False, 1, w["rim_width_px"])
    for a, b in w["spokes_px"]:
        cv2.line(wheel, tuple(a), tuple(b), 1, w["spoke_width_px"])
    cv2.circle(wheel, tuple(w["hub_px"]), w["hub_r_px"], 1, -1)
    ign = wheel.copy()
    for p in cfg["ignore_polys_px"].values():
        cv2.fillPoly(ign, [P(p)], 1)
    top = np.array(o["top"], float)
    above = np.arange(H)[:, None] < np.interp(np.arange(W), top[:, 0], top[:, 1])[None, :] + 10
    ign = ign | above
    bez = np.zeros((H, W), np.uint8)
    cv2.fillPoly(bez, [P(cfg["bezel_px"])], 1)
    return dash.astype(bool), wheel.astype(bool), ign.astype(bool), bez.astype(bool)


def red_of(img, loose=False):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(int)
    b, g, r = [img[..., i].astype(int) for i in range(3)]
    if loose:
        return (((hsv[..., 0] < 12) | (hsv[..., 0] > 165)) & (hsv[..., 1] > 60) & (hsv[..., 2] > 35) & (r - g > 18))
    return (((hsv[..., 0] < 10) | (hsv[..., 0] > 170)) & (hsv[..., 1] > 90) & (hsv[..., 2] > 60) & (r - g > 35))


def mm_per_px(dep, cam, x, y):
    H, W = dep.shape
    x = int(np.clip(x, 0, W - 1)); y = int(np.clip(y, 0, H - 1))
    d = dep[max(0, y - 15):y + 16, max(0, x - 15):x + 16]
    d = d[(d > 400) & (d < 5000)]          # background renders as ~328 mm
    z = float(np.median(d)) if len(d) else float(np.median(dep[(dep > 400) & (dep < 5000)]))
    return z / cam["f_px"]


def fit_ring(red, guess, scale=(0.75, 1.25)):
    """Ellipse through the red pixels near a guessed ring (RANSAC on cv2.fitEllipse)."""
    H, W = red.shape
    yy, xx = np.nonzero(red)
    (cx, cy), (rx, ry) = guess["centre"], guess["radii"]
    rr = np.hypot((xx - cx) / rx, (yy - cy) / ry)
    k = (rr > scale[0]) & (rr < scale[1])
    pts = np.column_stack([xx[k], yy[k]]).astype(np.float32)
    if len(pts) < 20:
        return None
    rng = np.random.default_rng(1)
    best = None
    for _ in range(300):
        s = pts[rng.choice(len(pts), 6, replace=False)]
        try:
            e = cv2.fitEllipse(s)
        except cv2.error:
            continue
        (ex, ey), (a, b), ang = e
        if not (0.8 * min(rx, ry) < min(a, b) / 2 and max(a, b) / 2 < 1.4 * max(rx, ry)) or np.hypot(ex - cx, ey - cy) > 0.3 * min(rx, ry):
            continue
        m = np.zeros((H, W), np.uint8); cv2.ellipse(m, e, 1, 7)
        n = m[pts[:, 1].astype(int), pts[:, 0].astype(int)].sum()
        if best is None or n > best[0]:
            best = (n, e)
    if best is None:
        return None
    e = best[1]
    m = np.zeros((H, W), np.uint8); cv2.ellipse(m, e, 1, 9)
    inl = pts[m[pts[:, 1].astype(int), pts[:, 0].astype(int)] > 0]
    if len(inl) >= 6:
        e2 = cv2.fitEllipse(inl)
        if np.hypot(e2[0][0] - cx, e2[0][1] - cy) <= 0.3 * min(rx, ry) and min(e2[1]) / 2 > 0.8 * min(rx, ry):
            return e2
    return e


def blobs(mask, min_area):
    n, lab, st, cen = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    out = []
    for i in range(1, n):
        if st[i, 4] < min_area:
            continue
        ys, xs = np.nonzero(lab == i)
        t = np.argmin(ys)
        out.append(dict(tip=(int(xs[t]), int(ys[t])), base_y=int(ys.max()), h=int(ys.max() - ys.min()), w=int(st[i, 2]),
                        area=int(st[i, 4]), mask=lab == i))
    return out


def main():
    cfg_path, rd, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    cfg = json.load(open(cfg_path))
    ref, cl, nrm, dep, cam, (W, H) = load(cfg, rd)
    rdash, wheel, ign, bez = ref_masks(cfg, (W, H))
    model_body = cl["face"] | cl["hood"] | cl["chin"] | cl["roll"] | cl["under"] | cl["plate"] | cl["piping"]
    model_all = model_body | cl["teeth"] | cl["picture"] | cl["bezel"]
    rep = dict(camera=dict(eye_mm=[round(v) for v in cam["eye"]], focal_px=round(cam["f_px"]), fit_rms_px=round(cam["rms_px"], 2)),
               misses=[])
    grey = cv2.cvtColor(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)

    # ---- 0: plain overlays
    flat = np.zeros_like(ref)
    names = list(PAL)
    for n in names:
        flat[cl[n]] = PAL[n][::-1]
    cv2.imwrite(os.path.join(out, "0_overlay_test_colours.jpg"), cv2.addWeighted(ref, 0.5, flat, 0.5, 0))
    cv2.imwrite(os.path.join(out, "0_test_colours.png"), flat)

    # ---- 1: outline
    o = cfg["dash_outline_px"]
    def col_y(poly, x):
        p = np.array(poly, float); p = p[np.argsort(p[:, 0])]
        return np.interp(x, p[:, 0], p[:, 1], left=np.nan, right=np.nan)
    top_rows, bot_rows = [], []
    img1 = grey // 2
    img1[model_body] = (img1[model_body] * 0.5 + np.array([120, 60, 0])).astype(np.uint8)
    for x in range(0, W, 4):
        colm = np.nonzero(model_body[:, x])[0]
        ty, by = col_y(o["top"], x), col_y(o["bottom"], x)
        if len(colm) == 0:
            continue
        for ry, my, rows, nm in ((ty, colm.min(), top_rows, "top"), (by, colm.max(), bot_rows, "bottom")):
            if np.isnan(ry) or wheel[int(np.clip(ry, 0, H - 1)), x] or ign[int(np.clip(ry, 0, H - 1)), x] and nm == "bottom":
                continue
            rows.append((x, ry, my, (my - ry) * mm_per_px(dep, cam, x, my)))
    cv2.polylines(img1, [P(o["top"] + o["right"][1:] + o["bottom"][1:])], False, (0, 255, 255), 2)
    cnts, _ = cv2.findContours(model_body.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(img1, cnts, -1, (40, 160, 255), 2)
    # right end: furthest-right model pixel between the passenger ring's rows vs the traced end
    ry0, ry1 = 330, 560
    rx_ref = max(p[0] for p in o["right"])
    xs = [np.nonzero(model_body[y])[0].max() for y in range(ry0, ry1) if model_body[y].any()]
    rx_mod = float(np.median(xs)) if xs else np.nan
    for nm, rows, where in (("top edge of the dash", top_rows, "x"), ("bottom edge of the dash", bot_rows, "x")):
        a = np.array(rows)
        if not len(a):
            continue
        for lo, hi, part in ((0, 560, "driver's side"), (560, 1000, "middle"), (1000, W, "passenger side")):
            k = (a[:, 0] >= lo) & (a[:, 0] < hi)
            if k.sum() < 3:
                continue
            px = float(np.median(a[k, 2] - a[k, 1])); mm = float(np.median(a[k, 3]))
            rep["misses"].append(dict(check="outline", what=f"{nm}, {part}", px=round(px), mm=round(mm),
                                      say=("model sits higher" if px < 0 else "model sits lower") + f" by ~{abs(round(px))} px"))
            xm = int(np.median(a[k, 0])); ym = int(np.median(a[k, 1]))
            cv2.putText(img1, f"{px:+.0f}px", (xm - 30, int(ym) + (-12 if nm.startswith('top') else 28)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    if not np.isnan(rx_mod):
        px = rx_mod - rx_ref
        rep["misses"].append(dict(check="outline", what="passenger end of the dash", px=round(px),
                                  mm=round(px * mm_per_px(dep, cam, rx_mod, 450)),
                                  say=("model ends further right" if px > 0 else "model ends short") + f" by ~{abs(round(px))} px"))
    inter = (rdash & model_body & ~ign).sum(); uni = ((rdash | model_body) & ~ign).sum()
    rep["outline_iou"] = round(float(inter / uni), 3)
    cv2.putText(img1, "yellow = photo's dash outline   orange = model outline   (blue fill = model)", (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.imwrite(os.path.join(out, "1_outline.jpg"), img1)

    # ---- 4 first (rings are needed to mask the claw rips out of the red lines)
    red = red_of(ref)
    rings = {}
    img4 = grey // 2
    for side, g in cfg["speaker_rings_guess_px"].items():
        e_ref = fit_ring(red & ~wheel & rdash, g)
        pl = cl["plate"].copy()
        if side == "passenger":
            pl[:, : W // 2] = False
        else:
            pl[:, W // 2:] = False
        cs, _ = cv2.findContours(pl.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        e_mod = None
        if cs:
            c = max(cs, key=cv2.contourArea)
            ep = cv2.fitEllipse(c)
            (ex, ey), (a, b), ang = ep
            gm = dict(centre=[ex, ey], radii=[a / 2 * 1.08, b / 2 * 1.08])
            e_mod = fit_ring(cl["piping"], gm, (0.9, 1.3)) or ep
        rings[side] = (e_ref, e_mod)
        if e_ref is not None:
            cv2.ellipse(img4, e_ref, (0, 255, 255), 3)
        if e_mod is not None:
            cv2.ellipse(img4, e_mod, (40, 160, 255), 3)
        if e_ref is not None and e_mod is not None:
            (rx_, ry_), (ra, rb), _ = e_ref; (mx_, my_), (ma, mb), _ = e_mod
            k = mm_per_px(dep, cam, mx_, my_)
            dx, dy = mx_ - rx_, my_ - ry_
            dsz = (np.sqrt(ma * mb) - np.sqrt(ra * rb)) / 2
            cv2.arrowedLine(img4, (int(rx_), int(ry_)), (int(mx_), int(my_)), (255, 255, 255), 2, tipLength=0.2)
            rep["misses"].append(dict(check="speakers", what=f"{side} speaker ring centre", px=round(float(np.hypot(dx, dy))),
                                      mm=round(float(np.hypot(dx, dy) * k)),
                                      say=f"model ring is {abs(dx):.0f} px {'right' if dx > 0 else 'left'} and {abs(dy):.0f} px {'low' if dy > 0 else 'high'}"))
            rep["misses"].append(dict(check="speakers", what=f"{side} speaker ring size", px=round(float(abs(dsz))), mm=round(float(abs(dsz) * k)),
                                      say=f"model ring radius is {abs(dsz):.0f} px {'bigger' if dsz > 0 else 'smaller'} ({np.sqrt(ma*mb)/2:.0f} vs {np.sqrt(ra*rb)/2:.0f} px)"))
    cv2.putText(img4, "speaker rings: yellow = photo, orange = model, arrow photo -> model", (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.imwrite(os.path.join(out, "4_speakers.jpg"), img4)

    # ---- 3: spikes (teeth)
    plates_ref = np.zeros((H, W), np.uint8)
    for side, (e_ref, e_mod) in rings.items():
        if e_ref is not None:
            (x, y), (a, b), ang = e_ref
            cv2.ellipse(plates_ref, ((x, y), (a * 1.12, b * 1.12), ang), 1, -1)
    plates_ref = plates_ref.astype(bool)
    plates_in = cv2.erode(plates_ref.astype(np.uint8), np.ones((41, 41), np.uint8)).astype(bool)
    o_top = np.array(o["top"], float)
    yy = np.arange(H)[:, None]; topy = np.interp(np.arange(W), o_top[:, 0], o_top[:, 1])[None, :]
    zone = (yy > topy + 40) & (yy < topy + 190) & rdash & ~ign & ~plates_ref & ~bez
    rt = cv2.morphologyEx((red_of(ref, True) & zone).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    rt = cv2.morphologyEx(rt, cv2.MORPH_OPEN, np.ones((4, 4), np.uint8))
    tref = [b for b in blobs(rt, 50) if 10 <= b["h"] <= 80 and 8 <= b["w"] <= 45 and b["h"] >= 0.6 * b["w"] and b["h"] <= 4 * b["w"]]
    tmod = [b for b in blobs(cl["teeth"], 30)]
    # spikes the photo can't show (behind the wheel) are not counted against the model
    tmod_vis = [b for b in tmod if not wheel[min(H - 1, b["base_y"]), min(W - 1, b["tip"][0])] and 0 <= b["tip"][0] < W]
    img3 = grey // 2
    for b in tref:
        img3[b["mask"]] = (0, 255, 255)
    for b in tmod:
        img3[b["mask"]] = (img3[b["mask"]] * 0.3 + np.array([40, 160, 255]) * 0.7).astype(np.uint8)
    if tref and tmod_vis:
        A = np.array([b["tip"] for b in tref], float); B = np.array([b["tip"] for b in tmod_vis], float)
        D = np.linalg.norm(A[:, None] - B[None], axis=-1)
        r_i, c_i = linear_sum_assignment(D)
        dd = []
        for i, j in zip(r_i, c_i):
            cv2.line(img3, tuple(map(int, A[i])), tuple(map(int, B[j])), (255, 255, 255), 2)
            dd.append((D[i, j], B[j][1] - A[i][1], tmod_vis[j]["h"] - tref[i]["h"], A[i][0]))
        dd = np.array(dd)
        for lo, hi, part in ((0, 640, "driver's side"), (640, W, "passenger side")):
            k = (dd[:, 3] >= lo) & (dd[:, 3] < hi)
            nr = sum(1 for b in tref if lo <= b["tip"][0] < hi); nm_ = sum(1 for b in tmod_vis if lo <= b["tip"][0] < hi)
            if k.sum():
                mmk = mm_per_px(dep, cam, int((lo + min(hi, W)) / 2), int(np.median(A[:, 1])))
                rep["misses"].append(dict(check="spikes", what=f"spike tips, {part}", px=round(float(np.median(dd[k, 0]))),
                                          mm=round(float(np.median(dd[k, 0]) * mmk)),
                                          say=f"photo shows {nr} spikes, model {nm_} in view; model tips sit {abs(np.median(dd[k,1])):.0f} px "
                                              f"{'higher' if np.median(dd[k,1]) < 0 else 'lower'}; model spikes {abs(np.median(dd[k,2])):.0f} px "
                                              f"{'taller' if np.median(dd[k,2]) > 0 else 'shorter'} (photo {np.median([b['h'] for b in tref if lo <= b['tip'][0] < hi]):.0f} px tall)"))
    cv2.putText(img3, "spikes: yellow = photo, orange = model, lines pair them up", (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.imwrite(os.path.join(out, "3_spikes.jpg"), img3)
    rep["spikes"] = dict(photo=len(tref), model_in_view=len(tmod_vis), model_total=len(tmod))

    # ---- 2: red lines
    teeth_ref = np.zeros((H, W), bool)
    for b in tref:
        teeth_ref |= b["mask"]
    teeth_ref = cv2.dilate(teeth_ref.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    near_dash = cv2.dilate((rdash | model_body).astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
    rline = red & near_dash & ~ign & ~bez & ~plates_in & ~teeth_ref
    rline = cv2.morphologyEx(rline.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(rline, 8)
    keep = np.zeros(n, bool); keep[1:] = st[1:, 4] >= 25
    rline = keep[lab]
    mline = cl["piping"] & ~ign
    rs, ms = skeletonize(rline), skeletonize(mline)
    d_to_m, lab_m = cv2.distanceTransformWithLabels((~ms).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    zy, zx = np.nonzero(ms)                      # label k (1-based) = k-th zero pixel in row-major order
    near_xy = np.zeros((lab_m.max() + 1, 2)); near_xy[1:len(zx) + 1] = np.column_stack([zx, zy])
    d_to_r = cv2.distanceTransform((~rs).astype(np.uint8), cv2.DIST_L2, 5)
    img2 = (grey * 0.35).astype(np.uint8)
    img2[model_body & ~ign] = (img2[model_body & ~ign] * 0.6 + 30).astype(np.uint8)
    img2[ign] = (img2[ign] * 0.4).astype(np.uint8)
    seg = cfg["line_segments_px"]
    segname = np.full((H, W), "", object)
    for nm, boxes in reversed([(k, v) for k, v in seg.items() if not k.startswith("_")]):
        for x0, y0, x1, y1 in boxes:
            segname[y0:y1, x0:x1] = nm
    ys, xs = np.nonzero(rs)
    dv = d_to_m[ys, xs]
    th = np.ones((3, 3), np.uint8)
    for col, k in ((GREEN, dv <= NEAR), (YELLOW, (dv > NEAR) & (dv <= FAR)), (RED, dv > FAR)):
        m = np.zeros((H, W), np.uint8); m[ys[k], xs[k]] = 1
        img2[cv2.dilate(m, th, iterations=2) > 0] = col
    ye, xe = np.nonzero(ms & (d_to_r > FAR))
    m = np.zeros((H, W), np.uint8); m[ye, xe] = 1
    img2[(cv2.dilate(m, th, iterations=1) > 0) & ~(img2 == np.array(RED)).all(-1)] = BLUE
    lines = {}
    # photo line pixels and the nearest model piping pixel to each, per segment (for lines_mm.py)
    nxy = near_xy[lab_m[ys, xs]]
    np.savez_compressed(os.path.join(out, "_line_pairs.npz"), xs=xs, ys=ys, nx=nxy[:, 0], ny=nxy[:, 1], d=dv,
                        seg=np.array([str(q) for q in segname[ys, xs]]))
    for nm in [k for k in seg if not k.startswith("_")]:
        k = segname[ys, xs] == nm
        ke = segname[ye, xe] == nm
        if k.sum() < 10:
            continue
        v = dv[k]
        mmk = mm_per_px(dep, cam, int(np.median(xs[k])), int(np.median(ys[k])))
        vec = near_xy[lab_m[ys[k], xs[k]]] - np.column_stack([xs[k], ys[k]])
        mdx, mdy = np.median(vec[:, 0]), np.median(vec[:, 1])
        lines_dir = f"model's line runs {abs(mdx):.0f} px {'right' if mdx > 0 else 'left'} and {abs(mdy):.0f} px {'lower' if mdy > 0 else 'higher'} (median)"
        lines[nm] = dict(direction=lines_dir, photo_px=int(k.sum()), median_px=round(float(np.median(v)), 1), p90_px=round(float(np.percentile(v, 90)), 1),
                         within_10px=round(float((v <= NEAR).mean()) * 100), missed_25px=round(float((v > FAR).mean()) * 100),
                         model_extra_px=int(ke.sum()), mm_per_px=round(mmk, 2))
        rep["misses"].append(dict(check="red lines", what=nm, px=round(float(np.median(v))), mm=round(float(np.median(v) * mmk)),
                                  say=f"{lines_dir}; {lines[nm]['within_10px']}% of the photo's line has the model's line within 10 px, "
                                      f"{lines[nm]['missed_25px']}% is more than 25 px off; worst 10% are {lines[nm]['p90_px']:.0f}+ px off"))
    allv = dv
    rep["red_lines_all"] = dict(within_10px=round(float((allv <= NEAR).mean()) * 100), within_25px=round(float((allv <= FAR).mean()) * 100),
                                median_px=round(float(np.median(allv)), 1))
    rep["red_lines"] = lines
    for nm, boxes in seg.items():
        if nm.startswith("_") or nm not in lines:
            continue
        x0, y0, x1, y1 = boxes[0]
        cv2.rectangle(img2, (x0, y0), (x1, y1), (90, 90, 90), 1)
        cv2.putText(img2, f"{lines[nm]['median_px']:.0f}px", (x0 + 4, y0 + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (220, 220, 220), 1)
    cv2.putText(img2, "photo's red lines: green = model line within 10 px, yellow = 10-25 px, red = missed (25+ px); blue = model line not in the photo",
                (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.imwrite(os.path.join(out, "2_red_lines_heat.jpg"), img2)

    # ---- 5: shape, by shading
    lum = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY).astype(np.float32)
    region = rdash & model_body & ~ign & ~bez & ~plates_ref & ~teeth_ref & ~cl["plate"] & ~cl["piping"] & ~rline.astype(bool)
    region = cv2.erode(region.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    sig = 7
    wts = cv2.GaussianBlur(region.astype(np.float32), (0, 0), sig) + 1e-6
    def blur(a):
        return cv2.GaussianBlur(a * region, (0, 0), sig) / wts
    lb = blur(lum)
    nb = np.stack([blur(nrm[..., i]) for i in range(3)], -1)
    nb /= np.linalg.norm(nb, axis=-1, keepdims=True) + 1e-6
    best = None
    sel = region & (np.indices((H, W)).sum(0) % 3 == 0)
    for az in np.radians(np.arange(-180, 180, 10)):
        for el in np.radians(np.arange(-30, 90, 10)):
            L = np.array([np.cos(el) * np.sin(az), np.sin(el), np.cos(el) * np.cos(az)])
            s = np.clip(nb[sel] @ L, 0, None)
            if s.std() < 1e-4:
                continue
            r = np.corrcoef(s, lb[sel])[0, 1]
            if best is None or r > best[0]:
                best = (r, L)
    r, L = best
    shade = np.clip(nb @ L, 0, None)
    A = np.column_stack([shade[sel], np.ones(sel.sum())])
    coef, *_ = np.linalg.lstsq(A, lb[sel], rcond=None)
    pred = coef[0] * shade + coef[1]
    resid = (lb - pred)
    sd = resid[region].std()
    z = np.clip(resid / (2.5 * sd), -1, 1)
    img5 = (grey * 0.45).astype(np.uint8)
    hot = np.zeros_like(ref)
    hot[..., 2] = (np.clip(z, 0, 1) * 255).astype(np.uint8)          # photo brighter than the model's surface would be: red
    hot[..., 0] = (np.clip(-z, 0, 1) * 255).astype(np.uint8)         # photo darker: blue
    img5[region] = (img5[region] * 0.35 + hot[region] * 0.9).clip(0, 255).astype(np.uint8)
    cv2.putText(img5, f"shape check: model lit from the best-fit light (fit r = {r:.2f}). red = photo brighter than the model's slope gives,",
                (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.putText(img5, "blue = photo darker. Big patches = the surface faces a different way there (wrong slope / missing bulge).",
                (14, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.imwrite(os.path.join(out, "5_shape_shading_heat.jpg"), img5)
    lit = (np.clip(pred, 0, 255)).astype(np.uint8)
    lit_img = cv2.cvtColor(lit, cv2.COLOR_GRAY2BGR); lit_img[~model_all] = 0
    cv2.imwrite(os.path.join(out, "5_model_lit_like_photo.jpg"), lit_img)
    rep["shape_fit_r"] = round(float(r), 3)
    np.save(os.path.join(out, "_shade_resid.npy"), np.where(region, z, np.nan).astype(np.float16))

    # ---- 6: shape lines (hood edges, bulge under the screen): photo traced by eye vs the model's folds.
    # Run on the dash sculpted WITHOUT leather grain (normals_plain.png, render.py SHAPE_ONLY=1 PLY_DIR=...),
    # so only real folds bend the surface. For every traced point, look along the line's normal (+-70 px) for the
    # nearest clear bend (a peak at least 40% of the strongest in the window) and report the signed offset to it (+ = outwards/down of the traced edge, see 'say').
    npath = os.path.join(rd, "normals_plain.png")
    plain = os.path.exists(npath)
    n6 = cv2.cvtColor(cv2.imread(npath, cv2.IMREAD_UNCHANGED), cv2.COLOR_BGR2RGB).astype(np.float32) / 65535.0 * 2 - 1 if plain else nrm
    sig6 = 4 if plain else 12
    nb6 = np.stack([cv2.GaussianBlur(n6[..., i], (0, 0), sig6) for i in range(3)], -1)
    g6 = sum(np.hypot(cv2.Sobel(nb6[..., i], cv2.CV_32F, 1, 0), cv2.Sobel(nb6[..., i], cv2.CV_32F, 0, 1)) for i in range(3))
    body6 = cv2.erode(model_body.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    g6[~body6] = 0
    g6[cv2.dilate((cl["picture"] | cl["bezel"]).astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)] = 0
    # the screen hollow and its lip (inside the red line round the screen) are not the surround's outer fold:
    # blank the convex hull of the model's piping round the screen, plus the piping itself
    py_, px_ = np.nonzero(cl["piping"])
    bx = np.int32(cfg["bezel_px"]); x0b, y0b = bx.min(0) - 80; x1b, y1b = bx.max(0) + [80, 10]
    kk = (px_ > x0b) & (px_ < x1b) & (py_ > y0b) & (py_ < y1b)
    if kk.sum() > 10:
        hull = cv2.convexHull(np.column_stack([px_[kk], py_[kk]]).astype(np.int32))
        hm_ = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(hm_, hull, 1)
        g6[cv2.dilate(hm_, np.ones((13, 13), np.uint8)).astype(bool)] = 0
    g6[cv2.dilate(cl["piping"].astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)] = 0
    img6 = (grey * 0.5).astype(np.uint8)
    rv = (g6 / (np.percentile(g6[body6], 99) + 1e-9)).clip(0, 1)
    img6[body6] = (img6[body6] * 0.5 + (rv[body6, None] * np.array([40, 160, 255]) * 0.9)).clip(0, 255).astype(np.uint8)
    shape = {}
    SEARCH = 70
    for nm, pts in cfg["shape_lines_px"].items():
        if nm.startswith("_"):
            continue
        pts = np.array(pts, float)
        seglen = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        tt = np.arange(0, seglen[-1], 3.0)
        xy = np.column_stack([np.interp(tt, seglen, pts[:, 0]), np.interp(tt, seglen, pts[:, 1])])
        tang = np.gradient(xy, axis=0); tang /= np.linalg.norm(tang, axis=1, keepdims=True) + 1e-9
        nrm2 = np.column_stack([-tang[:, 1], tang[:, 0]])
        offs = []
        for (x, y), nv in zip(xy, nrm2):
            ss = np.arange(-SEARCH, SEARCH + 1)
            qx = np.clip((x + ss * nv[0]).astype(int), 0, W - 1); qy = np.clip((y + ss * nv[1]).astype(int), 0, H - 1)
            prof = g6[qy, qx]
            if prof.max() <= 0.15 * np.percentile(g6[body6], 99):
                offs.append(np.nan); continue
            # nearest clear fold, not the strongest: a far, sharper fold (deck edge, spike lip) must not win
            pk = np.nonzero((prof[1:-1] >= prof[:-2]) & (prof[1:-1] >= prof[2:]) & (prof[1:-1] >= 0.4 * prof.max()))[0] + 1
            i = int(pk[np.argmin(np.abs(ss[pk]))]) if len(pk) else int(np.argmax(prof))
            offs.append(float(ss[i]))
            cv2.circle(img6, (int(qx[i]), int(qy[i])), 2, (255, 255, 255), -1)
        offs = np.array(offs)
        okk = np.isfinite(offs)
        for (x, y), o_ in zip(xy.astype(int), offs):
            col = (90, 90, 90) if not np.isfinite(o_) else GREEN if abs(o_) <= NEAR else YELLOW if abs(o_) <= FAR else RED
            cv2.circle(img6, (int(x), int(y)), 3, col, -1)
        if okk.sum() < 5:
            continue
        med = float(np.median(offs[okk])); mabs = float(np.median(np.abs(offs[okk])))
        mnv = np.median(nrm2, 0)
        dirw = ("lower" if mnv[1] * med > 0 else "higher") if abs(mnv[1]) > abs(mnv[0]) else ("right" if mnv[0] * med > 0 else "left")
        mmk = mm_per_px(dep, cam, int(np.median(xy[:, 0])), int(np.median(xy[:, 1])))
        shape[nm] = dict(median_abs_px=round(mabs, 1), median_signed_px=round(med, 1), within_10px=round(float((np.abs(offs[okk]) <= NEAR).mean()) * 100),
                         found=round(float(okk.mean()) * 100))
        rep["misses"].append(dict(check="shape lines", what=nm, px=round(mabs), mm=round(mabs * mmk),
                                  say=f"model's fold sits {abs(med):.0f} px {dirw} (median); {shape[nm]['within_10px']}% within 10 px; fold found on {shape[nm]['found']}% of the edge"))
        cv2.putText(img6, f"{med:+.0f}px", (int(xy[len(xy) // 2, 0]) + 6, int(xy[len(xy) // 2, 1]) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
    cv2.putText(img6, "shape edges traced off the photo (dots: green = model fold within 10 px, yellow 10-25, red 25+, grey none found);",
                (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.putText(img6, ("orange = where the model's surface bends, on the dash sculpted WITHOUT grain; white dots = the fold each point locked onto"
                       if plain else "orange = model creases (WITH grain: rough, rerun render.py SHAPE_ONLY=1 with a --plain sculpt)"),
                (14, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.imwrite(os.path.join(out, "6_shape_lines.jpg"), img6)
    rep["shape_lines"] = shape
    rep["shape_lines_on_plain_sculpt"] = plain

    # rank: biggest miss in mm first
    rep["misses"].sort(key=lambda m: -abs(m["mm"]))
    json.dump(rep, open(os.path.join(out, "report.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k != "misses"}, indent=1))
    for m in rep["misses"]:
        print(f"{m['mm']:>5} mm {m['px']:>4} px  {m['check']:<10} {m['what']:<45} {m['say']}")


if __name__ == "__main__":
    main()
