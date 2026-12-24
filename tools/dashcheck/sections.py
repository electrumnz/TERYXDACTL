"""Cuts through the sculpted dash to show the shapes a photo can only hint at: the screen hood's side walls
and the bulge under the screen. Draws the model's profile in each cut, with the screen marked.

    python tools/dashcheck/sections.py OUTDIR
"""
import os, sys
import numpy as np
import cv2
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "cad", "dash"))
import rex_sculpt as rx  # noqa: E402


def cut(mesh, origin, normal):
    s = mesh.section(plane_origin=origin, plane_normal=normal)
    return [] if s is None else [np.asarray(p) for p in s.discrete]


def draw(paths, ax_u, ax_v, origin, title, marks, out, span=(-260, 260, -200, 200), scale=2.0):
    u0, u1, v0, v1 = span
    W, H = int((u1 - u0) * scale), int((v1 - v0) * scale)
    img = np.full((H + 60, W, 3), 245, np.uint8)
    def px(p):
        d = p - origin
        return np.column_stack([(d @ ax_u - u0) * scale, 60 + (v1 - d @ ax_v) * scale]).astype(np.int32)
    for g in range(int(u0 // 50) * 50, int(u1) + 1, 50):
        x = int((g - u0) * scale); cv2.line(img, (x, 60), (x, H + 60), (225, 225, 225), 1)
        cv2.putText(img, str(g), (x + 2, H + 55), 0, 0.4, (150, 150, 150), 1)
    for g in range(int(v0 // 50) * 50, int(v1) + 1, 50):
        y = int(60 + (v1 - g) * scale); cv2.line(img, (0, y), (W, y), (225, 225, 225), 1)
        cv2.putText(img, str(g), (2, y - 2), 0, 0.4, (150, 150, 150), 1)
    for p in paths:
        cv2.polylines(img, [px(p).reshape(-1, 1, 2)], False, (20, 20, 20), 2)
    for (a, b, col, lab) in marks:
        q = px(np.array([a, b]))
        cv2.line(img, tuple(q[0]), tuple(q[1]), col, 3)
        cv2.putText(img, lab, (q[1][0] + 4, q[1][1]), 0, 0.5, col, 1)
    cv2.putText(img, title, (8, 22), 0, 0.6, (0, 0, 0), 2)
    cv2.putText(img, "mm, cut through the model (black), orange = the screen", (8, 46), 0, 0.45, (60, 60, 60), 1)
    cv2.imwrite(out, img)


def rnd(x):
    """Round to whole mm; None (not found on this shape) instead of crashing on NaN."""
    x = float(x)
    return None if not np.isfinite(x) else round(x)


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    m = trimesh.load(os.path.join(ROOT, "cad", "dash", "out", "rex_body.ply"), process=False)
    c = np.asarray(rx.SCR_C, float)
    M, V = np.asarray(rx.SCR_M, float), np.asarray(rx.SCR_V, float)    # M: out of the glass towards the cab, V: up the glass
    Z = np.array([0, 0, 1.0])
    w, h = rx.SCR[0], rx.SCR[1]
    # 1. vertical cut through the screen centre (shows the scoop top, the screen and what is under it)
    paths = cut(m, c, Z)
    Pm = np.vstack(paths); dm = Pm - c
    kb = (dm @ V < -h / 2) & (dm @ V > -h / 2 - 90)
    bulge_mm = float((dm @ M)[kb].max()) if kb.any() else float("nan")
    marks = [(c - V * h / 2, c + V * h / 2, (0, 140, 255), "screen face")]
    draw(paths, -np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), c, "Up-down cut through the middle of the screen (right = cab side, left = towards the windscreen)",
         marks, os.path.join(out, "7_cut_screen_middle.png"), span=(-260, 200, -330, 200))
    # 2. cut along the screen's width at mid-height (the hood's two side walls)
    paths = cut(m, c, V)
    marks = [(c - Z * w / 2, c + Z * w / 2, (0, 140, 255), "screen")]
    draw(paths, Z, M, c, "Side-to-side cut at screen mid-height, looking down the glass (left = driver's side)",
         marks, os.path.join(out, "7_cut_hood_sides.png"), span=(-330, 330, -60, 160))
    res = {}
    P = np.vstack(paths); d = P - c
    uu, vv = d @ Z, d @ M
    for side, sgn in (("driver", -1), ("passenger", 1)):
        k = (sgn * uu > w / 2 + 10) & (sgn * uu < w / 2 + 160) & (vv > -15)
        if k.sum() < 10:
            continue
        a = np.column_stack([sgn * uu[k], vv[k]]); a = a[np.argsort(a[:, 0])]
        bins = np.arange(a[0, 0], a[-1, 0], 2.0)
        top = np.array([a[(a[:, 0] >= b) & (a[:, 0] < b + 2), 1].max() if ((a[:, 0] >= b) & (a[:, 0] < b + 2)).any() else np.nan for b in bins])
        ok = ~np.isnan(top); bins, top = bins[ok], top[ok]
        if len(top) < 16:
            continue
        i_pk = int(np.argmax(top)); outer = top[i_pk:]
        face = float(np.median(top[-15:]))
        drop = float(top[i_pk] - face)
        slope = np.degrees(np.arctan(np.max(-np.diff(outer) / 2.0))) if len(outer) > 2 else float("nan")
        run = float(bins[i_pk + int(np.argmax(outer < face + 3))] - bins[i_pk]) if (outer < face + 3).any() else float("nan")
        res[side] = dict(hood_height_above_face_mm=rnd(drop), steepest_outer_wall_deg=rnd(slope), outer_wall_run_mm=rnd(run))
    # 3. side-to-side cut 40 mm under the screen's bottom edge (the bulge under the screen)
    o = c - V * (h / 2 + 40)
    paths = cut(m, o, V)
    marks = [(o - Z * w / 2, o + Z * w / 2, (0, 140, 255), "under the screen")]
    draw(paths, Z, M, o, "Side-to-side cut 40 mm under the screen (how far the bulge stands out)",
         marks, os.path.join(out, "7_cut_under_screen.png"), span=(-330, 330, -60, 160))
    P = np.vstack(paths); d = P - o
    k = np.abs(d @ Z) < 100
    res["bulge_under_screen"] = dict(stands_out_from_screen_plane_mm=rnd(bulge_mm),
                                     _how="furthest the surface comes out past the glass's plane, in the 90 mm under the screen, middle cut")
    import json
    json.dump(res, open(os.path.join(out, "sections.json"), "w"), indent=1)
    print(res)


if __name__ == "__main__":
    main()
