"""The small bolt-on bits of the sculpted T. rex dash: speaker grille plates and eyes (manifold solids)."""
import numpy as np
import manifold3d as mf
import rex_sculpt as rx

PLATE_R = 110.0
HOLE_PCD_R = 101.0
HOLE_ANGLES = (30, 90, 150, 210, 270, 330)


def _dome(off):
    return mf.Manifold.sphere(400.0, 256).translate([0, 0, 400.0 - off])


def grille(side):
    """Domed black armour plate with three claw slashes, on six legs that take the speaker's own screws.
    Returns (plate, cloth, R, c): solids in the speaker's frame (x right, y up, z into the dash) + its pose."""
    c, n, r, u = rx.spk_frame(side)
    R = np.column_stack([r * side, u, -n])
    cyl = mf.Manifold.cylinder(60.0, PLATE_R, PLATE_R, 128).translate([0, 0, -50.0])
    plate = (cyl ^ _dome(36.0)) - (cyl ^ _dome(32.0))            # 4 mm shell, 36 proud in the middle (Kenwood's own grille is 27)
    rng = np.random.default_rng(5 + (side > 0))
    cut = mf.Manifold()
    tip = mf.Manifold.cylinder(60.0, 7.5, 7.5, 24).translate([0, 0, -30.0])
    for i, off in enumerate((-44.0, 0.0, 44.0)):
        L = (140.0, 168.0, 132.0)[i]
        slash = mf.Manifold.batch_hull([tip.scale([2.5, 1, 1]).translate([-L / 2 + 8, 0, 0]),
                                        tip.scale([0.25, 0.25, 1]).translate([L / 2, 0, 0]),
                                        tip.translate([-L / 6, 0, 0])])
        cut = cut + slash.rotate([0, 0, 58.0 + rng.uniform(-4, 4)]).translate([off, rng.uniform(-8, 8), -25.0])
    plate = plate - cut
    legs, holes = mf.Manifold(), mf.Manifold()
    for a in HOLE_ANGLES:
        x, y = HOLE_PCD_R * np.cos(np.radians(a)), HOLE_PCD_R * np.sin(np.radians(a))
        legs = legs + mf.Manifold.cylinder(40.0, 5.5, 5.5, 32).translate([x, y, -40.0])
        holes = holes + mf.Manifold.cylinder(60.0, 2.25, 2.25, 24).translate([x, y, -50.0]) \
            + mf.Manifold.cylinder(30.0, 4.2, 4.2, 24).translate([x, y, -50.0])      # screw head sinks in to z = -20
    legs = legs - _keep_above(36.0)
    legs = legs ^ mf.Manifold.cylinder(33.0, PLATE_R, PLATE_R, 64).translate([0, 0, -40.0])   # stop on the speaker's rim (z = -7)
    plate = (plate + legs) - holes
    cloth = (cyl.scale([0.97, 0.97, 1]) ^ _dome(30.5)) - (cyl ^ _dome(29.5))
    return plate, cloth, R, c


def _keep_above(off):
    """everything in front of (outside) the plate's outer dome, so legs never poke through it"""
    big = mf.Manifold.cylinder(200.0, 150.0, 150.0, 64).translate([0, 0, -190.0])
    return big - _dome(off)


def eye(sgn):
    """Red eyeball and its black slit pupil, in vehicle coordinates. Returns (ball, pupil)."""
    c = rx.scr_world(sgn * rx.EYE[0], rx.EYE[1], rx.EYE[2] + 6.0)
    look = rx.unit(np.array([-300.0, 1150.0, -120.0]) - c)
    up = rx.unit(np.array([0, 1.0, 0]) - look * look[1])
    rt = np.cross(up, look)
    M = np.column_stack([rt, up, look, c])
    ball = mf.Manifold.sphere(rx.EYE_R, 64).transform(M.tolist())
    pupil = mf.Manifold.sphere(1.0, 32).scale([2.6, 10.5, 2.0]).translate([0, 0, rx.EYE_R - 0.9]).transform(M.tolist())
    return ball, pupil


def to_mesh(m, R=None, t=None):
    me = m.to_mesh()
    V = np.asarray(me.vert_properties)[:, :3]
    if R is not None:
        V = V @ np.asarray(R).T + np.asarray(t)
    return V, np.asarray(me.tri_verts)
