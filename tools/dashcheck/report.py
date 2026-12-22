"""Zoomed side-by-sides and the written report for a dashcheck run.

    python tools/dashcheck/report.py tools/dashcheck/reference.json RENDERDIR OUTDIR [label]
"""
import json, os, sys
import numpy as np
import cv2

ZOOMS = {
    "screen_and_hood": (540, 230, 1120, 690),
    "under_the_screen": (600, 500, 1140, 760),
    "passenger_corner": (980, 190, 1420, 680),
    "drivers_side": (0, 180, 700, 960),
}


def clahe(g):
    return cv2.createCLAHE(clipLimit=3.0, tileGridSize=(4, 4)).apply(cv2.GaussianBlur(g, (0, 0), 2.5))


def label(img, text):
    cv2.rectangle(img, (0, 0), (img.shape[1], 30), (0, 0, 0), -1)
    cv2.putText(img, text, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
    return img


def main():
    cfg_path, rd, out = sys.argv[1:4]
    tag = sys.argv[4] if len(sys.argv) > 4 else ""
    cfg = json.load(open(cfg_path))
    ref = cv2.imread(cfg["image"])
    flat = cv2.imread(os.path.join(out, "0_test_colours.png"))
    clay = cv2.imread(os.path.join(rd, "clay.png"))
    pg, cg = clahe(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY)), clahe(cv2.cvtColor(clay, cv2.COLOR_BGR2GRAY))
    shp = cv2.imread(os.path.join(out, "6_shape_lines.jpg"))
    for nm, (x0, y0, x1, y1) in ZOOMS.items():
        tiles = [label(ref[y0:y1, x0:x1].copy(), "photo"),
                 label(cv2.addWeighted(ref, 0.5, flat, 0.5, 0)[y0:y1, x0:x1].copy(), "model (test colours) over the photo"),
                 label(cv2.cvtColor(pg[y0:y1, x0:x1], cv2.COLOR_GRAY2BGR), "photo, shapes boosted"),
                 label(cv2.cvtColor(cg[y0:y1, x0:x1], cv2.COLOR_GRAY2BGR), "model, same view, plain grey, same boost")]
        if nm in ("screen_and_hood", "under_the_screen"):
            tiles = tiles[:2] + [label(shp[y0:y1, x0:x1].copy(), "photo's shape edges vs model creases")] + tiles[2:]
        row1 = np.hstack(tiles[:2]); rest = tiles[2:]
        row2 = np.hstack(rest[:2])
        sheet = np.vstack([row1, row2]) if len(rest) == 2 else np.vstack([np.hstack([tiles[0], tiles[1], tiles[2]]), np.hstack([rest[1], rest[2], np.zeros_like(tiles[0])])])
        cv2.imwrite(os.path.join(out, f"8_zoom_{nm}.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])
    # whole view for an overall-look read: photo over the plain grey model from the same camera
    cv2.imwrite(os.path.join(out, "11_look_whole.jpg"),
                np.vstack([label(ref.copy(), "photo"), label(clay.copy(), "model, same camera, plain grey (no leather colour or gloss)")]),
                [cv2.IMWRITE_JPEG_QUALITY, 85])
    rep = json.load(open(os.path.join(out, "report.json")))
    sec = json.load(open(os.path.join(out, "sections.json"))) if os.path.exists(os.path.join(out, "sections.json")) else {}
    L = [f"# Dash vs the armour photo: checker report {tag}".rstrip(), "",
         "Reference: `armour_driver.jpg` only. Camera solved from the screen picture's four corners alone "
         f"(eye {rep['camera']['eye_mm']} mm, focal {rep['camera']['focal_px']} px, corner fit {rep['camera']['fit_rms_px']} px). "
         "Nothing else is nudged to fit. mm are at the dash surface (render depth / focal).", "",
         "## Misses, biggest first", "", "| # | mm | px | check | what | detail |", "|---|---|---|---|---|---|"]
    for i, m in enumerate(rep["misses"], 1):
        L.append(f"| {i} | {abs(m['mm'])} | {abs(m['px'])} | {m['check']} | {m['what']} | {m['say']} |")
    L += ["", "## Totals", "",
          f"- Red lines: {rep['red_lines_all']['within_10px']}% of the photo's red line has the model's within 10 px, "
          f"{rep['red_lines_all']['within_25px']}% within 25 px (median {rep['red_lines_all']['median_px']} px).",
          f"- Outline overlap (IoU): {rep['outline_iou']}.",
          f"- Spikes: photo shows {rep['spikes']['photo']} clear of the wheel, model has {rep['spikes']['model_in_view']} in view ({rep['spikes']['model_total']} total).",
          f"- Shading fit r = {rep['shape_fit_r']} (low: the photo's light and dark come mostly from the scales, so the shading map is a rough guide only)."]
    if sec:
        L += ["", "## Cuts through the model (mm)", "", "```", json.dumps(sec, indent=1), "```"]
    dj = os.path.join(out, "depth.json")
    if os.path.exists(dj):
        dd = json.load(open(dj))
        L += ["", "## Depth and surface angle vs a 3D estimate of the photo (depth.py, MoGe)", "",
              f"MoGe's own focal length for the photo: {dd['moge_focal_px']} px (ours {dd['our_focal_px']}). Picture corners fit to {dd['corner_fit_mm']} mm.",
              "Trust near the screen; far from it the two cameras differ.", "",
              "| zone | photo mm in front of glass | model | model - photo | angle off | photo faces | model faces |", "|---|---|---|---|---|---|---|"]
        for k, v in dd["zones"].items():
            L.append(f"| {k} | {v['photo_mm']} | {v['model_mm']} | {v['model_minus_photo_mm']:+d} | {v['angle_off_deg']} deg | {v.get('photo_faces','')} | {v.get('model_faces','')} |")
    stp = os.path.join(out, "steps.json")
    if os.path.exists(stp):
        sj = json.load(open(stp))
        L += ["", f"## Hard steps the photo doesn't have (steps.py, over {sj['step_mm']:.0f} mm across {sj['gap_px']} px; 14_steps.jpg)", "",
              "| # | step mm | where (photo px box) | model proud mm | photo proud mm |", "|---|---|---|---|---|"]
        for k, c in enumerate(sj["clusters"][:12], 1):
            k = f"parked: {c['parked']}" if "parked" in c else k
            L.append(f"| {k} | {c['biggest_step_mm']:.0f} | {c['box_px']} | {c['model_proud_mm']} | {c['photo_proud_mm']} |")
    cl = os.path.join(out, "clash.json")
    if os.path.exists(cl):
        L += ["", "## Car parts inside the dash (clash.py)", "", "| part | points in or within 2.5 mm of the printed pieces (which) | in the 4 mm skin of the solid sculpt | in its hollow | deepest mm |", "|---|---|---|---|---|"]
        for k, v in sorted(json.load(open(cl)).items(), key=lambda kv: (-sum((kv[1].get("points_in_printed_pieces") or {}).values()), -kv[1]["points_in_skin"])):
            pp = v.get("points_in_printed_pieces")
            pps = "pieces not built" if pp is None else (f"{sum(pp.values())} ({', '.join(f'{a} {b}' for a, b in pp.items())})" if pp else "0")
            if v.get("unconfirmed"):
                k = f"{k} (unconfirmed: place is a guess, needs Sam's measurement)"
            L.append(f"| {k} | {pps} | {v['points_in_skin']} | {v['points_in_hollow']} | {v['deepest_mm']} |")
    open(os.path.join(out, "report.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
