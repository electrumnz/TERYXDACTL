"""The Shinegle motor and its reduction box (the transfer case), drawn from scratch, one object per real part.

Every size, outline, face depth and hole centre comes from config/teryx-model.yaml (motor_unit), which was
measured off Sam's scan of the unit after squaring the scan up rigidly. The scan and the photos are
reference only: none of the scan's mesh or texture is used here.

Motor frame (metres): x along the shafts, 0 at the machined seal face on the far side of the box and
growing toward the motor's tail; y up; z from the output shaft (z = 0) to the motor shaft (z = can.z).
Angles are measured about a shaft from +z toward +y.

build(mu) returns {part name: [(bmesh in Blender-local coords, material name), ...]}.
Run on its own to write just the motor as a GLB in the motor frame (for the check against the scan):
    python motor_unit.py --glb /tmp/motor.glb
"""
import math

import bpy  # noqa: F401  (must load before bmesh)
import bmesh
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import tessellate_polygon

M2B = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))   # motor (x, y, z) -> Blender (x, -z, y)

# materials this file uses: name -> (rgb, metal, rough). build_parts adds any it does not have yet.
MATS = {
    "GearCase": ((0.42, 0.43, 0.44), 0.7, 0.55),          # bare cast aluminium case
    "MotorAlloy": ((0.62, 0.64, 0.66), 0.9, 0.35),        # machined or extruded aluminium
    "Zinc": ((0.55, 0.56, 0.58), 0.9, 0.4),               # plated bolts and plugs
    "Bore": ((0.03, 0.03, 0.035), 0.3, 0.8),              # inside of a hole
    "Rubber": ((0.02, 0.02, 0.02), 0.0, 0.9),
    "WhitePlastic": ((0.8, 0.8, 0.78), 0.0, 0.5),
    "Rust": ((0.27, 0.12, 0.07), 0.2, 0.8),
    "BellPaint": ((0.74, 0.74, 0.72), 0.2, 0.55),         # the end bell is painted off-white
    "Board": ((0.55, 0.36, 0.14), 0.0, 0.6),              # terminal board
    "Plastic": ((0.03, 0.03, 0.03), 0.0, 0.6),            # cable sheath
    "TagRed": ((0.6, 0.05, 0.04), 0.0, 0.5),
    "TagBlue": ((0.05, 0.12, 0.5), 0.0, 0.5),
}


# ------------------------------------------------------------------ 2D outlines, (y, z) lists
def circle(cy, cz, r, n=32, rot=0.0):
    return [(cy + r * math.sin(rot + 2 * math.pi * i / n), cz + r * math.cos(rot + 2 * math.pi * i / n)) for i in range(n)]


def polar(cy, cz, r_of, n=144):
    """outline from a radius function of the angle (degrees)"""
    out = []
    for i in range(n):
        a = 360.0 * i / n
        r = r_of(a)
        out.append((cy + r * math.sin(math.radians(a)), cz + r * math.cos(math.radians(a))))
    return out


def lugged(r, lugs_deg, lug_d, lug_r, flat=None):
    """radius function: a round body of radius r with round lugs (centre lug_d out, radius lug_r), each
    joined to the body by straight tangent sides, and an optional flat (a chord `d` from the centre whose normal points at `deg`)"""
    def f(a):
        out = r
        for la in lugs_deg:
            d = math.radians((a - la + 180) % 360 - 180)
            s = lug_d * math.sin(d)
            if abs(d) < math.pi / 2 and abs(s) < lug_r:
                out = max(out, lug_d * math.cos(d) + math.sqrt(lug_r * lug_r - s * s))
            c = (r - lug_r) / lug_d                           # the casting runs straight from the body out to each lug
            if c < 1.0:
                phi = math.acos(c)
                tip = math.atan2(lug_r * math.sin(phi), lug_d + lug_r * math.cos(phi))
                if tip <= abs(d) <= phi:
                    out = max(out, r / math.cos(abs(d) - phi))
        if flat:
            d = math.radians((a - flat["deg"] + 180) % 360 - 180)
            if abs(d) < math.pi / 2:
                out = min(out, flat["d"] / math.cos(d))
        return out
    return f


def arc_slot(cy, cz, r0, r1, a0, a1, n=10):
    """a curved slot between two radii and two angles (degrees)"""
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cy + r1 * math.sin(a), cz + r1 * math.cos(a)))
    for i in range(n, -1, -1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cy + r0 * math.sin(a), cz + r0 * math.cos(a)))
    return pts


def _area(p):
    return 0.5 * sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))


def _ccw(p):
    p = [(float(y), float(z)) for y, z in p]
    return p if _area(p) > 0 else p[::-1]


def inset(p, d):
    """move a (counter-clockwise) outline inward by d: for the cast chamfer on a face's edge"""
    n = len(p)
    out = []
    for i in range(n):
        a, b, c = p[i - 1], p[i], p[(i + 1) % n]
        e1 = (b[0] - a[0], b[1] - a[1])
        e2 = (c[0] - b[0], c[1] - b[1])
        l1, l2 = math.hypot(*e1) or 1e-9, math.hypot(*e2) or 1e-9
        n1 = (-e1[1] / l1, e1[0] / l1)
        n2 = (-e2[1] / l2, e2[0] / l2)
        k = 1.0 + n1[0] * n2[0] + n1[1] * n2[1]
        k = max(k, 0.5)                                   # no long spikes at sharp corners
        out.append((b[0] + d * (n1[0] + n2[0]) / k, b[1] + d * (n1[1] + n2[1]) / k))
    return out


# ------------------------------------------------------------------ solids, built in the motor frame
def _done(bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.transform(M2B)
    return bm


def _cap(bm, ring_verts, loops_verts=(), flip=False):
    """fill a flat cap: outer ring of verts plus any hole rings, cut into triangles"""
    loops = [ring_verts] + list(loops_verts)
    flat = [v for lp in loops for v in lp]
    tris = tessellate_polygon([[Vector((v.co.y, v.co.z, 0.0)) for v in lp] for lp in loops])
    for a, b, c in tris:
        try:
            bm.faces.new((flat[c], flat[b], flat[a]) if flip else (flat[a], flat[b], flat[c]))
        except ValueError:
            pass


def _wall(bm, r0, r1):
    n = len(r0)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((r0[i], r0[j], r1[j], r1[i]))


def _inside(y, z, poly):
    n, inside = len(poly), False
    for i in range(n):
        (y0, z0), (y1, z1) = poly[i], poly[(i + 1) % n]
        if (z0 > z) != (z1 > z) and y < y0 + (y1 - y0) * (z - z0) / (z1 - z0):
            inside = not inside
    return inside


def prism(yz, x0, x1, chamfer=0.0, face=0, holes=()):
    """the outline pushed from x0 to x1. chamfer: a small cast bevel round the cap on the far side (face -1)
    or the motor side (face +1); the cap itself stays dead flat. holes: [(y, z, r, xa, xb)] drilled holes
    that run from depth xa to xb; any cap they pass through is cut open round them"""
    p = _ccw(yz)
    bm = bmesh.new()
    rings = []
    if chamfer and face < 0:
        rings.append([bm.verts.new((x0, y, z)) for y, z in inset(p, chamfer)])
        rings.append([bm.verts.new((x0 + chamfer, y, z)) for y, z in p])
        rings.append([bm.verts.new((x1, y, z)) for y, z in p])
    elif chamfer and face > 0:
        rings.append([bm.verts.new((x0, y, z)) for y, z in p])
        rings.append([bm.verts.new((x1 - chamfer, y, z)) for y, z in p])
        rings.append([bm.verts.new((x1, y, z)) for y, z in inset(p, chamfer)])
    else:
        rings.append([bm.verts.new((x0, y, z)) for y, z in p])
        rings.append([bm.verts.new((x1, y, z)) for y, z in p])
    for a, b in zip(rings, rings[1:]):
        _wall(bm, a, b)
    for ring, x, flip in ((rings[0], x0, True), (rings[-1], x1, False)):
        edge = [(v.co.y, v.co.z) for v in ring]
        loops = []
        for hy, hz, hr, xa, xb in holes:
            c = circle(hy, hz, hr, 14)
            if min(xa, xb) - 1e-5 < x < max(xa, xb) + 1e-5 and all(_inside(y, z, edge) for y, z in circle(hy, hz, hr + 0.0005, 14)):
                loops.append([bm.verts.new((x, y, z)) for y, z in _ccw(c)[::-1]])
        _cap(bm, ring, loops, flip=flip)
    return _done(bm)


def plate(yz, x0, x1, cuts=(), face=1):
    """a flat plate with real holes and pockets cut into one face. cuts: [{"yz": outline, "d": depth}].
    face +1 cuts the x1 side, -1 the x0 side. Returns (plate, floors): the floors of the cuts are a
    separate piece so they can be dark"""
    p = _ccw(yz)
    bm = bmesh.new()
    a = [bm.verts.new((x0, y, z)) for y, z in p]
    b = [bm.verts.new((x1, y, z)) for y, z in p]
    _wall(bm, a, b)
    xf = x1 if face > 0 else x0
    tops, floors = [], bmesh.new()
    for c in cuts:
        q = _ccw(c["yz"])[::-1]
        xb = xf - face * min(c["d"], abs(x1 - x0) - 0.0003)      # a cut never breaks out of the back of the plate
        t = [bm.verts.new((xf, y, z)) for y, z in q]
        f = [bm.verts.new((xb, y, z)) for y, z in q]
        _wall(bm, t, f)
        _cap(bm, f)
        tops.append(t)
        g = [floors.verts.new((xb + face * 0.0002, y, z)) for y, z in q]
        _cap(floors, g)
    _cap(bm, b if face > 0 else a, tops, flip=face < 0)
    _cap(bm, a if face > 0 else b, flip=face > 0)
    return _done(bm), _done(floors)


def lathe(at, prof, seg=32, rot=0.0, crease=25.0):
    """spin a profile [(r, x), ...] round the axis through (y, z) = at. Corners sharper than `crease`
    degrees get their own ring of verts so that flat faces stay flat when the part is shaded smooth.
    seg=6 with rot gives a hex head"""
    cy, cz = at
    pts = [(float(r), float(x)) for r, x in prof]
    pts = [p for i, p in enumerate(pts) if i == 0 or math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]) > 1e-7]
    bm = bmesh.new()

    def ring(r, x):
        if r < 1e-7:
            return [bm.verts.new((x, cy, cz))]
        return [bm.verts.new((x, cy + r * math.sin(rot + 2 * math.pi * i / seg), cz + r * math.cos(rot + 2 * math.pi * i / seg)))
                for i in range(seg)]

    prev = ring(*pts[0])
    for i in range(1, len(pts)):
        if i > 1:                                          # a sharp corner at pts[i-1]? start a fresh ring there
            a = math.atan2(pts[i - 1][1] - pts[i - 2][1], pts[i - 1][0] - pts[i - 2][0])
            b = math.atan2(pts[i][1] - pts[i - 1][1], pts[i][0] - pts[i - 1][0])
            if abs((b - a + math.pi) % (2 * math.pi) - math.pi) > math.radians(crease):
                prev = ring(*pts[i - 1])
        cur = ring(*pts[i])
        if len(prev) == 1 and len(cur) == 1:
            pass
        elif len(prev) == 1:
            for k in range(seg):
                bm.faces.new((prev[0], cur[k], cur[(k + 1) % seg]))
        elif len(cur) == 1:
            for k in range(seg):
                bm.faces.new((prev[k], cur[0], prev[(k + 1) % seg]))
        else:
            _wall(bm, prev, cur)
        prev = cur
    return _done(bm)


def disc(at, r0, r1, x, seg=32):
    """a flat washer-shaped face at x"""
    return lathe(at, [(r0, x), (r1, x)], seg)


def rod(at, r, x0, x1, seg=16, rot=0.0):
    """a solid bar along x, both ends closed and flat"""
    return lathe(at, [(0, x0), (r, x0), (r, x1), (0, x1)], seg, rot)


def rib(at, ang, poly, t):
    """a thin flat rib standing on a radial line: poly is its outline as (r, x) points, t its thickness"""
    cy, cz = at
    a = math.radians(ang)
    bm = bmesh.new()
    sides = []
    for s in (-t / 2, t / 2):
        sides.append([bm.verts.new((x, cy + r * math.sin(a) + s * math.cos(a), cz + r * math.cos(a) - s * math.sin(a)))
                      for r, x in poly])
    _wall(bm, sides[0], sides[1])
    bm.faces.new(sides[0][::-1])
    bm.faces.new(sides[1])
    return _done(bm)


def box(c, size, roll=0.0):
    """a plain box centred at c = (x, y, z), size (sx, sy, sz), rolled about the x axis through its centre"""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bm.transform(Matrix.Translation(c) @ Matrix.Rotation(roll, 4, "X"))
    return _done(bm)


def tube(pts, r, sides=8):
    """a round cable or pipe through the points (x, y, z)"""
    P = [Vector(p) for p in pts]
    bm = bmesh.new()
    rings = []
    up = Vector((0, 1, 0))
    for i, p in enumerate(P):
        d = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        u = (up - d * up.dot(d))
        u = u.normalized() if u.length > 1e-6 else Vector((1, 0, 0))
        w = d.cross(u)
        rings.append([bm.verts.new(p + r * (math.cos(2 * math.pi * k / sides) * u + math.sin(2 * math.pi * k / sides) * w))
                      for k in range(sides)])
    for a, b in zip(rings, rings[1:]):
        _wall(bm, a, b)
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    return _done(bm)


def hex_bolt(at, x_top, into, af, head, flange_r, mat="Zinc"):
    """a flanged hex bolt head: top at x_top, pointing along `into` (+1 or -1), across-flats af"""
    rc = af / math.sqrt(3)                                 # corner radius of the hex
    x1 = x_top + into * head
    return [(rod(at, rc, x_top, x1, 6, rot=0.3), mat),
            (rod(at, flange_r, x1, x1 + into * 0.002, 20), mat)]


def boss(at, x_face, face, boss_r, hole_r, depth, x_base, base_r=None, top_mat="MotorAlloy", body_mat="GearCase"):
    """a mount boss: cast post from x_base up to a FLAT machined annulus at x_face, with a real hole in it.
    face +1: the flat faces +x (toward the motor's tail); -1: it faces -x."""
    base_r = base_r or boss_r
    xb = x_face - face * depth
    return [
        (lathe(at, [(boss_r, x_face - face * 0.0006), (boss_r, x_face - face * 0.004), (base_r, x_base)], 28), body_mat),
        (lathe(at, [(hole_r, x_face), (boss_r, x_face), (boss_r, x_face - face * 0.0006)], 28), top_mat),   # flat top
        (lathe(at, [(hole_r, x_face), (hole_r, xb), (0, xb)], 20), "Bore"),                                    # the hole
    ]


def face_outward(parts):
    """turn every face so its front is the side you can see from outside the unit. Open shapes (a flat
    machined ring, a hole wall) have no inside for Blender to work out, so look instead: from each face,
    whichever side has a clear view out is the front."""
    verts, polys = [], []
    for pieces in parts.values():
        for bm, _ in pieces:
            n = len(verts)
            bm.verts.index_update()
            verts += [v.co.copy() for v in bm.verts]
            polys += [[n + v.index for v in f.verts] for f in bm.faces]
    tree = BVHTree.FromPolygons(verts, polys)
    tilt = [(math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)) for k in range(8)]

    def views(f, n):
        """how many lines of sight get clear away from this side of the face (looked at from its middle and
        from near each corner, since the middle may sit under another part)"""
        t = n.orthogonal().normalized()
        b = n.cross(t)
        dirs = [n] + [(n * 0.55 + (t * ca + b * sa) * 0.835).normalized() for ca, sa in tilt]
        c = f.calc_center_median()
        spots = [c] + [c + (v.co - c) * 0.85 for v in list(f.verts)[:4]]
        return sum(1 for q in spots for d in dirs if tree.ray_cast(q + d * 3e-5, d, 3.0)[0] is None)

    for pieces in parts.values():
        for bm, _ in pieces:
            bm.normal_update()
            todo = set(bm.faces)
            while todo:                                        # one island of joined faces at a time
                isl, stack = [], [todo.pop()]
                while stack:
                    f = stack.pop()
                    isl.append(f)
                    for e in f.edges:
                        for g in e.link_faces:
                            if g in todo:
                                todo.remove(g)
                                stack.append(g)
                step = max(1, len(isl) // 150)
                votes = []
                for f in isl[::step]:
                    a, b = views(f, f.normal), views(f, -f.normal)
                    if a != b:
                        votes.append((f, (a - b) * f.calc_area()))
                good = sum(w for _, w in votes if w > 0)
                bad = -sum(w for _, w in votes if w < 0)
                if good + bad == 0:
                    continue
                if min(good, bad) > 0:                           # a mixed-up island: judge each face by itself
                    flip = []
                    for f in isl:
                        if views(f, -f.normal) > views(f, f.normal):
                            flip.append(f)
                elif bad > good:
                    flip = isl
                else:
                    flip = []
                if flip:
                    bmesh.ops.reverse_faces(bm, faces=flip)
            bm.normal_update()
    return parts


# ------------------------------------------------------------------ the unit
def build(mu):
    gb, can = mu["gearbox"], mu["can"]
    cz = can["z"]
    MA = (0.0, cz)                                         # motor shaft axis
    OA = (0.0, 0.0)                                        # output shaft axis
    F = gb["faces"]
    H = mu["mount_holes"]
    SZ = H["sizes"]
    P = {k: [] for k in ("Motor", "GearCover", "GearFasteners", "MotorFrontBell", "MotorCan", "MotorEndBell",
                         "MotorEndCover", "MotorTerminals")}
    drilled = []                                           # every mount hole: (y, z, r, depth it starts, depth it ends)
    for key, sgn in (("P", 1), ("E", -1)):
        for k, v in H[key].items():
            if k != "face":
                drilled.append((v[1], v[2], SZ[key]["hole_r"], v[0], v[0] - sgn * SZ[key]["depth"]))
    _e1 = H["extra"]["E1"]["at"]
    drilled.append((_e1[1], _e1[2], SZ["E1"]["hole_r"], _e1[0], _e1[0] + SZ["E1"]["depth"]))

    # ---------------- far cover of the box (the half you see from the far side)
    cv, ff = P["GearCover"], gb["far_face"]
    for s in gb["cover_prisms"]:                                            # stacked slabs, one per flat face
        cv.append((prism(s["yz"], s["x"][0], s["x"][1], 0.0015 if s["face"] else 0.0, s["face"], drilled), "GearCase"))
    o = ff["output"]
    cv.append((lathe(OA, o["cone"], 64), "GearCase"))
    cv.append((lathe(OA, o["ring"], 64), "MotorAlloy"))                      # machined seal face, x = 0
    cv.append((lathe(OA, o["oring"], 48), "Rubber"))
    cv.append((lathe(OA, o["sleeve"], 48), "WhitePlastic"))
    cv.append((lathe(OA, o["bore"], 24), "Bore"))
    rb = ff["ribs"]
    cone = o["cone"]

    def cone_x(r):
        for (r0, x0), (r1, x1) in zip(cone, cone[1:]):
            if r0 <= r <= r1:
                return x0 + (x1 - x0) * (r - r0) / max(r1 - r0, 1e-9)
        return cone[-1][1]
    for k in range(int(round(360 / rb["step_deg"]))):
        a = k * rb["step_deg"]
        r0, r1 = rb["cone_r"]
        cv.append((rib(OA, a, [(r0, cone_x(r0) - rb["proud"]), (r1, cone_x(r1) - rb["proud"]),
                               (r1, cone_x(r1) + 0.001), (r0, cone_x(r0) + 0.001)], rb["t"]), "GearCase"))
        if not any(abs((a - s + 180) % 360 - 180) < 1 for s in rb["skip_outer_deg"]):
            r0, r1 = rb["outer_r"]
            cv.append((rib(OA, a, [(r0, rb["outer_x"][0]), (r1, rb["outer_x"][1]), (r1, F["cover"] + 0.001),
                                   (r0, F["cover"] + 0.001)], rb["t"]), "GearCase"))
    tc = ff["tag_cap"]                                                      # round cap with the model tag
    at = tuple(tc["at"])
    cv.append((lathe(at, [(0, tc["x"]), (tc["r"] * 0.6, tc["x"] + 0.0003), (tc["r"] - 0.0015, tc["x_edge"]),
                          (tc["r"], tc["x_edge"] + 0.0015), (tc["r"], tc["x_edge"] + 0.008)], 48), "MotorAlloy"))
    cv.append((lathe(at, [(tc["r"], tc["x_edge"] + 0.008), (tc["r"] + 0.0035, tc["x_edge"] + 0.009),
                          (tc["r"] + 0.0035, tc["x_base"])], 48), "GearCase"))
    mc = ff["motor_cover"]                                                  # rimmed, spoked face over the motor shaft
    at = tuple(mc["at"])
    cv.append((lathe(at, [(mc["r"] - 0.0015, mc["x_base"]), (mc["r"] - 0.0015, mc["x_rim"]),
                          (mc["r"] + 0.0015, mc["x_rim"]), (mc["r"] + 0.0015, mc["x_base"])], 48), "GearCase"))
    for a in mc["spokes_deg"]:
        cv.append((rib(tuple(mc["hub"]), a, [(0.004, mc["x_rim"]), (mc["spoke_r"], mc["x_rim"]),
                                             (mc["spoke_r"], mc["x_base"]), (0.004, mc["x_base"])], 0.003), "GearCase"))
    br = ff["bracket"]                                                      # four-armed star bracket on a post
    by, bz = br["at"]
    star = []
    for k in range(4):
        a = math.radians(br["arms_deg"][k])
        for da, rr in ((-0.09, br["arms_r"][k]), (0.09, br["arms_r"][k]), (math.pi / 4, br["waist_r"])):
            star.append((by + rr * math.sin(a + da), bz + rr * math.cos(a + da)))
    pl, fl = plate(star, br["x"], br["x"] + br["thick"], [{"yz": circle(by, bz, br["hole_r"], 16), "d": br["thick"] + 0.004}], -1)
    P["GearFasteners"] += [(pl, "Zinc"), (fl, "Bore")]
    P["GearFasteners"].append((lathe((by, bz), [(br["hole_r"] + 0.0005, br["x"] + br["thick"]), (0.008, br["x"] + br["thick"]),
                                                (0.008, br["x_base"])], 16), "Zinc"))
    pg = ff["plug"]                                                         # two big hex plugs
    for q in ff["plugs"]:
        at = tuple(q["at"])
        P["GearFasteners"] += hex_bolt(at, q["x"], 1, pg["af"], pg["head"], pg["flange_r"])
        cv.append((lathe(at, [(0, q["x"] + pg["head"] + 0.002), (pg["boss_r"], q["x"] + pg["head"] + 0.002),
                              (pg["boss_r"], F["cover"] + 0.001)], 28), "GearCase"))
    bt = ff["bolt"]                                                         # the ten case bolts round the edge
    for y, z, xt in ff["bolts"]:
        P["GearFasteners"] += hex_bolt((y, z), xt, 1, bt["af"], bt["head"], bt["flange_r"])
        xs = xt + bt["head"] + 0.002
        cv.append((lathe((y, z), [(0, xs), (bt["lug_r"], xs), (bt["lug_r"], F["joint"])], 20), "GearCase"))
    if ff.get("breather"):
        b = ff["breather"]
        P["GearFasteners"].append((tube([b["from"], b["to"]], b["r"], 10), "Zinc"))
    e1 = H["extra"]["E1"]                                                   # tapped boss beside the output
    s = SZ["E1"]
    cv += boss((e1["at"][1], e1["at"][2]), e1["at"][0], -1, s["boss_r"], s["hole_r"], s["depth"], e1["at"][0] + 0.004)

    # ---------------- main case (the half the motor bolts to)
    case = P["Motor"]
    ms = gb["motor_side"]
    pk = ms.get("pocket", {"rim": 0.004, "d": 0.0})
    for s in gb["case_prisms"]:
        if s["name"] == "rear" and pk["d"]:                                 # the motor-side face is a shallow tray: a rim with a sunk floor
            pl, _ = plate(s["yz"], s["x"][0], s["x"][1], [{"yz": inset(_ccw(s["yz"]), pk["rim"]), "d": pk["d"]}], 1)
            case.append((pl, "GearCase"))
            continue
        case.append((prism(s["yz"], s["x"][0], s["x"][1], 0.0015 if s["face"] else 0.0, s["face"], drilled), "GearCase"))
    floor = F["rear"] - pk["d"]
    ml = gb["motor_lugs"]                                                   # lugs the motor's bolts go through
    fb = mu["front_bell"]
    for a in fb["lugs_deg"]:
        ly, lz = fb["lug_d"] * math.sin(math.radians(a)), cz + fb["lug_d"] * math.cos(math.radians(a))
        cuts = []
        if a in ml["open_holes_deg"]:
            cuts = [{"yz": circle(ml["hole_r"] * math.sin(math.radians(a)), cz + ml["hole_r"] * math.cos(math.radians(a)), 0.004, 12), "d": 0.012}]
        pl, fl = plate(circle(ly, lz, fb["lug_r"], 24), ml["x"][0], ml["x"][1], cuts, -1)
        case += [(pl, "GearCase")] + ([(fl, "Bore")] if cuts else [])
    s = SZ["E"]
    for k, v in H["E"].items():                                             # spot-faced ears, facing away from the motor
        if k != "face":
            case += boss((v[1], v[2]), v[0], -1, s["boss_r"], s["hole_r"], s["depth"], F["back_flange"])
    s = SZ["P"]
    names = [k for k in H["P"] if k != "face"]
    for k in names:                                                         # P bosses: flat tapped tops facing the motor
        v = H["P"][k]
        case += boss((v[1], v[2]), v[0], 1, s["boss_r"], s["hole_r"], s["depth"], floor - 0.001, s["boss_r"] + 0.0015)
    se = ms["seal"]                                                         # output on the motor side
    case.append((lathe(OA, se["cone"], 64), "GearCase"))
    case.append((lathe(OA, se["disc"], 64), "MotorAlloy"))
    case.append((lathe(OA, se["cap"], 48), "WhitePlastic"))
    case.append((lathe(OA, se["bore"], 24), "Bore"))
    rr = ms["ribs"]                                                         # gusset ribs from the seal cone out across the tray
    for r in rr["rings"]:
        case.append((lathe(OA, [(r - 0.0015, floor - 0.0005), (r - 0.0015, rr["ring_x"]), (r + 0.0015, rr["ring_x"]),
                                (r + 0.0015, floor - 0.0005)], 64), "GearCase"))
    k = 0
    while k * rr["step_deg"] < 360:
        a = rr["first_deg"] + k * rr["step_deg"]
        k += 1
        if rr["span_deg"][0] <= (a % 360) <= rr["span_deg"][1]:               # only where the box is not behind the motor
            prof = [tuple(q) for q in rr["prof"]]
            case.append((rib(OA, a, prof + [(prof[-1][0], floor - 0.0005), (prof[0][0], floor - 0.0005)], rr["t"]), "GearCase"))

    # ---------------- motor: front bell, finned can, end bell, end cover, terminals
    f = P["MotorFrontBell"]
    lug_fn = lugged(fb["r"], fb["lugs_deg"], fb["lug_d"], fb["lug_r"])
    f.append((prism(polar(0.0, cz, lug_fn), fb["x0"], fb["x1"]), "MotorAlloy"))
    f.append((lathe(MA, [(fb["r"], fb["x1"]), (fb["r2"], fb["x2"]), (can["r_body"], fb["x2"])], 64), "MotorAlloy"))
    for a in fb["lugs_deg"]:                                                # heads of the bolts that hold the motor on
        if a in ml["open_holes_deg"]:
            continue
        at = (fb["hole_r"] * math.sin(math.radians(a)), cz + fb["hole_r"] * math.cos(math.radians(a)))
        P["GearFasteners"] += hex_bolt(at, fb["x1"] + 0.008, -1, 0.013, 0.006, 0.0095)
    m = P["MotorCan"]
    x0, x1 = can["x0"], can["x0"] + can["len"]
    m.append((lathe(MA, [(can["r_body"], x0), (can["r_body"], x1)], 72), "MotorAlloy"))
    g0, g1 = can["fin_gap_deg"]
    a = 0.0
    while a < 360:
        if not (g0 <= a <= g1):
            m.append((rib(MA, a, [(can["r_body"] - 0.001, x0 + 0.003), (can["r"], x0 + 0.006), (can["r"], x1 - 0.003),
                                  (can["r_body"] - 0.001, x1 - 0.001)], can["fin_t"]), "MotorAlloy"))
        a += can["fin_step_deg"]
    lb = can.get("label")
    if lb:                                                                  # rating plate on the bare strip
        r = can["r_body"] + 0.0004
        m.append((prism(arc_slot(0.0, cz, can["r_body"] - 0.002, r, lb["deg"][0], lb["deg"][1], 8), lb["x"][0], lb["x"][1]),
                  "WhitePlastic"))
    tf = mu["tail_flange"]
    e = P["MotorEndBell"]
    bell = polar(0.0, cz, lugged(tf["r"], tf["ears_deg"], tf["ear_d"], tf["ear_r"], tf.get("flat")))
    sl = tf["slots"]
    cuts = []
    for k in range(sl["count"]):
        a = sl["first_deg"] + k * 360.0 / sl["count"]
        cuts.append({"yz": arc_slot(0.0, cz, sl["r"][0], sl["r"][1], a - sl["half_deg"], a + sl["half_deg"]), "d": sl["depth"]})
    s = SZ["M"]
    for k, v in H["M"].items():
        if k != "face":
            cuts.append({"yz": circle(v[1], v[2], s["hole_r"], 14), "d": s["depth"]})
    pl, fl = plate(bell, tf["x0"], tf["x1"], cuts, 1)
    e += [(pl, "BellPaint"), (fl, "Bore")]
    e.append((lathe(MA, tf["ring"], 48), "BellPaint"))                       # raised ring round the end cover
    for y, z in tf.get("screws", []):
        e.append((rod((y, z), 0.003, tf["x1"] + 0.001, tf["x1"] + 0.003, 10), "Zinc"))
    ec = mu["end_cap"]
    P["MotorEndCover"].append((lathe(MA, ec["prof"], 56), "Rust"))
    t = P["MotorTerminals"]
    tm = mu["terminals"]
    bd = tm["board"]
    ang = math.radians(bd["deg"])
    rc = can["r_body"] + bd["h"] / 2
    t.append((box((bd["x"], rc * math.sin(ang), cz + rc * math.cos(ang)), (bd["len"], bd["h"], bd["w"]), math.pi / 2 - ang), "Board"))
    rs = can["r_body"] + bd["h"]
    cols = ("Plastic", "TagBlue", "TagRed")
    for i, off in enumerate(tm["stud_offsets"]):
        a2 = ang + off / rs
        up = Vector((0.0, math.sin(a2), math.cos(a2)))
        base = Vector((tm["stud_x"], 0.0, cz)) + up * rs
        t.append((tube([base, base + up * 0.012], 0.004, 8), "Zinc"))        # stud
        t.append((tube([base + up * 0.004, base + up * 0.004 + Vector((0.02, 0, 0))], 0.006, 8), cols[i]))   # lug sleeve
        p0 = base + up * 0.004 + Vector((0.02, 0, 0))
        t.append((tube([p0, p0 + Vector((0.035, 0, 0)) + up * 0.006, p0 + Vector((0.06, 0, 0)) + up * 0.02,
                        p0 + Vector((0.05, 0, 0)) + up * 0.04, p0 + Vector((0.0, 0, 0)) + up * 0.05], 0.0055, 8), "Plastic"))
    for path in tm.get("leads", []):
        t.append((tube(path, 0.0025, 6), "Plastic"))
    return face_outward(P)


# ------------------------------------------------------------------ on its own: just the motor, in the motor frame
if __name__ == "__main__":
    import os
    import sys

    import bpy
    import yaml

    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    out = args[args.index("--glb") + 1] if "--glb" in args else "/tmp/motor.glb"
    cfg = args[args.index("--config") + 1] if "--config" in args else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "config", "teryx-model.yaml")
    mu = yaml.safe_load(open(cfg))["motor_unit"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {}
    for name, (rgb, metal, rough) in MATS.items():
        mt = bpy.data.materials.new(name)
        mt.use_nodes = True
        b = mt.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*rgb, 1)
        b.inputs["Metallic"].default_value = metal
        b.inputs["Roughness"].default_value = rough
        mats[name] = mt
    tris = 0
    for pname, pieces in build(mu).items():
        big, used = bmesh.new(), []
        me = bpy.data.meshes.new(pname)
        for bm, mname in pieces:
            if mname not in used:
                used.append(mname)
            tmp = bpy.data.meshes.new("tmp")
            bm.to_mesh(tmp)
            bm.free()
            for fc in tmp.polygons:
                fc.material_index = used.index(mname)
            big.from_mesh(tmp)
            bpy.data.meshes.remove(tmp)
        for fc in big.faces:
            fc.smooth = True
        for ed in big.edges:
            if len(ed.link_faces) == 2 and ed.calc_face_angle(0) > math.radians(48):
                ed.smooth = False
        tris += sum(len(fc.verts) - 2 for fc in big.faces)
        big.to_mesh(me)
        big.free()
        for mname in used:
            me.materials.append(mats[mname])
        ob = bpy.data.objects.new(pname, me)
        bpy.context.scene.collection.objects.link(ob)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=True)
    print("wrote", out, "triangles", tris)
