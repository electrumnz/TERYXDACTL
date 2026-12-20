"""Kenwood KFC-2053MRB 8" marine coaxial: the speaker as its own model, for
clash checks against the pod and for renders with or without it.

MEASURED / FROM THE BOX (Sam's speaker and its cut-out template, 18 Dec 2026):
  cut-out        185 mm (7-5/16")         template (Kenwood's web page says 180: the template wins)
  screw holes    6 x 4.5 mm on R101 (202 mm circle), one at the top and bottom, 60 deg apart
  grille         round, black plastic with horizontal bars over stainless mesh,
                 ring round the tweeter in the middle
  back           round basket, big round magnet cover, 6 window slots, two spade
                 terminals at the bottom (6 o'clock when the logo reads level)
  label          300 W peak, 100 W RMS, 4 ohm
Published (kenwood.com spec pages):
  mounting depth  86 mm (3-3/8")   size with grille 230 x 230 x 113 (so the grille is 27 proud)

STILL GUESSES (measure and change them here; the clash check follows):
  FRAME_T, GRILLE_ID, TERMINAL_*
  (the back's shape comes from Sam's 3D scan of the speaker, 18 Dec 2026:
  the scan has no true scale, so it is scaled to the published 230 mm frame;
  it agrees with the published 113 mm overall depth to within 3 mm)

Coordinates: mounting face at Z=0, the speaker fires towards -Z, X right, Y up.

    python cad/sculpt/kenwood_kfc2053mrb.py out.stl            # detailed
    python cad/sculpt/kenwood_kfc2053mrb.py out.stl envelope   # clash solid
"""
import sys
import numpy as np
import manifold3d as mf

# ---- measured / published
CUTOUT_D = 185.0          # template
HOLE_PCD = 202.0          # template: R101
HOLE_ANGLES = (30, 90, 150, 210, 270, 330)   # 6 holes, top and bottom one
HOLE_D = 4.5              # template
DEPTH = 86.0              # mounting face to the back of the magnet cover
FRAME_D = 230.0           # round frame, across
TOTAL_DEPTH = 113.0       # with grille
GRILLE_PROUD = TOTAL_DEPTH - DEPTH   # 27

# ---- guesses (see the docstring)
FRAME_T = 7.0             # flat rim thickness at the outside edge
GRILLE_ID = 188.0         # the domed grille starts inside this
PILOT_D = 3.5             # pilot hole in the box for the screws
CONE_D = 170.0            # cone + surround the air comes off
TWEETER_RING = (72.0, 52.0)   # ring round the tweeter, outside / inside
MAGNET_D = 150.0          # the round magnet cover on the back (Sam's scan, 18 Dec)
MAGNET_H = 20.0
BASKET_D = 182.0          # just behind the rim; has to pass the 185 cut-out
TERMINAL_W, TERMINAL_R, TERMINAL_Z = 48.0, 80.0, (52.0, 72.0)   # spade block at 6 o'clock

N = 128


def _cyl(h, r1, r2=None, z=0.0):
    return mf.Manifold.cylinder(h, r1, r1 if r2 is None else r2, N, False).translate([0, 0, z])


def _revolve(profile):
    """Solid of revolution from (r, z) points (r >= 0), closed on the axis."""
    p = np.asarray(profile, float)
    area = 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
    if area < 0: p = p[::-1]                     # manifold wants counter-clockwise
    return mf.Manifold.revolve(mf.CrossSection([p.tolist()]), N)


def holes():
    r = HOLE_PCD / 2
    return [(r * np.cos(np.radians(a)), r * np.sin(np.radians(a))) for a in HOLE_ANGLES]


def _grille_profile(r):
    """Front of the grille dome (Z, negative is forward) at radius r."""
    R = GRILLE_ID / 2
    return -FRAME_T - (GRILLE_PROUD - FRAME_T) * np.sqrt(max(0.0, 1 - (r / R) ** 2))


def _front_envelope():
    rs = np.linspace(0, GRILLE_ID / 2, 40)
    prof = [(0.0, 0.0)] + [(r, _grille_profile(r)) for r in rs] + \
           [(FRAME_D / 2 - 4, -FRAME_T), (FRAME_D / 2, -FRAME_T + 2), (FRAME_D / 2, 0.0)]
    return _revolve(prof)


def _back_envelope():
    """Everything behind the mounting face: basket, magnet, terminals."""
    # radius of the back at each depth, from Sam's scan of his speaker (18 Dec 2026,
    # scaled by 0.955 so the frame comes out at the published 230 mm)
    prof = [(0.0, 0.0), (BASKET_D / 2, 0.0), (BASKET_D / 2, 8.0), (88.0, 26.0), (84.5, 36.0),
            (82.0, 46.0), (79.5, 56.0), (77.0, 66.0), (MAGNET_D / 2, DEPTH - MAGNET_H),
            (MAGNET_D / 2, DEPTH - 4), (MAGNET_D / 2 - 4, DEPTH), (0.0, DEPTH)]
    back = _revolve(prof)
    term = mf.Manifold.cube([TERMINAL_W, 14, TERMINAL_Z[1] - TERMINAL_Z[0]]) \
        .translate([-TERMINAL_W / 2, TERMINAL_R - 14, TERMINAL_Z[0]])
    return back + term.rotate([0, 0, 180])        # terminals at 6 o'clock (bottom)


def envelope():
    """Solid outline of the whole speaker: use this for clash checks."""
    return _front_envelope() + _back_envelope()


def behind():
    return _back_envelope()


def build():
    """Detailed speaker for renders (fits inside envelope())."""
    # flat rim with the 6 screw holes
    rim = _revolve([(GRILLE_ID / 2 - 2, 0.0), (FRAME_D / 2, 0.0), (FRAME_D / 2, -FRAME_T + 2),
                    (FRAME_D / 2 - 4, -FRAME_T), (GRILLE_ID / 2 - 2, -FRAME_T)])
    for x, y in holes():
        rim = rim - _cyl(30, HOLE_D / 2, z=-15).translate([x, y, 0])
        rim = rim - _cyl(5, 4.5, z=-FRAME_T - 4).translate([x, y, 0])      # screw head recess
    # mesh dome: thin shell, with spokes and two rings on top
    rs = np.linspace(0, GRILLE_ID / 2, 40)
    outer = _revolve([(0.0, 0.0)] + [(r, _grille_profile(r) + 2.0) for r in rs] + [(GRILLE_ID / 2, 0.0)])
    inner = _revolve([(0.0, 1.0)] + [(r, _grille_profile(r) + 3.6) for r in rs[:-1]] + [(GRILLE_ID / 2 - 2, 1.0)])
    mesh = outer - inner
    shell = _front_envelope() - outer           # the 2 mm layer the spokes live in
    spokes = mf.Manifold()
    for y, w in ((58, 16), (14, 12), (-14, 12), (-58, 20)):      # horizontal bars, as on Sam's speaker
        spokes = spokes + mf.Manifold.cube([GRILLE_ID, w, 40]).translate([-GRILLE_ID / 2, y - w / 2, -40])
    ro, ri = TWEETER_RING[0] / 2, TWEETER_RING[1] / 2
    spokes = (spokes - _cyl(40, ro, z=-40)) + (_cyl(40, ro, z=-40) - _cyl(40, ri, z=-40))
    grille = mesh + (shell ^ spokes)
    # tweeter pod in the middle
    tw = mf.Manifold.sphere(TWEETER_RING[1] / 2, N).scale([1, 1, 0.55]).translate([0, 0, _grille_profile(0) + 16])
    tw = tw.trim_by_plane([0, 0, -1], 0)
    # behind: basket with 6 windows, magnet, back plate, terminals
    back = _back_envelope()
    hollow = _revolve([(0.0, 3.0), (BASKET_D / 2 - 3, 3.0), (BASKET_D / 2 - 3, 10.0),
                       (MAGNET_D / 2 - 3, DEPTH - MAGNET_H - 6), (0.0, DEPTH - MAGNET_H - 6)])
    windows = mf.Manifold()
    for k in range(6):
        windows = windows + mf.Manifold.cube([BASKET_D, 30, DEPTH - MAGNET_H - 22]).translate([0, -15, 12]).rotate([0, 0, k * 60])
    ring = _cyl(DEPTH, BASKET_D / 2 + 5) - _cyl(DEPTH, 30.0)      # leave the centre pole
    back = back - hollow - (windows ^ ring)
    cone = _revolve([(0.0, 6.0), (CONE_D / 2, 2.0), (CONE_D / 2, 4.0), (22.0, 40.0), (0.0, 40.0)])
    out = rim + grille + tw + back + cone
    for x, y in holes():                         # screws go through the bars too
        out = out - _cyl(40, HOLE_D / 2, z=-35).translate([x, y, 0]) - _cyl(30, 4.5, z=-FRAME_T - 34).translate([x, y, 0])
    return out


def to_trimesh(m):
    import trimesh
    g = m.to_mesh()
    return trimesh.Trimesh(np.asarray(g.vert_properties)[:, :3], np.asarray(g.tri_verts))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "kenwood_kfc2053mrb.stl"
    m = envelope() if "envelope" in sys.argv[2:] else build()
    to_trimesh(m).export(out)
    t = to_trimesh(envelope())
    print("envelope size", np.ptp(t.vertices, axis=0).round(1), "volume behind face L", round(behind().volume() / 1e6, 2))
