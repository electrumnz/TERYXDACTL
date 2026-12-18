# Vehicle bodywork from the scan

These scripts draw every bodywork part of the Teryx (red front, bumper, bed, cage, roof, windscreen,
wheels, side covers, dash and the small bits) from Sam's whole-vehicle scan, and pack the result into
`teryx/web/virtual/blender/vehicle_parts.npz`. `build_teryx.py` and `build_parts.py` read that file and
make one Blender object per part.

The scan mesh is never used as geometry. It is the ruler: every size and position is measured off it,
and each part is then drawn clean. Photos are only used to check the result and to place sharp details
the scan blurs (bonnet creases, guard strakes, headlight pocket edges). Scans and photos stay out of
the repo, in the project files.

## Run it

```
pip install trimesh pillow scipy shapely opencv-python-headless matplotlib embreex rtree scikit-image bpy==5.2.4   # Python 3.13
tools/model/vehicle/build_all.sh /path/to/1-whole-teryx.glb
python3.13 teryx/web/virtual/blender/build_teryx.py          # teryx.glb
python3.13 teryx/web/virtual/blender/build_parts.py          # dash/web/model/data/teryx-parts.glb
python -m teryx model                                        # manifest, fit report
```

Work files go in `$TERYX_VEHICLE_WORK` (default `/tmp/vb`): the squared scan, straight-on reference
views (`ref/`, 2 mm per pixel), one `.npz` per drawn part (`parts/`) and check pictures (`p/`).

## The steps

1. `tools/scan/vehicle_square.py` squares the scan with a **rigid** turn and shift only. No stretch or
   shear, so what is measured off it is true. (The older `align.py` left a 3.2 degree lean.)
2. `refviews.py` makes colour and depth pictures of the squared scan from six sides.
3. One script per group of parts (`b_*.py`) draws the parts. `mesalib.py` holds the method.
4. `bundle.py` thins each mesh (keeping it within 0.3 mm of what was drawn, 0.075 mm for painted
   panels, which show every long thin triangle as a streak) and packs them, with the material, group,
   layer and source of each part. A part without a rule there stops the build.

## How a moulded panel is drawn (`mesalib.Panel`)

Each panel is worked in the view that sees it square-on.

- **Sample**: a height map off the scan by ray casting, only the wanted colour, left and right sides
  averaged (the scan's two sides disagree by 5 to 15 mm, so one side alone is not trusted).
- **Faces**: each flat-ish face is a low-order polynomial fitted robustly to the scan. A polynomial is
  never used outside the area it was fitted on.
- **Walls** between faces are a ramp of fixed width from a clean outline: a soft S by default, or
  (`compose(crisp=0.2)`) a straight wall with tight corners where the photos show a sharp edge that the
  scan rounds off (the bonnet's edge).
- **Creases** (bonnet grooves, guard strakes, tailgate ribs) are added on top as drawn
  sections placed from the scan's colour picture. The two lines along the bonnet are grooves pressed
  in, not ridges: they notch the bonnet's back edge in the front photos. Their lines are handed to the mesher
  (`mesh(extra=..., line_step=, line_clear=)`) so triangles run along them. Without that the crest
  comes out as saw teeth and the panel looks crumpled.
- **Edges**: the band along the panel's edge is measured in edge coordinates (distance in from the
  edge, place along it) and smoothed along the edge, so the rolled edge is one clean section.
  `rim(crisp=...)` ends a stretch of edge in a crease instead of a roll (the bonnet's brow, with a flat
  face below it: `apron_draw(flat=...)`), and `rim(fine=...)` smooths only lightly along the edge where
  the section changes fast (the bonnet's front corners stand right beside the low guard fronts).
- **The front of the clip** (x > 0.95) is measured from the FIRST surface a ray from above meets.
  Taking the first red within three hits, as under the cage, went wrong there: glare washes the steep
  guard fronts out to pink, the ray carried on and found the red inner skin 5 to 9 cm lower, and where
  the scan's two sides disagreed by more than 2 cm the point was dropped. Both left the guard fronts
  3 to 5 cm too high and the front corners melted. The top-view numbers for the whole panel hid it:
  check the nose from the FRONT view and with sections as well.
- **Apron**: what hangs below a top-view panel's edge (guard sides, legs, nose return) is one ribbon
  measured by level rays cast inward, carried on from the panel's own edge points. The red front is
  one moulding with no seams because of this.
- **Mesh**: an even mesh in the middle, a sweep along the edge, joined on shared points.

Other ways a part is drawn, each for a reason:

- **Bed side** (`b_bed.py`): two fitted faces (upper face and wheel flare) that meet on a traced
  crease, a pocket for the latch, and the rear corner wrapped round into the lamp post so side and
  tailgate share one seam. The faces use plain terms only (no twist term), so they cannot run away
  outside the area they were fitted on.
- **Dash** (`b_cab.py`): three fitted faces (fascia, slope, firewall) joined with a rounded max/min,
  with the gauge pod, cubby, glovebox seam and switches placed from the scan's colour picture.
- **Front bumper** (`b_bumper.py`): the scan of it is too rough to fit a surface to, so its bars are
  sized from the scan and then blended into ONE moulding (a distance field with a smooth union,
  meshed with marching cubes). Plain boxes looked like a stand-in.
- **Wheels** (`b_wheels.py`): lathed from the scan's side-view depth by radius (side wall, flange,
  bowl-shaped disc, centre), left and right averaged, with real vent holes.
- **Cage, sills, small parts**: tubes, lofted sections and lathes whose sizes and lines are read off
  the scan. The script for each part says where each number comes from.

## Checks

- every panel prints how far its drawn surface sits from the scan (median, share within 5, 10, 20 mm)
- `partcheck.py [name]`: EVERY part against the raw scan in every view that sees it, with the signed
  gap. Off the same way on both sides means the part is drawn wrong (this found tyres 12 to 20 mm too
  fat, sills 2 cm out and blocky bed wheel boxes). Off opposite ways is the scan's own drift.
- `section.py axis value u0 u1 v0 v1 out.png`: a cut through scan and model on one plane. Shows why.
- `proof.py out.jpg`: the proof sheet. Scan, model and gap in four views plus a part-by-part table,
  measured against the mean of the scan's two sides, with the scan's own left/right spread beside it.
- `shade.py out.png view u0 u1 v0 v1 Part...`: parts under a low raking light with smooth shading.
  Crumples, saw-tooth creases and slivers that a flat render hides show up at once.
- `facecheck.py model.glb`: inside-out faces. Looks at the shipped GLB square-on from six sides and lists,
  per object, how much of what is seen is turned away from the viewer. `bundle.py` turns every piece
  the right way out before it writes the parts file (closed pieces by volume, open skins by what is
  seen of them), so this should only ever list single skins seen from behind (under a guard, the back
  of the dash). It first found every cage tube, the steering wheel, the headlight pockets and the arch
  liners inside out: they looked fine in Cycles but go black or vanish in the web viewer. It also showed
  the arch liners poking up through the bed floor and past the guard lips; they are now tucked 8 mm
  under whatever panel is drawn above them (`b_misc.py`).
- `persp.py out.png ex ey ez tx ty tz fov [--colour] Part...`: a quick perspective look at drawn parts
  from any eye point, without Blender (seconds, not minutes). Use it from the spots Sam's photos were
  taken from.
- `sheet.py out.jpg names [front]`: scan | model | depth difference, same straight-on views
- `over.py out.jpg names view`: model outlines over the scan picture. Use this for thin parts (cage
  tubes), where a depth compare against a fuzzy scan says nothing.
- `iso.py`, `relief.py`: quick shaded looks. The shaded relief of a height map shows crumples that a
  plain render hides.
- `tools/model/beauty.py` renders the finished model in Cycles to hold beside Sam's photos.

## Known limits

- Seats, seat base and engine cover were out when the scan was made. The seats in the model are drawn
  from the stock two-seater and tagged `not in scan`.
- The chassis under the body is not in the scan in any useful detail. It is still the guessed frame in
  `build_parts.py`.
- The roof top, the windscreen and the cage tubes scan badly (the roof is a 6 to 10 cm thick blob, a
  5 cm tube shows as a 9 cm lump). Those parts follow the scan's outline and the photos; a depth
  number for them says little. For tubes, check with `section.py` that the tube sits inside the lump.
- The scan drifts: its left and right sides sit up to 2 cm out of step in places (seat base covers,
  bed), so a part can read 2 cm off on each side and still be right in the middle.
- The bonnet's brow and edge are drawn crisp, but the cheeks beside the mouth, the sill under each
  headlight pocket and the guard strakes are still softer than the real thing, which has flat facets
  with sharp folds between them. The scan's triangles there are 2 to 5 cm and its two sides sit 2 cm
  out of step, so the folds cannot be placed from it. A close scan of the front clip would fix this.
- Embossed lettering (bumper, tailgate) and stickers are not drawn. The scan's colour picture is too
  blurred to trace them (about 3 mm a dot); they would have to be drawn from the photos.
- The thinning check in `bundle.py` must use an exact closest-point distance. An earlier nearest-
  triangle-centre shortcut gave false failures on big flat triangles and left the model twice as heavy.
