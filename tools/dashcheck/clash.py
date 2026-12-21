"""Flag car parts that poke into the sculpted dash.

    python tools/dashcheck/clash.py OUTDIR [RENDERDIR]

Samples the surface of every part of dash/web/model/data/teryx-parts.glb (except the stock dash bits the
printed dash replaces) and tests each point against the sculpt's own distance field (rex_sculpt.field,
d < 0 inside the dash). Points in the outer 6 mm are in the printed skin (a real clash: the part shows
through or the skin can't be printed there); deeper points are inside the hollow behind the skin (fine for
a hollow print if the part has room, listed so it can be looked at). With RENDERDIR, the skin clashes are
also drawn over the photo view.
"""
import json, os, sys
import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "cad", "dash"))
import rex_sculpt as rx  # noqa: E402

REPLACED = {"Body_Dash", "Body_DashCubby", "Body_GaugePod", "Body_GaugeScreen", "Body_DashIgnition",
            "Body_DashSwitches", "Body_DashKnob", "Screen", "PiBox", "ControlBox"}
SKIN = 6.0


def main():
    out = sys.argv[1]
    rd = sys.argv[2] if len(sys.argv) > 2 else None
    os.makedirs(out, exist_ok=True)
    sc = trimesh.load(os.path.join(ROOT, "dash", "web", "model", "data", "teryx-parts.glb"))
    lo, hi = np.array([300.0, 650, -650]), np.array([700.0, 1250, 650])      # around the dash, mm
    res, hits = {}, []
    for name, geom in sc.geometry.items():
        pass
    for node in sc.graph.nodes_geometry:
        T, gname = sc.graph[node]
        part = node.split(".")[0]
        if part in REPLACED:
            continue
        m = sc.geometry[gname].copy(); m.apply_transform(T)
        V = np.asarray(m.vertices) * 1000.0                 # glTF metres, same axes as the model frame
        if not ((V.max(0) > lo).all() and (V.min(0) < hi).all()):
            continue
        n = int(min(200000, max(2000, m.area * 1e6 / 4.0)))      # ~1 point per 4 mm^2
        P, _ = trimesh.sample.sample_surface(m, n, seed=1)
        P = np.vstack([np.asarray(P) * 1000.0, V])
        k = ((P > lo) & (P < hi)).all(1)
        P = P[k]
        if not len(P):
            continue
        d = np.concatenate([rx.field(*P[i:i + 200000].T)[0] for i in range(0, len(P), 200000)])
        skin = (d < 0) & (d > -SKIN); deep = d <= -SKIN
        if skin.any() or deep.any():
            res[part] = dict(points_in_skin=int(skin.sum()), points_in_hollow=int(deep.sum()),
                             deepest_mm=round(float(-d.min()), 1),
                             skin_box_mm=[np.round(P[skin].min(0)).tolist(), np.round(P[skin].max(0)).tolist()] if skin.any() else None)
            hits.append(P[skin])
    json.dump(res, open(os.path.join(out, "clash.json"), "w"), indent=1)
    for k, v in sorted(res.items(), key=lambda kv: -kv[1]["points_in_skin"]):
        print(f"{k:<24} skin {v['points_in_skin']:>7}  hollow {v['points_in_hollow']:>7}  deepest {v['deepest_mm']} mm  {v['skin_box_mm']}")
    if rd and hits:
        import cv2
        cam = json.load(open(os.path.join(rd, "cam.json")))
        cfg = json.load(open(os.path.join(HERE, "reference.json")))
        R, t, f = np.array(cam["R"]), np.array(cam["t"]), cam["f_px"]
        W, H = cam["size"]
        Q = np.vstack(hits) @ R.T + t
        uv = (Q[:, :2] / Q[:, 2:3]) * f + np.array([W / 2, H / 2])
        img = cv2.imread(cfg["image"]) // 2
        for x, y in uv.astype(int):
            if 0 <= x < W and 0 <= y < H:
                img[y, x] = (255, 0, 255)
        cv2.putText(img, "magenta = car parts inside the dash's printed skin (not hidden by anything; may be behind the dash's face)",
                    (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.imwrite(os.path.join(out, "9_clash.jpg"), img)


if __name__ == "__main__":
    main()
