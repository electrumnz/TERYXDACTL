"""Printed T. rex dash, second go (19 Dec 2026): the whole dash SCULPTED as one armoured T. rex face.

The first go (PR #117) was a flat-sided box with the look bolted on. This one is drawn from scratch as
a solid sculpt (a distance field on a fine grid, then turned into a mesh), so the brow, eyes, lips,
tooth sockets, crest plates and every armour scale are REAL geometry that prints, not a render trick.

Frame: the vehicle model's own (x forward, y up, z right, millimetres, origin on the ground
mid-wheelbase, driver on the LEFT, z < 0), checked against dash/web/model/data/teryx-parts.glb.

    pip install numpy scipy scikit-image trimesh manifold3d
    python cad/dash/rex_sculpt.py [--vox 1.25]      # writes cad/dash/out/rex_*.ply + rex.json

Layout in one line: one wide mouth across the cab, the screen is the forehead between two eyes under
a heavy brow (the brow is the screen's sun hood), a Kenwood 8 sits in each corner of the mouth, red
teeth grow out of black gum sockets in the lips (no red strip), armour plates run along the top.
"""
import json, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(HERE, "out")

# ------------------------------------------------------------------ hard points (mm)
# MEASURED off the rebuilt body model (squared scan, PR #113)
CAGE_IN_Z = 575                      # 10 mm inside the cage side tubes
COWL_X, COWL_Y = 447, 1085           # cowl strip under the windscreen: seat-side edge, underside
WHEEL_C = np.array([175.0, 1155.0, -390.0])            # steering wheel centre
COL_A = np.array([206.0, 1150.0, -390.0])              # steering column axis, top end
COL_B = np.array([445.0, 980.0, -390.0])               # and lower end
COL_R = 24.0
# GUESSES until Sam scans the bare frame (same ones as the first go)
FIREWALL_X = 612
DASH_BOTTOM_Y = 736

# screen: 273 x 192 x 41 bezel, 217 x 135 cut-out
SCR = (273.0, 192.0, 41.0)
SCR_C = np.array([372.0, 1040.0, 0.0])                 # centre of the glass
SCR_TILT = 14.0                                        # deg, glass faces up
# speakers (Kenwood KFC-2053MRB, 230 frame, 185 cut-out): centre of the mounting face
SPK_Y, SPK_Z, SPK_X = 864.0, 445.0, 392.0
SPK_UP, SPK_IN = 6.0, 6.0                             # deg, fires up and in at the seats
SPK_FRAME_R = 115.0

BEZEL_T = 6.0                                          # GUESS: thickness of the screen's front flange
CUTOUT = (218.5, 136.5)                                # listing 217 x 135 + clearance

SEED = 2013


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


# screen frame: u right (z), v up along the glass, m out of the glass at the seats
_t = np.radians(SCR_TILT)
SCR_M = np.array([-np.cos(_t), np.sin(_t), 0.0])
SCR_V = np.array([np.sin(_t), np.cos(_t), 0.0])
COL_D = unit(COL_B - COL_A)


def spk_frame(side):
    """centre, normal (at the seats), right, up of a speaker's mounting face. side -1 driver, +1 passenger."""
    a, b = np.radians(SPK_UP), np.radians(SPK_IN)
    n = unit([-np.cos(a) * np.cos(b), np.sin(a), -side * np.cos(a) * np.sin(b)])
    r = unit(np.cross([0, 1, 0], -n)) * 1.0
    u = np.cross(-n, r)
    c = np.array([SPK_X, SPK_Y, side * SPK_Z])
    return c, n, r, u


# ------------------------------------------------------------------ distance-field helpers
def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b + (a - b) * h - k * h * (1.0 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def sstep(e0, e1, v):
    t = np.clip((v - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def rbox2(px, py, hx, hy, r):
    qx, qy = np.abs(px) - hx + r, np.abs(py) - hy + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def rbox3(px, py, pz, hx, hy, hz, r):
    qx, qy, qz = np.abs(px) - hx + r, np.abs(py) - hy + r, np.abs(pz) - hz + r
    out = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2 + np.maximum(qz, 0) ** 2)
    return out + np.minimum(np.maximum(np.maximum(qx, qy), qz), 0) - r


def capsule(x, y, z, a, b, ra, rb=None):
    rb = ra if rb is None else rb
    a = np.asarray(a, float); b = np.asarray(b, float)
    ba = b - a
    px, py, pz = x - a[0], y - a[1], z - a[2]
    t = np.clip((px * ba[0] + py * ba[1] + pz * ba[2]) / float(ba @ ba), 0.0, 1.0)
    return np.sqrt((px - ba[0] * t) ** 2 + (py - ba[1] * t) ** 2 + (pz - ba[2] * t) ** 2) - (ra + (rb - ra) * t)


def ellipsoid(x, y, z, c, r):
    k = np.sqrt(((x - c[0]) / r[0]) ** 2 + ((y - c[1]) / r[1]) ** 2 + ((z - c[2]) / r[2]) ** 2)
    return (k - 1.0) * min(r)


def scr_local(x, y, z):
    """vehicle -> screen frame (u, v, w): w is depth INTO the dash from the glass."""
    px, py = x - SCR_C[0], y - SCR_C[1]
    u = z - SCR_C[2] + 0 * px
    v = px * SCR_V[0] + py * SCR_V[1]
    w = -(px * SCR_M[0] + py * SCR_M[1])
    return u, v, w


def scr_world(u, v, w):
    return SCR_C + np.array([0, 0, 1.0]) * u + SCR_V * v - SCR_M * w


# ------------------------------------------------------------------ the armour plates along the top
def crest_plates():
    """[(centre, half-length along z, half-width, height, lean)] : big keeled plates, mixed sizes."""
    rng = np.random.default_rng(SEED)
    out = []
    for side in (-1, 1):
        s = 232.0
        while s < 548:
            L = rng.uniform(26, 44) * (1.15 - 0.35 * (s - 232) / 316)       # bigger near the head
            h = L * rng.uniform(0.62, 0.95)
            s += L
            droop = 14 * sstep(380, 575, s)
            out.append((np.array([392 + rng.uniform(-5, 5), 1127 - droop, side * s]), L, rng.uniform(15, 20), h,
                        side * rng.uniform(0.10, 0.30)))
            s += L * rng.uniform(0.72, 0.9)
    return out


CREST = crest_plates()


# ------------------------------------------------------------------ tooth layout (sockets are in the sculpt)
def tooth_layout():
    """Every tooth: dict(base, dir, length, width, hook). Upper teeth hang from the top lip, lower ones
    stand on the bottom lip. Sizes are mixed on purpose (Sam: not uniform), a few big fangs, odd gaps."""
    rng = np.random.default_rng(SEED + 7)
    teeth = []
    for side in (-1, 1):
        c, n, r, u = spk_frame(side)
        # upper row along the lip, from the screen pod to the cheek
        s = 222.0
        while s < 548:
            fang = rng.random() < 0.22
            L = rng.uniform(64, 88) if fang else rng.uniform(30, 56)
            wd = L * rng.uniform(0.36, 0.44)
            s += wd * 0.5
            col_gap = side < 0 and abs(s - 390) < 58                 # the steering column bites through here
            if not col_gap and s < 550:
                droop = 14 * sstep(380, 575, s)
                base = np.array([368 + rng.uniform(-3, 3), 1057 - droop + rng.uniform(-2, 3), side * s])
                d = unit([0.16 + rng.uniform(-0.08, 0.1), -1.0, side * rng.uniform(-0.16, 0.16)])
                teeth.append(dict(base=base, dir=d, length=L, width=wd, hook=np.array([1.0, 0, 0]) * rng.uniform(0.18, 0.34),
                                  row="upper", side=side))
            s += wd * 0.5 + rng.uniform(3, 12) + (rng.uniform(10, 22) if rng.random() < 0.12 else 0)
        # lower row: round the bottom of the speaker ring, standing up
        a = 205.0
        while a < 335:
            L = rng.uniform(20, 38) * (1.35 if rng.random() < 0.25 else 1.0)
            wd = L * rng.uniform(0.36, 0.46)
            da = np.degrees(wd / 124.0)
            a += da * 0.5
            ar = np.radians(a)
            base = c + 124.0 * (np.cos(ar) * r * side + np.sin(ar) * u) + n * 13.0
            d = unit(-(np.cos(ar) * r * side + np.sin(ar) * u) * 0.45 + np.array([0, 1.0, 0]) * 0.9 + n * 0.15 + r * rng.uniform(-0.2, 0.2))
            teeth.append(dict(base=base, dir=d, length=L, width=wd, hook=-n * rng.uniform(0.15, 0.3), row="lower", side=side))
            a += da * 0.5 + rng.uniform(5, 15)
    return teeth


TEETH = tooth_layout()


# ------------------------------------------------------------------ the sculpt
def mouth2d(s, y):
    """Outline of the mouth opening seen from the seats (s = |z|): < 0 inside."""
    circ = np.hypot(s - SPK_Z, y - SPK_Y) - 121.0
    droop = 14 * sstep(380, 575, s)
    slot = rbox2(s - 386.0, y - (972.0 - droop * 0.5), 174.0, 74.0, 34.0)
    return smin(circ, slot, 14.0)


def field(x, y, z):
    """Returns (d, mask). d < 0 inside the dash. mask 1 where armour scales go, 0 where the skin stays smooth."""
    s = np.abs(z)
    side = np.where(z < 0, -1.0, 1.0)
    droop = 14 * sstep(380, 575, s)

    # body: a deep jaw block with a fat upper lip rolled along its top front edge
    bot = 850.0 - (850.0 - DASH_BOTTOM_Y) * sstep(150, 320, s)
    top = 1066.0 - droop
    core = rbox2(x - 492.0, y - (bot + top) / 2, 120.0, (top - bot) / 2, 30.0)
    lip_r = 40.0 + 5.0 * np.cos(s / 575.0 * np.pi * 2.6)                       # the lip swells and thins a little
    lip = np.hypot(x - 398.0, y - (1092.0 - droop)) - lip_r
    d2 = smin(core, lip, 16.0)
    # lower lip: a jutting bottom jaw each side
    jaw = np.hypot(x - (372.0 - 6 * sstep(200, 420, s)), y - (bot + 26.0)) - 27.0
    d2 = smin(d2, jaw, 14.0)
    # ends: rounded cheeks at the cage
    R = 34.0
    qa, qb = np.maximum(d2 + R, 0), np.maximum(s - CAGE_IN_Z + R, 0)
    d = np.hypot(qa, qb) - R + np.minimum(np.maximum(d2 + R, s - CAGE_IN_Z + R), 0)

    # skull: the screen pod, cheek bones, brow
    u, v, w = scr_local(x, y, z)
    pod = rbox3(u, v + 24.0, w - 74.0, 176.0, 138.0, 84.0, 46.0)
    d = smin(d, pod, 34.0)
    au = np.abs(u)
    cheek = ellipsoid(au, v, w, (194.0, 78.0, 6.0), (52.0, 56.0, 62.0))
    d = smin(d, cheek, 22.0)
    snout = ellipsoid(au, v, w, (0.0, -136.0, 30.0), (150.0, 46.0, 64.0))
    d = smin(d, snout, 26.0)
    # brow: low in the middle, peaks over each eye, then sweeps down the outside (angry)
    b1 = capsule(au, v, w, (0.0, 126.0, -58.0), (112.0, 140.0, -58.0), 26.0, 32.0)
    b2 = capsule(au, v, w, (112.0, 140.0, -58.0), (214.0, 128.0, -46.0), 32.0, 24.0)
    b3 = capsule(au, v, w, (214.0, 128.0, -46.0), (256.0, 74.0, -8.0), 24.0, 13.0)
    brow = np.minimum(np.minimum(b1, b2), b3)
    d = smin(d, brow, 13.0)
    # nose ridge down the middle of the brow
    d = smin(d, capsule(au, v, w, (0.0, 146.0, -52.0), (0.0, 124.0, -80.0), 15.0, 11.0), 10.0)

    # steering column collar (driver side): a neck ring the column passes through
    px, py, pz = x - COL_A[0], y - COL_A[1], z - COL_A[2]
    t = px * COL_D[0] + py * COL_D[1]
    rad = np.sqrt(np.maximum(px * px + py * py + pz * pz - t * t, 0))
    collar = smax(rad - 52.0, np.abs(t - 214.0) - 44.0, 10.0)
    d = smin(d, collar, 12.0)

    # crest plates
    for c, L, wd, h, lean in CREST:
        if abs(c[2]) > 0:
            dz = z - c[2]
            near = np.abs(dz) < L + 12
            if not np.any(near):
                continue
            yy = y - c[1] - lean * dz * 0.35
            body = ellipsoid(x, yy, z, (c[0], 0.0, c[2]), (wd, h, L))
            keel = ellipsoid(x, yy, z, (c[0] + 3.0, h * 0.25, c[2]), (4.5, h * 1.45, L * 0.8))
            d = smin(d, np.minimum(body, keel), 5.0)

    # gum sockets: a black collar swells out of the lip round the root of every tooth
    for tooth in TEETH:
        b, dr, L, wd = tooth["base"], tooth["dir"], tooth["length"], tooth["width"]
        near = (np.abs(z - b[2]) < wd + 16)
        if not np.any(near):
            continue
        gum = capsule(x, y, z, b - dr * (wd * 0.9), b + dr * (wd * 0.42), wd * 0.72, wd * 0.60)
        d = smin(d, gum, 6.0)

    # ---- carving
    mask = np.ones_like(d)
    # mouth: everything in front of the speaker plane, inside the mouth outline
    m2 = mouth2d(s, y)
    nx, ny, nz = spk_frame(1)[1]
    pd = (x - SPK_X) * nx + (y - SPK_Y) * ny + (s - SPK_Z) * nz        # > 0 in front of the plane
    cut = smax(m2, -pd, 8.0)
    d = smax(d, -cut, 7.0)
    # palate ridges across the roof of the mouth (smooth skin, no scales)
    inm = (1.0 - sstep(-14.0, -4.0, m2)) * sstep(-6.0, 0.0, -np.abs(pd)) 
    d = d - 1.3 * inm * np.sin((y + 0.25 * s) * (2 * np.pi / 15.0))
    mask = mask * sstep(-2.0, 5.0, np.maximum(m2, -pd - 4.0))
    # screen pocket + a 2 mm step so the bezel sits flush
    # screen: a recess the bezel drops into, then the 217 x 135 cut-out its body goes through (clips grip the panel)
    pocket = rbox3(u, v, w + 60.0 - BEZEL_T / 2, SCR[0] / 2 + 1.5, SCR[1] / 2 + 1.5, 60.0 + BEZEL_T / 2, 3.0)
    d = np.maximum(d, -pocket)
    d = np.maximum(d, -rbox3(u, v, w - 20.0, CUTOUT[0] / 2, CUTOUT[1] / 2, 60.0, 1.0))
    mask = mask * sstep(2.0, 9.0, pocket)
    # switch strip under the screen
    sw = rbox3(u, v + 131.0, w + 60.0 - 5.0, 112.0, 23.0, 60.0, 8.0)
    d = np.maximum(d, -sw)
    mask = mask * sstep(1.0, 6.0, sw)
    # eye sockets
    eye = capsule(au, v, w, EYE, (EYE[0] - 4.0, EYE[1] - 14.0, EYE[2] - 70.0), 25.0, 30.0)
    d = smax(d, -eye, 5.0)
    mask = mask * sstep(0.0, 6.0, eye)
    # column hole
    hole = rad - 38.0
    d = smax(d, -np.where(z < 0, hole, 1e3), 3.0)
    # tooth sockets (the red tooth root plugs in 9 mm)
    for tooth in TEETH:
        b, dr, L, wd = tooth["base"], tooth["dir"], tooth["length"], tooth["width"]
        near = (np.abs(z - b[2]) < wd + 6)
        if not np.any(near):
            continue
        sock = capsule(x, y, z, b - dr * 9.0, b + dr * 30.0, wd * 0.5 + 0.15)
        d = np.maximum(d, -sock)
        mask = mask * sstep(0.5, 4.0, sock)
    # nothing behind the cowl line or on the back gets scales
    mask = mask * (1.0 - sstep(455.0, 475.0, x))
    return d, mask


EYE = (194.0, 80.0, -30.0)      # in the screen frame (|u|, v, w)
EYE_R = 21.0


def scale_size(p):
    """Wanted scale size (mm) at a point: big plates up top and on the brow, small round the lips and eyes."""
    y = p[:, 1]
    s = np.abs(p[:, 2])
    big = sstep(1075.0, 1135.0, y)
    size = 13.0 + 20.0 * big
    u, v, w = scr_local(p[:, 0], y, p[:, 2])
    near_eye = np.sqrt((np.abs(u) - EYE[0]) ** 2 + (v - EYE[1]) ** 2 + (w - EYE[2]) ** 2)
    size = size * (0.45 + 0.55 * sstep(22.0, 75.0, near_eye))
    return size


def poisson_seeds(P, size, rng):
    """Pick scale centres on the surface, spaced by the local scale size (dart throwing on a hash grid)."""
    order = rng.permutation(len(P))
    cell = 8.0
    grid = {}
    keep = []
    for i in order:
        p = P[i]; r = size[i]
        k = (int(p[0] // cell), int(p[1] // cell), int(p[2] // cell))
        n = int(r // cell) + 1
        ok = True
        for a in range(k[0] - n, k[0] + n + 1):
            for b in range(k[1] - n, k[1] + n + 1):
                for c in range(k[2] - n, k[2] + n + 1):
                    for j in grid.get((a, b, c), ()):
                        q = P[j]
                        if (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2 < (0.5 * (r + size[j])) ** 2:
                            ok = False; break
                    if not ok: break
                if not ok: break
            if not ok: break
        if ok:
            grid.setdefault(k, []).append(i); keep.append(i)
    return np.array(keep)


def build_field(vox=1.25, scales=True, log=print):
    """The finished sculpt as a grid: (D, origin). D < 0 inside."""
    from skimage import measure
    from scipy.spatial import cKDTree
    t0 = time.time()
    x0, x1, y0, y1, z0, z1 = 296.0, 640.0, 728.0, 1224.0, -592.0, 592.0
    xs = np.arange(x0, x1 + vox, vox, dtype=np.float32)
    ys = np.arange(y0, y1 + vox, vox, dtype=np.float32)
    zs = np.arange(z0, z1 + vox, vox, dtype=np.float32)
    D = np.empty((len(xs), len(ys), len(zs)), np.float32)
    M = np.empty_like(D)
    step = 48
    for k in range(0, len(zs), step):
        X, Y, Z = np.meshgrid(xs, ys, zs[k:k + step], indexing="ij")
        d, m = field(X, Y, Z)
        D[:, :, k:k + step] = d; M[:, :, k:k + step] = m
    log(f"field {D.shape} {time.time() - t0:.0f}s")
    org = np.array([x0, y0, z0])
    if scales:
        rng = np.random.default_rng(SEED + 3)
        st = max(1, int(round(2.5 / vox)))
        v, f, _, _ = measure.marching_cubes(D[::st, ::st, ::st], 0.0, spacing=(vox * st,) * 3)
        v = v + org
        v = v[v[:, 0] < 480.0]
        if len(v) > 400000:
            v = v[rng.choice(len(v), 400000, replace=False)]
        size = scale_size(v)
        seeds = poisson_seeds(v, size, rng)
        S, Ssize = v[seeds], size[seeds]
        log(f"{len(S)} scales {time.time() - t0:.0f}s")
        tree = cKDTree(S)
        band = np.argwhere((np.abs(D) < 5.0) & (M > 0.01))
        P = band * vox + org
        dist, idx = tree.query(P, k=2, workers=-1)
        sz = Ssize[idx[:, 0]]
        edge = (dist[:, 1] - dist[:, 0]) * 0.5                       # ~ distance to the crack between two scales
        gw = 1.1 + 0.035 * sz                                        # crack half-width
        depth = 0.9 + 0.055 * sz                                     # how proud a scale stands
        up = sstep(0.0, 1.0, edge / gw)
        dome = np.clip(1.0 - (dist[:, 0] / (0.62 * sz)) ** 2, 0.0, 1.0)
        h = depth * up * (0.72 + 0.28 * dome)
        bi = tuple(band.T)
        D[bi] -= (h * M[bi]).astype(np.float32)
        log(f"scales cut {time.time() - t0:.0f}s")
    return D, org


def mesh_of(D, org, vox, level=0.0):
    from skimage import measure
    v, f, _, _ = measure.marching_cubes(D, level, spacing=(vox,) * 3)
    return (v + org).astype(np.float32), f[:, ::-1].astype(np.int32)


def build(vox=1.25, scales=True, log=print):
    D, org = build_field(vox, scales, log)
    return mesh_of(D, org, vox)


# ------------------------------------------------------------------ teeth, eyes (the red parts)
def tooth_mesh(t, n_ring=14, n_seg=20):
    """A curved, slightly flattened fang with a root plug. Returns (V, F)."""
    b, dr, L, wd = t["base"], t["dir"], t["length"], t["width"]
    hook = t["hook"] - dr * (t["hook"] @ dr)
    side = unit(np.cross(dr, hook if np.linalg.norm(hook) > 1e-6 else [0, 0, 1.0]))
    fwd = unit(np.cross(side, dr))
    rings = []
    root = 8.5
    ts = np.concatenate([[-root / L, -0.02], np.linspace(0.0, 1.0, n_seg) ** 0.85])
    for tt in ts:
        c = b + dr * (L * tt) + (hook * L) * (max(tt, 0) ** 2)
        if tt <= 0:
            ra = rb = wd * 0.5
        else:
            prof = (1.0 - tt ** 1.7) ** 0.75
            ra = max(wd * 0.5 * prof, 0.35)            # across the jaw
            rb = max(wd * 0.5 * prof * 0.86, 0.3)      # front to back, a touch thinner
        ang = np.linspace(0, 2 * np.pi, n_ring, endpoint=False)
        rings.append(c + np.outer(np.cos(ang), side) * ra + np.outer(np.sin(ang), fwd) * rb)
    V = np.vstack(rings + [rings[0].mean(0, keepdims=True), rings[-1].mean(0, keepdims=True)])
    F = []
    for i in range(len(rings) - 1):
        for j in range(n_ring):
            a, b2 = i * n_ring + j, i * n_ring + (j + 1) % n_ring
            c2, d2 = a + n_ring, b2 + n_ring
            F += [(a, b2, c2), (b2, d2, c2)]
    ca, cb = len(V) - 2, len(V) - 1
    last = (len(rings) - 1) * n_ring
    for j in range(n_ring):
        F += [(ca, (j + 1) % n_ring, j), (cb, last + j, last + (j + 1) % n_ring)]
    return V, np.array(F)


def write_ply(path, V, F):
    with open(path, "wb") as fh:
        fh.write((f"ply\nformat binary_little_endian 1.0\nelement vertex {len(V)}\nproperty float x\nproperty float y\n"
                  f"property float z\nelement face {len(F)}\nproperty list uchar int vertex_indices\nend_header\n").encode())
        fh.write(np.asarray(V, "<f4").tobytes())
        rec = np.empty(len(F), dtype=[("n", "u1"), ("v", "<i4", 3)])
        rec["n"] = 3; rec["v"] = F
        fh.write(rec.tobytes())


def main():
    args = sys.argv[1:]
    vox = float(args[args.index("--vox") + 1]) if "--vox" in args else 1.25
    os.makedirs(OUT, exist_ok=True)
    V, F = build(vox, scales="--plain" not in args)
    write_ply(os.path.join(OUT, "rex_body.ply"), V, F)
    tv, tf, o = [], [], 0
    for t in TEETH:
        v, f = tooth_mesh(t)
        tv.append(v); tf.append(f + o); o += len(v)
    write_ply(os.path.join(OUT, "rex_teeth.ply"), np.vstack(tv), np.vstack(tf))
    info = dict(vox=vox, teeth=len(TEETH), crest_plates=len(CREST),
                tooth_lengths=sorted(round(float(t["length"]), 1) for t in TEETH),
                bounds=[V.min(0).round(1).tolist(), V.max(0).round(1).tolist()])
    json.dump(info, open(os.path.join(OUT, "rex.json"), "w"), indent=1)
    print(json.dumps({k: info[k] for k in ("teeth", "crest_plates", "bounds")}))


if __name__ == "__main__":
    main()
