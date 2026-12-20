# Printed T. rex dash

A whole new dash to print, replacing the stock plastic one. It is built to one reference picture
that Sam confirmed (21 Dec 2026): the black reptile-leather dash seen from the driver's seat.

- a fat padded loaf in **black reptile leather**, every scale real shape that prints
- the leather is in **panels** divided by the seams, one scale pattern per panel: big plates on the upper face, pebbles on the screen hood, small scales low down, rows of belly scales on the lower roll, big scutes on the top and its upstand
- the **red piping** is traced off the reference: round the screen, out in a curl at the lower right, and from the left of the screen down under the driver's speaker to the end of the dash. The wavy line under the screen starts as a black seam and turns red
- the screen sits 50 mm towards the passenger, as it does in the reference
- the leather **wraps in over the screen's black frame** to a torn edge just outside the picture, so no frame shows (Sam, 21 Dec)
- 18 red hooked **fangs** of every size in no order along the top edge, each gripped by a jagged black joint
- a round plate with three ragged **claw rips** over each Kenwood 8, red cloth behind
- a **T. rex skull cap** for the centre of the steering wheel

![Reference (top) and the model (bottom)](../img/dash/side_by_side_driver.jpg)
![Model laid over the reference](../img/dash/overlay_driver.jpg)
![From the cab](../img/dash/rex_cab.jpg)
![The print pieces](../img/dash/rex_parts_front.jpg)

Sam (21 Dec): "looking a lot better", then asked for bigger scales, meaner teeth, the red lines to
follow the reference, the leather in panels, no screen frame showing and a way to get the screen out.
All are in. The look is not signed off yet. Checked with a heat map of the red lines against the
reference: the lines round the screen, the curl and the passenger speaker ring land on it; the bottom
left does not, because the reference's dash is wider and hangs lower there than a Teryx dash can.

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
| Screen surround (pulls out with the screen in it) | `rex_pod` | 278 x 204 x 64 | 498 g |
| Corner, driver side (speaker box, 15.6 L) | `rex_jaw_L` | 281 x 321 x 299 | 2418 g |
| Corner, passenger side (speaker box, 15.5 L) | `rex_jaw_R` | 264 x 318 x 293 | 1994 g |
| Face, driver side | `rex_cheek_L` | 271 x 317 x 290 | 788 g |
| Face, passenger side | `rex_cheek_R` | 271 x 320 x 284 | 756 g |
| Top inner, driver side | `rex_deck_in_L` | 260 x 156 x 290 | 565 g |
| Top inner, passenger side | `rex_deck_in_R` | 259 x 118 x 284 | 491 g |
| Top outer, driver side | `rex_deck_out_L` | 265 x 156 x 287 | 589 g |
| Top outer, passenger side | `rex_deck_out_R` | 230 x 153 x 304 | 507 g |
| Screen clamp plate | `rex_screen_clamp` | 282 x 208 x 4 | 113 g |
| Grille plates | `rex_grille_L`, `rex_grille_R` | 236 across | 163 g each |
| Spikes | `teeth/tooth_top_*` | 21 to 66 long | 114 g the lot |
| Wheel cap | `rex_wheel_cap` | 132 across, 12 thick | 150 g |

- The two corners are also the **sealed speaker boxes**, printed in one: 12 mm baffle, 185 cut-out,
  6 x M4 insert holes on the 202 circle, M12 gland hole in the back.
- **Getting the screen out:** the screen surround is its own piece. The screen goes into the back of it,
  face against the leather flap, and the clamp plate (8 x M3 into inserts in the surround's top and bottom
  rails) holds it there. Four M5 bolts, two above and two below, hold the surround in the dash; they are
  reached from behind or under the dash. Undo them and the surround and screen come out into the cab.
  The dash is empty behind the surround. The opening assumes the picture is 217 x 136 mm and centred
  in the 273 x 192 frame (GUESS, to be measured on the screen).
- Every skin piece has a `_stitch` file: its red piping, in place, to print as the second colour.
- Each spike has a 9 mm root that glues into its joint.
- All pieces fit the Bambu H2C (300 x 320 x 325). The skin is about 8.6 kg at 4 mm.
- Joints: 4 mm flanges inside each cut with M5 bolt holes (67 in all). Bolts that go into a
  speaker box need a dab of sealant.
- Print joints you can see: a hairline across the upper face (lower on the driver's side, and arched over
  the passenger speaker), one above and below the screen, and one round the screen surround under the red piping. They are tight butt joints, to be filled if wanted.

## Checks (`rex_parts.json`)

- every piece fits the H2C
- the spikes really are mixed sizes
- on the driver's side no spike reaches the driver's line of sight to the front of the bonnet (10 mm under it). On the passenger's side the big fangs stand up to 10 mm over it. The eye height is a guess
- speaker frame and magnet clear the steering column (18 mm and 26 mm, on the stock column's spot)
- each speaker box has 8 L of air or more

The STL files are closed solids with the right volume. The big ones have some pinched edges
(two surfaces touching along a line). Nothing has been sliced or test printed.

## Guesses, until Sam scans the bare frame with the dash off

- where the firewall is (x 612) and how low the dash can come: y 692 on the driver's side (dropped to follow the reference), 732 in the middle, 786 under the passenger speaker
- the frame and its bolt points: **nothing holds the dash to the car yet**
- the steering column: drawn where the stock one is. The Aqua EPS column and its motor may sit
  differently, and the driver's speaker box has a tunnel for the column through it
- the cowl strip under the windscreen: the top is drawn as a lid over it
- where the lit picture sits in the screen's frame, and M5 hole sizes
- legs: no knee check yet, and the driver's side now hangs lower than before
- the driver's eye point used for the spike check
- the wheel cap: its size, how far it stands off the hub, and how it fixes on are not worked out.
  It needs the real wheel centre measured
