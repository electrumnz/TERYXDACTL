"""Printed T. rex dash, second go (19 Dec 2026): the whole dash SCULPTED as one armoured T. rex face.

The first go (PR #117) was a flat-sided box with the look bolted on. This one is drawn from scratch as
a solid sculpt (a distance field on a fine grid, then turned into a mesh), so the padding, the leather
grain, the stitches and the tooth joints are REAL geometry that prints, not a render trick.

Frame: the vehicle model's own (x forward, y up, z right, millimetres, origin on the ground
mid-wheelbase, driver on the LEFT, z < 0), checked against dash/web/model/data/teryx-parts.glb.

    pip install numpy scipy scikit-image trimesh manifold3d
    python cad/dash/rex_sculpt.py [--vox 1.25]      # writes cad/dash/out/rex_*.ply + rex.json

The look is the Armour photo Sam picked (/mnt/project-files/printed-dash/ai/armour_*.jpg): a padded loaf
in black Jurassic leather with red stitching, a raised screen pod with a pointed chin, a round claw-slashed
plate over each Kenwood 8, big hide plates along the top deck. Where the photo has cone spikes, red teeth
of mixed sizes stand along the shoulder, each gripped by a jagged black spike joint (no red strip).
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
DASH_BOTTOM_Y = 734

# screen: 273 x 192 x 41 bezel, 217 x 135 cut-out
SCR = (273.0, 192.0, 41.0)
SCR_OFF = 50.0                                        # the screen sits this far towards the passenger (the reference is off-centre)
SCR_C = np.array([380.0, 1006.0, SCR_OFF])                 # centre of the glass
SCR_TILT = 14.0                                        # deg, glass faces up
# speakers (Kenwood KFC-2053MRB, 230 frame, 185 cut-out): centre of the mounting face
SPK_Y, SPK_Z, SPK_X = 912.0, 396.0, 384.0
BULGE_D = 40.0       # the driver's side of the face swells this far towards the driver (the reference's depth; Sam, 22 Dec: the full 40 mm). The speaker moves out with it
SPK_Y_PASS = 954.5
SPK_Z_PASS = 413.5   # traced from the reference: in and up, the ring almost touches the curl
# (was 914 / 445)                                    # the passenger's speaker sits higher (the reference); the driver's is held low by the steering column
SPK_UP_D = -4.0         # driver's plate tilts down a little: in the reference it reads wider than tall (checker, 0a9e3d3)
SPK_UP, SPK_IN = 4.0, 6.0
SPK_IN_P = 4.0          # passenger plate: the checker's fit to the reference's ring OUTLINE (8c968b6): normal (-0.995, 0.070, -0.070). Its depth-plane fit (12.6 up) stood the ring upright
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
    a, b = np.radians(SPK_UP_D if side < 0 else SPK_UP), np.radians(SPK_IN if side < 0 else SPK_IN_P)
    n = unit([-np.cos(a) * np.cos(b), np.sin(a), -side * np.cos(a) * np.sin(b)])
    r = unit(np.cross([0, 1, 0], -n)) * 1.0
    u = np.cross(-n, r)
    c = np.array([SPK_X - (BULGE_D if side < 0 else 0.0), SPK_Y if side < 0 else SPK_Y_PASS, -SPK_Z if side < 0 else SPK_Z_PASS])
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


SEAM_Y = 1050.5          # print seam across the upper face (rex_parts cuts here): a crack between two scale rows hides it
FRAME_SKY = 1134.0       # nothing in front of the scute band stands higher than this near the screen
HOOD_HUMP = 42.0         # the face top rises this much behind the screen: the surround's top rolls up into the top band (the reference)


def hump(z):
    """How much higher the face top is at z: full behind the screen, gone 80 mm either side of the surround."""
    a = np.asarray(z, float) - 50.0
    return HOOD_HUMP * (1.0 - np.where(a > 0, sstep(150.0, 215.0, a), sstep(120.0, 230.0, -a)))


SHOULDER_Y = 1090.0      # top of the face. The top band stands 40 mm higher behind it: the reference's band of big scutes, with the spikes on the lip in front of it
TOOTH_X = 402.0          # the teeth stand along the top front edge


# ------------------------------------------------------------------ teeth along the top edge
def tooth_layout():
    """Every tooth: dict(base, dir, length, width, hook, phase). They stand along the shoulder where the
    face meets the top deck (where the photo has its cone spikes). Mixed sizes on purpose (Sam: not
    uniform, shaped like the Jaws ones): a few big fangs, odd gaps, each leaning its own way."""
    rng = np.random.default_rng(SEED + 7)
    teeth = []
    eye, brow = np.array([-350.0, 1450.0]), np.array([1277.0, 874.0])       # same GUESSED sight line as the check in rex_parts
    for side in (-1, 1):
        s = 226.0 + side * SCR_OFF
        while s < 556:
            # T. rex mouth: thick curved fangs of every size in no order, some crowded shoulder to shoulder,
            # a stub next to a big one, the odd gap where one has fallen out
            r = rng.random()
            L = rng.uniform(58, 78) if r < 0.34 else rng.uniform(36, 54) if r < 0.74 else rng.uniform(18, 28)
            d = unit([-0.20 + rng.uniform(-0.16, 0.14), 1.0, rng.uniform(-0.32, 0.32)])
            droop = 12.0 * sstep(380, 575, s)
            base = np.array([TOOTH_X + rng.uniform(-4, 4), SHOULDER_Y + float(hump(side * s)) - 17.0 - droop, side * s])
            # driver's side: never taller than 10 mm under the driver's line of sight to the front of the bonnet.
            # passenger's side may stand up to 12 mm over that line (Sam: bigger, more aggressive)
            line = eye[1] + (brow[1] - eye[1]) * (base[0] - eye[0]) / (brow[0] - eye[0])
            L = min(L, (line + (-10.5 if side < 0 else 12.0) - base[1]) / d[1])
            wd = L * rng.uniform(0.46, 0.58)
            if s + wd * 0.5 < 566:
                base[2] = side * (s + wd * 0.5)
                teeth.append(dict(base=base, dir=d, length=L, width=wd, side=side, row="top",
                                  hook=np.array([1.0, 0, 0]) * rng.uniform(0.24, 0.42), phase=rng.uniform(0, 6.28)))
            g = rng.random()
            s += wd + (rng.uniform(2, 7) if g < 0.55 else rng.uniform(12, 24) if g < 0.88 else rng.uniform(34, 50))
    return teeth


DROOP = 12.0
TEETH = tooth_layout()
JOINTS = False           # Sam 23 Dec: teeth parked while the shape is matched, so no spike joints on the top edge either
JOINT_T = 2.6            # how thick the black spike joint is round a tooth
JOINT_SPIKES = 5


def tooth_radius(t, tt):
    """Tooth radius at tt = distance along it / length (0 at the gum, 1 at the tip)."""
    return t["width"] * 0.5 * np.clip(1.0 - np.clip(tt, 0, 1) ** 1.7, 0, 1) ** 0.75


def tooth_axes(t):
    dr = t["dir"]
    hook = t["hook"] - dr * (t["hook"] @ dr)
    side = unit(np.cross(dr, hook))
    fwd = unit(np.cross(side, dr))
    return dr, hook, side, fwd


def tooth_local(t, x, y, z):
    """(along / length, radial distance from the curved centre line, angle round it)"""
    dr, hook, side, fwd = tooth_axes(t)
    b, L = t["base"], t["length"]
    px, py, pz = x - b[0], y - b[1], z - b[2]
    al = (px * dr[0] + py * dr[1] + pz * dr[2]) / L
    k = np.clip(al, 0, 1.2) ** 2 * L
    qx, qy, qz = px - hook[0] * k, py - hook[1] * k, pz - hook[2] * k
    a = qx * side[0] + qy * side[1] + qz * side[2]
    c = qx * fwd[0] + qy * fwd[1] + qz * fwd[2]
    return al, np.hypot(a, c), np.arctan2(c, a)


# ------------------------------------------------------------------ the sculpt
POD_HALF = 182.0


def pod_outline(u, v):
    """Screen hood seen square on (the reference): a squarish padded block with rounded corners and a flat
    top, a touch wider at the bottom where the piping curls out into an ear. < 0 inside."""
    hx = 190.0 + 34.0 * (1.0 - sstep(-110.0, -10.0, v)) + 20.0 * (u < 0)        # wider on the driver's side (the reference)
    return rbox2(u * 190.0 / hx, v + 1.0, 190.0, 153.0, 42.0)


PICTURE = (217.0, 136.0)      # the lit picture (GUESS: centred in the 273 x 192 frame; Sam to measure)
FLAP_EDGE = 2.4               # flap thickness at its edge
SCR_GAP = 0.5                 # between the back of the flap and the screen's face


def screen_opening(u, v):
    """The hole in the leather round the picture: never covers the picture, wanders up to ~9 mm out
    over the black frame like hide torn back. < 0 in the hole."""
    a = np.arctan2(v / (PICTURE[1] / 2), u / (PICTURE[0] / 2))
    rag = 2.0 + 1.9 * np.sin(7 * a + 1.0) + 1.5 * np.sin(17 * a + 2.3) + 1.1 * np.sin(31 * a + 0.4) + 1.0 * np.sin(53 * a + 4.0)
    if not LEATHER:
        rag = 0.0 * a          # smooth finish for now: a clean edge round the picture
    return rbox2(u, v, PICTURE[0] / 2 + 1.5, PICTURE[1] / 2 + 1.5, 7.0) - np.maximum(rag, 0.0)


LIP_U, LIP_V = (-131.5, 120.0), (-80.0, 92.0)     # the recess mouth hugs the picture (checker, 21 Dec: the old one was 16-38 mm too big)


def lip_outline(u, v):
    """Mouth of the screen recess, where the red piping runs: a rounded rectangle close round the
    picture, a little wider on the driver's side as in the reference. < 0 inside."""
    cu, cv = (LIP_U[0] + LIP_U[1]) / 2, (LIP_V[0] + LIP_V[1]) / 2
    r = np.where((np.asarray(u) < cu) & (np.asarray(v) > cv), 52.0, 34.0)     # 25 Dec: the reference's top left corner is a wide sweep
    return rbox2(u - cu, v - cv, (LIP_U[1] - LIP_U[0]) / 2, (LIP_V[1] - LIP_V[0]) / 2, r)      # self audit, 24 Dec: the reference's opening has big round corners


def pod_cut_outline(u, v):
    """Outline of the pull-out screen surround (the print cut): big enough for the screen's whole case."""
    return rbox2(u, v, 141.0, 104.0, 20.0)


# The red lines of the reference, traced off it (its red pixels mapped flat through the screen's corners)
# and given here in the (z, y) plane seen from the cab.
# LINE_RIM: leaves the driver's speaker ring, climbs to the screen, runs up its left side, across the top and
#   down the right side, swings far out in a curl at the hood's lower right corner, then carries on down and
#   left as the bottom line of the lower roll (the bottom-edge line takes over at z = -110).
# LINE_ROLL: the top of the lower roll. Starts faded to nothing under the middle of the screen and waves
#   away to the driver's speaker ring.
# (z here is measured from the screen's centre line)
# passenger side of the mouth: the reference's bead as (across, up, proud of the glass), from the photo's depth
UNDER_ROLL = 7.0
LOW_DIP = 10.0
CURL_FILL = 10.0
LOW_EXTRA = 8.0
BACK_FALL = 0.0       # tried 16 (27 Dec): by eye it read as a dent beside the corner, not as the face falling away. Off until the whole shoulder is reshaped
ROLL_TAPER = 5.0
BEAD_PSIDE = [(100.5, 94.0, 24.6), (104.2, 90.0, 26.4), (108.6, 86.0, 27.1), (113.6, 82.0, 27.5), (117.1, 78.0, 28.3), (119.2, 74.0, 26.5), (120.2, 70.0, 29.5), (121.8, 66.0, 29.2), (122.7, 62.0, 28.6), (123.0, 58.0, 28.3), (123.0, 54.0, 27.9), (123.0, 50.0, 27.1), (123.0, 46.0, 26.1), (122.7, 42.0, 25.2), (122.1, 38.0, 24.6), (121.8, 34.0, 24.0), (121.8, 30.0, 23.4), (121.7, 27.5, 21.0), (121.4, 25.3, 20.2), (121.5, 23.1, 19.7), (121.7, 21.0, 19.3), (121.9, 18.8, 18.7), (122.2, 16.7, 17.9), (122.6, 14.6, 16.9), (123.0, 12.4, 15.7), (123.5, 10.3, 14.5), (124.0, 8.2, 13.5), (124.7, 6.1, 12.8), (125.3, 4.1, 12.0), (126.1, 2.0, 11.2), (126.9, 0.0, 10.7), (127.7, -2.0, 10.5), (128.6, -4.0, 10.4), (129.6, -5.9, 10.2), (130.7, -7.9, 10.1), (131.7, -9.8, 10.0), (132.9, -11.6, 9.9), (134.1, -13.4, 9.7), (135.3, -15.2, 9.5), (136.6, -17.0, 9.4), (137.9, -18.7, 9.4), (139.3, -20.4, 9.1), (140.8, -22.0, 8.8), (142.3, -23.6, 8.7), (143.8, -25.1, 8.8), (145.4, -26.6, 8.7), (147.0, -28.1, 8.4), (148.7, -29.4, 8.0), (150.4, -30.8, 7.7), (152.1, -32.0, 7.3), (153.9, -33.3, 6.8), (155.8, -34.4, 6.1), (157.6, -35.5, 5.5), (159.5, -36.5, 4.9), (161.5, -37.5, 4.2), (163.5, -38.4, 3.6), (165.5, -39.2, 3.2)]
# Its proud values below up 30 are read off the body and bead meshes of a build that already has the bead on this
# path (two builds: lay the path, build, read, build again). field() alone is 2 to 3 mm off here, as the feather pass
# in build_field reshapes this roll afterwards.
# (27 Dec: the bead rides the TOP of the roll beside the mouth (proudest body vertex per 4 mm of up, down to up -10),
#  now only down to up 30. Below that the roll tapers into the face (ROLL_TAPER in field()) and the bead follows the
#  lip, then the reference's own path in across/up, proud read off the new surface. Older note: then leaves it in one smooth curve (a cubic Bezier in across/up from the crest at up 20 to the curl, starting straight down the crest,
#  proud read off the body and bead meshes together, since the body alone has the bead's pocket in it: points
#  snapped one by one zigzagged into a kink). A path lower on the wall, at the reference's measured
#  height, was hidden from the reference's camera behind our taller roll: it showed as a gap. If the surface beside
#  the mouth's passenger side changes, work this path out again from rex_body.ply and ray-test it from REF_CAM's eye)
LINE_RIM = [(-628, 708), (-563, 708), (-493, 708), (-438, 716), (-388, 750), (-343, 785), (-326, 815), (-330, 850),
            (-275, 905), (-208, 945), (-160, 975), (-152, 984), (-145.5, 992), (-140.5, 1000), (-137, 1008), (-135.3, 1016), (-135, 1024), (-135, 1046), (-131.5, 1066), (-120, 1085), (-102, 1096.5), (-79, 1098.5),
            (86, 1098.5), (105, 1095), (119, 1084), (125, 1068), (123.5, 1040), (123.5, 1012), (126, 1001), (135.5, 994.2), (139.2, 988.8), (144.9, 983.8), (149.2, 979.0), (153.9, 976.2), (158.3, 973.1), (165.5, 970.0), (175.5, 966.2), (186.8, 962.5), (199.2, 958.8), (209.9, 953.8), (218.2, 948.4), (225, 938),
            (219, 912), (180, 888), (130, 871), (40, 864), (-3, 854), (-38, 839), (-73, 814), (-88, 803), (-100, 800), (-120, 798.5), (-150, 798), (-170, 796), (-190, 790.5), (-206, 780), (-222, 770.5)]      # 27 Dec: under the screen it sat 4 to 19 px above the reference's shelf (checker 2af72b1)
# (25 Dec, checker e72b879: the reference's line is an S, a flat shelf under the screen's left side then a steep climb)
# (24 Dec: the last three points run the curl's tail on into the roll's bottom line, as one unbroken sweep like the
# reference; it used to stop dead under the screen with a second line starting below it)
# top of the lower roll: black seam (no red) as far as the middle of the screen, then red, waving left
# until it runs into LINE_RIM beside the driver's speaker
LINE_ROLL = [(130, 871), (90, 877), (46, 879), (-28, 881), (-67, 889), (-100, 893), (-150, 890), (-200, 876), (-260, 848),
             (-300, 818), (-335, 790)]
_TREES = {}
# the padded lobe under the screen: bounded by the screen's bottom edge above and the red line (curl,
# then the line running back under the screen) below
LOBE_POLY = [(-185, 940), (-140, 930), (118, 930), (124, 981), (168, 974), (211, 960), (225, 938), (219, 912),
             (180, 888), (130, 871), (40, 853), (-40, 839), (-110, 831), (-178, 850)]
LOBE_PROUD = 26.0
LOBE_V = [-260.0, -192.0, -172.0, -152.0, -134.0, -116.0, -93.0, -72.0, -60.0]      # mm along the glass, below the screen centre
LOBE_H = [-60.0, -30.0, -14.0, 0.0, 8.0, 12.0, 9.0, 5.0, 2.0]                    # mm in front of the glass plane there


def lobe_depth(zr, y, where):
    """How far inside LOBE_POLY (mm, 0 outside), only worked out where `where` is set."""
    if "lobe" not in _TREES:
        _TREES["lobe"] = _line_tree(LOBE_POLY + LOBE_POLY[:1])
    out = np.zeros(np.broadcast(zr, y, where).shape, np.float32)
    zz, yy = np.broadcast_to(zr, out.shape)[where], np.broadcast_to(y, out.shape)[where]
    dist, _ = _TREES["lobe"].query(np.column_stack([zz, yy]))
    out[where] = np.where(in_poly(zz, yy, LOBE_POLY), dist, 0.0)
    return out


def _line_tree(pts):
    from scipy.spatial import cKDTree
    P = np.array(pts, float)
    for _ in range(3):                                   # round every corner
        Q = np.empty((2 * len(P), 2)); Q[0], Q[-1] = P[0], P[-1]
        Q[1:-1:2] = 0.75 * P[:-1] + 0.25 * P[1:]; Q[2:-1:2] = 0.25 * P[:-1] + 0.75 * P[1:]
        P = Q
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    t = np.concatenate([[0], np.cumsum(seg)])
    tt = np.arange(0, t[-1], 0.4)
    return cKDTree(np.column_stack([np.interp(tt, t, P[:, 0]), np.interp(tt, t, P[:, 1])]))


def line_dist(name, z, y, where):
    """Distance (mm, seen from the cab) to one of the traced red lines, only worked out where `where` is true."""
    if name not in _TREES:
        _TREES[name] = _line_tree(globals()[name])
    out = np.full(np.shape(z), 60.0, np.float32)
    zz, yy = np.broadcast_to(z, out.shape)[where], np.broadcast_to(y, out.shape)[where]
    if len(zz):
        out[where] = np.minimum(_TREES[name].query(np.column_stack([zz, yy]), workers=-1)[0], 60.0)
    return out


def curl_fill(u, v):
    """28 Dec: the face above the piping where it turns out into the curl (passenger side, under the screen's
    corner) was a hollow, 10 mm low against the reference, which is full and flat right down to the piping and
    then rolls off (checker 621c47c, fold83.py). The hollow turned the line into a corner."""
    # wider on the side away from the screen and tighter below the piping (checker 06ad5fb: 5 to 7 mm short out at
    # across 215 to 230, 2 mm too full just under the bead)
    return CURL_FILL * np.exp(-0.5 * ((u - 180.0) / np.where(u > 180.0, 36.0, 22.0)) ** 2 - 0.5 * ((v + 40.0) / np.where(v < -40.0, 10.0, 13.0)) ** 2)


def low_dip(z):
    """28 Dec: how much lower the lowest red line (and the edge under it) runs between the knee and the driver's
    speaker. The model's line met its driver's-end stretch in a corner where the reference has one sagging curve
    (checker f3c53c6: 21 px high at the corner, 12 and 7 px either side)."""
    return LOW_DIP * sstep(-110.0, -185.0, z) * (1.0 - sstep(-200.0, -295.0, z))


def low_extra(z):
    """... and how much further the edge drops than the line there, so a strip of leather shows under the line
    as in the reference: the line used to sit on the very edge, where it broke up and went thin."""
    return LOW_EXTRA * sstep(-80.0, -150.0, z) * (1.0 - sstep(-300.0, -350.0, z))


def dash_bottom(z):
    """Bottom edge of the dash at z. The driver's side hangs lower (the reference: the roll and its two red
    lines sweep under the driver's speaker). GUESS: knee room there is not measured."""
    return np.where(z < 0, smax(BOT_C - (BOT_C - BOT_D) * sstep(-70.0, -340.0, z) - low_dip(z) - low_extra(z), BOT_D, 8.0), BOT_C - (BOT_C - BOT_P) * sstep(150.0, 284.0, z))


def lip_lines(z, bot):
    """Top and bottom of the padded lower roll, as heights at z: the top is LINE_ROLL, the bottom is the
    bottom-edge line. The roll is on the driver's side and under the screen only (the reference)."""
    R = np.array(LINE_RIM[0:6] + LINE_ROLL[::-1], float)
    up = np.interp(z - SCR_OFF, R[:, 0], R[:, 1])
    # the line stays where the reference has it: the middle of the bottom edge was raised 14 mm (22 Dec), the line was not
    lift = 14.0 * np.where(z < 0, 1.0 - sstep(-70.0, -340.0, z), 1.0 - sstep(150.0, 284.0, z))
    # the line is set out from the edge as it was before the edge was dropped under it (28 Dec), less the sag
    b0 = np.where(z < 0, BOT_C - (BOT_C - BOT_D) * sstep(-70.0, -340.0, z) - low_dip(z), bot)
    lo = b0 - lift + 34.7 - 8.0 * sstep(-110.0, -340.0, z)
    # checker, 15f36f3: where the reference's line lands on the model (driver's end much higher, a dip under the screen)
    lo = np.maximum(lo + np.interp(z, [-417.0, -385.0, -367.0, -348.0, -328.0, -260.0, -210.0, -150.0, -109.0, -70.0, -44.0],
                                   [48.0, 36.0, 24.0, 12.0, 0.0, -12.0, -17.0, -7.0, -25.0, -13.0, 0.0]), bot + 3.0)      # 27 Dec: the reference's line falls away faster left of the knee (checker 60c835e)
    return up, lo


def in_poly(z, y, poly):
    """Points inside a polygon in the (z, y) plane (ray casting)."""
    P = np.array(poly, float)
    inside = np.zeros(np.shape(z), bool)
    for (z0, y0), (z1, y1) in zip(P, np.roll(P, -1, axis=0)):
        if y0 == y1:
            continue
        hit = ((y0 > y) != (y1 > y)) & (z < z0 + (y - y0) * (z1 - z0) / (y1 - y0))
        inside ^= hit
    return inside


# Leather panels: the seams divide the hide and every panel has its own texture (Sam, 21 Dec).
PANEL_SIZE = {"face": 28.0, "hood": 12.0, "chin": 13.0, "under": 10.0}       # scale size, mm; the roll is laid in rows
CHIN_POLY = LINE_RIM[6:12] + LINE_RIM[18:26] + LINE_ROLL[1:]


def panel_of(x, y, z):
    """Which leather panel a surface point is in: 0 face (big plates), 1 hood (pebbles), 2 chin (small scales,
    between the line round the screen and the roll's top seam), 3 roll (belly rows), 4 under (below the roll)."""
    bot = dash_bottom(z)
    up, lo = lip_lines(z, bot)
    u, v, w = scr_local(x, y, z)
    pan = np.zeros(np.shape(z), np.int8)
    pan[pod_outline(u, v) < 0] = 1
    pan[in_poly(z - SCR_OFF, y, CHIN_POLY)] = 2
    low = (z < 130.0 + SCR_OFF) & (x < 470.0)
    pan[low & (y < up) & (y > lo)] = 3
    pan[low & (y <= lo)] = 4
    return pan


def dash(t, half, pitch=13.0, on=8.5):
    """Stitch: capsule on a line. t = distance along the seam, half = distance off it."""
    return np.abs(half) - STITCH_R + 0 * t        # the photo has smooth red piping, not dashes


STITCH_R = 1.45


def field(x, y, z):
    """Returns (d, mask, st). d < 0 inside the dash. mask 1 where leather grain goes. st = stitch distance (< 0 in a stitch)."""
    s = np.abs(z)
    droop = DROOP * sstep(380, 575, s)

    # body: a padded loaf. Face block with a soft shoulder, the top deck rolled along behind it.
    bot = dash_bottom(z)
    top = SHOULDER_Y + hump(z) - droop
    # the driver's side swells towards the driver in one long soft curve (the reference; Sam: "the curvature of
    # the whole thing is quite soft"): full depth from the speaker outwards, easing away to nothing by the screen
    # surround, and easing off again towards the top edge so the spikes' lip stays put
    bg = BULGE_D * sstep(-235.0, -420.0, z - SCR_OFF) * (1.0 - sstep(1010.0, 1095.0, y))
    core = rbox2(x - (492.0 - bg / 2), y - (bot + top) / 2, 120.0 + bg / 2, (top - bot) / 2, 75.0)       # a fat rounded loaf, not a box
    # the lower half turns under on a tighter roll, so the face carries on down below the screen (the reference)
    core = np.minimum(core, rbox2(x - (492.0 - bg / 2), y - (3 * bot + top) / 4, 120.0 + bg / 2, (top - bot) / 4, 38.0))
    # top band: a fat roll along the top edge that stops at the FRONT of the car's red cowl strip, so the
    # red shows in a band above the scutes (the reference). Until 22 Dec this was a lid over the strip.
    # 23 Dec, from the reference's depth map: the shelf in front of the band is about 85 mm deep there and the band is
    # short and leans back. Ours: the band's foot is right at the cowl strip's front (58 mm of shelf, all the car allows
    # with the face where it is), and it leans back over the strip with a round top.
    xf = DECK_X0 + DECK_LEAN * np.maximum(y - 1128.0, 0.0)      # upright while the cowl strip (top y 1130) is behind it, leaning back above that
    deck = rbox2((x - xf) / 1.063 - 16.0, y - (DECK_TOP - 40.0 - DECK_DROOP * droop), 16.0, 40.0, 15.5)
    deck = np.maximum(deck, -(y - 1060.0))
    d2 = smin(core, deck, 10.0)
    # a small upstand along the back of the dash, under the windscreen (the reference)
    d2 = smin(d2, rbox2(x - (DECK_X1 - 13.0), y - (DECK_TOP + UPSTAND - 28.0 - DECK_DROOP * droop), 12.0, 28.0, 11.0), 10.0)
    # the red cap: a smooth painted-looking band behind the scutes, over the car's cowl strip (22 Dec, Sam: match the
    # render first; the car's own strip is too low to show over a scute band this tall)
    d2 = smin(d2, rbox2(x - (DECK_X1 + 52.0), y - (CAP_TOP - 30.0), 50.0, 30.0, 26.0), 3.0)
    R = 36.0
    qa, qb = np.maximum(d2 + R, 0), np.maximum(s - CAGE_IN_Z + R, 0)
    d = np.hypot(qa, qb) - R + np.minimum(np.maximum(d2 + R, s - CAGE_IN_Z + R), 0)

    # stay in front of the windscreen's lower frame bar (Body_WindscreenLower: from (645, 1056) up and back to (528, 1242))
    d = np.maximum(d, (x + 0.627 * (y - 1056.0) - WSCREEN_CLEAR) / 1.18)
    # nothing stands higher than the top band (the screen's brow melts into it), so the car's red cowl strip
    # behind always shows over the top
    d = -smin(-d, -(y - (DECK_TOP + UPSTAND + 1.0 + 80.0 * (x > DECK_X1 - 3.0))), 16.0)

    # screen cover: no separate box. The leather itself swells into a fat padded roll round the screen
    # (the reference), and a padded lower lip runs under it from speaker to speaker.
    u, v, w = scr_local(x, y, z)
    o = pod_outline(u, v)
    # A padded roll, not a block (Sam, 21 Dec: "the monitor surround angles back to dash are too harsh"),
    # and not a long ramp either (the checker, 22 Dec): full height for about 20 mm outside the piping,
    # then a rounded fold down to the face that ends about 50 mm out, as the reference's roll does.
    front_only = 1.0 - sstep(90.0, 130.0, w)
    q = lip_outline(u, v) - 16.0 * sstep(40.0, 90.0, v) - 13.0 * sstep(-60.0, -140.0, u) - 6.0 * sstep(60.0, 125.0, u) - 1.0 * sstep(70.0, 120.0, u) * sstep(45.0, 90.0, v)   # the roll is wider above the screen and on the driver's side (the reference)
    d = d - POD_PROUD * (1.0 - 0.95 * sstep(-100.0, -150.0, u) * sstep(-65.0, -30.0, v)) * (1.0 - sstep(POD_ROLL[0], POD_ROLL[1], q)) * (0.6 + 0.4 * sstep(-150.0, -95.0, v)) * front_only * (1.0 - sstep(DECK_X0 - 12.0, DECK_X0 + 2.0, x)) * (1.0 - 0.75 * sstep(-45.0, -20.0, v) * sstep(40.0, 130.0, u) * sstep(4.0, 26.0, lip_outline(u, v)) * (1.0 - sstep(30.0, 80.0, v)))     # lower on the passenger side, but full height at the piping (the flap over the screen's frame hangs off it) and at the top corner    # the pad stops at the scute band: it used to swell the band and the red cap behind the screen into a slab
    # under the spikes right of the frame's top corner the reference is one even swell; ours dipped 10 mm there
    # (checker, 6ce7a9c). A soft mound, no edges: a floor with a faded edge made a shelf here before.
    d = d - 4.0 * np.exp(-((u - 228.0) / 45.0) ** 2 - ((v - 100.0) / 40.0) ** 2) * front_only
    # the lower half of the frame's top-right corner held out 12 to 16 mm too long (checker, 0d04d9e, y 315 at 177 to
    # 200 across); a shallow wide hollow, no edges
    d = d + 6.0 * np.exp(-((u - 186.0) / 22.0) ** 2 - ((v - 72.0) / 17.0) ** 2) * front_only
    # a brow above the screen: the padded face carries on up for about 30 mm above the piping before it
    # folds back onto the top (the reference's band above the screen), in place of a 45 degree chamfer
    uc, uh = (LIP_U[0] + LIP_U[1]) / 2, (LIP_U[1] - LIP_U[0]) / 2 + 26.0
    brow = -smin(-rbox2(v - 91.0, w + 2.0 + 12.0 * sstep(45.0, 120.0, u) - 46.0 * sstep(146.0, 178.0, u), 14.0, 17.0, 13.0), -np.maximum(u - uc - (uh + 14.0), uc - uh - u), 20.0)     # a clear rounded rim, with a dip behind it before the scute band (the reference)
    brow = np.maximum(brow, (0.6 * (v - 85.0) - (w + 30.0)) / 1.17)      # its front leans back about 30 degrees (the reference's band faces up, not at the cab)
    if not REF_FACE:        # with the reference's own face in use the frame's top roll comes from its depth map
        d = smin(d, brow, 18.0)
    d = -smin(-d, -(y - (DECK_TOP + UPSTAND + 1.0 + 80.0 * (x > DECK_X1 - 3.0))), 16.0)      # the brow never tops the band either
    # the frame's skyline stays under the scute band, so the row shows between the red and the frame (checker, 0a9e3d3)
    d = -smin(-d, -(y - (FRAME_SKY + 60.0 * sstep(200.0, 250.0, np.abs(z - SCR_OFF)) + 200.0 * (x > DECK_X0 - 2.0))), 10.0)
    # the roll under the lobe stands a little further out than the face (the depth check), which
    # also tips the lobe to face upwards
    d = d - 7.0 * sstep(-105.0, -150.0, v) * sstep(-250.0, -215.0, v) * (1.0 - sstep(170.0, 230.0, np.abs(u))) * front_only
    # and under the screen the padded lobe that sticks out (Sam: "bottom of monitor is missing that
    # protruding part"): everything between the screen and the red line that curls round below it
    lobe_in = lobe_depth(z - SCR_OFF, y, (x < 480.0) & (np.abs(z - SCR_OFF) < 280.0) & (y > 780.0) & (y < 1010.0))
    # Sam, 22 Dec, circling it: "This lip / shelf thing is wrong". It was a flat-topped ledge with a gap under it.
    # Now ONE soft pad, set out from the glass plane as the reference's depth map reads: a few mm proud at the
    # screen's bottom edge, 17 mm at about 65 mm under it, back to the glass plane 40 mm further down, then on
    # down into the face with a rounded fillet. No flat top, no dip and no undercut.
    hp = np.interp(v - 8.0 * sstep(-20.0, 170.0, u), LOBE_V, LOBE_H)      # finishes higher towards the curl: it follows the S of the piping (checker, 9e4203c)
    # Sam, 22 Dec, two more marks: "why this harsh step out? not feathered like render?" (driver's side of the
    # screen pad) and "why this harsh step back" (passenger end of the pad under the screen). Same cause both
    # times: the face round the pad sat 20 to 30 mm too far back, so the pad read as a block stuck on. In the
    # reference the face beside the frame is as proud as the frame. So ONE blanket, set out from the glass plane:
    # the driver's-side face comes up to about 20 mm right beside the frame, the face from the pad to the
    # passenger ring to about 9 mm, and the pad under the screen is a lens with a long pointed left tip that
    # runs on into the curl. Everything fades out, nothing ends in a wall.
    def _bl(val, m):
        return val * m - 60.0 * (1.0 - m)
    # 24 Dec, by eye with the steering wheel hidden: this was a flat patch with its own top, bottom and left edges
    # (a raised rectangle between the frame and the driver's speaker). Now it runs from the face's top edge down
    # into the lower roll, rises gently towards the speaker's boss and thins out downwards, so nothing ends on it.
    cD, nD = spk_frame(-1)[:2]
    qD = np.stack([x - cD[0], y - cD[1], z - cD[2]], -1)
    aD = qD @ nD
    rrD = np.sqrt(np.maximum((qD ** 2).sum(-1) - aD ** 2, 0.0))
    PL = _bl(20.0 - 12.0 * sstep(-40.0, -175.0, v),
             sstep(-105.0 + 85.0 * sstep(-70.0, -120.0, v), -165.0 - 45.0 * sstep(-70.0, -120.0, v), u) * sstep(-175.0, -70.0, v) * sstep(PLATE_R + 8.0, PLATE_R + 60.0, rrD) * (1.0 - sstep(-330.0, -400.0, u)))
    # passenger side: the frame is lower there and the face beside it comes up to meet it, all the way up (the
    # mirror of Sam's first mark; checker's step scan, 3aa8450)
    PR = _bl(9.0 + 5.0 * sstep(-80.0, -20.0, v), sstep(40.0, 120.0, u) * (1.0 - sstep(290.0, 360.0, u)) * sstep(-205.0, -150.0, v) * (1.0 - sstep(62.0, 104.0, v)))
    PC = _bl(hp, sstep(-260.0, -20.0, u) * (1.0 - sstep(190.0, 250.0, u)))
    PP = smax(smax(PL, PR, 10.0), PC, 10.0)
    PP = _bl(PP, sstep(-4.0, 14.0, lip_outline(u, v)))                    # never over the screen's scoop
    pad = np.maximum(np.maximum(-(w + PP), w - 80.0), np.maximum(np.maximum(y - (top - 3.0), -(v + 235.0)), bot + 10.0 - y))
    pad = np.where(PP > -50.0, pad, 1e3)          # no ghost sheet where the blanket is switched off (the soft union would puff the whole dash up a few mm)
    d = smin(d, pad, 16.0)
    # the ear beside the curl keeps a lower, round-backed swell
    d = d - 9.0 * sstep(0.0, 50.0, lobe_in) * sstep(110.0, 170.0, z - SCR_OFF) * front_only
    c, n, r_, u_ = spk_frame(1)
    spy = np.where(z < 0, SPK_Y, SPK_Y_PASS)
    px, py, pz = x - np.where(z < 0, c[0] - BULGE_D, c[0]), y - spy, s - np.where(z < 0, SPK_Z, SPK_Z_PASS)
    nd = spk_frame(-1)[1]                                       # the driver's plate has its own tilt (mirrored into this side's frame)
    pd = px * np.where(z < 0, nd[0], n[0]) + py * np.where(z < 0, nd[1], n[1]) + pz * np.where(z < 0, -nd[2], n[2])    # > 0 in front of the mounting face
    rr = np.sqrt(np.maximum(px * px + py * py + pz * pz - pd * pd, 0))
    l_up, l_lo = lip_lines(z, bot)
    band = np.abs(y - (l_up + l_lo) / 2) - (l_up - l_lo) / 2
    d = d - 9.0 * (1.0 - sstep(-16.0, 6.0, band)) * (1.0 - sstep(400.0, 440.0, x)) * sstep(PLATE_R + 10.0, PLATE_R + 40.0, rr) * (1.0 - sstep(-10.0, 70.0, z - SCR_OFF))

    # THE REFERENCE'S OWN FACE (23 Dec; Sam: "just shape, the dash to the render"). ref_face.npz is the reference
    # picture's surface as mm in front of the screen glass on a (u, v) grid, from its depth map (ref_map.py,
    # ref_face.py). Where the picture shows the face clearly (round the screen, under it, across to the passenger
    # end) that surface IS the dash face, in place of the stack of pads above. It fades out over 36 mm at its
    # edges, stays out of the screen's scoop and off our own speaker boss (a real 8 inch plate, bigger than the
    # picture's).
    if REF_FACE:
        # the reference map is squeezed to 0.84 up and down to fit the frame; under the screen there is room, so
        # it is read unsqueezed there (checker, 490cfb7: the pad under the screen peaked 35 mm too high and
        # ended 35 to 55 mm too soon)
        # right of the corner the map's top 30 mm is lumpy (what is left of the reference's spikes), so the
        # face there carries on upwards from its height at v 72
        vq = v - sstep(190.0, 250.0, u) * np.maximum(v - 72.0, 0.0)
        _, wr = ref_face(u, np.where(v < -68.0, -68.0 + (v + 68.0) * 0.84 + 18.0 * sstep(-68.0, -100.0, v), vq))
        # the face's height comes from one table, smoothed as a whole (Sam, 24 Dec: "needs a lot of feathering
        # and smoothing"): the map and every local correction are added up first and then blurred together, so
        # no correction leaves its own edge
        hr = ref_sheet(u, v)
        # right of the frame's corner the face's top edge is 14 mm higher: the reference's shoulder under the
        # spikes is still 20 to 30 mm forward at v 90 to 100, above the old edge
        top_r = top + SHOULDER_UP * sstep(150.0, 215.0, u)        # over the same run as the hump's fall, so the edge falls once (32 to 14) with no dip
        # only in front of the top band: the same (u, v) further back is the band's own wall
        wr = wr * sstep(-2.0, 6.0, lip_outline(u, v)) * sstep(PLATE_R + 4.0, PLATE_R + 20.0, rr) * front_only * (1.0 - sstep(DECK_X0 - 16.0, DECK_X0 - 4.0, x))
        # self audit, 24 Dec: under the screen the mapped pad ended dead at the map's driver's-side edge (z about -80):
        # a crease up the face and a knob on the bottom edge. It fades into the driver's side over 150 mm there.
        wr = wr * (1.0 - sstep(-95.0, -135.0, v) * (1.0 - sstep(-175.0, -25.0, u)))
        # (the corrections to the face's height are in ref_sheet)
        #          # checker, 6b8003e: the band above the screen stood 15 mm too proud
        sheet = np.maximum(-(w + hr), d - 70.0)
        # the face ends on the shelf in one clean rounded edge at the shelf's own height (a fade across the top
        # edge left a lumpy ridge here)
        sheet = smax(sheet, y - top_r, 30.0 + 14.0 * sstep(150.0, 230.0, u))
        d = d + wr * (sheet - d)
        # the depth map reads the padded frame round the screen flatter than it looks in the reference, so the roll
        # gets FRAME_BOOST more: full from the piping to 24 mm outside it, rounded away by 46 mm
        lo = lip_outline(u, v)
        # where the depth map has nothing (behind the steering wheel) the frame's own top gets the same rounded
        # edge onto the shelf, in place of a flat cut with a hard corner
        fz = (1.0 - sstep(DECK_X0 - 16.0, DECK_X0 - 4.0, x)) * front_only
        d = d + fz * (smax(d, y - top_r, 28.0) - d)
        # 26 Dec, checker's depth profiles on b2363bc: beside the screen the reference's crest is a soft 15 to 16 mm
        # (ours stood 19 to 23), and behind the frame's top the reference drops away fast above up 108 where ours
        # ramped back gently. So less boost down the sides, and a soft dip behind the top's crest.
        side_ = sstep(95.0, 118.0, np.abs(u)) * (1.0 - sstep(34.0, 60.0, v))
        d = d - FRAME_BOOST * (1.0 - 0.65 * side_) * sstep(-6.0, 4.0, lo) * (1.0 - sstep(16.0, 84.0, lo)) * front_only * (1.0 - sstep(DECK_X0 - 30.0, DECK_X0 - 12.0, x))
        # checker, 81d7e0b: on the driver's side the face peaked right beside the frame (26 to 28 mm proud where the
        # reference has 12 to 17) and fell 21 mm into it: a ridge. 11 mm lower there, nothing by 200 across.
        d = d + 11.0 * sstep(-235.0, -180.0, u) * sstep(-138.0, -168.0, u) * sstep(2.0, 14.0, lo) * sstep(-90.0, -40.0, v) * (1.0 - sstep(105.0, 165.0, v)) * front_only      # 25 Dec: longer fades, it ended in a dent at the surround's top left corner
        d = d - 8.0 * sstep(-150.0, -225.0, u) * (1.0 - sstep(-330.0, -385.0, u)) * sstep(-50.0, -15.0, v) * (1.0 - sstep(60.0, 92.0, v)) * front_only      # 26 Dec: beyond the wheel the reference's face is 8 mm prouder
        d = d - 4.0 * sstep(-190.0, -225.0, u) * (1.0 - sstep(-330.0, -385.0, u)) * sstep(8.0, 26.0, v) * (1.0 - sstep(60.0, 92.0, v)) * front_only      # checker 307330a: still 4 to 5 low at up 30
        # checker, a6350a1: the passenger side of the roll and its top right corner read 7 mm low and thin
        d = d - 3.0 * sstep(-5.0, 4.0, lo) * (1.0 - sstep(26.0, 50.0, lo)) * sstep(40.0, 100.0, u) * (wr > 0.5) * front_only

    if REF_FACE:
        # the top: one soft slope from the face's top edge back up to the band (checker's look, 2fd34f1: the
        # reference's surround rolls back into the scute band in one curve; ours was a shelf and a flat plank)
        ramp = y - np.minimum(top_r + 3.0 + 0.5 * np.maximum(x - 404.0, 0.0), DECK_TOP + 6.0)
        ramp = np.maximum(np.maximum(ramp, 1075.0 - y), np.maximum(402.0 - x, x - (DECK_X1 + 1.0)))
        ramp = smax(ramp, np.abs(z) - 552.0, 12.0)           # stops short of the dash's ends
        d = smin(d, ramp, 14.0)
        # self audit, 24 Dec: the reference's top is ONE tall band standing nearly upright behind the face, with the
        # thin red strip on top of it. Ours was a low bump on a flat plank with ledge lines. A leaning slab from the
        # face's top edge up to the red cap, fused in softly.
        band = np.maximum((412.0 + 0.42 * (y - 1090.0)) - x, x - (DECK_X1 + 40.0))
        band = np.maximum(band, np.maximum(1070.0 - y, y - (CAP_TOP - 8.0)))      # its top is level with the red cap: no ledge line along the band
        band = smax(band, np.abs(z) - np.where(z > 0, 567.0, 556.0), 16.0) - 8.0          # rounded edges
        d = smin(d, band, 34.0)      # soft into the face below: no ledge either side of the screen
        # 26 Dec: the hump over the screen stood up to 17 mm in front of the band's face at the red's height, with
        # abrupt ends (measured on the mesh): that stepped the red band's lower edge. Nothing stands in front of the
        # band's face from just under the red upwards.
        capdepth = 28.0 - 21.0 * np.clip((z + 556.0) / 1123.0, 0.0, 1.0)
        edge = CAP_TOP - capdepth
        # (second go, 26 Dec) a flush cut left the face in plateaus 3.6 mm apart along the dash (measured), which read as
        # overlapping slabs in the red. From just under the red upwards the face is now ONE ruled surface, the same at
        # every z: the band's leaning plane rounded over into the cap's top.
        xp = 407.5 + 0.42 * (y - 1090.0)
        dz = smax(xp - x, y - CAP_TOP, 10.0)
        wz = sstep(edge - 14.0, edge - 5.0, y) * (1.0 - sstep(xp + 12.0, xp + 30.0, x)) * (1.0 - sstep(532.0, 552.0, np.abs(z)))
        d = d + wz * (dz - d)
        # 26 Dec: the red band's lower edge is a real lip now, like the reference's cowl edge over the scutes. As a colour
        # change on a flat face it showed saw teeth: the red shell's edge is where two fields cross, which the mesher can
        # only place to about a voxel, and the taper makes that jump every ~67 mm. The lip's edge is plain geometry.
        d = d + 2.0 * sstep(edge + 0.2, edge - 1.2, y) * sstep(edge - 30.0, edge - 12.0, y) * (x < DECK_X1 + 45.0)
    # passenger end: a full pillow round the speaker, level with the ring, so the plate sits in the face as in
    # the reference (24 Dec: the plate stood out on a drum with the face well behind it)
    if SPK_PILLOW:
        qx, qy = rr - (PLATE_R + 50.0 - 30.0), pd - (19.0 - 30.0)
        pil = np.minimum(np.maximum(qx, qy), 0.0) + np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0)) - 30.0
        pil = np.maximum(np.maximum(pil, (PLATE_R + 3.0) - rr), np.maximum(-(pd + 45.0), np.maximum(z - 564.0, bot + 4.0 - y)))
        pil = np.where(z > 150.0, smax(pil, y - (top - 6.0), 22.0), 1e3)      # soft top: it left ledge lines above the speaker
        d = smin(d, pil, 26.0)
    # speaker surround: a padded ring round each plate
    ring = np.hypot(np.maximum(rr - (PLATE_R + 3.0), 0.0), pd - np.where(z < 0, 5.0, 11.0)) - 9.0          # a low round boss the plate sits in
    d = smin(d, ring, 8.0)
    # self audit, 24 Dec: the reference has a fat padded ring standing round each plate, with the plate sunk inside
    # it and the red piping round its outer foot. Ours had no ring, only a thin red line at the plate's edge.
    # (24 Dec, later: the padded ring and its red piping are now on the trim piece, rex_trim.RING_PROF, inside the socket)      # lower on the driver's side: that corner piece is at the printer's limit

    # steering column: a padded collar
    qx, qy, qz = x - COL_A[0], y - COL_A[1], z - COL_A[2]
    t = qx * COL_D[0] + qy * COL_D[1]
    rad = np.sqrt(np.maximum(qx * qx + qy * qy + qz * qz - t * t, 0))
    d = smin(d, smax(rad - 47.0, np.abs(t - 206.0) - 20.0, 9.0), 9.0)

    mask = np.ones_like(d)
    # ---- teeth: a black jagged spike joint grips the root of every tooth
    for tooth in (TEETH if JOINTS else []):
        b, wd, L = tooth["base"], tooth["width"], tooth["length"]
        k = np.abs(z[0, 0] - b[2]) < wd + 14 if z.ndim == 3 else np.ones(1, bool)
        if not np.any(k):
            continue
        sl = (slice(None), slice(None), k) if z.ndim == 3 else Ellipsis
        al, rho, th = tooth_local(tooth, x[sl], y[sl], z[sl])
        rt = tooth_radius(tooth, al)
        # zig-zag top edge: five spikes of mixed height climbing the tooth
        tri = np.abs(np.mod(th * JOINT_SPIKES / (2 * np.pi) + tooth["phase"], 1.0) - 0.5) * 2.0       # 0..1
        tall = 0.20 + 0.10 * np.sin(2 * th + tooth["phase"])
        edge = (tall + 0.26 * tri) * L
        joint = np.maximum(np.maximum(rho - (rt + JOINT_T * (1.0 - 0.55 * np.clip(al * L / np.maximum(edge, 1), 0, 1))), al * L - edge), -(al * L + wd * 0.8))
        d[sl] = smin(d[sl], joint, 2.5)
        sock = np.maximum(rho - (np.where(al < 0, wd * 0.5, rt) + 0.15), -(al * L + ROOT))
        d[sl] = np.maximum(d[sl], -sock)
        mask[sl] = mask[sl] * sstep(JOINT_T + 0.5, JOINT_T + 4.0, sock)

    # self audit, 24 Dec: the passenger end's top corner is one big round shoulder falling to the speaker (the
    # reference's end is a rounded lobe; ours was a square corner with a kink where the band met the end wall)
    END_R = 75.0
    endc = np.hypot(np.maximum(z - (579.0 - END_R), 0.0), np.maximum(y - (1154.0 - END_R), 0.0)) - END_R
    d = d + (smax(d, smin(endc, 462.0 - x, 24.0), 14.0) - d) * sstep(380.0, 440.0, z)      # in front of the band only: the band and the red strip run on to the pillar
    # 27 Dec: where the bead leaves the frame on the passenger side the reference has no roll left: its face rises
    # smoothly outward (proud 6.7 at 118 across, 13.0 at 126, 14.2 at 134, at up 0). Ours kept a 5 to 7 mm roll with
    # a wall on its outer side all the way down, and the bead crossing that wall thinned to nothing. The roll tapers
    # into the face from up 26 down. It must come BEFORE the carving: added after it, it thinned the flap over the
    # screen's frame from both sides and opened a slot along the mouth's edge.
    d = d + ROLL_TAPER * sstep(26.0, 2.0, v) * (1.0 - sstep(-45.0, -62.0, v)) * sstep(117.0, 120.0, u) * (1.0 - sstep(122.0, 125.0, u)) * (x < 470.0)      # ends at the roll's outer foot: run on to 127.5 it cut a 2 mm trench in the face beside it
    # 27 Dec (checker 156125e, photo rows 300 / 315): behind the frame's top right corner the reference's face falls
    # away towards the spike line (6 mm proud at 160 across, -10 at 177, -22 at 200); ours stayed a flat shoulder at
    # 5 to 10, which made the corner read boxy. Lowered in a soft-edged patch that ends before the speaker's pillow
    # and under the top band.
    d = d + BACK_FALL * sstep(150.0, 192.0, u) * (1.0 - sstep(218.0, 262.0, u)) * sstep(48.0, 78.0, v) * (1.0 - sstep(112.0, 140.0, v)) * (x < 455.0)
    # 27 Dec (checker 60c835e): under the screen the reference shows a strip of roll below the lowest line that faces
    # the cab. Ours curled under and away, so nothing showed below the line from the seat. The strip just under the
    # line stands forward now.
    d = d - curl_fill(u, v) * (x < 455.0)
    _t = np.array(LINE_RIM[-9:], float)[::-1]
    _ly = np.interp(z - SCR_OFF, _t[:, 0], _t[:, 1])
    _ly = np.where(z < -170.0, lip_lines(z, dash_bottom(z))[1] + 5.0 * sstep(-175.0, -230.0, z), _ly)      # left of the join the line is the roll's bottom line: the roll under it follows that, not the tail's last height (that left a lump)
    d = d - UNDER_ROLL * sstep(_ly - 1.0, _ly - 8.0, y) * (1.0 - sstep(_ly - 15.0, _ly - 27.0, y)) * sstep(-310.0, -250.0, z) * (1.0 - sstep(-30.0, 10.0, z)) * (x < 455.0)      # long fades: a short patch read as a lump under the line
    # 29 Dec (checker 834305e, crest86.py): on the driver's side of the frame the model climbed into a narrow ridge
    # right beside the rim (22 mm proud at up 39, 28 to 30 at up 52 to 65) where the reference is a broad shoulder
    # at 14 to 17. So the shoulder comes down as a whole and the ridge by the rim comes off. Before the carving,
    # so the mouth's edge and the bead stay whole.
    _lo = lip_outline(u, v)
    _dn = (np.interp(v, [0.0, 20.0, 39.0, 52.0, 65.0, 80.0], [0.0, 1.5, 4.5, 7.0, 6.0, 0.0]) * sstep(3.0, 10.0, _lo) * (1.0 - sstep(28.0, 70.0, _lo))      # from 3 mm outside the mouth: the bead (3.5 out) keeps its height, or it slides off its line from the reference's eye (checker c80bdef)
           + np.interp(v, [20.0, 39.0, 52.0, 65.0, 80.0], [0.0, 0.9, 3.6, 3.0, 0.0]) * np.exp(-((_lo - 10.0) / 5.0) ** 2))
    d = d + _dn * sstep(-60.0, -110.0, u) * front_only * (x < 455.0)
    # ---- carving
    # speaker socket: everything in front of the mounting face inside the ring
    d = smax(d, -np.maximum(rr - (PLATE_R + 2.0), -pd), 2.0)
    mask = mask * sstep(0.0, 4.0, np.maximum(rr - (PLATE_R + 4.0), -pd - 3.0))
    # the screen sits deep in the pillow: the lip slopes in to the bezel like a funnel
    lip = lip_outline(u, v)
    # the leather wraps in over the screen's black frame and stops just short of the picture (Sam, 21 Dec:
    # "make that disappear with the dash ... doesn't have to be a clean cut rectangle"). The screen goes in
    # from behind, its face against the back of this flap.
    op = np.maximum(screen_opening(u, v), lip + 7.0)       # < 0 in the hole round the picture; always inside the piping
    # smooth finish (23 Dec, the reference's depth map): the leather climbs from the picture's edge to the crest of
    # the roll in about 16 mm, so the frame is one fat roll from the picture to its outer edge with the piping on
    # its crest; there is no flat floor round the picture
    w_top = -(FLAP_EDGE + (0.55 * np.clip(op, 0.0, 34.0) if LEATHER else 12.0 * sstep(1.0, 17.0, op)))
    #   # the flap: thin at its torn edge, dishing up to the padded roll (no step, no frame)
    rec = np.maximum(lip + 2.0 + 0.15 * w, w - w_top)      # steep walls, floor = the flap
    d = smax(d, -rec, 3.0)
    d = np.maximum(d, -np.maximum(op, np.abs(w) - 14.0))   # the hole through the flap
    mask = mask * sstep(0.5, 4.0, op)                      # the torn edge itself is smooth
    # behind the flap: the pocket the whole screen case slides into from the back
    pocket = rbox3(u, v, w - (SCR_GAP + 70.0), SCR[0] / 2 + 0.75, SCR[1] / 2 + 0.75, 70.0, 3.0)
    d = np.maximum(d, -pocket)
    # 26 Dec: the soft dip behind the frame's top crest (see FRAME_BOOST), last so nothing fills it back in
    d = d + 17.0 * sstep(113.0, 127.0, v) * (1.0 - sstep(136.0, 160.0, v)) * (1.0 - sstep(120.0, 155.0, np.abs(u))) * (x < 470.0)
    # 26 Dec (checker 5341966, by eye): under the screen and towards the passenger ring a sheet hung 55 to 90 mm below
    # the lowest red line with a wavy edge and ripples. In the reference the dash ends just under that line, as a fat
    # roll. So the bottom is cut to follow the line about 20 mm below it and rounded under.
    cutl = np.interp(z, [-150.0, -90.0, -40.0, 0.0, 40.0, 80.0, 120.0, 200.0, 260.0, 300.0, 340.0, 385.0],
                     [600.0, 745.0, 764.0, 797.0, 830.0, 841.0, 847.0, 847.0, 838.0, 826.0, 810.0, 788.0])     # checker ef8cc15: was 8 to 15 mm deep still
    d = smax(d, cutl - y, 24.0)
    # checker ef8cc15: the fill left the driver's crest a few mm proud (zone 22 against 16), more so high up (measured 29 to 31)
    # (measured before this: 14 at up 0, 7 to 9 at up -30, 19 to 23 at up 30, 25 to 31 at up 60; the reference is about 14)
    d = d + np.interp(v, [-75.0, -55.0, -30.0, 0.0, 30.0, 60.0, 85.0, 100.0], [0.0, -2.0, -5.0, 0.0, 2.0, 0.0, 0.0, 0.0]) * sstep(-160.0, -146.0, u) * (1.0 - sstep(-138.0, -132.0, u))      # nothing high up or at the mouth's edge: trimming there opened a hole at the top left corner and ate the bead * (x < 470.0)
    # column hole
    d = smax(d, -np.where(z < 0, rad - 38.0, 1e3), 3.0)
    mask = mask * (1.0 - sstep(455.0, 475.0, x) * (y < DECK_TOP - 30.0 - DECK_DROOP * droop))      # no grain on the hidden back

    # ---- red stitching: rows of stitches along the seams, each row in a soft pressed-in line
    front = (x < 470.0) & (y < SHOULDER_Y - 50.0)
    seams = []
    near = (x < 470.0) & (np.abs(d) < 9.0) & (np.abs(z) < 580.0) & (y > 680.0)
    clear = front & (x < 452.0) & (rr > PLATE_R + RING_OFF)
    ring_out = rr > PLATE_R + RING_OFF
    zero = 0.0 * d
    # round the screen the traced line IS the recess's edge, and the piping is set out in the (z, y) view, so it lay
    # on the recess's wall all the way down it (a stepped red ribbon on the passenger side). Round the recess the
    # bead now sits 4.5 mm outside the edge, on the crest of the padded roll, as the reference's does (24 Dec)
    rim = np.abs(line_dist("LINE_RIM", z - SCR_OFF, y, near))
    lo_ = lip_outline(u, v)
    rim = np.where((lo_ < np.where(v > 20.0, 18.0, 11.0)) & (rim < 27.0) & ~((u > 60.0) & (v < -20.0)) & ~((u < -60.0) & (v < 16.0)), np.abs(lo_ - 3.5 - 2.0 * sstep(70.0, 115.0, u) * sstep(45.0, 75.0, v)), rim)      # not below where the line leaves for the curl; on the passenger side the crest's peak is 2 mm out
    # 26 Dec: down the passenger side of the mouth the wall faces the reference's camera, and a bead set out in
    # (u, v) only smeared down it (thin under the corner, a fat patch halfway, a gap low). There the bead is a tube
    # along the reference's measured path in (across, up, proud): it slides down the wall from the corner to
    # 12.5 mm proud, then turns out into the curl (checker, bead_pside.py on b906e5e).
    pz = near & (u > 96.0) & (u < 168.0) & (v > -41.0) & (v < 93.0)      # 27 Dec: runs on round the turn into the curl, so the turn is one curve and not a V
    if np.any(pz):
        # across counts for less than half: the wall is side-on, so the model's wall can sit a couple of mm left or
        # right of the measured path and the bead must still land on it
        sc = np.array([1.0, 1.0, 1.0])
        P = np.array(BEAD_PSIDE, float)
        P[:, 2] += curl_fill(P[:, 0], P[:, 1])               # the tube rides the filled face
        P = P * sc
        q = np.stack([np.asarray(u)[pz], np.asarray(v)[pz], -np.asarray(w)[pz]], axis=1) * sc
        best = np.full(len(q), 1e9)
        for A, B in zip(P[:-1], P[1:]):
            ab = B - A
            if ab @ ab < 1e-6:                                # two snapped points on one vertex
                continue
            t = np.clip(((q - A) @ ab) / (ab @ ab), 0.0, 1.0)
            best = np.minimum(best, np.linalg.norm(q - (A + t[:, None] * ab), axis=1))
        vv = np.asarray(v)[pz]
        rim = np.array(rim, dtype=float, copy=True)
        vv = np.asarray(v)[pz]
        best = np.maximum(best - 0.5 - 0.6 * sstep(-30.0, 40.0, vv) - 1.0 * sstep(0.0, 25.0, vv) * (1.0 - sstep(60.0, 80.0, vv)), 0.0)      # 29 Dec: fatter down the wall, which the cab sees edge-on (it went thin there)      # 28 Dec: the width changes over 70 mm, not 10 (it read as a jog)      # fatter on the roll, where the cab sees it side-on; plain on the face below, where it faces the cab
        rim[pz] = np.where((vv > -39.0) & (vv < 78.0), best, np.minimum(best, rim[pz]))      # the old line only at the two ends
    # the lowest sweep lies where the roll turns under, so the cab sees it at a grazing angle: thin and dashed. A fatter bead there
    # (27 Dec: measured 2 to 3 px wide left of z -65 and 5 to 6 px right of it, where the face turns to the cab; the
    # reference's is an even 2 to 3 px, so the extra goes mostly to the grazing stretch)
    rim = np.where(y < 885.0, np.maximum(rim - (0.3 + 0.8 * sstep(-45.0, -80.0, z) + 0.7 * sstep(799.0, 791.0, y)) * sstep(885.0, 870.0, y) * sstep(-262.0, -232.0, z), 0.0), rim)      # 29 Dec: not where this line starts at the driver's speaker: the extra made a wide flat band of it there      # + more at its lowest, where it sits furthest under the roll
    seams.append((rim, zero, near & (ring_out | (z > SCR_OFF))))                # round the screen, the curl, the roll's bottom
    seams.append((line_dist("LINE_ROLL", z - SCR_OFF, y, near), 0.7 * sstep(10.0, 125.0, z - SCR_OFF), near & ring_out))    # top of the roll: red, then a black seam
    seams.append((np.maximum(np.abs(y - l_lo - 5.0 * sstep(-175.0, -230.0, z)) - 1.8, 0.0), zero, clear & (z < -168.0) & (z > -298.0)))      # 28 Dec: as fat as the tail it joins (it stepped from thick to thin there)                                  # the roll's bottom line carries on under the driver's speaker
    # (the ring round each speaker is the red bead on the trim piece now)
    # seams.append((rr - (PLATE_R + RING_OFF), zero, (pd > -25.0) & (o > 12.0)))                              # round each speaker
    seams.append(((s - 540.0 + 14.0 * sstep(-20.0, -100.0, y - spy)) * np.where(z < 0, 1.0 + 0.9 * sstep(880.0, 820.0, y), 1.0), zero,      # 29 Dec: thinner low on the driver's end, which is nearest the cab and read as a wide band
    (x < 410.0) & ring_out & (y > np.where(z < 0, 712.0, spy - 96.0)) & (y < SHOULDER_Y - 26.0 - droop)))   # down each end
    st = np.full_like(d, 60.0)
    press = np.zeros_like(d)
    for off, fade, where in seams:                       # fade > 0: the red thins out to nothing, the seam's groove stays
        st = np.minimum(st, np.where(where, np.abs(off) + fade - STITCH_R, 60.0))
        press = np.maximum(press, np.where(where, np.exp(-(off / 3.2) ** 2) * (1.0 + 0.35 * fade), 0.0))
    # 25 Dec: the reference's red band is 25 to 40 px tall from the seat, so the red also takes the top 28 mm of the
    # band's front face (it was only the cap's top, seen edge-on as a 5 px line)
    # the red is a smooth distance, not a yes/no mask: a mask on the grid gave the band's lower edge saw teeth (25 Dec)
    capdepth = 28.0 - 21.0 * np.clip((z + 556.0) / 1123.0, 0.0, 1.0)     # 28 mm at the driver's end to 7 at the passenger's: level from the seat
    cap_top = np.maximum((DECK_X1 + 1.0) - x, (CAP_TOP - 16.0) - y)
    cap_face = np.maximum(np.maximum((400.0 + 0.42 * (y - 1090.0)) - x, x - (DECK_X1 + 45.0)), (CAP_TOP - capdepth - 0.6) - y)      # the red ends on the lip's underside
    st = np.minimum(st, np.maximum(np.minimum(cap_top, cap_face), -5.0))
    d = d + 1.1 * press * (mask > 0.5)
    mask = mask * sstep(1.0, 3.5, st)
    return d, mask, st.astype(np.float32)


PLATE_R = 118.0          # the speaker plate (it has to cover the speaker's own 115 mm frame)
RING_OFF = 10.5           # the red ring sits this far outside the plate (the reference's ring is small)
CAP_TOP = 1168.0         # top of the red cap behind the scute band (the reference's wide red band); it covers the car's own cowl strip
DECK_LEAN = 0.36         # the band leans back this much per mm of height (the reference's band faces up at the cab, 23 Dec depth map)
DECK_X0, DECK_X1, DECK_TOP = 445.0, 480.0, 1134.0      # the deck's front edge, back edge and top
DECK_DROOP = 0.0        # the deck is a lid over the car's cowl strip (top y 1130 the whole way across), so it barely drops at the ends
BOT_D = 741.0            # bottom of the dash on the driver's side (GUESS: 72 mm lower than the passenger's, knee room not measured)
BOT_P = 800.0            # bottom of the dash on the passenger's side: rises to just under the speaker ring, as in the reference
BOT_C = 779.0     # 27 Dec, was 792: the lowest red line under the screen is at 786 to 790 now, and the reference shows a roll of leather below it
# old note:            # bottom of the dash in the middle (GUESS at knee room; the ends are DASH_BOTTOM_Y)
UPSTAND = 6.0           # how far the upstand at the back stands above the deck
WSCREEN_CLEAR = 631.0    # the bar's front face is at x + 0.627 (y - 1056) = 640; 9 mm of air in front of it
SHOULDER_UP = 0.0        # extra height of the face's top edge right of the frame. Was 14 from a depth reading; by eye the
                         # reference's shoulder there is level with the top of the screen recess (the spikes' feet), 24 Dec
POD_ROLL = (18.0, 72.0)   # the surround's fold: starts and ends this far outside the recess mouth
POD_PROUD = 17.0         # the pod's face stands this far in front of the glass
ROOT = 9.0               # tooth root that plugs into the joint


def grain_size(p, st, rng=None):
    """Wanted leather scale size (mm): one size per leather panel, changing sharply at the seams."""
    pan = panel_of(p[:, 0], p[:, 1], p[:, 2])
    size = np.choose(np.minimum(pan, 4), [PANEL_SIZE["face"], PANEL_SIZE["hood"], PANEL_SIZE["chin"], 14.0, PANEL_SIZE["under"]]).astype(float)
    each = rng.lognormal(0.0, 0.18, len(p)) if rng is not None else 1.0
    return size * each


def deck_plates(rng):
    """Big rounded-square hide plates in rows across the top deck (the photo's rows of belly scales):
    one row down the rolled front edge, then rows back to the windscreen, laid like bricks."""
    S = []
    rows = [(DECK_X0 - 6.0, DECK_TOP - 14.0, 30.0), (DECK_X0 - 6.0, DECK_TOP - 41.0, 30.0)]      # two tight rows of pebble-like domed scutes along the band, laid like bricks (checker, 8ff3346: one row of 46 mm ones read twice the reference's width)
    for i, (xr, yr, pitch) in enumerate(rows):
        zc = -572.0 + (pitch / 2 if i % 2 else 0.0)
        while zc < 575:
            droop = DROOP * sstep(380, 575, abs(zc))
            S.append((xr + rng.uniform(-3, 3), yr - DECK_DROOP * droop, zc + rng.uniform(-3.5, 3.5)))
            zc += pitch
    return np.array(S)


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


# Sam, 23 Dec: "worry about the actual form of the print for now, worry about leather texture later, just make it
# flat finish". So the scale texture is OFF: the sculpt and the print pieces are smooth. Set True to bring it back
# (or run with --leather).
LEATHER = False
REF_FACE = True          # use the reference picture's own depth map as the dash face (see field())
SPK_PILLOW = True
FRAME_BOOST = 6.0          # checker, 6b8003e: 7 was too much
_REF = None



_SHEET = None
REF_SMOOTH = 20.0        # mm, blur of the face's height table


def ref_sheet(u, v):
    """The face's height in front of the glass (mm) at (u, v): the reference map with every local correction,
    added up on a 2 mm table and blurred once by REF_SMOOTH."""
    global _SHEET
    from scipy.ndimage import map_coordinates, gaussian_filter
    us, vs = np.arange(-640.0, 600.1, 2.0), np.arange(-340.0, 230.1, 2.0)
    if _SHEET is None:
        u2, v2 = np.meshgrid(us, vs)
        hr, wt = _sheet_table(u2, v2)
        wt = np.clip(wt, 0.0, 1.0) + 1e-3
        _SHEET = (gaussian_filter(hr * wt, REF_SMOOTH / 2.0) / gaussian_filter(wt, REF_SMOOTH / 2.0)).astype(np.float32)
    co = np.array([((v - vs[0]) / 2.0).ravel(), ((u - us[0]) / 2.0).ravel()])
    return map_coordinates(_SHEET, co, order=1, mode="nearest").reshape(np.shape(u))


def _sheet_table(u, v):
    vq = v - sstep(190.0, 250.0, u) * np.maximum(v - 72.0, 0.0)
    hr, wr = ref_face(u, np.where(v < -68.0, -68.0 + (v + 68.0) * 0.84 + 18.0 * sstep(-68.0, -100.0, v), vq))
    hr = hr + 4.0 * sstep(-105.0, -135.0, v) * (1.0 - sstep(-158.0, -180.0, v)) * (1.0 - sstep(120.0, 170.0, -u)) * (1.0 - sstep(190.0, 225.0, u))
    hr = hr + 5.0 * sstep(-66.0, -78.0, v) * (1.0 - sstep(-96.0, -118.0, v)) * (1.0 - sstep(130.0, 170.0, -u)) * (1.0 - sstep(50.0, 100.0, u)) - 6.0 * sstep(-160.0, -178.0, v) * (1.0 - sstep(150.0, 190.0, np.abs(u)))
    hr = hr + 6.0 * sstep(110.0, 150.0, u) * (1.0 - sstep(190.0, 225.0, u)) * sstep(-95.0, -120.0, v) * (1.0 - sstep(-158.0, -180.0, v))
    hr = hr - 7.0 * sstep(70.0, 86.0, v) * (1.0 - sstep(120.0, 160.0, u)) + (7.0 * sstep(150.0, 200.0, u) + 8.0 * sstep(220.0, 290.0, u) * (1.0 - sstep(78.0, 98.0, v))) * sstep(50.0, 80.0, v) + (-35.0 * sstep(215.0, 250.0, u) * (1.0 - sstep(290.0, 335.0, u))) * sstep(78.0, 98.0, v)
    # 26 Dec, same profiles: further out the reference's face rises again (19 mm at 220 across on the passenger side,
    # 29 beyond the wheel on the driver's), which is what makes its surround read wide and padded
    hr = hr + 5.5 * sstep(168.0, 215.0, u) * (1.0 - sstep(255.0, 295.0, u)) * sstep(-50.0, -15.0, v) * (1.0 - sstep(55.0, 82.0, v))
    hr = hr + 3.5 * sstep(122.0, 142.0, u) * (1.0 - sstep(255.0, 295.0, u)) * sstep(-40.0, -22.0, v) * (1.0 - sstep(8.0, 24.0, v))     # checker 307330a: 3 to 4 mm low at up 0
    return hr, wr


def ref_face(u, v):
    """The reference's face height (mm in front of the glass) and how far to trust it (0 to 1) at (u, v)."""
    global _REF
    from scipy.ndimage import map_coordinates
    if _REF is None:
        r = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ref_face.npz"))
        _REF = (r["us"], r["vs"], r["H"].astype(np.float32), r["W"].astype(np.float32), r["T"].astype(np.float32))
    us, vs, H, W, T = _REF
    g = float(us[1] - us[0])
    co = np.array([((v - vs[0]) / g).ravel(), ((u - us[0]) / g).ravel()])
    h = map_coordinates(H, co, order=1, mode="nearest").reshape(np.shape(u))
    wt = map_coordinates(W, co, order=1, mode="constant", cval=0.0).reshape(np.shape(u))
    # the face ends at its top edge T(u), where the reference drops onto the shelf behind: full trust up to it,
    # then gone over 12 mm, which rounds the edge off
    top = np.interp(np.asarray(u, float).ravel(), us, T).reshape(np.shape(u))
    return h, wt


FINE_BOXES = [(306.0, 500.0, 880.0, 1130.0, -130.0, 230.0),       # round the screen: x0, x1, y0, y1, z0, z1
              (306.0, 470.0, 740.0, 900.0, -340.0, -130.0)]      # the red lines sweeping to the driver's speaker


def _up2(a):
    """Twice the samples along every axis, straight-line between the old ones."""
    for ax in range(3):
        a = np.moveaxis(a, ax, 0)
        o = np.empty((2 * a.shape[0] - 1,) + a.shape[1:], np.float32)
        o[::2] = a; o[1::2] = 0.5 * (a[:-1] + a[1:])
        a = np.moveaxis(o, 0, ax)
    return a


def build_field(vox=1.25, scales=True, log=print, fine=None):
    """The finished sculpt as grids: (D, R, origin). D < 0 inside the black leather, R < 0 inside the red stitches.
    fine: an empty dict to fill with the same thing at half the grid step inside each of FINE_BOXES (fine["boxes"]: D, R, org, vox), for the
    pictures: the piping is a 1.45 mm cord and the mouth of the screen recess a sharp edge, and a 1.25 mm grid draws
    both as rows of steps (the saw-teeth at the screen's corners, 27 Dec)."""
    from skimage import measure
    from scipy.spatial import cKDTree
    t0 = time.time()
    x0, x1, y0, y1, z0, z1 = 306.0, 622.0, 650.0, 1192.0, -592.0, 592.0
    xs = np.arange(x0, x1 + vox, vox, dtype=np.float32)
    ys = np.arange(y0, y1 + vox, vox, dtype=np.float32)
    zs = np.arange(z0, z1 + vox, vox, dtype=np.float32)
    D = np.empty((len(xs), len(ys), len(zs)), np.float32)
    M = np.empty_like(D); ST = np.empty_like(D)
    step = 48
    for k in range(0, len(zs), step):
        X, Y, Z = np.meshgrid(xs, ys, zs[k:k + step], indexing="ij")
        D[:, :, k:k + step], M[:, :, k:k + step], ST[:, :, k:k + step] = field(X, Y, Z)
    if fine is not None:
        bis = [[int(round((B[0] - x0) / vox)), int(round((B[1] - x0) / vox)) + 1, int(round((B[2] - y0) / vox)), int(round((B[3] - y0) / vox)) + 1,
                int(round((B[4] - z0) / vox)), int(round((B[5] - z0) / vox)) + 1] for B in FINE_BOXES]
        Draws = [D[bi[0]:bi[1], bi[2]:bi[3], bi[4]:bi[5]].copy() for bi in bis]
    # Feathering (26 Dec; Sam: "needs a lot of feathering and smoothing"): across the top either side of and above the
    # screen the hump, the band, the frame's roll and the side fills met in folds and terraces (measured: a flat 9 mm
    # terrace beside the mouth's top left corner). One blur of the distance field there rounds every fold at once.
    from scipy.ndimage import gaussian_filter
    kz0, kz1 = int((-240.0 - z0) / vox), int((400.0 - z0) / vox)
    jy0 = int((985.0 - y0) / vox)
    sub = D[:, jy0:, kz0:kz1]
    X, Y, Z = np.meshgrid(xs, ys[jy0:], zs[kz0:kz1], indexing="ij")
    u_, v_, _w = scr_local(X, Y, Z)
    wgt = (sstep(-275.0, -250.0, u_) * (1.0 - sstep(300.0, 335.0, u_)) * sstep(-5.0, 25.0, v_)
           * sstep(6.0, 18.0, lip_outline(u_, v_)) * (1.0 - sstep(455.0, 475.0, X)) * sstep(128.0, 190.0, np.hypot(u_ - (SPK_Z_PASS - SCR_OFF), v_ + 53.0))).astype(np.float32)   # not the passenger speaker's seat; a long fade (27 Dec): the old 140..165 edge stood as a ridge arching over the speaker
    D[:, jy0:, kz0:kz1] = sub + wgt * (gaussian_filter(sub, 9.0 / vox) - sub)
    # 27 Dec: a dent with a diagonal crease was left just outside the mouth's top right corner, where the frame's
    # roll, the hump and the band meet. A wider blur on that patch alone, well clear of the flap over the screen.
    wg2 = (sstep(105.0, 135.0, u_) * (1.0 - sstep(215.0, 255.0, u_)) * sstep(55.0, 80.0, v_)
           * sstep(26.0, 44.0, lip_outline(u_, v_)) * (1.0 - sstep(455.0, 475.0, X))).astype(np.float32)    # from 26 mm out: at 18 it took 5 mm off the frame's crest at the corner (checker 156125e)
    sub = D[:, jy0:, kz0:kz1]
    D[:, jy0:, kz0:kz1] = sub + wg2 * (gaussian_filter(sub, 15.0 / vox) - sub)
    del wg2
    # 27 Dec: just under the lowest red line the face stepped forward 14 mm between z -95 and -70, where the fat roll
    # under the screen meets the driver's side (measured at y 790: x 378 -> 364). It showed as a second edge under
    # the line and kinked the line itself. One blur of the underside there; the line's own height is untouched.
    kz0, kz1 = int((-170.0 - z0) / vox), int((0.0 - z0) / vox)
    jy0, jy1 = max(int((735.0 - y0) / vox), 0), int((815.0 - y0) / vox)
    sub = D[:, jy0:jy1, kz0:kz1]
    X, Y, Z = np.meshgrid(xs, ys[jy0:jy1], zs[kz0:kz1], indexing="ij")
    wg3 = (sstep(-160.0, -130.0, Z) * (1.0 - sstep(-40.0, -15.0, Z)) * sstep(740.0, 750.0, Y) * (1.0 - sstep(797.0, 808.0, Y))).astype(np.float32)
    D[:, jy0:jy1, kz0:kz1] = sub + wg3 * (gaussian_filter(sub, 9.0 / vox) - sub)
    del X, Y, Z, u_, v_, _w, wgt, wg3, sub
    # 29 Dec: soft folds above the passenger speaker, where the reference is one roll
    kz0, kz1 = int((300.0 - z0) / vox), int((575.0 - z0) / vox)
    jy0, jy1 = int((985.0 - y0) / vox), int((1120.0 - y0) / vox)
    sub = D[:, jy0:jy1, kz0:kz1]
    X, Y, Z = np.meshgrid(xs, ys[jy0:jy1], zs[kz0:kz1], indexing="ij")
    wg4 = (sstep(315.0, 345.0, Z) * (1.0 - sstep(535.0, 560.0, Z)) * sstep(1000.0, 1020.0, Y) * (1.0 - sstep(1085.0, 1105.0, Y)) * (1.0 - sstep(440.0, 460.0, X))
           * sstep(PLATE_R + 22.0, PLATE_R + 50.0, np.hypot(Z - SPK_Z_PASS, Y - SPK_Y_PASS))).astype(np.float32)      # not the speaker's seat or its ring
    D[:, jy0:jy1, kz0:kz1] = sub + wg4 * (gaussian_filter(sub, 12.0 / vox) - sub)
    del X, Y, Z, wg4, sub
    # 27 Dec: the same for the face left of the frame and below its bottom left corner, where the driver's crest, the
    # side fill and the pad's end met in soft ledges (seen in clay; the reference is one padded surface)
    kz0, kz1 = int((-250.0 - z0) / vox), int((40.0 - z0) / vox)
    jy0, jy1 = int((860.0 - y0) / vox), int((1040.0 - y0) / vox)
    sub = D[:, jy0:jy1, kz0:kz1]
    X, Y, Z = np.meshgrid(xs, ys[jy0:jy1], zs[kz0:kz1], indexing="ij")
    u_, v_, _w = scr_local(X, Y, Z)
    wgt = (sstep(-285.0, -260.0, u_) * (1.0 - sstep(-70.0, -25.0, u_)) * sstep(-135.0, -112.0, v_) * (1.0 - sstep(-2.0, 22.0, v_))
           * sstep(18.0, 36.0, lip_outline(u_, v_)) * (1.0 - sstep(455.0, 475.0, X))).astype(np.float32)    # well clear of the mouth: at 8 to 20 the blur
    # pulled the recess into the face and left a pocket under the frame's bottom left corner
    D[:, jy0:jy1, kz0:kz1] = sub + wgt * (gaussian_filter(sub, 8.0 / vox) - sub)
    del X, Y, Z, u_, v_, _w, wgt, sub
    # The piping lines are set out in the (z, y) view, so where the face turns side-on (the wall beside the screen
    # frame) a line smeared into a wide red ribbon. Thin it there so the piping stays one width on the surface.
    for k in range(0, len(zs), step):
        gx = np.abs(np.gradient(D[:, :, k:k + step], vox, axis=0))
        s_ = ST[:, :, k:k + step]
        X, Y, Z = np.meshgrid(xs, ys, zs[k:k + step], indexing="ij")
        c = np.clip(gx, np.where(Z < -330.0, 0.45, 0.8), 1.0)      # 28 Dec: the seam down the driver's end smeared wide beside the speaker
        # 29 Dec: the seams down each end are set out across z, so they smear where the face turns towards z
        gz = np.gradient(D[:, :, max(k - 1, 0):k + step + 1], vox, axis=2)[:, :, (1 if k > 0 else 0):][:, :, :s_.shape[2]]
        # ... and so does the long line where it starts at the driver's speaker (z -330 to -250, below y 870): it runs
        # nearly straight down a face that turns towards z, and read as a wide flat band (measured on the mesh, 29 Dec)
        c = c * np.where((np.abs(Z) > 500.0) | ((Z > -335.0) & (Z < -250.0) & (Y < 870.0)), np.clip(np.sqrt(np.clip(1.0 - gz * gz, 0.0, 1.0)), 0.35, 1.0), 1.0)
        # not the red cap: thinning its edge by the local slope stepped it like overlapping slabs (26 Dec)
        pip = (s_ > -STITCH_R - 0.01) & (s_ < 8.0) & ~((Y > CAP_TOP - 36.0) & (X > 392.0 + 0.42 * (Y - 1090.0)))
        s_ = np.where(pip, (s_ + STITCH_R) / c - STITCH_R, s_)
        # round the screen's mouth the piping only shows where the roll faces the cab: on the wall falling into the
        # recess it smeared into a thick ragged band at the top right corner (24 Dec)
        # (the bead round the mouth sits 7 mm outside the edge now, where the roll faces the cab on every side: measured
        # on the mesh, 26 Dec. The rule that hid it on the recess wall is gone; it left the top run thin and the sides ragged)
        ST[:, :, k:k + step] = s_
    log(f"field {D.shape} {time.time() - t0:.0f}s")
    org = np.array([x0, y0, z0])
    if fine is not None:
        # the same field at half the step: the raw field worked out afresh, plus what the feathering did (a smooth
        # change, so the coarse grid's copy of it is good enough)
        fv = 0.5 * vox
        fine["boxes"] = []
        for bi, Draw in zip(bis, Draws):
            dl = _up2(D[bi[0]:bi[1], bi[2]:bi[3], bi[4]:bi[5]] - Draw)
            fo = np.array([x0 + bi[0] * vox, y0 + bi[2] * vox, z0 + bi[4] * vox])
            fx = (fo[0] + fv * np.arange(dl.shape[0])).astype(np.float32)
            fy = (fo[1] + fv * np.arange(dl.shape[1])).astype(np.float32)
            fz = (fo[2] + fv * np.arange(dl.shape[2])).astype(np.float32)
            Df = np.empty(dl.shape, np.float32); Sf = np.empty(dl.shape, np.float32)
            for k in range(0, len(fz), 24):
                X, Y, Z = np.meshgrid(fx, fy, fz[k:k + 24], indexing="ij")
                d_, _m, s_ = field(X, Y, Z)
                d_ = d_ + dl[:, :, k:k + 24]
                c = np.clip(np.abs(np.gradient(d_, fv, axis=0)), np.where(Z < -330.0, 0.45, 0.8), 1.0)
                gz = np.gradient(d_, fv, axis=2) if d_.shape[2] > 1 else np.zeros_like(d_)
                c = c * np.where((Z > -335.0) & (Z < -250.0) & (Y < 870.0), np.clip(np.sqrt(np.clip(1.0 - gz * gz, 0.0, 1.0)), 0.35, 1.0), 1.0)
                pip = (s_ > -STITCH_R - 0.01) & (s_ < 8.0) & ~((Y > CAP_TOP - 36.0) & (X > 392.0 + 0.42 * (Y - 1090.0)))
                Df[:, :, k:k + 24] = d_
                Sf[:, :, k:k + 24] = np.where(pip, (s_ + STITCH_R) / c - STITCH_R, s_)
            del dl, X, Y, Z
            fine["boxes"].append(dict(R=smax(smax(Sf, Df - 1.0, 1.0), -(Df + 1.7), 1.0), D=smax(Df, -smax(Sf - 0.1, -(Df + 1.7), 1.0), 0.8), org=fo, vox=fv))
            del Df, Sf
        del Draws
        log(f"fine fields {[b['D'].shape for b in fine['boxes']]} {time.time() - t0:.0f}s")
    if scales and LEATHER:
        rng = np.random.default_rng(SEED + 3)
        st = max(1, int(round(2.5 / vox)))
        v, f, _, _ = measure.marching_cubes(D[::st, ::st, ::st], 0.0, spacing=(vox * st,) * 3)
        v = v + org
        u_, v_, w_ = scr_local(v[:, 0], v[:, 1], v[:, 2])
        on_deck = (v[:, 1] > np.minimum(DECK_TOP - 12.0, SHOULDER_Y + hump(v[:, 2]) + 6.0) - DROOP * sstep(380, 575, np.abs(v[:, 2]))) & (v[:, 0] > DECK_X0 - 16.0) & ((pod_outline(u_, v_) > 4.0) | (w_ > 34.0))
        v = v[((v[:, 0] < 480.0) | (v[:, 1] > DECK_TOP - 60.0)) & ~on_deck]
        if len(v) > 400000:
            v = v[rng.choice(len(v), 400000, replace=False)]
        stv = field(v[:, 0], v[:, 1], v[:, 2])[2]
        topv = SHOULDER_Y + hump(v[:, 2]) - DROOP * sstep(380, 575, np.abs(v[:, 2])) - v[:, 1]             # how far below the top edge
        face = v[:, 0] < 452.0
        # ordered rows of belly scales: two rows along every red piping line, two along the top edge under the teeth
        rows, rsize = [], []
        sv = np.abs(v[:, 2])
        botv = dash_bottom(v[:, 2])
        upv, lov = lip_lines(v[:, 2], botv)
        roll = face & (v[:, 2] < 130.0) & (v[:, 1] < upv - 5.0) & (v[:, 1] > lov + 5.0) & (stv > 5.0)
        # the lower roll: belly scales in neat rows that run along it
        for f in (0.2, 0.5, 0.8):
            pv = v[roll & (np.abs(v[:, 1] - (lov + f * (upv - lov))) < 1.3)]
            keep = poisson_seeds(pv, np.full(len(pv), 15.0), rng)
            rows.append(pv[keep]); rsize.append(np.full(len(keep), 14.0))
        # one row of small scales against every red line
        pv = v[(np.abs(stv - 9.0) < 1.3) & ~roll]
        keep = poisson_seeds(pv, np.full(len(pv), 16.0), rng)
        rows.append(pv[keep]); rsize.append(np.full(len(keep), 15.0))
        free = (stv > 19.0) & ~(face & (v[:, 2] < 130.0) & (v[:, 1] < upv) & (v[:, 1] > lov))
        v, stv = v[free], stv[free]
        size = grain_size(v, stv, rng)
        seeds = poisson_seeds(v, size, rng)
        plates = deck_plates(rng)
        S = np.vstack([v[seeds], plates] + rows)
        Ssize = np.concatenate([size[seeds], np.full(len(plates), 38.0)] + rsize)
        log(f"{len(S)} leather scales {time.time() - t0:.0f}s")
        tree = cKDTree(S)
        band = np.argwhere((np.abs(D) < 5.0) & (M > 0.01))
        P = band * vox + org
        dist, idx = tree.query(P, k=3, workers=-1)
        sz = Ssize[idx[:, 0]]
        big = sz > 35.0                                             # the top band's scutes
        e2 = (dist[:, 1] - dist[:, 0]) * 0.5                        # ~ distance to the nearest crack
        e3 = (dist[:, 2] - dist[:, 0]) * 0.5                        # ... and to the next one round the corner
        kr = 0.10 * sz                                              # round each scale's corners (soft min of the two)
        hh = np.clip(0.5 + 0.5 * (e3 - e2) / kr, 0.0, 1.0)
        edge = e3 + (e2 - e3) * hh - kr * hh * (1.0 - hh)
        gw = 0.45 + 0.010 * sz                                       # crack half-width: a thin dark line
        depth = np.where(big, 3.8, np.minimum(0.6 + 0.045 * sz, 1.9))    # how proud a scale stands
        # a rounded shoulder out of a thin crack, then a nearly flat, slightly puffed top: soft hide, not cut
        # stone (steep faces) and not hammered metal (one slow slope right across each scale)
        t = np.clip((edge - 0.5 * gw) / np.where(big, 0.34 * sz, 0.24 * sz), 0.0, 1.0)
        up = np.sqrt(1.0 - (1.0 - t) ** 2)
        dome = np.clip(1.0 - (dist[:, 0] / (0.62 * sz)) ** 2, 0.0, 1.0) ** 0.7
        wr = 0.05 * np.sin(P[:, 2] * 1.9 + 2.0 * np.sin(P[:, 1] * 0.35) + idx[:, 0] * 1.7) * up
        h = depth * up * np.where(big, 0.2 + 0.8 * dome ** 1.5, 0.5 + 0.5 * dome) + wr     # big scutes: full round pillows. Only 5 mm of field is reworked, so a 6 mm scute came out with a clipped flat top
        bi = tuple(band.T)
        D[bi] -= (h * M[bi]).astype(np.float32)
        log(f"grain cut {time.time() - t0:.0f}s")
    del M
    # stitches: red thread sits in a shallow pocket, a touch proud of the leather
    # 27 Dec: soft maxima, not hard ones. A hard max leaves a knife edge where the bead's side meets its top and where the
    # pocket meets the leather, and a 1.25 mm grid can only draw a knife edge as a row of steps: the saw-teeth on the
    # piping at the mouth's corners. Rounded by about a millimetre the grid follows it, and the bead reads as a cord.
    R = smax(smax(ST, D - 1.0, 1.0), -(D + 1.7), 1.0)
    D = smax(D, -smax(ST - 0.1, -(D + 1.7), 1.0), 0.8)
    return D, R, org


def mesh_of(D, org, vox, level=0.0):
    from skimage import measure
    v, f, _, _ = measure.marching_cubes(D, level, spacing=(vox,) * 3)
    # zero-area triangles (the surface passing exactly through grid points) shade as bright hairlines in a render:
    # the stray "L" mark under the screen (24 Dec). They carry no surface, so they go.
    t = v[f]
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    f = f[area > 1e-6]
    return (v + org).astype(np.float32), f[:, ::-1].astype(np.int32)


def tooth_mesh(t, n_ring=18, n_seg=22):
    """A curved fang with a root plug, round in section so it matches its socket. Returns (V, F)."""
    dr, hook, side, fwd = tooth_axes(t)
    b, L, wd = t["base"], t["length"], t["width"]
    rings = []
    ts = np.concatenate([[-ROOT / L, -0.02], np.linspace(0.0, 1.0, n_seg) ** 0.85])
    for tt in ts:
        c = b + dr * (L * tt) + (hook * L) * (max(tt, 0) ** 2)
        ra = wd * 0.5 if tt <= 0 else max(float(tooth_radius(t, tt)), 0.35)
        ang = np.linspace(0, 2 * np.pi, n_ring, endpoint=False)
        rings.append(c + np.outer(np.cos(ang), side) * ra + np.outer(np.sin(ang), fwd) * ra)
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
    global LEATHER
    args = sys.argv[1:]
    LEATHER = LEATHER or "--leather" in args
    vox = float(args[args.index("--vox") + 1]) if "--vox" in args else 1.25
    os.makedirs(OUT, exist_ok=True)
    fine = {} if "--fine" in args else None
    D, R, org = build_field(vox, scales="--plain" not in args, fine=fine)
    V, F = mesh_of(D, org, vox)
    write_ply(os.path.join(OUT, "rex_body.ply"), V, F)
    Vs, Fs = mesh_of(R, org, vox)
    write_ply(os.path.join(OUT, "rex_stitch.ply"), Vs, Fs)
    for nm in ("rex_body_fine.ply", "rex_stitch_fine.ply"):
        if os.path.exists(os.path.join(OUT, nm)):
            os.remove(os.path.join(OUT, nm))
    if fine:
        # for the pictures only: the coarse mesh with the box round the screen swapped for the fine one. The two
        # overlap by a couple of mm so no gap shows; the print pieces and the phone viewer keep the plain mesh.
        for nm, (cv, cf), key in (("rex_body_fine.ply", (V, F), "D"), ("rex_stitch_fine.ply", (Vs, Fs), "R")):
            c = cv[cf].mean(1)
            keep = np.ones(len(cf), bool)
            vs, fs, o = [cv], [], len(cv)
            for B, g in zip(FINE_BOXES, fine["boxes"]):
                keep &= ~np.all((c > np.array(B[0::2]) + 2.0) & (c < np.array(B[1::2]) - 2.0), axis=1)
                fv_, ff_ = mesh_of(g[key], g["org"], g["vox"])
                vs.append(fv_); fs.append(ff_ + o); o += len(fv_)
            write_ply(os.path.join(OUT, nm), np.vstack(vs), np.vstack([cf[keep]] + fs))
    tv, tf, o = [], [], 0
    for t in TEETH:
        v, f = tooth_mesh(t)
        tv.append(v); tf.append(f + o); o += len(v)
    write_ply(os.path.join(OUT, "rex_teeth.ply"), np.vstack(tv), np.vstack(tf))
    info = dict(vox=vox, teeth=len(TEETH), tooth_lengths=sorted(round(float(t["length"]), 1) for t in TEETH),
                bounds=[V.min(0).round(1).tolist(), V.max(0).round(1).tolist()])
    json.dump(info, open(os.path.join(OUT, "rex.json"), "w"), indent=1)
    print(json.dumps({k: info[k] for k in ("teeth", "bounds")}), len(V), len(Vs))


if __name__ == "__main__":
    main()
