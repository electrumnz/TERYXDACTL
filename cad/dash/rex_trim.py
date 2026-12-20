"""The small bolt-on bits of the sculpted T. rex dash: speaker grille plates and eyes (manifold solids)."""
import numpy as np
import manifold3d as mf
import rex_sculpt as rx

PLATE_R = 118.0
DOME_R = 800.0          # nearly flat, like the plates in the photo
HOLE_PCD_R = 101.0
HOLE_ANGLES = (30, 90, 150, 210, 270, 330)


def _dome(off):
    return mf.Manifold.sphere(DOME_R, 384).translate([0, 0, DOME_R - off])


def grille(side):
    """Domed black armour plate with three claw slashes, on six legs that take the speaker's own screws.
    Returns (plate, cloth, R, c): solids in the speaker's frame (x right, y up, z into the dash) + its pose."""
    c, n, r, u = rx.spk_frame(side)
    R = np.column_stack([r * side, u, -n])
    cyl = mf.Manifold.cylinder(60.0, PLATE_R, PLATE_R, 128).translate([0, 0, -50.0])
    plate = (cyl ^ _dome(34.0)) - (cyl ^ _dome(30.0))            # 4 mm shell, 34 proud in the middle (Kenwood's own grille is 27)
    rng = np.random.default_rng(5 + (side > 0))
    cut = mf.Manifold()
    for i, off in enumerate((-44.0, 0.0, 44.0)):
        # a ragged rip, as if a claw tore the plate: fat in the middle, torn jagged edges, thin torn ends
        L = (128.0, 158.0, 128.0)[i]
        t = np.linspace(0.0, 1.0, 19)
        half = 2.0 + 9.5 * np.sin(np.pi * t) ** 0.6
        up = half * (0.75 + 0.5 * rng.random(len(t))) + rng.uniform(-1.5, 1.5, len(t))
        dn = half * (0.75 + 0.5 * rng.random(len(t))) + rng.uniform(-1.5, 1.5, len(t))
        x = (t - 0.5) * L + rng.uniform(-2.5, 2.5, len(t))
        poly = [(x[j], max(up[j], 1.0)) for j in range(len(t))] + [(x[j], -max(dn[j], 1.0)) for j in range(len(t) - 1, -1, -1)]
        slash = mf.CrossSection([poly[::-1]]).extrude(60.0).translate([0, 0, -30.0])          # poly wound anticlockwise
        cut = cut + slash.rotate([0, 0, 58.0 + rng.uniform(-4, 4)]).translate([off, rng.uniform(-8, 8), -25.0])
    plate = plate - cut
    legs, holes = mf.Manifold(), mf.Manifold()
    for a in HOLE_ANGLES:
        x, y = HOLE_PCD_R * np.cos(np.radians(a)), HOLE_PCD_R * np.sin(np.radians(a))
        legs = legs + mf.Manifold.cylinder(40.0, 5.5, 5.5, 32).translate([x, y, -40.0])
        holes = holes + mf.Manifold.cylinder(60.0, 2.25, 2.25, 24).translate([x, y, -50.0]) \
            + mf.Manifold.cylinder(30.0, 4.2, 4.2, 24).translate([x, y, -50.0])      # screw head sinks in to z = -20
    legs = legs - _keep_above(34.0)
    legs = legs ^ mf.Manifold.cylinder(33.0, PLATE_R, PLATE_R, 64).translate([0, 0, -40.0])   # stop on the speaker's rim (z = -7)
    plate = (plate + legs) - holes
    cloth = (cyl.scale([0.97, 0.97, 1]) ^ _dome(29.0)) - (cyl ^ _dome(28.0))
    return plate, cloth, R, c


def _keep_above(off):
    """everything in front of (outside) the plate's outer dome, so legs never poke through it"""
    big = mf.Manifold.cylinder(200.0, 150.0, 150.0, 64).translate([0, 0, -190.0])
    return big - _dome(off)


def to_mesh(m, R=None, t=None):
    me = m.to_mesh()
    V = np.asarray(me.vert_properties)[:, :3]
    if R is not None:
        V = V @ np.asarray(R).T + np.asarray(t)
    return V, np.asarray(me.tri_verts)
