"""Printed T. rex dash: first LAYOUT (concept stage, 18 Dec 2026).

A brand-new dash to replace the stock plastic one, built in the vehicle model's own frame
(x forward, y up, z right, millimetres, origin on the ground mid-wheelbase; driver on the LEFT, z < 0)
so it can be checked against the rebuilt body (dash/web/model/data/teryx-parts.glb, PR #113).

What it holds:
  * both Kenwood KFC-2053MRB 8in speakers in sealed pockets in the outer corners, firing back at the seats
  * the 10.1in screen (273 x 192 x 41) in the middle, tipped back and turned a little to the driver,
    under a brow that is its sun hood
  * the Pi box behind the screen, with room kept for the AI HAT+ 2 (taller stack + active cooler)
  * a switch strip under the screen (F-N-R, hazards, the hidden toggles) and a glovebox on the passenger side

What it checks every run (written to out/info.json):
  * net air in each speaker pocket (target ~10 L)
  * the speaker's own outline (cad/sculpt/kenwood_kfc2053mrb.py envelope) against the pocket walls
  * clearance to the steering wheel, column, Aqua EPS column/motor, windscreen, cowl, bonnet, cage, seats
  * clearance to rough leg zones (knees and shins) for both seats
  * the part split: every printed piece must fit the Bambu H2C (300 x 320 x 325 with both nozzles)

Everything the scan of the bare frame will change is in the GUESSES block. Nothing here is final.

    pip install numpy trimesh manifold3d rtree shapely scipy
    python cad/dash/trex_dash.py            # writes cad/dash/out/ (not in git)
"""
import json, os, sys
import numpy as np
import manifold3d as mf
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "cad", "sculpt"))
import kenwood_kfc2053mrb as kw   # noqa: E402

OUT = os.path.join(HERE, "out")
GLB = os.path.join(ROOT, "dash", "web", "model", "data", "teryx-parts.glb")

# ------------------------------------------------------------------------------------------------
# MEASURED off the rebuilt body model (squared whole-vehicle scan, PR #113). The scan had the dash IN,
# so the frame, its brackets and the bolt points behind the dash are NOT known yet.
CAGE_IN_Z = 575          # 10 mm inside the cage side tubes (model: tube inner face ~0.585 m), room for a rubber strip
FASCIA_X = 365           # stock fascia face at the centre, y 0.95-1.10 m (0.357-0.389 m measured)
COWL = (612, 1100)       # cowl strip under the windscreen: x, y of its seat-side edge
WHEEL_C = np.array([175, 1155, -390])   # steering wheel centre (model)

# GUESSES (the frame scan replaces these)
FIREWALL_X = 610         # how far forward the dash may go behind the fascia (stock dash reaches ~0.61-0.65)
DASH_BOTTOM_Y = 740      # lowest edge of the new dash in the corners
WALL = 3.0               # skin thickness (ASA)
H2C = (300, 320, 325)    # Bambu H2C build volume with both nozzles (Sam's AMS prints), mm

# speakers: centre of the mounting face, aim point (between chest and head of each seat)
SPK_Y = 935
SPK_Z = 458              # +- ; outer edge of the 230 frame then sits 2 mm inside the dash's end wall
SPK_FACE_X = 392         # mounting face (grille sits 27 mm proud of this, so ~flush with stock fascia)
AIM = np.array([-250, 1150, 360])       # z sign follows the side

# screen (bezel 273 x 192 x 41, listing)
SCR = (273, 192, 41)
SCR_C = np.array([372, 1040, 10])       # centre of the glass
SCR_TILT = 14            # deg, glass faces up this much (top further forward than the bottom)
SCR_YAW = 8              # deg, turned toward the driver

# Pi box with AI HAT+ 2 room: today's box (130 x 105 x 56 inside, + 3 mm alu lid + 40 mm heatsink)
# grown by the HAT stack (+~20 mm) and its cooler (+~15 mm). Kept as an empty block behind the screen.
PI_KEEP = (200, 170, 160)    # w (z), h (y), depth (x)

# rough legs: hip, knee, ankle per seat (seat centres z +-360). GUESS until Sam sits in it with a tape.
LEGS = [((-250, 860), (200, 960), (470, 420))]
LEG_R = 70
LEG_DZ = (-100, 100)      # two legs per seat, +- from the seat centre
SEAT_Z = 360


def rot(axis, deg):
    return trimesh.transformations.rotation_matrix(np.radians(deg), axis)[:3, :3]


def place(m, R, t):
    M = np.eye(4)[:3]
    M = np.hstack([R, np.asarray(t, float).reshape(3, 1)])
    return m.transform(M.tolist())


def frame_towards(d, up=(0, 1, 0)):
    """3x3 that turns the speaker's own frame (fires to -Z, Y up) so it fires along d."""
    d = np.asarray(d, float); d /= np.linalg.norm(d)
    Z = -d
    Y = np.asarray(up, float) - np.dot(up, Z) * Z; Y /= np.linalg.norm(Y)
    X = np.cross(Y, Z)
    return np.column_stack([X, Y, Z])


def extrude_profile(pts, z0, z1):
    """Prism from an (x, y) outline, from z0 to z1."""
    p = np.asarray(pts, float)
    if np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]) < 0:
        p = p[::-1]                                  # manifold keeps counter-clockwise outlines only
    cs = mf.CrossSection([p.tolist()])
    return mf.Manifold.extrude(cs, z1 - z0).translate([0, 0, z0])


# ------------------------------------------------------------------------------------------------
# side outline of the dash (x, y), seat side on the left. The brow is the screen's sun hood.
def outline(brow=True):
    p = [(FASCIA_X + 40, DASH_BOTTOM_Y), (FASCIA_X + 5, 860), (FASCIA_X - 5, 960)]
    if brow:
        p += [(FASCIA_X - 25, 1120), (FASCIA_X - 40, 1170), (FASCIA_X - 20, 1192), (425, 1180), (448, 1150)]
    else:
        p += [(FASCIA_X - 10, 1110), (FASCIA_X + 10, 1138), (432, 1140), (448, 1120)]
    p += [(450, COWL[1] - 32), (FIREWALL_X, 1060), (FIREWALL_X, DASH_BOTTOM_Y)]   # tucks under the cowl strip
    return p


def dash_body():
    """Outer solid: centre section with the brow, outer bays plain, cheeks round the speakers."""
    mid = extrude_profile(outline(True), -190, 190)
    side = extrude_profile(outline(False), -CAGE_IN_Z, CAGE_IN_Z)
    body = mid + side
    # round the outer ends a little where they meet the cage (seen from above)
    return body


def speaker_pose(side):
    c = np.array([SPK_FACE_X, SPK_Y, side * SPK_Z], float)
    aim = AIM * np.array([1, 1, side])
    return frame_towards(aim - c), c


def speaker(side, env=True):
    R, c = speaker_pose(side)
    return place(kw.envelope() if env else kw.build(), R, c)


# ---- print parts: speaker tubs and joints (GUESS sizes for inserts: check the kit Sam bought)
TUB_WALL = 4.0           # sealed tub wall (ASA, 100% infill round the baffle)
BAFFLE = 12.0            # baffle thickness behind the mounting face
FLANGE_W = 10.0          # joint flange: how far it reaches in from the skin
FLANGE_T = 4.0           # joint flange thickness
SKIN_GAP = WALL + FLANGE_W + 1.0   # tub stays this far inside the skin's outside, so it clears the flanges
M4_INSERT = (5.6, 8.0)   # hole d, depth (cad/measurements.scad m4_insert_d)
M5_INSERT = (6.4, 10.0)  # GUESS: typical M5 heat-set insert hole
M5_CLEAR = 5.5
PIN_D = 4.2              # 4 mm steel pin or printed peg
JOINT_PITCH = 80.0       # bolt / pin spacing along a joint
GLAND_D = 12.5           # M12 gland for the speaker lead
SCR_PANEL = (217, 135, 4.0, 6.0)   # screen cut-out w, h (listing), panel thickness, bezel thickness GUESS


def _region(side, inset, z_inner, keep, keep_grow):
    from shapely.geometry import Polygon
    pts = list(Polygon(outline(False)).buffer(-inset, join_style=2).exterior.coords)[:-1]
    za, zb = sorted([side * z_inner, side * (CAGE_IN_Z - inset)])
    r = extrude_profile(pts, za, zb)
    for k in keep:
        lo, hi = k
        r = r - mf.Manifold.cube((hi - lo + 2 * keep_grow).tolist()).translate((lo - keep_grow).tolist())
    return r


def _inset(air, outer):
    """air must stay TUB_WALL inside outer: drop air within TUB_WALL of outer's skin (approx: shrink by voxel test)."""
    # manifold has no exact 3D offset here, so take outer shrunk by a Minkowski difference with a small cube
    shrunk = outer.minkowski_difference(mf.Manifold.cube([2 * TUB_WALL] * 3, center=True)) if hasattr(outer, "minkowski_difference") else outer
    return air ^ shrunk


def tub(side, keep):
    """Sealed speaker tub: separate print that bolts in behind the corner piece. Returns (solid, air)."""
    R, c = speaker_pose(side)
    n = -R[:, 2]
    gap = WALL + 1.0
    outer = _region(side, gap, 352 + FLANGE_T + 2, keep, 10.0)
    outer = outer.trim_by_plane((-n).tolist(), float(np.dot(-n, c)))           # front of the baffle = mounting face
    # notch round the skin's face/top joint flange (a band FLANGE_W deep at y = SPLIT_Y)
    from shapely.geometry import Polygon
    band = Polygon(outline(False)).difference(Polygon(outline(False)).buffer(-SKIN_GAP, join_style=2))
    band = band.intersection(Polygon([(0, SPLIT_Y[0] - FLANGE_T / 2 - 3), (2000, SPLIT_Y[0] - FLANGE_T / 2 - 3),
                                      (2000, SPLIT_Y[0] + FLANGE_T / 2 + 3), (0, SPLIT_Y[0] + FLANGE_T / 2 + 3)]))
    geoms = getattr(band, "geoms", [band])
    for g in geoms:
        if g.area > 1:
            outer = outer - extrude_profile(list(g.exterior.coords)[:-1], -CAGE_IN_Z - 5, CAGE_IN_Z + 5)
    # whatever is left above the notch is only a thin wedge under the top lip: drop it
    outer = outer.trim_by_plane([0, -1, 0], -(SPLIT_Y[0] - FLANGE_T / 2 - 3))
    air = _region(side, gap + TUB_WALL, 352 + FLANGE_T + 2 + TUB_WALL, keep, 10.0 + TUB_WALL)
    air = air ^ outer.trim_by_plane((-n).tolist(), float(np.dot(-n, c)) + BAFFLE)
    air = air - (_region(side, -50, 0, [], 0) - _region(side, gap + TUB_WALL, 0, [], 0))   # keep the wall where notched
    air = _inset(air, outer)
    solid = outer - air
    # cut-out, 6 insert holes on the 202 circle, 4 M5 inserts to bolt it to the skin, gland at the bottom
    hole = mf.Manifold.cylinder(80, kw.CUTOUT_D / 2, kw.CUTOUT_D / 2, 128).translate([0, 0, -40])
    for x, y in kw.holes():
        hole = hole + mf.Manifold.cylinder(M4_INSERT[1], M4_INSERT[0] / 2, M4_INSERT[0] / 2, 24).translate([x, y, 0])
    for a in (60, 120, 240, 300):
        x, y = 128 * np.cos(np.radians(a)), 128 * np.sin(np.radians(a))
        hole = hole + mf.Manifold.cylinder(M5_INSERT[1], M5_INSERT[0] / 2, M5_INSERT[0] / 2, 24).translate([x, y, 0])
    solid = solid - place(hole, R, c)
    lo, hi = to_tm(air).bounds
    g = mf.Manifold.cylinder(60, GLAND_D / 2, GLAND_D / 2, 32).rotate([90, 0, 0]).translate([0, 0, 0])
    gx, gz = lo[0] + 0.6 * (hi[0] - lo[0]), side * 470
    solid = solid - g.translate([gx, lo[1] + 30, gz])
    return solid, air, outer


def _ring_points(solid, axis, at, inset, pitch):
    """Points along the middle of a joint flange: the solid's section at the cut, pulled in by inset."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    tm = to_tm(solid)
    normal = np.eye(3)[axis]
    sec = tm.section(plane_origin=normal * at, plane_normal=normal)
    if sec is None:
        return []
    keep = [i for i in range(3) if i != axis]
    polys = []
    for loop in sec.discrete:
        p = Polygon(loop[:, keep])
        if p.is_valid and p.area > 50:
            polys.append(p)
    if not polys:
        return []
    shape = unary_union(polys)
    pts = []
    for g in getattr(shape, "geoms", [shape]):
        inner = g.exterior.buffer(0).buffer(0) if False else g.buffer(-inset, join_style=2)
        for gg in getattr(inner, "geoms", [inner]):
            if gg.is_empty:
                continue
            ring = gg.exterior
            n = max(3, int(ring.length // pitch))
            for k in range(n):
                q = ring.interpolate(k * ring.length / n)
                v = np.zeros(3); v[axis] = at; v[keep[0]], v[keep[1]] = q.x, q.y
                pts.append(v)
    return pts


def _flange(solid_outer, axis, at, width, t):
    """Lip inside a part at a cut plane: the outer solid minus itself shrunk by width, in a slab t thick."""
    shrunk = solid_outer.minkowski_difference(mf.Manifold.cube([2 * width] * 3, center=True))
    lo = [-3000.0] * 3; size = [6000.0] * 3
    lo[axis] = at - t / 2; size[axis] = t
    return (solid_outer - shrunk) ^ mf.Manifold.cube(size).translate(lo)


def _bolts(pts, axis, d, length, at_offset=0.0):
    m = mf.Manifold()
    for p in pts:
        c = mf.Manifold.cylinder(length, d / 2, d / 2, 20, True)
        if axis == 0:
            c = c.rotate([0, 90, 0])
        elif axis == 1:
            c = c.rotate([90, 0, 0])
        m = m + c.translate((np.asarray(p, float) + np.eye(3)[axis] * at_offset).tolist())
    return m


def split_tub(side, solid, outer):
    """Tubs are too tall for the bed: cut level through the speaker centre, inward lips, M4 inserts below,
    clearance holes above, TPU gasket (or sealant) between."""
    at = SPK_Y
    lip = _flange(outer, 1, at, TUB_WALL + 10.0, 2 * FLANGE_T)
    whole = solid + lip
    pts = _ring_points(outer, 1, at, TUB_WALL + 5.0, 60.0)
    R, c = speaker_pose(side)
    pts = [p for p in pts if abs(np.dot(p - c, R[:, 2])) > 20 or np.hypot(*(p - c)[[0, 2]]) > kw.CUTOUT_D / 2 + 12]
    low = whole.trim_by_plane([0, -1, 0], -at) - _bolts(pts, 1, M4_INSERT[0], 2 * M4_INSERT[1], -M4_INSERT[1])
    high = whole.trim_by_plane([0, 1, 0], at) - _bolts(pts, 1, 4.5, 2 * FLANGE_T + 2, FLANGE_T)
    return low, high, len(pts)


def keepout_boxes(parts, names, grow=10.0):
    out = []
    for nm in names:
        if nm in parts:
            lo, hi = parts[nm].bounds * 1000
            out.append(mf.Manifold.cube((hi - lo + 2 * grow).tolist()).translate((lo - grow).tolist()))
    return out


def load_parts():
    s = trimesh.load(GLB)
    out = {}
    for node in s.graph.nodes_geometry:
        T, gn = s.graph[node]
        m = s.geometry[gn].copy(); m.apply_transform(T)
        out[node] = m
    return out


def to_tm(m):
    g = m.to_mesh()
    return trimesh.Trimesh(np.asarray(g.vert_properties)[:, :3], np.asarray(g.tri_verts), process=False)


def leg_solids():
    legs = []
    for side in (-1, 1):
        for dz in LEG_DZ:
            z = side * SEAT_Z + dz
            for (hip, knee, ankle) in LEGS:
                for a, b in ((hip, knee), (knee, ankle)):
                    A = np.array([a[0], a[1], z]); B = np.array([b[0], b[1], z])
                    L = np.linalg.norm(B - A); d = (B - A) / L
                    cap = mf.Manifold.cylinder(L, LEG_R, LEG_R, 24)
                    R = frame_towards(-d)                       # cylinder runs along +Z -> along d
                    legs.append(place(cap, R, A) + mf.Manifold.sphere(LEG_R, 24).translate(A.tolist())
                                + mf.Manifold.sphere(LEG_R, 24).translate(B.tolist()))
    return legs


def screen_pose():
    R = rot([0, 1, 0], -SCR_YAW) @ rot([0, 0, 1], -SCR_TILT)   # face tipped up to the eyes (top goes forward), turned to the driver
    return R, SCR_C


def screen_solid():
    w, h, d = SCR
    R, c = screen_pose()
    box = mf.Manifold.cube([d, h, w]).translate([0, -h / 2, -w / 2])   # glass at x=0, case goes forward (+x)
    return place(box, R, c)


def screen_cut(margin=4):
    """The opening: the glass outline pushed straight out toward the people, so nothing sits in front of it."""
    w, h, d = SCR
    R, c = screen_pose()
    box = mf.Manifold.cube([d + 200, h + 2 * margin, w + 2 * margin]).translate([-200, -h / 2 - margin, -w / 2 - margin])
    return place(box, R, c)


def pi_keep():
    w, h, d = PI_KEEP
    R, c = screen_pose()
    box = mf.Manifold.cube([d, h, w]).translate([SCR[2] + 4, -h / 2 + 10, -w / 2])
    return place(box, R, c)


def gap(a_tm, b_tm, n=6000):
    """Smallest distance between two meshes (b may be open), negative = overlap (approx)."""
    pts, _ = trimesh.sample.sample_surface_even(b_tm, n) if b_tm.area > 0 else (b_tm.vertices, None)
    if len(pts) == 0:
        pts = b_tm.vertices
    pts = np.vstack([pts, b_tm.vertices])
    inside = a_tm.contains(pts)
    d = trimesh.proximity.closest_point(a_tm, pts)[1]
    d[inside] *= -1
    return float(d.min())


# ------------------------------------------------------------------------------------------------
# part split: cut lines sit on the style lines (brow edge, cheek seams), never across the screen opening
SPLIT_Z = [-CAGE_IN_Z, -352, -190, -10, 190, 352, CAGE_IN_Z]   # bays across the car
SPLIT_Y = [1060]                                               # top deck / face


def split(body):
    pieces = []
    for i in range(len(SPLIT_Z) - 1):
        z0, z1 = SPLIT_Z[i], SPLIT_Z[i + 1]
        slab = body ^ mf.Manifold.cube([2000, 2000, z1 - z0]).translate([-500, -500, z0])
        lo = slab.trim_by_plane([0, -1, 0], -SPLIT_Y[0])
        hi = slab.trim_by_plane([0, 1, 0], SPLIT_Y[0])
        for nm, part in (("face", lo), ("top", hi)):
            if part.volume() > 1:
                pieces.append((f"{nm}_{i}", part))
    return pieces


def best_fit(tm):
    """Try lying the piece every 15 deg about each axis; smallest bounding box that fits the H2C."""
    best = None
    bed = np.array(sorted(H2C))
    for ax in ([1, 0, 0], [0, 1, 0], [0, 0, 1]):
        for a in range(0, 180, 15):
            v = tm.vertices @ rot(ax, a).T
            ext = np.sort(np.ptp(v, axis=0))
            ok = bool(np.all(ext <= bed))
            if best is None or (ok and not best[0]) or (ok == best[0] and ext.max() < best[1].max()):
                best = (ok, ext)
    return best


def main():
    os.makedirs(OUT, exist_ok=True)
    parts = load_parts()
    ctx = {k: v for k, v in parts.items() if k.startswith("Body_") or k in ("EpsColumn", "EpsMotor", "ControlBox")}

    shell_out = dash_body()
    # hollow it: inside = same outline pulled in by the wall
    from shapely.geometry import Polygon
    inner2d = Polygon(outline(False)).buffer(-WALL, join_style=2)
    inner = extrude_profile(list(inner2d.exterior.coords)[:-1], -CAGE_IN_Z + WALL, CAGE_IN_Z - WALL)
    inner2dm = Polygon(outline(True)).buffer(-WALL, join_style=2)
    inner = inner + extrude_profile(list(inner2dm.exterior.coords)[:-1], -190 + WALL, 190 - WALL)
    shell = shell_out - inner
    # open back (against the firewall, for service), leaving a 20 mm return all round for stiffness and mounting
    back_open = mf.Manifold.cube([1000, 1040 - (DASH_BOTTOM_Y + 20), 2 * (CAGE_IN_Z - 20)]) \
        .translate([FIREWALL_X - WALL - 1, DASH_BOTTOM_Y + 20, -(CAGE_IN_Z - 20)])
    # joint lips inside every cut (each piece gets its own FLANGE_T lip, bolted back to back)
    joints = []
    for z in SPLIT_Z[1:-1]:
        shell = shell + _flange(shell_out, 2, z, WALL + FLANGE_W, 2 * FLANGE_T)
        joints.append((2, z, _ring_points(shell_out, 2, z, WALL + FLANGE_W / 2, JOINT_PITCH)))
    for y in SPLIT_Y:
        shell = shell + _flange(shell_out, 1, y, WALL + FLANGE_W, 2 * FLANGE_T)
        joints.append((1, y, _ring_points(shell_out, 1, y, WALL + FLANGE_W / 2, JOINT_PITCH)))
    # screen: recess walls round the bezel and a flat panel behind it with the 217 x 135 cut-out; the
    # screen's own clips clamp this panel, its VESA back plate takes the weight (cad/parts/back_plate.scad)
    w, h, d = SCR
    pw, ph, pt, bt = SCR_PANEL
    R, c = screen_pose()
    sleeve = mf.Manifold.cube([bt + pt + 60, h + 2 * 8, w + 2 * 8]).translate([-60, -h / 2 - 8, -w / 2 - 8])   # 4 mm walls round the 4 mm recess gap
    sleeve = sleeve - mf.Manifold.cube([300, ph + 2, pw + 2]).translate([bt + pt, -ph / 2 - 1, -pw / 2 - 1])
    shell = shell + (place(sleeve, R, c) ^ shell_out)
    shell = shell - place(mf.Manifold.cube([200 + bt, h + 8, w + 8]).translate([-200, -h / 2 - 4, -w / 2 - 4]), R, c)
    shell = shell - place(mf.Manifold.cube([200, ph + 2, pw + 2]).translate([bt, -ph / 2 - 1, -pw / 2 - 1]), R, c)
    shell = shell - back_open
    # speaker openings
    for s in (-1, 1):
        R, c = speaker_pose(s)
        hole = place(mf.Manifold.cylinder(200, kw.CUTOUT_D / 2 + 25, kw.CUTOUT_D / 2 + 25, 96).translate([0, 0, -150]), R, c)
        shell = shell - hole
    # joint holes: bolts and pins take turns
    nbolt = npin = 0
    for axis, at, pts in joints:
        pts = [p for p in pts if (shell ^ mf.Manifold.sphere(3, 12).translate(p.tolist())).volume() > 50]   # lip still there
        bolts = pts[0::2]; pins = pts[1::2]
        shell = shell - _bolts(bolts, axis, M5_CLEAR, 2 * FLANGE_T + 4) - _bolts(pins, axis, PIN_D, 2 * FLANGE_T + 4)
        nbolt += len(bolts); npin += len(pins)

    info = {"units": "mm, vehicle frame (x forward, y up, z right, driver z<0)", "speakers": {}, "clearance_mm": {},
            "joints": {"M5_bolts": nbolt, "pins": npin}}
    keep = [tuple(np.array(parts[n].bounds) * 1000) for n in ("EpsColumn", "EpsMotor", "Body_SteeringColumn") if n in parts]
    pk = to_tm(pi_keep()).bounds; keep.append((pk[0], pk[1]))
    tub_parts = []
    for s, nm in ((-1, "driver"), (1, "passenger")):
        sol, air, outer = tub(s, keep)
        spk_back = place(kw.behind().trim_by_plane([0, 0, 1], BAFFLE), *speaker_pose(s))   # past the baffle
        net = (air - spk_back).volume() / 1e6
        clash = (spk_back - air).volume() / 1e3   # cm3 of speaker back that pokes out of the tub's air
        lo, hi, nb = split_tub(s, sol, outer)
        R, c = speaker_pose(s)
        d = -R[:, 2]
        info["speakers"][nm] = {
            "net_air_L": round(net, 2),            # tub air less the speaker's back; bracing takes ~3%, wadding gives some back
            "speaker_back_outside_air_cm3": round(clash, 1),
            "tub_bolts_M4": nb,
            "face_centre_mm": [round(v) for v in c],
            "aim_up_deg": round(float(np.degrees(np.arcsin(d[1]))), 1),
            "aim_in_deg": round(float(np.degrees(np.arctan2(-s * d[2], -d[0]))), 1),
        }
        to_tm(air).export(os.path.join(OUT, f"pocket_air_{nm}.stl"))
        to_tm(speaker(s, env=False)).export(os.path.join(OUT, f"speaker_{nm}.stl"))
        tub_parts += [(f"tub_{nm}_low", lo), (f"tub_{nm}_high", hi)]

    body_tm = to_tm(shell_out)
    # the steering column, the Aqua EPS column and its motor go THROUGH the dash (as on the stock one):
    # the body numbers for those are overlaps by design; the speaker pockets are kept clear of them (keepouts)
    for nm in ["Body_SteeringWheel", "Body_WindscreenLower",
               "Body_WindscreenGlass", "Body_CowlStrip", "Body_FrontClip", "Body_CageSideL", "Body_CageSideR",
               "Body_SeatL_Seat", "Body_SeatR_Seat", "ControlBox"]:
        if nm in ctx:
            m = ctx[nm].copy(); m.apply_scale(1000)
            info["clearance_mm"][nm] = round(gap(body_tm, m), 1)
    legs = leg_solids()
    info["clearance_mm"]["legs (rough)"] = round(min(gap(body_tm, to_tm(l), 3000) for l in legs), 1)
    for s, nm in ((-1, "driver"), (1, "passenger")):
        info["clearance_mm"][f"speaker {nm} to legs"] = round(min(gap(to_tm(speaker(s)), to_tm(l), 3000) for l in legs), 1)
    info["clearance_mm"]["pi+hat room to firewall"] = round(FIREWALL_X - to_tm(pi_keep()).bounds[1][0], 1)

    pieces = split(shell) + tub_parts
    info["pieces"] = []
    for nm, p in pieces:
        tm = to_tm(p)
        ok, ext = best_fit(tm)
        info["pieces"].append({"name": nm, "fits_H2C": ok, "size_mm": [round(e) for e in ext],
                               "mass_g_ASA": round(tm.volume / 1000 * 1.07 * (1.0 if nm.startswith("tub") else 1.10))})   # +10% ribs on skin
        tm.export(os.path.join(OUT, f"piece_{nm}.stl"))
    to_tm(shell).export(os.path.join(OUT, "dash_shell.stl"))
    # solid version with the same openings, for the concept renders (smoothed there)
    solid = shell_out - place(mf.Manifold.cube([200 + SCR_PANEL[3], SCR[1] + 8, SCR[0] + 8]).translate([-200, -SCR[1] / 2 - 4, -SCR[0] / 2 - 4]), *screen_pose())
    for s in (-1, 1):
        R, c = speaker_pose(s)
        solid = solid - place(mf.Manifold.cylinder(200, kw.CUTOUT_D / 2 + 25, kw.CUTOUT_D / 2 + 25, 96).translate([0, 0, -150]), R, c)
    to_tm(solid).export(os.path.join(OUT, "dash_solid.stl"))
    to_tm(screen_solid()).export(os.path.join(OUT, "screen.stl"))
    to_tm(pi_keep()).export(os.path.join(OUT, "pi_hat_room.stl"))
    for i, l in enumerate(legs):
        to_tm(l).export(os.path.join(OUT, f"leg_{i}.stl"))
    info["total_mass_kg_ASA"] = round(sum(p["mass_g_ASA"] for p in info["pieces"]) / 1000, 2)
    json.dump(info, open(os.path.join(OUT, "info.json"), "w"), indent=1)
    print(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
