"""Steering wheel centre cap: a round black cap with a T. rex skull raised on it (Sam, 21 Dec 2026: keep the
dinosaur in the middle of the wheel, as in the reference picture). Original, stylised skull, drawn here.

    from rex_wheel import cap      # (manifold in its own frame, R, centre) like rex_trim.grille
The hub it clips to is a GUESS until Sam measures the wheel centre.
"""
import numpy as np
import manifold3d as mf
import rex_sculpt as rx

CAP_R = 66.0
CAP_T = 10.0
RELIEF = 2.2
STANDOFF = 26.0          # GUESS: the cap's face sits this far towards the driver from the wheel centre point


def skull(width=92.0):
    """The skull as a flat shape (mm), from the black-and-white drawing art/rex_skull.png (made for this
    cap on fal from our own rough outline; original, not from any film or logo)."""
    import os
    from PIL import Image
    from skimage import measure
    im = np.asarray(Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "art", "rex_skull.png")).convert("L"), float)
    ink = np.pad((im < 128).astype(float), 2)
    k = width / ink.shape[1]
    loops = []
    for c in measure.find_contours(ink, 0.5):
        c = measure.approximate_polygon(c, 0.6)
        pts = [((q[1] - ink.shape[1] / 2) * k, (ink.shape[0] / 2 - q[0]) * k) for q in c[:-1]]
        if len(pts) < 3:
            continue
        area = 0.5 * sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1]))
        if abs(area) > 1.0:
            loops.append((area, pts))
    # find_contours winds every loop the same way round the ink, so holes come out with the opposite sign
    sign = np.sign(max(loops, key=lambda l: abs(l[0]))[0])
    cs = mf.CrossSection([p if a > 0 else p[::-1] for a, p in loops if np.sign(a) == sign])
    for a, p in loops:
        if np.sign(a) != sign:
            cs = cs - mf.CrossSection([p if a > 0 else p[::-1]])
    return cs


def cap():
    disc = mf.Manifold.cylinder(CAP_T, CAP_R, CAP_R - 2.0, 96).translate([0, 0, -CAP_T])
    rim = mf.Manifold.cylinder(1.2, CAP_R - 3.0, CAP_R - 4.0, 96) - mf.Manifold.cylinder(3.0, CAP_R - 7.0, CAP_R - 7.0, 96).translate([0, 0, -1])
    body = disc + rim + skull().extrude(RELIEF)
    out = -rx.COL_D
    right = np.array([0.0, 0.0, 1.0])
    up = np.cross(out, right)
    R = np.column_stack([right, up, out])
    c = rx.WHEEL_C + out * STANDOFF
    return body, R, c
