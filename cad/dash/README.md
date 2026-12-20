# Printed T. rex dash

A whole new dash to print, replacing the stock plastic one. It is built to one reference picture
that Sam confirmed (21 Dec 2026): the black reptile-leather dash seen from the driver's seat.

- a fat padded loaf in **black reptile leather**, every scale real shape that prints
- the screen sunk in a square **padded hood** with a plain rectangular recess
- one long line of thin **red piping**: up the left of the screen, across the top, down the right, out in a curl at the lower right corner, then back under the screen and away to the driver's side
- one unbroken hide of big scales (no rows across it, only along the piping), big plates on top
- 18 red hooked **fangs** of every size in no order along the top edge, each gripped by a jagged black joint
- a round plate with three ragged **claw rips** over each Kenwood 8, red cloth behind
- a **T. rex skull cap** for the centre of the steering wheel

![Reference (top) and the model (bottom)](../img/dash/side_by_side_driver.jpg)
![Model laid over the reference](../img/dash/overlay_driver.jpg)
![From the cab](../img/dash/rex_cab.jpg)
![The print pieces](../img/dash/rex_parts_front.jpg)

Sam (21 Dec): "looking a lot better", then asked for bigger skin scales and bigger, more random,
more aggressive teeth than the reference has, and then for the red lines and hood to follow the
reference properly with no patchwork look. All are in. The look is not signed off yet.

Earlier goes, all replaced by this: PR #117 (flat box with bolt-ons), a sculpted T. rex face, and
PR #120 (leather, but built to the wrong picture).

## How it is made

The dash is sculpted as a solid on a fine grid (1.25 mm) and then turned into a mesh, in the vehicle
model's own frame (x forward, y up, z right, mm), against `dash/web/model/data/teryx-parts.glb`.

| File | What it does |
|---|---|
| `rex_sculpt.py` | The sculpt: body, screen hood, lower lip, speaker bosses, leather grain, piping, spikes and their joints. Writes `out/rex_body.ply`, `rex_stitch.ply`, `rex_teeth.ply` |
| `rex_parts.py` | Hollows it (4 mm wall), cuts it into printer-sized pieces, adds joints, speaker boxes and holes, checks it. Writes `out/parts/*.stl` and `out/rex_parts.json` |
| `rex_trim.py` | Speaker grille plates with the claw rips |
| `rex_wheel.py` | Steering wheel centre cap. The skull outline is `art/rex_skull.png` |
| `rex_render.py` | Blender renders in the car, and the parts sheet |
| `rex_export.py` | The phone viewer model, `dash/web/printed-dash/rex.glb` (online at `/printed-dash/`) |

```
pip install numpy scipy scikit-image trimesh manifold3d bpy pillow
python cad/dash/rex_sculpt.py          # about 2 minutes
python cad/dash/rex_parts.py           # about 4 minutes, needs about 6 GB of memory
python cad/dash/rex_render.py cab driver passenger34
python cad/dash/rex_render.py parts_front parts_back
python cad/dash/rex_export.py
python cad/dash/rex_parts.py --check   # quick coarse run of the checks (CI runs this)
```

## The pieces

| Piece | File | Size (mm) | Weight (ASA) |
|---|---|---|---|
| Screen recess (liner the screen sits in) | `rex_pod` | 288 x 204 x 85 | 543 g |
| Corner, driver side (speaker box, 14.4 L) | `rex_jaw_L` | 281 x 318 x 290 | 2355 g |
| Corner, passenger side (speaker box, 15.7 L) | `rex_jaw_R` | 265 x 318 x 289 | 2102 g |
| Face, driver side | `rex_cheek_L` | 278 x 296 x 290 | 707 g |
| Face, passenger side | `rex_cheek_R` | 278 x 296 x 290 | 700 g |
| Top inner, driver side | `rex_deck_in_L` | 260 x 100 x 300 | 483 g |
| Top inner, passenger side | `rex_deck_in_R` | 260 x 106 x 300 | 487 g |
| Top outer, driver side | `rex_deck_out_L` | 238 x 110 x 277 | 454 g |
| Top outer, passenger side | `rex_deck_out_R` | 230 x 121 x 285 | 478 g |
| Grille plates | `rex_grille_L`, `rex_grille_R` | 236 across | 163 g each |
| Spikes | `teeth/tooth_top_*` | 21 to 66 long | 115 g the lot |
| Wheel cap | `rex_wheel_cap` | 132 across, 12 thick | 150 g |

- The two corners are also the **sealed speaker boxes**, printed in one: 12 mm baffle, 185 cut-out,
  6 x M4 insert holes on the 202 circle, M12 gland hole in the back.
- The screen recess piece holds the screen: a 6 mm recess for its bezel and a 218.5 x 136.5 cut-out. The
  screen's own clips grip the 4 mm panel. There is only empty room behind it.
- Every skin piece has a `_stitch` file: its red piping, in place, to print as the second colour.
- Each spike has a 9 mm root that glues into its joint.
- All pieces fit the Bambu H2C (300 x 320 x 325). The skin is about 8.3 kg at 4 mm,
  8.9 kg with the trim.
- Joints: 4 mm flanges inside each cut with M5 bolt holes (57 in all). Bolts that go into a
  speaker box need a dab of sealant.
- Print joints you can see: a hairline across the upper face, one down the middle above and below
  the screen, and one round the wall of the screen recess. They are tight butt joints, to be filled if wanted.

## Checks (`rex_parts.json`)

- every piece fits the H2C
- the spikes really are mixed sizes
- on the driver's side no spike reaches the driver's line of sight to the front of the bonnet (10 mm under it). On the passenger's side the big fangs stand up to 10 mm over it. The eye height is a guess
- speaker frame and magnet clear the steering column (10 mm and 16 mm, on the stock column's spot)
- each speaker box has 8 L of air or more

The STL files are closed solids with the right volume. The big ones have some pinched edges
(two surfaces touching along a line). Nothing has been sliced or test printed.

## Guesses, until Sam scans the bare frame with the dash off

- where the firewall is (x 612) and how low the dash can come (y 734 at the ends)
- the frame and its bolt points: **nothing holds the dash to the car yet**
- the steering column: drawn where the stock one is. The Aqua EPS column and its motor may sit
  differently, and the driver's speaker box has a tunnel for the column through it
- the cowl strip under the windscreen: the top is drawn as a lid over it
- the screen's bezel thickness (6 mm) and M5 hole sizes
- legs: no knee check yet
- the driver's eye point used for the spike check
- the wheel cap: its size, how far it stands off the hub, and how it fixes on are not worked out.
  It needs the real wheel centre measured
