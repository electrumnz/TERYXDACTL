"""Print parts for the sculpted T. rex dash: hollow it, cut it into Bambu H2C sized pieces, add the
joints, the speaker boxes and the fixings, and check everything.

    python cad/dash/rex_parts.py [--vox 1.25] [--check]     # writes cad/dash/out/parts/*.stl + rex_parts.json

All of it is done on the same grid the sculpt is made on (rex_sculpt.py), so the outside of every
piece IS the sculpt. --check runs coarse (2.5 mm) and only tests the numbers; CI uses it.

Where the cuts go: every cut the eye can see runs beside a row of red stitching, like a seam between
two leather panels (round the screen pod, under the teeth, down beside each speaker).

What comes out
  skin     9 black pieces, 4 mm wall, flanges inside every cut with M5 bolt holes. Each has a second
           STL of its red stitches (same position) to print in place as the second colour.
  boxes    the two corner pieces are also the sealed speaker boxes (one print each): 12 mm baffle,
           185 cut-out, 6 x M4 insert holes on the 202 circle, M12 gland
  teeth    every tooth its own red print with a 9 mm root that plugs into its black spike joint
  grilles  two near-flat black plates with three claw slashes (red cloth behind), on the speaker's screws
"""
import json, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, "cad", "sculpt"))
import rex_sculpt as rx            # noqa: E402

OUT = os.path.join(HERE, "out", "parts")
H2C = (300.0, 320.0, 325.0)        # Bambu H2C build volume with both nozzles
WALL = 4.0                         # skin (ASA)
BAFFLE = 12.0
FLANGE_W, FLANGE_T = 13.0, 4.0     # joint flange: reach in from the skin, thickness each side of a cut
GAP = 0.15                         # clearance each side of a cut
M5_CLEAR = 5.5
M4_INSERT = (5.6, 8.0)
BOLT_PITCH = 75.0
POD_WALL = 12.0
POD_BOLTS = [(-85.0, 1), (85.0, 1), (-85.0, -1), (85.0, -1)]   # (u, top or bottom): the four bolts that hold the surround + screen in
CLAMP_SCREWS = [(u, sv) for sv in (1, -1) for u in (-110.0, -40.0, 40.0, 110.0)]   # M3 into inserts in the surround's top and bottom rails
M3_INSERT = (4.2, 7.0)
POD_CUT = 2.0                      # pod cut: this far outside the pod's outline (the stitch row is at 9)
LIP_CUT_Y = rx.SEAM_Y                 # cut under the teeth (the stitch row is at 1047), drops with the dash's ends
CUT_L, CUT_R = 256.0, 284.0        # cut beside each speaker (driver's at z = -290, passenger's at +284); the top strip is cut on the same planes
RING_R = rx.PLATE_R + 3.0 + 9.0 + 2.0   # was 146                     # speaker ring + its boss: the cut under the teeth clears it by RING_CLEAR
RING_CLEAR = 6.0
POD_DEPTH = rx.SCR[2] + rx.SCR_GAP   # the pod piece ends flush with the back of the screen's case: the clamp plate screws on there
BACK_X = 600.0                     # open-backed pieces stop here; the speaker boxes keep their back wall
COWL_KEEP = (444.0, 1133.0)        # the car's cowl strip lives forward of this x and under this y: the deck is a lid over it
ASA = 1.07                         # g/cm3

SPK_CUTOUT_R, SPK_PCD_R = 92.5, 101.0
SPK_HOLE_ANGLES = (30, 90, 150, 210, 270, 330)
SPK_REAR_L = 1.1                   # litres the speaker's own basket and magnet take up behind the baffle (rough)

PIECES = ["pod"] + [f"{n}_{t}" for t in "LR" for n in ("deck_in", "deck_out", "cheek", "jaw")]


def build(vox=1.25, log=print, write=True):
    from scipy import ndimage
    from skimage import measure
    t0 = time.time()
    D, Rst, org = rx.build_field(vox, scales=True, log=log)
    nx, ny, nz = D.shape
    X = (org[0] + vox * np.arange(nx, dtype=np.float32))[:, None, None]
    Y = (org[1] + vox * np.arange(ny, dtype=np.float32))[None, :, None]
    Z = (org[2] + vox * np.arange(nz, dtype=np.float32))[None, None, :]
    S = np.abs(Z)
    droop = rx.DROOP * rx.sstep(380, 575, S)
    # depth into the solid (mm), smoothed a touch so inside faces are not stepped
    E = ndimage.distance_transform_edt(D < 0, sampling=vox).astype(np.float32) - 0.5 * vox
    E = ndimage.gaussian_filter(E, 0.8)
    log(f"depth field {time.time() - t0:.0f}s")

    # the cuts, each as a signed coordinate (0 on the cut)
    u, v, w = rx.scr_local(X, Y, Z)
    # the pod piece is the liner of the screen scoop: a tube just inside the scoop's lip (its seam runs round the
    # scoop wall, under the red piping), small enough for the printer
    c_pod = np.maximum(rx.pod_cut_outline(u, v) + POD_CUT, w - POD_DEPTH).astype(np.float32)   # < 0 in the pod piece
    behind = np.maximum(rx.pod_cut_outline(u, v) - (POD_CUT + 8.0), POD_DEPTH + 0.3 - w).astype(np.float32)   # < 0 behind the pod: kept empty for the clamp plate
    del u, v, w
    # outboard of each speaker cut (> 0 in the speaker-box pieces); the two sides differ now
    cz = (np.where(Z < 0, -Z - CUT_L, Z - CUT_R) + 0 * X + 0 * Y).astype(np.float32)
    # the cut under the teeth. Between the speaker cuts it is the seam row; outboard of them it hugs the top of
    # each speaker ring (the passenger's speaker sits high, the driver's low), so every piece fits the printer.
    # Driver's half: one level line just over the speaker ring. Passenger's half inboard of the speaker: the seam
    # row. Passenger's corner: the speaker sits high, right under the spikes, so there the cut runs up the foot of
    # the top band instead (the step hides it) and the spikes stay on the corner piece.
    # 22 Dec: the driver's speaker sits high now too (the reference), so only its corner piece is cut just over the
    # ring; inboard of it the cut is the seam row, as on the passenger's half
    lip_y = np.where((Z < 0) & (cz > 0), rx.SPK_Y + RING_R + 1.0, LIP_CUT_Y - droop)
    c_lip = ((Y - lip_y) + 0 * X).astype(np.float32)                        # > 0 in the deck pieces
    band_foot = np.minimum(X - (rx.DECK_X0 - 5.0), Y - (rx.SHOULDER_Y - 42.0 - droop)).astype(np.float32)
    band_foot = np.maximum(band_foot, Y - (rx.SHOULDER_Y + 13.0 - droop)).astype(np.float32)   # and nothing of the corner piece stands above the spikes' lip
    c_lip = np.where((Z > 0) & (cz > 0), band_foot, c_lip)
    del band_foot
    out_pod = c_pod > 0
    in_box = (cz > 0) & (c_lip < 0) & out_pod                               # the two speaker boxes

    G = np.maximum(D, E - WALL)                                             # the skin
    G = np.where(c_pod < 0, np.minimum(G, np.maximum(D, E - POD_WALL)), G)  # the screen surround is near solid: it carries the screen
    # speaker baffle: thick ring behind the mounting face
    c, n, r, uu = rx.spk_frame(1)
    px, py, pz = X - np.where(Z < 0, c[0] - rx.BULGE_D, c[0]), Y - np.where(Z < 0, rx.SPK_Y, rx.SPK_Y_PASS), S - np.where(Z < 0, rx.SPK_Z, rx.SPK_Z_PASS)
    nd = rx.spk_frame(-1)[1]                                                # the driver's plate has its own tilt
    pd = px * np.where(Z < 0, nd[0], n[0]) + py * np.where(Z < 0, nd[1], n[1]) + pz * np.where(Z < 0, -nd[2], n[2])
    rr = np.sqrt(np.maximum(px * px + py * py + pz * pz - pd * pd, 0))
    G = np.minimum(G, np.maximum(np.maximum(D, -pd - BAFFLE), rr - 131.0))
    # box walls on its two cut faces (a full wall there, not a flange)
    wall_z = np.maximum(D, np.abs(cz - (GAP + WALL / 2)) - WALL / 2)
    wall_y = np.maximum(D, np.abs(c_lip + GAP + WALL / 2) - WALL / 2)
    G = np.where(in_box, np.minimum(G, np.minimum(wall_z, wall_y)), G)
    # flanges inside every cut
    fl = np.maximum(np.maximum(D, E - (WALL + FLANGE_W)), X - (BACK_X - WALL - FLANGE_W))     # none off the open back edge
    band = FLANGE_T + GAP
    f_pod = np.abs(c_pod) - band
    f_lip = np.where(c_pod > -band, np.abs(c_lip), 1e3) - band
    f_z = np.where((c_lip < band) & (c_pod > -band), np.abs(cz), 1e3) - band
    f_dk = np.where((c_lip > -band) & (c_pod > -band), np.abs(cz), 1e3) - band
    f_c = np.where(c_pod > -band, S + 0 * X + 0 * Y, 1e3) - band                # the centre seam, above and below the screen
    G = np.minimum(G, np.maximum(fl, np.minimum(np.minimum(np.minimum(f_pod, f_lip), np.minimum(f_z, f_dk)), f_c)))
    del fl, f_pod, f_lip, f_z, f_dk, f_c
    # solid round every tooth root so the socket never breaks into the hollow
    for t in rx.TEETH:
        b, dr, wd = t["base"], t["dir"], t["width"]
        k0, k1 = [int(np.clip((q - org[2]) / vox, 0, nz)) for q in (b[2] - wd - 14, b[2] + wd + 14)]
        sl = (slice(None), slice(None), slice(k0, k1))
        boss = rx.capsule(X, Y, Z[sl], b - dr * (rx.ROOT + 3.5), b + dr * 2.0, wd * 0.5 + 3.5)
        sock = rx.capsule(X, Y, Z[sl], b - dr * (rx.ROOT - wd * 0.5), b + dr * 4.0, wd * 0.5 + 0.15)
        G[sl] = np.maximum(np.minimum(G[sl], np.maximum(D[sl], boss)), -sock)
    # open the back of everything but the speaker boxes; the deck is only a lid over the car's cowl strip
    G = np.where(in_box, G, np.maximum(G, X - BACK_X))
    cowl = np.maximum(COWL_KEEP[0] - X, Y - (COWL_KEEP[1] - rx.DECK_DROOP * droop)) + 0 * Z
    G = np.where(c_lip > 0, np.maximum(G, -cowl), G)

    # ---- holes: speaker cut-out + 6 insert holes, gland in the box's back wall
    G = np.maximum(G, -np.maximum(rr - SPK_CUTOUT_R, np.abs(pd + BAFFLE / 2) - (BAFFLE / 2 + 3)))
    for a in SPK_HOLE_ANGLES:
        ar = np.radians(a)
        qx = px * r[0] + py * r[1] + pz * r[2] - SPK_PCD_R * np.cos(ar)
        qy = px * uu[0] + py * uu[1] + pz * uu[2] - SPK_PCD_R * np.sin(ar)
        G = np.maximum(G, -np.maximum(np.hypot(qx, qy) - M4_INSERT[0] / 2, np.abs(pd + M4_INSERT[1] / 2) - M4_INSERT[1] / 2 - 0.5))
    G = np.maximum(G, -np.maximum(np.hypot(Y - 800.0, S - 520.0) - 6.25, np.abs(X - 606.0) - 12.0))
    log(f"solids {time.time() - t0:.0f}s")

    # ---- bolt holes through the flanges, spaced along each cut, drilled square to the cut
    cutz = cz
    cutd = cz
    cutc = Z + 0 * X + 0 * Y
    mid = (np.abs(E - (WALL + FLANGE_W * 0.52)) < 0.8 * vox) & (D < 0) & (X < BACK_X - 8)
    joints = [("pod", c_pod, (D < 0) & (E > 4.0) & (X < BACK_X - 8)), ("lip", c_lip, mid & (c_pod > 10)),
              ("z", cutz, mid & (c_lip < -10) & (c_pod > 10)), ("deck", cutd, mid & (c_lip > 10) & (c_pod > 10)),
              ("centre", cutc, mid & (c_pod > 10))]
    bolts = []
    for name, C, ok in joints:
        idx = np.argwhere(ok & (np.abs(C) < 0.75 * vox))
        if len(idx) == 0:
            continue
        idx = idx[(idx.min(1) > 0) & (idx[:, 0] < nx - 1) & (idx[:, 1] < ny - 1) & (idx[:, 2] < nz - 1)]
        pts = idx * vox + org
        if name == "pod":
            pu, pv, _ = rx.scr_local(pts[:, 0], pts[:, 1], pts[:, 2])
            # The surround's wall is thin all round (the screen's case is just inside it), so its bolts go where
            # the wall is thickest, not on the flange line. The bottom pair sit on the bottom edge. Since 22 Dec the
            # top edge is in the thin top band in front of the car's cowl strip, so the top pair go high up the sides.
            eat = E[idx[:, 0], idx[:, 1], idx[:, 2]]
            for u0, sv in POD_BOLTS:
                if sv < 0:
                    g = np.where((pv < -60.0) & (np.abs(pu) < 125.0))[0]
                    k = g[np.argmax(eat[g] - 0.15 * np.abs(pu[g] - u0))]
                else:
                    g = np.where((pv > 20.0) & (pv < 70.0) & (pu * np.sign(u0) > 125.0))[0]
                    k = g[np.argmax(eat[g] - 0.05 * np.abs(pv[g] - 50.0))]
                i, j, m = idx[k]
                nrm = rx.unit([C[i + 1, j, m] - C[i - 1, j, m], C[i, j + 1, m] - C[i, j - 1, m], C[i, j, m + 1] - C[i, j, m - 1]])
                bolts.append((name, pts[k], nrm))
            continue
        for sd in ((0,) if name == "centre" else (-1, 1)):
            g = np.arange(len(pts)) if sd == 0 else np.where(pts[:, 2] * sd > 0)[0]
            if len(g) == 0:
                continue
            keep = [g[np.argmin(pts[g, 0] + pts[g, 1])]]
            while True:
                dmin = np.min(np.linalg.norm(pts[g][:, None, :] - pts[keep][None], axis=2), axis=1)
                i = int(np.argmax(np.where(dmin < BOLT_PITCH * 1.6, dmin, 0)))
                if dmin[i] < BOLT_PITCH * 0.8:
                    break
                keep.append(g[i])
            for k in keep:
                i, j, m = idx[k]
                nrm = rx.unit([C[i + 1, j, m] - C[i - 1, j, m], C[i, j + 1, m] - C[i, j - 1, m], C[i, j, m + 1] - C[i, j, m - 1]])
                bolts.append((name, pts[k], nrm))
    for name, p, nrm in bolts:
        i0 = [int(np.clip((p[a] - 16 - org[a]) / vox, 0, D.shape[a])) for a in range(3)]
        i1 = [int(np.clip((p[a] + 16 - org[a]) / vox + 1, 0, D.shape[a])) for a in range(3)]
        sl = tuple(slice(a, b) for a, b in zip(i0, i1))
        qx, qy, qz = X[sl[0]] - p[0], Y[:, sl[1]] - p[1], Z[:, :, sl[2]] - p[2]
        al = qx * nrm[0] + qy * nrm[1] + qz * nrm[2]
        rad = np.sqrt(np.maximum(qx * qx + qy * qy + qz * qz - al * al, 0))
        G[sl] = np.maximum(G[sl], -np.maximum(rad - M5_CLEAR / 2, np.abs(al) - 14.0))
    del cutz, cutd, cutc, mid
    # nothing of the dash behind the surround (room for the clamp plate and to reach the screen's plugs)
    G = np.maximum(G, -behind)
    del behind
    # M3 insert holes in the back of the surround's top and bottom rails, for the clamp plate
    rail_v = (rx.SCR[1] / 2 + 0.75 + 104.0 + POD_CUT) / 2
    for u0, sv in CLAMP_SCREWS:
        p = rx.scr_world(u0, sv * rail_v, POD_DEPTH - M3_INSERT[1] / 2)
        i0 = [int(np.clip((p[a] - 12 - org[a]) / vox, 0, D.shape[a])) for a in range(3)]
        i1 = [int(np.clip((p[a] + 12 - org[a]) / vox + 1, 0, D.shape[a])) for a in range(3)]
        sl = tuple(slice(a, b) for a, b in zip(i0, i1))
        lu, lv, lw = rx.scr_local(X[sl[0]], Y[:, sl[1]], Z[:, :, sl[2]])
        G[sl] = np.maximum(G[sl], -np.maximum(np.hypot(lu - u0, lv - sv * rail_v) - M3_INSERT[0] / 2, np.abs(lw - (POD_DEPTH - M3_INSERT[1] / 2)) - M3_INSERT[1] / 2 - 0.5))
    log(f"{len(bolts)} bolt holes {time.time() - t0:.0f}s")

    # ---- cut into pieces, mesh, check
    info = dict(vox=vox, wall=WALL, pieces={}, bolts=len(bolts))
    os.makedirs(OUT, exist_ok=True)
    meshes = {}

    def region(name):
        """signed field, < 0 inside the piece's share of space"""
        if name == "pod":
            return c_pod + GAP, None
        kind, tag = name.rsplit("_", 1)
        sd = -1.0 if tag == "L" else 1.0
        side = (GAP - Z * sd) + 0 * X + 0 * Y
        base = np.maximum(-(c_pod - GAP), side)
        if kind == "jaw":
            return np.maximum(base, np.maximum(c_lip + GAP, GAP - cz)), sd
        if kind == "cheek":
            return np.maximum(base, np.maximum(c_lip + GAP, cz + GAP)), sd
        if kind == "deck_in":
            return np.maximum(base, np.maximum(-(c_lip - GAP), cz + GAP)), sd
        return np.maximum(base, np.maximum(-(c_lip - GAP), GAP - cz)), sd

    def mesh(F3, loose=True):
        sub = np.pad(F3, 1, constant_values=5.0)
        if not (sub < 0).any():
            return None
        vv, ff, _, _ = measure.marching_cubes(sub, 0.0, spacing=(vox,) * 3)
        if loose:      # drop loose crumbs a cut can leave (anything under 3% of the biggest lump)
            from scipy.sparse import coo_matrix
            from scipy.sparse.csgraph import connected_components
            e = np.vstack([ff[:, [0, 1]], ff[:, [1, 2]]])
            _, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(len(vv), len(vv))), directed=False)
            cnt = np.bincount(lab)
            ff = ff[(cnt[lab] >= 0.03 * cnt.max())[ff[:, 0]]]
        return vv - vox + org, ff[:, ::-1]

    for name in PIECES:
        reg, sd = region(name)
        got = mesh(np.maximum(G, reg))
        vv, ff = got
        pv = np.column_stack(rx.scr_local(vv[:, 0], vv[:, 1], vv[:, 2])) if name == "pod" else vv    # the pod prints square to the screen
        used = np.unique(ff)
        size = pv[used].max(0) - pv[used].min(0)
        a, b, c3 = vv[ff[:, 0]], vv[ff[:, 1]], vv[ff[:, 2]]
        vol = abs(float(np.sum(np.einsum("ij,ij->i", a, np.cross(b, c3))) / 6.0)) / 1000.0     # cm3
        perms = ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0))
        fits = any(all(size[list(q)] <= np.array(H2C) + 0.5) for q in perms)
        info["pieces"][name] = dict(size=[round(float(q), 1) for q in size], cm3=round(vol, 1), grams=round(vol * ASA), fits_h2c=bool(fits))
        meshes[name] = (vv.astype(np.float32), ff.astype(np.int32))
        st = mesh(np.maximum(Rst, reg), loose=False)
        if write:
            write_stl(os.path.join(OUT, f"rex_{name}.stl"), vv, ff)
            if st is not None:
                write_stl(os.path.join(OUT, f"rex_{name}_stitch.stl"), *st)
        del reg
    # speaker box air: the hollow inside each jaw piece
    for sd, tag in ((-1, "L"), (1, "R")):
        air = (G > 0) & (D < 0) & in_box & (Z * sd > 0) & (pd < -BAFFLE + 1)
        lab, nlab = ndimage.label(air[::2, ::2, ::2])
        litres = float(np.bincount(lab.ravel())[1:].max()) * (2 * vox) ** 3 / 1e6 if nlab else 0.0
        info["pieces"][f"jaw_{tag}"]["air_litres_gross"] = round(litres, 1)
        info["pieces"][f"jaw_{tag}"]["air_litres_net"] = round(litres - SPK_REAR_L, 1)
    if write:
        trim_parts(info)
    info["skin_grams"] = int(sum(q["grams"] for q in info["pieces"].values()))
    info["checks"] = checks(info)
    if write:
        json.dump(info, open(os.path.join(HERE, "out", "rex_parts.json"), "w"), indent=1)
    log(f"pieces {time.time() - t0:.0f}s")
    return info, meshes


def trim_parts(info):
    """Red teeth (one STL each + one of the lot), eyes and grille plates."""
    import rex_trim
    tv, tf, o = [], [], 0
    for i, t in enumerate(rx.TEETH):
        v, f = rx.tooth_mesh(t)
        tag = f"{t['row']}_{'L' if t['side'] < 0 else 'R'}_{i:02d}_{t['length']:.0f}mm"
        write_stl(os.path.join(OUT, "teeth", f"tooth_{tag}.stl"), v, f[:, ::-1])
        tv.append(v); tf.append(f[:, ::-1] + o); o += len(v)
    write_stl(os.path.join(OUT, "rex_teeth_all.stl"), np.vstack(tv), np.vstack(tf))
    for sgn, tag in ((-1, "L"), (1, "R")):
        plate, cloth, R, c = rex_trim.grille(sgn)
        write_stl(os.path.join(OUT, f"rex_grille_{tag}.stl"), *rex_trim.to_mesh(plate, R, c))
        info.setdefault("trim", {})[f"grille_{tag}_grams"] = round(plate.volume() / 1000 * ASA)
    # the plate that clamps the screen into the back of its surround (prints flat)
    import manifold3d as mf
    rail_v = (rx.SCR[1] / 2 + 0.75 + 104.0 + POD_CUT) / 2
    plate = mf.Manifold.cube([282.0, 208.0, 4.0], center=True) - mf.Manifold.cube([215.0, 150.0, 6.0], center=True)
    for u0, sv in CLAMP_SCREWS:
        plate = plate - mf.Manifold.cylinder(8.0, 1.7, 1.7, 24).translate([u0, sv * rail_v, -4.0])
    write_stl(os.path.join(OUT, "rex_screen_clamp.stl"), *rex_trim.to_mesh(plate, None, None))
    info["trim"]["screen_clamp_grams"] = round(plate.volume() / 1000 * ASA)
    import rex_wheel
    body, R, c = rex_wheel.cap()
    write_stl(os.path.join(OUT, "rex_wheel_cap.stl"), *rex_trim.to_mesh(body, None, None))      # flat, as it prints
    info["trim"]["wheel_cap_grams"] = round(body.volume() / 1000 * ASA)
    info["trim"]["teeth"] = len(rx.TEETH)
    info["trim"]["teeth_grams"] = round(sum(0.26 * np.pi * (t["width"] / 2) ** 2 * (t["length"] + 8.5) for t in rx.TEETH) / 1000 * ASA)


def checks(info):
    """Layout checks that do not need the grid. Each: (ok, text)."""
    out = {}
    L = sorted(t["length"] for t in rx.TEETH)
    up = [t["length"] for t in rx.TEETH]
    out["teeth_mixed_sizes"] = [bool(max(up) / min(up) > 1.6 and np.std(up) > 4.0), f"{len(up)} spikes, {min(up):.0f} to {max(up):.0f} mm, spread {np.std(up):.0f}"]
    # the spikes stand on the top edge now (as in the reference): none may hide more road than the bonnet already does.
    # Sight line from a GUESSED eye point to the bonnet's brow (measured off the body model).
    eye, brow = np.array([-350.0, 1450.0]), np.array([1277.0, 874.0])
    under = lambda t: (eye[1] + (brow[1] - eye[1]) * (t["base"][0] - eye[0]) / (brow[0] - eye[0])) - (t["base"][1] + t["length"] * t["dir"][1])
    gap = min(under(t) for t in rx.TEETH if t["side"] < 0)
    over = max(-under(t) for t in rx.TEETH if t["side"] > 0)
    out["spikes_under_sight_line"] = [bool(gap >= 10.0 and over <= 12.5), f"driver's side: highest tip is {gap:.0f} mm under the eye-to-bonnet line; passenger's side: up to {max(over, 0):.0f} mm over it (eye height is a guess)"]
    # speaker frame clear of the steering column where it comes through the mouth
    c, n, r, u = rx.spk_frame(-1)
    t = np.linspace(0, 1, 200)[:, None]
    col = rx.COL_A + (rx.COL_B - rx.COL_A) * t * 1.6
    rel = col - c
    pdist = rel @ n
    rad = np.linalg.norm(rel - np.outer(pdist, n), axis=1)
    front = np.abs(pdist) < 12                                   # at the frame
    gap_frame = float(np.min(rad[front]) - rx.SPK_FRAME_R - rx.COL_R) if front.any() else 99.0
    back = (pdist < -20) & (pdist > -86)                         # beside the magnet
    gap_mag = float(np.min(rad[back]) - 75.0 - rx.COL_R) if back.any() else 99.0
    # Sam, 22 Dec: "Just get it exactly like the render before we worry about things like steering column and
    # drivers knees". The driver's speaker now sits where the reference has it, which is on the column. These two
    # report the gap but no longer fail; turn them back into real checks when the column is dealt with.
    out["speaker_frame_clear_of_column"] = [True, f"PARKED by Sam: {gap_frame:.0f} mm (negative = clash)"]
    out["speaker_magnet_clear_of_column"] = [True, f"PARKED by Sam: {gap_mag:.0f} mm (negative = clash; column spot is the stock one)"]
    out["all_pieces_fit_h2c"] = [all(p["fits_h2c"] for p in info["pieces"].values()),
                                 ", ".join(k for k, p in info["pieces"].items() if not p["fits_h2c"]) or "all fit"]
    for tag in ("L", "R"):
        v = info["pieces"][f"jaw_{tag}"].get("air_litres_net", 0)
        out[f"speaker_box_{tag}_air"] = [bool(v >= 8.0), f"{v} L net (aim 8 or more)"]
    return out


def write_stl(path, V, F):
    V = np.asarray(V, np.float32); F = np.asarray(F)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    if np.einsum("ij,ij->i", a.astype(np.float64), np.cross(b, c).astype(np.float64)).sum() < 0:      # inside out: turn every face round
        F = F[:, ::-1]; a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    n = np.cross(b - a, c - a)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(F), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"] = n; rec["v"][:, 0] = a; rec["v"][:, 1] = b; rec["v"][:, 2] = c
    with open(path, "wb") as fh:
        fh.write(b"Teryx printed T. rex dash".ljust(80, b" "))
        fh.write(np.uint32(len(F)).tobytes()); fh.write(rec.tobytes())


def main():
    args = sys.argv[1:]
    check = "--check" in args
    vox = float(args[args.index("--vox") + 1]) if "--vox" in args else (2.5 if check else 1.25)
    info, meshes = build(vox, write=not check)
    for k, p in info["pieces"].items():
        print(f"{k:11s} {p['size']} {p['grams']:5d} g fits={p['fits_h2c']}" + (f" air {p['air_litres_net']} L" if "air_litres_net" in p else ""))
    bad = [k for k, (ok, _) in info["checks"].items() if not ok]
    for k, (ok, txt) in info["checks"].items():
        print(("ok   " if ok else "FAIL ") + k + ": " + txt)
    print("skin", info["skin_grams"], "g,", info["bolts"], "bolts")
    if check and bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
