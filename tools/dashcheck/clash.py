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
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "cad", "dash"))
import rex_sculpt as rx  # noqa: E402

REPLACED = {"Body_Dash", "Body_DashCubby", "Body_GaugePod", "Body_GaugeScreen", "Body_DashIgnition",
            "Body_DashSwitches", "Body_DashKnob", "Screen", "PiBox", "ControlBox"}
SKIN = 4.0      # printed skin thickness (rex_parts.py)
TOUCH = 2.5     # mm from a printed piece's surface that counts as in or touching its skin
PIECE_SKIP = ("stitch", "teeth", "tooth", "grille", "clamp", "wheel")


def guessed_parts():
    """Glb part names whose place is a guess in config/teryx-model.yaml (src: guess, or wired with one that is)."""
    import yaml
    cfg = yaml.safe_load(open(os.path.join(ROOT, "config", "teryx-model.yaml")))
    items = []
    def walk(o):
        if isinstance(o, dict):
            if "id" in o and isinstance(o["id"], str):
                items.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(cfg)
    wires = {i.get("wiring") for i in items if i.get("src") == "guess" and i.get("wiring")}
    ids = {i["id"] for i in items if i.get("src") == "guess" or (i.get("wiring") in wires and i.get("wiring"))}
    return {"".join(w.capitalize() for w in k.split("_")) for k in ids}


def main():
    out = sys.argv[1]
    rd = sys.argv[2] if len(sys.argv) > 2 else None
    os.makedirs(out, exist_ok=True)
    sc = trimesh.load(os.path.join(ROOT, "dash", "web", "model", "data", "teryx-parts.glb"))
    lo, hi = np.array([300.0, 650, -650]), np.array([700.0, 1250, 650])      # around the dash, mm
    res, hits = {}, []
    # the printed pieces themselves (cad/dash/out/parts/rex_*.stl, model frame) when rex_parts.py has been run:
    # these carry the cuts the sculpt field doesn't (cowl hollow COWL_KEEP, column tunnel, speaker boxes)
    pdir = os.path.join(ROOT, "cad", "dash", "out", "parts")
    pieces = {}
    if os.path.isdir(pdir):
        for fn in sorted(os.listdir(pdir)):
            if fn.startswith("rex_") and fn.endswith(".stl") and not any(k in fn for k in PIECE_SKIP):
                pm = trimesh.load(os.path.join(pdir, fn), process=False)
                V0 = np.asarray(pm.vertices)
                pieces[fn[4:-4]] = (cKDTree(V0), V0.min(0) - TOUCH, V0.max(0) + TOUCH)
        print("printed pieces:", ", ".join(pieces))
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
        inp = {}
        if pieces and (d < 2).any():
            Pc = P[d < 2]            # only points at or inside the sculpt's outer surface can be in a piece
            allin = np.zeros(len(Pc), bool)
            for pn, (tree, bl, bh) in pieces.items():
                kk = ((Pc > bl) & (Pc < bh)).all(1)
                if kk.any():
                    # the skin is a 4 mm shell meshed at ~1.25 mm, so a point inside it (or touching it) is within
                    # TOUCH of one of its surface vertices; the meshes are cut open, so no inside/outside test
                    ins = np.zeros(len(Pc), bool); ins[kk] = tree.query(Pc[kk], distance_upper_bound=TOUCH)[0] <= TOUCH
                    if ins.any():
                        inp[pn] = int(ins.sum()); allin |= ins
        if skin.any() or deep.any() or inp:
            res[part] = dict(points_in_skin=int(skin.sum()), points_in_hollow=int(deep.sum()),
                             deepest_mm=round(float(-d.min()), 1),
                             skin_box_mm=[np.round(P[skin].min(0)).tolist(), np.round(P[skin].max(0)).tolist()] if skin.any() else None)
            if pieces:
                res[part]["points_in_printed_pieces"] = inp
                res[part]["printed_box_mm"] = [np.round(Pc[allin].min(0)).tolist(), np.round(Pc[allin].max(0)).tolist()] if inp else None
                hits.append(Pc[allin])
            else:
                hits.append(P[skin])
    try:
        gp = guessed_parts()
    except Exception:
        gp = set()
    for k in res:
        if k in gp:
            res[k]["unconfirmed"] = "this part's place is a guess in config/teryx-model.yaml: needs Sam's measurement"
    json.dump(res, open(os.path.join(out, "clash.json"), "w"), indent=1)
    for k, v in sorted(res.items(), key=lambda kv: -kv[1]["points_in_skin"]):
        print(f"{k:<24} skin {v['points_in_skin']:>7}  hollow {v['points_in_hollow']:>7}  deepest {v['deepest_mm']} mm  {v['skin_box_mm']}"
              + (f"  in printed pieces {v['points_in_printed_pieces']} {v['printed_box_mm']}" if "points_in_printed_pieces" in v else ""))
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
        cv2.putText(img, "magenta = car parts in or touching (2.5 mm) the printed pieces" if pieces else "magenta = car parts inside the dash's skin (sculpt field; pieces not built)",
                    (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.imwrite(os.path.join(out, "9_clash.jpg"), img)


if __name__ == "__main__":
    main()
