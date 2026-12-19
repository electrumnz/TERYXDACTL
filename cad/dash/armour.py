"""Armour look for the printed dash (Sam's pick, 19 Dec 2026): the bolt-on parts, as real print solids.

Two colours off the AMS, no paint:
  * RED spike strips along the top deck of the four outer bays. Each spike is a curved tooth (like the Jaws teeth),
    with mixed heights, widths, lean and spacing so no two are alike (Sam: "too consistent"). Seeded, so it rebuilds
    the same every time.
  * BLACK speaker grille plates with three claw slashes and a field of small hex holes for the sound, sat in a
    RED rim that follows the skin round each speaker. Red speaker cloth goes behind the plate, so the slashes show red.
Scales on the skin stay a texture for now (Bambu Studio's surface texture or a later pass).

    python cad/dash/armour.py         # -> cad/dash/out/armour_*.stl + armour.json (needs trex_dash.py run first)
"""
import json, math, os, sys
import numpy as np
import manifold3d as mf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import trex_dash as td   # noqa: E402

OUT = td.OUT
SEED = {-1: 11, 1: 23}

# ---- spikes (mm, vehicle frame)
DECK_Y = 1140.0          # top of the outer bays' deck (outline(False))
RAIL = (380.0, 424.0, 7.0)   # rail x from, x to, thickness (sits 1 mm into the deck)
SPIKE_Z = (205.0, 560.0)     # where the spikes run, each side (none over the screen brow)
H_RANGE = (20.0, 50.0)       # tooth heights, inner small -> outer big, then shuffled about
LEAN_FWD = 0.45              # how far the tip sweeps forward, as a share of the height
M4_CLEAR = 4.5
EYE = (-300.0, 1620.0)       # GUESS: seated eye x, y (hip 860 + ~760); same both seats
BONNET_TIP = (1270.0, 870.0) # front of the bonnet's nose band (body model)
SIGHT_MARGIN = 25.0          # spike tips stay this far under the eye-to-bonnet-front line

# ---- grilles (speaker frame: mounting face z=0, out of the cone is -z)
GAP, PLATE_T = 3.0, 4.0      # our plate follows the Kenwood grille dome (27 proud) 3 mm in front, 4 mm thick
HOLE_FIELD_R = 100.0         # sound holes over the cone (cone 170 dia) and a bit more
RIM_R = (118.0, 138.0)       # red rim bore (Kenwood frame is 230 dia), outside
PLATE_R = 131.0              # black plate sits flush in the rim's front rebate, 4 M4 button heads at FIX_R
FIX_R = 124.0
HEX = (6.4, 7.6)             # hex hole across flats, pitch (1.2 mm webs)
CLAWS = [((-92, 78), (30, -96), 20), ((-50, 102), (78, -72), 24), ((-4, 114), (106, -38), 20)]   # start, end, max width


def _ring(c, a, b, n=18):
    """ellipse ring points round centre c in the x-z plane (a along z, b along x)"""
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.stack([c[0] + b * np.cos(t), np.full(n, c[1]), c[2] + a * np.sin(t)], 1)


def tooth(base, h, a, b, fwd, side_lean, n_seg=9):
    """Curved tooth standing up from base: hull of each pair of rings up the curve."""
    rings = []
    for k in range(n_seg + 1):
        t = k / n_seg
        c = np.array(base, float) + [fwd * h * t * t, h * t, side_lean * h * t * t]
        s = max((1 - t) ** 0.85, 0.06)
        rings.append(_ring(c, a * s, b * s))
    parts = [mf.Manifold.hull_points(np.vstack([rings[k], rings[k + 1]]).tolist()) for k in range(n_seg)]
    return mf.Manifold.batch_boolean(parts, mf.OpType.Add)


def sight_y(x):
    """height of the line from the eye to the bonnet's front edge at x: anything under it hides only bonnet"""
    return EYE[1] + (BONNET_TIP[1] - EYE[1]) * (x - EYE[0]) / (BONNET_TIP[0] - EYE[0])


def sight_cap(z):
    x_tip = 0.5 * (RAIL[0] + RAIL[1]) + LEAN_FWD * 1.3 * 60
    return sight_y(x_tip) - SIGHT_MARGIN - (DECK_Y + RAIL[2] - 2)


def spike_layout(side):
    rng = np.random.default_rng(SEED[side])
    z, out = SPIKE_Z[0] + 6, []
    i = 0
    while z < SPIKE_Z[1] - 8:
        u = (z - SPIKE_Z[0]) / (SPIKE_Z[1] - SPIKE_Z[0])          # 0 inner .. 1 outer
        h = H_RANGE[0] + (H_RANGE[1] - H_RANGE[0]) * (0.25 + 0.75 * u ** 0.8)
        h *= (1.18 if i % 2 == 0 else 0.78) * rng.uniform(0.85, 1.15)   # big/small like real teeth, then jitter
        if rng.random() < 0.15:
            h *= 0.6                                                     # the odd broken / young one
        h = min(h, sight_cap(z))
        a = max(7.5, 0.36 * h * rng.uniform(0.85, 1.2))                  # half length along the rail
        b = a * rng.uniform(0.6, 0.8)                                  # blade-flat across
        x = 0.5 * (RAIL[0] + RAIL[1]) + rng.uniform(-5, 5)
        out.append(dict(z=side * z, x=x, h=h, a=a, b=b, fwd=LEAN_FWD * rng.uniform(0.7, 1.3),
                        lean=side * rng.uniform(-0.12, 0.18)))
        z += a * 2 + rng.uniform(3, 12)
        i += 1
    return out


def spike_strips(side):
    """One red strip per outer bay (bay seams at |z| 352), rail + teeth + countersunk M4 holes."""
    spikes = spike_layout(side)
    strips = []
    for z0, z1 in ((SPIKE_Z[0], 352.0), (352.0, SPIKE_Z[1] + 6)):
        za, zb = sorted([side * (z0 + 2), side * (z1 - 2)])
        rail = mf.Manifold.cube([RAIL[1] - RAIL[0], RAIL[2], zb - za]).translate([RAIL[0], DECK_Y - 1, za])
        teeth = [tooth([s["x"], DECK_Y + RAIL[2] - 2, s["z"]], s["h"], s["a"], s["b"], s["fwd"], s["lean"])
                 for s in spikes if za + s["a"] < s["z"] < zb - s["a"]]
        strip = rail + mf.Manifold.batch_boolean(teeth, mf.OpType.Add) if teeth else rail
        for zz in np.linspace(za + 15, zb - 15, 3):
            hole = mf.Manifold.cylinder(40, M4_CLEAR / 2, M4_CLEAR / 2, 20).rotate([-90, 0, 0])
            strip = strip - hole.translate([RAIL[0] + 6, DECK_Y - 20, float(zz)])
        strips.append((f"spikes_{'L' if side < 0 else 'R'}{len(strips)}", strip, len(teeth)))
    return strips, spikes


def _slash(p0, p1, w, n=14):
    """Claw slash: thick in the middle, pointed at both ends, a slight curve."""
    p0, p1 = np.array(p0, float), np.array(p1, float)
    d = p1 - p0; L = np.linalg.norm(d); nrm = np.array([-d[1], d[0]]) / L
    disks = []
    for k in range(n + 1):
        t = k / n
        c = p0 + d * t + nrm * 10 * math.sin(math.pi * t)
        r = max(0.8, 0.5 * w * math.sin(math.pi * t) ** 0.7)
        disks.append(mf.Manifold.cylinder(80, r, r, 20).translate([c[0], c[1], -60]))
    return mf.Manifold.batch_boolean([mf.Manifold.batch_hull([disks[k], disks[k + 1]]) for k in range(n)], mf.OpType.Add)


def _dome(r, off):
    """Kenwood grille dome front (Z, negative = forward) at radius r, pushed forward by off."""
    return td.kw._grille_profile(min(r, td.kw.GRILLE_ID / 2)) - off


def grille(side):
    """Black domed plate (claw slashes + hex holes) and red rim, in the vehicle frame (plate also flat-ready)."""
    R, c = td.speaker_pose(side)
    mirror = -1 if side < 0 else 1        # slashes run the other way on the driver side
    claws = [((mirror * a[0], a[1]), (mirror * b[0], b[1]), w) for a, b, w in CLAWS]
    slash = mf.Manifold.batch_boolean([_slash(a, b, w) for a, b, w in claws], mf.OpType.Add)
    # the plate follows the Kenwood's own grille dome GAP mm in front of it, PLATE_T thick, flat past the dome
    rs = list(np.linspace(0, td.kw.GRILLE_ID / 2, 30)) + [PLATE_R]
    back = [(r, _dome(r, GAP)) for r in rs]
    front = [(r, _dome(r, GAP + PLATE_T)) for r in rs]
    dome = td.kw._revolve([(0.0, back[0][1])] + back + front[::-1])
    hexes = []
    f, p = HEX
    for i in range(-20, 21):
        for j in range(-20, 21):
            x, y = (i + 0.5 * (j % 2)) * p, j * p * math.sqrt(3) / 2
            if math.hypot(x, y) < HOLE_FIELD_R:
                hexes.append(mf.Manifold.cylinder(80, f / math.sqrt(3), f / math.sqrt(3), 6).translate([x, y, -60]))
    holes = mf.Manifold.batch_boolean(hexes, mf.OpType.Add)
    band = mf.Manifold.batch_boolean([_slash(a, b, w + 8) for a, b, w in claws], mf.OpType.Add)   # crisp edge round each slash
    cut = (holes - band) + slash
    disk = mf.Manifold.cylinder(80, HOLE_FIELD_R, HOLE_FIELD_R, 96).translate([0, 0, -60])
    open_area = (cut ^ disk).volume() / disk.volume()
    plate = dome - cut
    for k in range(4):     # 4 M4 button heads on r137 (look like rivets) into inserts in the rim's bosses
        ang = math.radians(45 + 90 * k)
        plate = plate - mf.Manifold.cylinder(40, 2.25, 2.25, 24).translate([FIX_R * math.cos(ang), FIX_R * math.sin(ang), -50])
    # rim: hollow red ring (3 mm walls) from the plate's flat edge back to the skin, front rebate for the plate,
    # solid bosses at the 4 inserts; whatever ends up inside the skin is cut off after placing
    zf = _dome(PLATE_R, GAP + PLATE_T)     # plate's flat front at the edge
    zb = _dome(PLATE_R, GAP)               # and its back
    L = 90.0
    outer = mf.Manifold.cylinder(L, RIM_R[1], RIM_R[1], 128).translate([0, 0, zf])
    bore = mf.Manifold.cylinder(L + 10, RIM_R[0], RIM_R[0], 128).translate([0, 0, zf - 5])
    core = mf.Manifold.cylinder(L, RIM_R[1] - 3, RIM_R[1] - 3, 128).translate([0, 0, zb + 3]) - \
        mf.Manifold.cylinder(L + 2, RIM_R[0] + 3, RIM_R[0] + 3, 128).translate([0, 0, zb + 2])
    bosses = [mf.Manifold.cylinder(L, 5.0, 5.0, 32).translate([FIX_R * math.cos(math.radians(45 + 90 * k)),
                                                             FIX_R * math.sin(math.radians(45 + 90 * k)), zb])
              for k in range(4)]
    ring = outer - bore - (core - mf.Manifold.batch_boolean(bosses, mf.OpType.Add))
    ring = ring - mf.Manifold.cylinder(PLATE_T + 1, PLATE_R + 0.3, PLATE_R + 0.3, 128).translate([0, 0, zf - 1])
    for k in range(4):
        ang = math.radians(45 + 90 * k)
        ring = ring - mf.Manifold.cylinder(td.M4_INSERT[1] + 1, td.M4_INSERT[0] / 2, td.M4_INSERT[0] / 2, 20) \
            .translate([FIX_R * math.cos(ang), FIX_R * math.sin(ang), zb])
    solid_plate = dome
    # clip plate and rim to the dash face's "shadow" (the speaker sits close to the outer corner, so a full
    # circle would hang out past the dash edge): the body swept 70 mm toward the seats along the speaker axis
    body = td.dash_body()
    fwd = R @ np.array([0.0, 0.0, -1.0])
    shadow = mf.Manifold.batch_boolean([body.translate((fwd * k).tolist()) for k in range(0, 71, 5)], mf.OpType.Add)
    # where the speaker sits recessed under the dash's hood, the plate stops at the skin (the hood is its frame there)
    hole = td.place(mf.Manifold.cylinder(400, RIM_R[0], RIM_R[0], 96).translate([0, 0, -200]), R, c)
    skin = body - hole
    plate_v = (td.place(plate, R, c) ^ shadow) - skin
    rim_v = (td.place(ring, R, c) ^ shadow) - body
    solid_plate = (td.place(solid_plate, R, c) ^ shadow) - skin
    plate = td.place(plate_v, R.T, -R.T @ c)          # back to the speaker frame for the flat print file
    cloth = td.kw._revolve([(0.0, _dome(0, GAP - 0.2))] + [(r, _dome(r, GAP - 0.2)) for r in rs[:-1]] +
                           [(r, _dome(r, GAP - 1.0)) for r in rs[:-1][::-1]])
    lite = (td.place(dome - slash, R, c) ^ shadow) - skin     # phone viewer: slashes only, no hex field (keeps the GLB small)
    td.to_tm(lite).export(os.path.join(OUT, f"armour_view_platelite_{'driver' if side < 0 else 'passenger'}.stl"))
    for nm_, m_ in (("plate", plate), ("cloth", cloth)):     # for the renders / viewer only
        td.to_tm(td.place(m_, R, c)).export(os.path.join(OUT, f"armour_view_{nm_}_{'driver' if side < 0 else 'passenger'}.stl"))
    return plate_v, rim_v, open_area, plate.translate([0, 0, -zb]), solid_plate


def main():
    os.makedirs(OUT, exist_ok=True)
    info = {"spikes": {}, "grilles": {}, "pieces": []}
    placed = {}
    for side, nm in ((-1, "driver"), (1, "passenger")):
        strips, spikes = spike_strips(side)
        hs = [s["h"] for s in spikes]
        info["spikes"][nm] = {"count": len(spikes), "height_mm": [round(min(hs)), round(max(hs))],
                              "tallest_tip_y": round(DECK_Y + RAIL[2] + max(hs))}
        for pn, strip, n in strips:
            info["pieces"].append((pn, strip, "red"))
        plate, rim, open_area, plate_flat, plate_solid = grille(side)
        spk = td.place(td.kw.envelope(), *td.speaker_pose(side))
        info["grilles"][nm] = {"open_area_pct": round(100 * open_area), "plate_vs_speaker_mm3": round((plate ^ spk).volume()),
                               "rim_vs_speaker_mm3": round((rim ^ spk).volume())}
        info["pieces"] += [(f"grille_plate_{nm}", plate_flat, "black"), (f"grille_rim_{nm}", rim, "red")]
        placed[nm] = (plate_solid, rim, strips)
    parts = td.load_parts()
    ctx = {}
    for n in ("Body_WindscreenLower", "Body_WindscreenGlass", "Body_CowlStrip", "Body_SteeringWheel", "Body_CageSideL", "Body_CageSideR"):
        if n in parts:
            m = parts[n].copy(); m.apply_scale(1000); ctx[n] = m
    clear = {}
    for nm, (plate, rim, strips) in placed.items():
        # convex hulls keep the distance maths small (the hex field is ~1M faces); hulls only ever read closer
        sp_all = td.to_tm(mf.Manifold.batch_boolean([st for _, st, _ in strips], mf.OpType.Add))
        sp = td.to_tm(mf.Manifold.batch_boolean([st.hull() for _, st, _ in strips], mf.OpType.Add))
        gr = td.to_tm((plate + rim).hull())
        for n, m in ctx.items():
            clear[f"spikes {nm} to {n}"] = round(td.gap(sp, m, 3000), 1)
            clear[f"grille {nm} to {n}"] = round(td.gap(gr, m, 3000), 1)
        tips = sp_all.vertices
        clear[f"spikes {nm} under sight line (min)"] = round(float(np.min(sight_y(tips[:, 0]) - tips[:, 1])), 1)
        legs = td.leg_solids()
        clear[f"grille {nm} to legs (rough)"] = round(min(td.gap(td.to_tm(plate), td.to_tm(l), 3000) for l in legs), 1)
    info["clearance_mm"] = clear
    out = []
    for pn, m, col in info["pieces"]:
        tm = td.to_tm(m)
        ok, ext = td.best_fit(tm)
        tm.export(os.path.join(OUT, f"armour_{pn}.stl"))
        out.append({"name": pn, "colour": col, "fits_H2C": ok, "size_mm": [round(e) for e in ext],
                    "mass_g_ASA": round(tm.volume / 1000 * 1.07)})
    info["pieces"] = out
    json.dump(info, open(os.path.join(OUT, "armour.json"), "w"), indent=1)
    print(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
