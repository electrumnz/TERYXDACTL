"""Print parts for the sculpted T. rex dash: hollow it, cut it into Bambu H2C sized pieces, add the
joints, the speaker boxes and the fixings, and check everything.

    python cad/dash/rex_parts.py [--vox 1.25] [--check]     # writes cad/dash/out/parts/*.stl + rex_parts.json

All of it is done on the same grid the sculpt is made on (rex_sculpt.py), so the outside of every
piece IS the sculpt. --check runs coarse (2.5 mm) and only tests the numbers; CI uses it.

What comes out
  skin     10 black pieces, 4 mm wall, flanges inside every cut with M5 bolt holes
  boxes    the two mouth-corner pieces are also the sealed speaker boxes (one print each, no leaky
           joints): 12 mm baffle, 185 cut-out, 6 x M4 insert holes on the 202 circle, M12 gland
  teeth    every tooth its own red print with an 8.5 mm root that plugs into its black gum socket
  eyes     two red balls with a slit pupil
  grilles  two domed black plates with three claw slashes (red cloth behind), held by the speaker's screws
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
M5_CLEAR, M5_INSERT = 5.5, 6.4     # GUESS for the insert hole: check the kit
M4_INSERT = (5.6, 8.0)
BOLT_PITCH = 75.0
CUT_Z1, CUT_Z2 = 147.0, 290.0      # cuts across the car (|z|)
CUT_Y_LIP, CUT_Y_BROW = 1045.0, 1146.0
BACK_X = 600.0                     # open-backed pieces stop here; the speaker boxes keep their back wall
ASA = 1.07                         # g/cm3

SPK_CUTOUT_R, SPK_PCD_R = 92.5, 101.0
SPK_HOLE_ANGLES = (30, 90, 150, 210, 270, 330)
SPK_REAR_L = 1.1                   # litres the speaker's own basket and magnet take up behind the baffle (rough)


def pieces():
    """name -> (side, s0, s1, y0, y1). side 0 = spans the middle."""
    P = {"brow": (0, -1, CUT_Z1, CUT_Y_BROW, 9e3), "face": (0, -1, CUT_Z1, -9e3, CUT_Y_BROW)}
    for sd, tag in ((-1, "L"), (1, "R")):
        P[f"eye_{tag}"] = (sd, CUT_Z1, CUT_Z2, CUT_Y_LIP, 9e3)
        P[f"cheek_{tag}"] = (sd, CUT_Z1, CUT_Z2, -9e3, CUT_Y_LIP)
        P[f"lip_{tag}"] = (sd, CUT_Z2, 9e3, CUT_Y_LIP, 9e3)
        P[f"jaw_{tag}"] = (sd, CUT_Z2, 9e3, -9e3, CUT_Y_LIP)      # the sealed speaker box
    return P


def build(vox=1.25, log=print, write=True):
    from scipy import ndimage
    from skimage import measure
    t0 = time.time()
    D, org = rx.build_field(vox, scales=True, log=log)
    nx, ny, nz = D.shape
    X = (org[0] + vox * np.arange(nx, dtype=np.float32))[:, None, None]
    Y = (org[1] + vox * np.arange(ny, dtype=np.float32))[None, :, None]
    Z = (org[2] + vox * np.arange(nz, dtype=np.float32))[None, None, :]
    S = np.abs(Z)
    # depth into the solid (mm), smoothed a touch so inside faces are not stepped
    E = ndimage.distance_transform_edt(D < 0, sampling=vox).astype(np.float32) - 0.5 * vox
    E = ndimage.gaussian_filter(E, 0.8)
    log(f"depth field {time.time() - t0:.0f}s")

    in_box = (S > CUT_Z2) & (Y < CUT_Y_LIP)                    # the two speaker boxes
    G = np.maximum(D, E - WALL)                                # the skin
    # speaker baffle: thick ring behind the mouth plane
    c, n, r, u = rx.spk_frame(1)
    px, py, pz = X - c[0], Y - c[1], S - c[2]
    pd = px * n[0] + py * n[1] + pz * n[2]
    rr = np.sqrt(np.maximum(px * px + py * py + pz * pz - pd * pd, 0))
    G = np.minimum(G, np.maximum(np.maximum(D, -pd - BAFFLE), rr - 130.0))
    # box walls on the cuts (the box side of each cut is a full wall, not a flange)
    wall_z = np.maximum(D, np.abs(S - (CUT_Z2 + GAP + WALL / 2)) - WALL / 2)
    wall_y = np.maximum(D, np.abs(Y - (CUT_Y_LIP - GAP - WALL / 2)) - WALL / 2)
    G = np.where(in_box, np.minimum(G, np.minimum(wall_z, wall_y)), G)
    # flanges inside every other cut
    fl = np.maximum(D, E - (WALL + FLANGE_W))
    cz1 = np.abs(S - CUT_Z1) - (FLANGE_T + GAP)
    cz2 = np.abs(S - CUT_Z2) - (FLANGE_T + GAP)
    cy1 = np.where(S > CUT_Z1, np.abs(Y - CUT_Y_LIP), 1e3) - (FLANGE_T + GAP)
    cy2 = np.where(S < CUT_Z1, np.abs(Y - CUT_Y_BROW), 1e3) - (FLANGE_T + GAP)
    G = np.minimum(G, np.maximum(fl, np.minimum(np.minimum(cz1, cz2), np.minimum(cy1, cy2))))
    # solid round every tooth socket so the root has something to plug into
    for t in rx.TEETH:
        b, dr, wd = t["base"], t["dir"], t["width"]
        k0, k1 = [int(np.clip((v - org[2]) / vox, 0, nz)) for v in (b[2] - wd - 14, b[2] + wd + 14)]
        sl = (slice(None), slice(None), slice(k0, k1))
        boss = rx.capsule(X, Y, Z[sl], b - dr * 12.0, b + dr * 3.0, wd * 0.5 + 3.5)
        G[sl] = np.minimum(G[sl], np.maximum(D[sl], boss))
        G[sl] = np.maximum(G[sl], -rx.capsule(X, Y, Z[sl], b - dr * 9.0, b + dr * 30.0, wd * 0.5 + 0.15))
    # open the back of everything but the speaker boxes
    G = np.where(in_box, G, np.maximum(G, X - BACK_X))

    # ---- holes
    # speaker cut-out + 6 insert holes, gland in the box's back wall
    G = np.maximum(G, -np.maximum(rr - SPK_CUTOUT_R, np.abs(pd + BAFFLE / 2) - (BAFFLE / 2 + 3)))
    for a in SPK_HOLE_ANGLES:
        ar = np.radians(a)
        hx, hy = SPK_PCD_R * np.cos(ar), SPK_PCD_R * np.sin(ar)
        qx = px * r[0] + py * r[1] + pz * r[2] - hx
        qy = px * u[0] + py * u[1] + pz * u[2] - hy
        G = np.maximum(G, -np.maximum(np.hypot(qx, qy) - M4_INSERT[0] / 2, np.abs(pd + M4_INSERT[1] / 2) - M4_INSERT[1] / 2 - 0.5))
    gland = np.maximum(np.hypot(Y - 800.0, S - 520.0) - 6.25, np.abs(X - 606.0) - 12.0)
    G = np.maximum(G, -gland)
    log(f"solids {time.time() - t0:.0f}s")

    # bolt holes through the flanges, spaced along each cut
    bolts = []

    def drill(mask_fn, axis, cut, blind_side=None):
        """pick points along a flange's middle line and drill along the cut's normal."""
        lo, hi = cut - 0.75 * vox, cut + 0.75 * vox
        if axis == "z":
            ks = np.where((np.abs(np.abs(Z.ravel()) - cut) < 0.75 * vox))[0]
            for k in ks:
                sl = np.argwhere((np.abs(E[:, :, k] - (WALL + FLANGE_W * 0.52)) < 0.8 * vox) & (D[:, :, k] < 0) & mask_fn(X[:, :, 0], Y[:, :, 0], Z.ravel()[k]))
                pts = np.column_stack([org[0] + sl[:, 0] * vox, org[1] + sl[:, 1] * vox, np.full(len(sl), Z.ravel()[k])])
                yield pts
        else:
            j = int(round((cut - org[1]) / vox))
            sl = np.argwhere((np.abs(E[:, j, :] - (WALL + FLANGE_W * 0.52)) < 0.8 * vox) & (D[:, j, :] < 0) & mask_fn(X[:, 0, :], cut, Z[0]))
            yield np.column_stack([org[0] + sl[:, 0] * vox, np.full(len(sl), cut), org[2] + sl[:, 1] * vox])

    def spaced(pts):
        if len(pts) == 0:
            return []
        keep = [pts[np.argmin(pts[:, 0] + pts[:, 1])]]
        while True:
            d = np.min(np.linalg.norm(pts[:, None, :] - np.array(keep)[None], axis=2), axis=1)
            i = int(np.argmax(np.where(d < BOLT_PITCH * 1.6, d, 0)))
            if d[i] < BOLT_PITCH * 0.8:
                break
            keep.append(pts[i])
        return keep

    cuts = [("z", CUT_Z1, lambda x, y, z: (x < BACK_X - 8) & (y > 0)),
            ("z", CUT_Z2, lambda x, y, z: (x < BACK_X - 8) & (y > 0)),
            ("y", CUT_Y_LIP, lambda x, y, z: (x < BACK_X - 8) & (np.abs(z) > CUT_Z1 + 10)),
            ("y", CUT_Y_BROW, lambda x, y, z: (x < BACK_X - 8) & (np.abs(z) < CUT_Z1 - 10))]
    for axis, cut, fn in cuts:
        for pts in drill(fn, axis, cut):
            if axis == "y":      # split the plane's points into connected runs per side so spacing is per joint
                groups = [pts[pts[:, 2] < 0], pts[pts[:, 2] >= 0]]
            else:
                groups = [pts]
            for g in groups:
                for p in spaced(g):
                    bolts.append((axis, p))
    for axis, p in bolts:
        i0 = [int(np.clip((p[a] - 16 - org[a]) / vox, 0, D.shape[a])) for a in range(3)]
        i1 = [int(np.clip((p[a] + 16 - org[a]) / vox + 1, 0, D.shape[a])) for a in range(3)]
        sl = tuple(slice(a, b) for a, b in zip(i0, i1))
        xx, yy, zz = X[sl[0]], Y[:, sl[1]], Z[:, :, sl[2]]
        if axis == "z":
            rad = np.hypot(xx - p[0], yy - p[1]) + 0 * zz
            along = np.abs(zz - p[2]) + 0 * xx + 0 * yy
        else:
            rad = np.hypot(xx - p[0], zz - p[2]) + 0 * yy
            along = np.abs(yy - p[1]) + 0 * xx + 0 * zz
        G[sl] = np.maximum(G[sl], -np.maximum(rad - M5_CLEAR / 2, along - 14.0))
    log(f"{len(bolts)} bolt holes {time.time() - t0:.0f}s")

    # ---- cut into pieces, mesh, check
    info = dict(vox=vox, wall=WALL, pieces={}, bolts=len(bolts))
    os.makedirs(OUT, exist_ok=True)
    meshes = {}
    for name, (sd, s0, s1, y0, y1) in pieces().items():
        if sd == 0:
            reg = np.maximum(np.maximum(S - (s1 - GAP), (y0 + GAP) - Y), Y - (y1 - GAP))
            ks = np.where(np.abs(Z.ravel()) < s1 + 2)[0]
        else:
            reg = np.maximum(np.maximum((s0 + GAP) - S, S - (s1 - GAP)), np.maximum((y0 + GAP) - Y, Y - (y1 - GAP)))
            ks = np.where((Z.ravel() * sd > s0 - 2) & (Z.ravel() * sd < s1 + 2))[0]
        k0, k1 = ks.min(), ks.max() + 1
        sub = np.maximum(G[:, :, k0:k1], np.broadcast_to(reg, D.shape)[:, :, k0:k1])
        sub = np.pad(sub, 1, constant_values=5.0)
        v, f, _, _ = measure.marching_cubes(sub, 0.0, spacing=(vox,) * 3)
        v = v - vox + org + np.array([0, 0, k0 * vox])
        f = f[:, ::-1]
        lo, hi = v.min(0), v.max(0)
        size = hi - lo
        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        vol = abs(float(np.sum(np.einsum("ij,ij->i", a, np.cross(b, c))) / 6.0)) / 1000.0     # cm3
        fits = any(all(size[list(p)] <= np.array(H2C) + 0.5) for p in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)))
        info["pieces"][name] = dict(size=[round(float(x), 1) for x in size], cm3=round(vol, 1), grams=round(vol * ASA), fits_h2c=bool(fits))
        meshes[name] = (v.astype(np.float32), f.astype(np.int32))
        if write:
            write_stl(os.path.join(OUT, f"rex_{name}.stl"), v, f)
    # speaker box air: the hollow inside each jaw piece
    for sd, tag in ((-1, "L"), (1, "R")):
        air = (G > 0) & (D < 0) & in_box & (Z * sd > 0) & (pd < -BAFFLE + 1)
        lab, nlab = ndimage.label(air[::2, ::2, ::2])
        if nlab:
            cnt = np.bincount(lab.ravel())[1:]
            litres = float(cnt.max()) * (2 * vox) ** 3 / 1e6
        else:
            litres = 0.0
        info["pieces"][f"jaw_{tag}"]["air_litres_gross"] = round(litres, 1)
        info["pieces"][f"jaw_{tag}"]["air_litres_net"] = round(litres - SPK_REAR_L, 1)
    if write:
        trim_parts(info)
    info["skin_grams"] = int(sum(p["grams"] for p in info["pieces"].values()))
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
        ball, pupil = rex_trim.eye(sgn)
        write_stl(os.path.join(OUT, f"rex_eye_{tag}.stl"), *rex_trim.to_mesh(ball))
        write_stl(os.path.join(OUT, f"rex_pupil_{tag}.stl"), *rex_trim.to_mesh(pupil))
        plate, cloth, R, c = rex_trim.grille(sgn)
        write_stl(os.path.join(OUT, f"rex_grille_{tag}.stl"), *rex_trim.to_mesh(plate, R, c))
        info.setdefault("trim", {})[f"grille_{tag}_grams"] = round(plate.volume() / 1000 * ASA)
    info["trim"]["teeth"] = len(rx.TEETH)
    info["trim"]["teeth_grams"] = round(sum(0.26 * np.pi * (t["width"] / 2) ** 2 * (t["length"] + 8.5) for t in rx.TEETH) / 1000 * ASA)


def checks(info):
    """Layout checks that do not need the grid. Each: (ok, text)."""
    out = {}
    L = sorted(t["length"] for t in rx.TEETH)
    up = [t["length"] for t in rx.TEETH if t["row"] == "upper"]
    out["teeth_mixed_sizes"] = [bool(max(up) / min(up) > 2.0 and np.std(up) > 9.0), f"upper teeth {min(up):.0f} to {max(up):.0f} mm, spread {np.std(up):.0f}"]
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
    out["speaker_frame_clear_of_column"] = [bool(gap_frame > 3), f"{gap_frame:.0f} mm"]
    out["speaker_magnet_clear_of_column"] = [bool(gap_mag > 0), f"{gap_mag:.0f} mm (column spot is the stock one, the Aqua column may differ)"]
    out["all_pieces_fit_h2c"] = [all(p["fits_h2c"] for p in info["pieces"].values()),
                                 ", ".join(k for k, p in info["pieces"].items() if not p["fits_h2c"]) or "all fit"]
    for tag in ("L", "R"):
        v = info["pieces"][f"jaw_{tag}"].get("air_litres_net", 0)
        out[f"speaker_box_{tag}_air"] = [bool(v >= 8.0), f"{v} L net (aim about 10)"]
    # brow under the driver's sight line to the bonnet edge is not checked here (eye point is a guess)
    return out


def write_stl(path, V, F):
    V = np.asarray(V, np.float32); F = np.asarray(F)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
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
        print(f"{k:10s} {p['size']} {p['grams']:5d} g fits={p['fits_h2c']}" + (f" air {p['air_litres_net']} L" if "air_litres_net" in p else ""))
    bad = [k for k, (ok, _) in info["checks"].items() if not ok]
    for k, (ok, txt) in info["checks"].items():
        print(("ok   " if ok else "FAIL ") + k + ": " + txt)
    print("skin", info["skin_grams"], "g,", info["bolts"], "bolts")
    if check and bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
