"""The small bolt-on bits of the sculpted T. rex dash: speaker grille plates and eyes (manifold solids)."""
import numpy as np
import manifold3d as mf
import rex_sculpt as rx

PLATE_R = 118.0         # the whole trim piece: it has to cover the speaker's own 115 mm frame
VIS_R = 95.0            # the flat plate you see (24 Dec: the reference's plates are small; 190 mm still clears the 180 mm cone)
DOME_R = 800.0          # nearly flat, like the plates in the photo
HOLE_PCD_R = 101.0
HOLE_ANGLES = (30, 90, 150, 210, 270, 330)


def _dome(off):
    return mf.Manifold.sphere(DOME_R, 384).translate([0, 0, DOME_R - off])


def _revolve(prof):
    """solid of revolution from a (radius, proud height) outline; proud is towards the cab (-z here)"""
    p = np.asarray(prof, float)
    area = 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
    if area < 0:
        p = p[::-1]
    return mf.CrossSection([[tuple(q) for q in p]]).revolve(128).scale([1, 1, -1])


# the padded leather ring round the plate: it covers the speaker's frame and its screws, and prints as part of
# the trim piece. The plate sits sunk inside its roll; the red piping runs round the roll's outer foot.
# (checker, 81d7e0b: with the bead at R 108.5 the roll's crest hid it from the driver's eye on three quarters of the
# ring; the reference's red line is the ring's OUTER edge. Lower crest, bead on the outer shoulder.)
RING_PROF = [(93.0, 23.0), (95.0, 27.0), (98.0, 28.5), (102.0, 29.2), (106.0, 29.0), (110.0, 27.5), (115.0, 23.5),
             (118.0, 21.0), (118.0, 12.0), (114.0, 12.0), (110.0, 19.0), (104.0, 23.0), (97.0, 23.0), (93.0, 21.0)]
BEAD_R, BEAD_H = 109.5, 28.0     # checker 2d7b82d: the reference's bead fits R 108 to 110; the roll's crest is lowered so it shows


def grille(side, split=False):
    """Black armour plate with three claw slashes inside a padded leather ring, on six legs that take the speaker's
    own screws (the legs and screws are under the ring).
    Returns (plate, cloth, R, c): solids in the speaker's frame (x right, y up, z into the dash) + its pose.
    split=True returns (plate, cloth + red piping bead, R, c, ring) so a render can colour the ring as leather."""
    c, n, r, u = rx.spk_frame(side)
    R = np.column_stack([r * side, u, -n])
    cyl = mf.Manifold.cylinder(60.0, VIS_R, VIS_R, 128).translate([0, 0, -50.0])
    plate = (cyl ^ _dome(34.0)) - (cyl ^ _dome(30.0))            # 4 mm shell, 34 proud in the middle (Kenwood's own grille is 27)
    rng = np.random.default_rng(5 + (side > 0))
    cut = mf.Manifold()
    for i, off in enumerate((-35.0, 0.0, 35.0)):
        # a ragged rip, as if a claw tore the plate: fat in the middle, torn jagged edges, thin torn ends
        L = (102.0, 126.0, 102.0)[i]
        t = np.linspace(0.0, 1.0, 19)
        half = 2.0 + 7.5 * np.sin(np.pi * t) ** 0.6
        up = half * (0.75 + 0.5 * rng.random(len(t))) + rng.uniform(-1.5, 1.5, len(t))
        dn = half * (0.75 + 0.5 * rng.random(len(t))) + rng.uniform(-1.5, 1.5, len(t))
        x = (t - 0.5) * L + rng.uniform(-2.5, 2.5, len(t))
        poly = [(x[j], max(up[j], 1.0)) for j in range(len(t))] + [(x[j], -max(dn[j], 1.0)) for j in range(len(t) - 1, -1, -1)]
        slash = mf.CrossSection([poly[::-1]]).extrude(60.0).translate([0, 0, -30.0])          # poly wound anticlockwise
        cut = cut + slash.rotate([0, 0, 122.0 + rng.uniform(-4, 4)]).translate([off, rng.uniform(-8, 8), -25.0])
    plate = plate - cut
    legs, holes = mf.Manifold(), mf.Manifold()
    for a in HOLE_ANGLES:
        x, y = HOLE_PCD_R * np.cos(np.radians(a)), HOLE_PCD_R * np.sin(np.radians(a))
        legs = legs + mf.Manifold.cylinder(40.0, 5.5, 5.5, 32).translate([x, y, -40.0])
        holes = holes + mf.Manifold.cylinder(60.0, 2.25, 2.25, 24).translate([x, y, -50.0]) \
            + mf.Manifold.cylinder(30.0, 4.2, 4.2, 24).translate([x, y, -50.0])      # screw head sinks in to z = -20
    legs = legs ^ mf.Manifold.cylinder(17.0, PLATE_R, PLATE_R, 64).translate([0, 0, -24.0])   # from under the ring down to the speaker's rim (z = -7)
    ring = (_revolve(RING_PROF) + legs) - holes
    cloth = (cyl.scale([0.97, 0.97, 1]) ^ _dome(29.0)) - (cyl ^ _dome(28.0))
    if split:
        a = np.linspace(0, 2 * np.pi, 16, endpoint=False)
        bead = _revolve([(BEAD_R + 1.7 * np.cos(t), BEAD_H + 1.7 * np.sin(t)) for t in a])
        return plate, cloth + bead, R, c, ring
    return plate + ring, cloth, R, c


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
