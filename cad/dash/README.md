# Printed T. rex dash

A whole new dash to print, replacing the stock plastic one. It is built to one reference picture
that Sam confirmed (21 Dec 2026): the black reptile-leather dash seen from the driver's seat.

- a fat padded loaf in **black reptile leather**, every scale real shape that prints
- the leather is in **panels** divided by the seams, one scale pattern per panel: big plates on the upper face, pebbles on the screen hood, small scales low down, rows of belly scales on the lower roll, big scutes on the top and its upstand
- the **red piping** is traced off the reference: round the screen, out in a curl at the lower right, and from the left of the screen down under the driver's speaker to the end of the dash. The wavy line under the screen starts as a black seam and turns red
- the screen sits 50 mm towards the passenger, as it does in the reference, in a **low padded surround** (about 10 mm proud, folding down to the face about 50 mm out from the piping, with a padded brow above the screen) and a **padded lobe** under the screen, edged by the red line
- the face stops 40 mm below the top: the top is a raised **band of big scutes** that ends at the front of the car's red cowl strip, so the red shows in a band above it (22 Dec; before that the top was a lid over the strip). The spikes stand on the lip in front of the band
- the leather is matte, each scale a rounded pillow with a thin dark crack round it; the driver's side swells 40 mm further out than the passenger's in one soft curve (Sam's pick, 22 Dec)
- the leather **wraps in over the screen's black frame** to a torn edge just outside the picture, so no frame shows (Sam, 21 Dec)
- 17 red hooked **fangs** of every size in no order along the top edge, each gripped by a jagged black joint
- a round plate with three ragged **claw rips** over each Kenwood 8, red cloth behind
- a **T. rex skull cap** for the centre of the steering wheel

![Reference (top) and the model (bottom)](../img/dash/side_by_side_driver.jpg)
![Model laid over the reference](../img/dash/overlay_driver.jpg)
![From the cab](../img/dash/rex_cab.jpg)
![The print pieces](../img/dash/rex_parts_front.jpg)

Sam (21 Dec): "looking a lot better", then asked for bigger scales, meaner teeth, the red lines to
follow the reference, the leather in panels, no screen frame showing and a way to get the screen out.
All are in. The look is not signed off yet.

**Checking against the reference** is done by a separate checker (`tools/dashcheck`, PR #122): it solves
the photo's camera from the screen's four corners, renders the model from there and measures the misses.
Its first run (21 Dec) showed the earlier flat heat map had flattered the model. After working through
its lists: 52% of the photo's red line had the model's within 10 px and 74% within 25 px (was 17% and 42%).

Sam (22 Dec): "still way off ... big differences", "the curvature of the whole thing is quite soft". Chasing line
scores had hidden that the overall look was wrong. Reworked by eye, side by side: matte hide, rounded scales,
thin dark piping, the 40 mm swell on the driver's side, and the top cut back to show the car's red strip.
The checker then found that lowering the top had taken the body from behind the top of the screen surround (bezel
showing, a ledge left floating, frame nearly flush). Fixed the same day: the face top rises 26 mm behind the
screen (`HOOD_HUMP`), the frame stands 17 mm in front of the glass, finer scales on the frame, one row of domed
scutes along the band. My copy of the checker gave 50% / 69% on the red lines for this shape; the checker's own run is the one that counts.

Sam (22 Dec, later): "Just get it exactly like the render before we worry about things like steering column and
drivers knees". So, for now, on purpose:
- the driver's speaker sits where the reference has it (y 912, z -396, set so the part of its plate you can see past the wheel lines up
  with the reference's), tilted 4 degrees down (`SPK_UP_D`) because the reference's plate reads wider than tall;
  more tilt pushes the driver's corner past the printer's 300 mm. That is ON the stock steering column: the
  magnet clashes by about 21 mm. The two column checks in `rex_parts.py` report the gap but are parked.
- the driver's bottom edge is where the reference has it (y 741); knee room is still not measured.
- the scute band (top y 1140) stands in front of the car's cowl strip, and a rounded **red cap** (top y 1171,
  printed in the red colour) rises behind it over the strip: the reference's wide red band, about 30 mm of red
  showing above the scutes from the reference's eye height. (At b185a51 the band's top was 1146, which put the
  scutes where the reference has its red: the checker caught it.) The car's
  own strip is too low to show over a band this tall. Not checked against the windscreen wiper or the real cowl.
- the screen frame has a rounded rim along its top with a dip behind it. Nothing in front of the scute band
  stands above y 1110 near the screen (`FRAME_SKY`), so the scute row shows between the red and the frame; the
  screen's padding no longer swells the band and cap behind the screen (that was the ragged slab at 0a9e3d3).
- under the screen (Sam, 22 Dec, circling it: "This lip / shelf thing is wrong"): the flat-topped lobe with a gap
  under it is now one soft pad set out from the glass plane (`LOBE_V` / `LOBE_H`, from the checker's read of the
  reference's depth map): about 12 mm proud 50 mm under the screen's edge, back to the glass plane 40 mm lower.
- top band scutes (checker, 22 Dec): two tight rows of 30 mm domed scutes laid like bricks, 3.8 mm proud, in place
  of one row of 46 mm ones, which read twice the reference's width and had clipped flat tops (the grain only
  reworks 5 mm of the field).
- frame's top-right corner (22 Dec, by eye): the brow above the screen used to end in a boxy block standing over
  the corner with a shadow under it. It now fades back over u 96 to 150 and the frame's passenger edge is one fat
  rounded roll into the face (roll bonus 12 in that corner; the passenger-side lowering is 0.45 and starts 12 mm
  outside the piping). A dip cut beside the corner from the checker's depth numbers was tried first and made the
  edge read sharper, so it is not in. The checker then found the corner's top 15 mm low (thin beside the
  reference's fat roll), so the fade-back now starts at u 136 (34 mm over 136 to 182), the brow runs 14 mm further
  to the passenger side with a 20 mm blend. (An 11 mm fuller roll down the passenger edge was tried and read 9 to
  13 mm too proud lower down, so it is back at 6.) The corner's top run stands 12 mm further out again from u 70 to
  120 (dropped by mistake in 4890a64). Now: the rise runs over u 45 to 120, the fall is 46 mm over u 146 to 178
  (starting it at 138 took the corner's top down again), the roll's corner bonus is 1 with a 6 mm shallow hollow
  at (u 186, v 72) so the lower half of the corner falls away sooner, and the passenger-side
  lowering is 0.75 starting 4 mm outside the piping (0.45 left the passenger edge 8 to 13 mm too proud).
- red lines (checker's `lines_mm.py`, 22 Dec): the fuller surface had carried the lines forward, so the curl, the
  line under the screen, the roll's bottom line and the driver's side of the screen rim were moved by the measured
  3 to 10 mm (a second round took the driver's side of the rim back halfway and the curl a little further; moving
  the passenger speaker did not help its ring line, so it is back at `SPK_Z_PASS` 434; the checker's ring fit then showed only the plate's tilt was off, and
  that a higher `SPK_UP` made it worse, so it is -4 like the driver's, which matched; the plate then moved 8 mm towards
  the screen, `SPK_Z_PASS` 421.5, `SPK_Y_PASS` 952.5, `SPK_UP` -4: tilting or lifting it further opened a deep gap between the ring's top and the spikes; a soft 4 mm mound fills the dip under the spikes right of the frame's corner; the band just outside the passenger rim line is 14 mm lower from 1 to 13 mm outside the piping; the brow's end follows the checker's cut of the reference: full height to 145 mm across, rolled back by 182); a raise of the frame's passenger edge was tried and undone (the
  checker's probe had read the piping, not the crest); the brow runs 28 mm further on the
  passenger side, 10 mm more proud, rolling back over its last 35 mm, and the roll is 16 mm wider in the
  frame's top-right corner so that corner is square, not rounded off early; `hump()` keeps the face top up
  out to 215-300 mm on the passenger side, behind the frame's top-right corner. `build_field` now thins the piping
  where the face turns side-on (it used to smear into a wide red ribbon on the wall beside the screen frame).
- round the screen pad (Sam, 22 Dec, two more marks: "why this harsh step out? not feathered like render?" and
  "why this harsh step back"): the face beside the pad sat 20 to 30 mm too far back, so the pad read as a block
  stuck on. One blanket set out from the glass plane (`PL` / `PR` / `PC` in `field`) now brings the driver's-side
  face up to about 20 mm right beside the frame and the face from the pad to the passenger ring to about 9 mm,
  with long fades at every end. The driver's-side swell is gone by the screen's bottom edge (at e493e15 it
  carried on below the pad as a flat tab: the checker caught it). On the passenger side the frame itself is half as proud
  and the face beside it comes up to about 14 mm, all the way up (the checker's step scan, 3aa8450). The frame keeps
  its full height at the piping and at its top corner: lowering it there opened a gap in the flap over the
  screen's own frame (checker, 1e861be). The blanket is switched fully off outside its area: a soft union with a sheet
  that is merely 'far away' puffs the whole dash up a few mm (seen as the bounds growing to z -592).

**Depth check** (Sam's idea, 21 Dec): the reference was run through a depth model (MoGe on fal) that gives a
3D point for every pixel. Scaled off the screen picture's width, it says how far each part stands in front
of the screen glass. Against the model's own depth from the same camera: the screen surround was 23 to 30 mm
too proud and is now within 1 to 8 mm, the band above the screen within 8 mm, the lobe under the screen
within 1 mm. The top band used to read about 45 mm further back than the reference's; since 22 Dec it stops at the front of the cowl strip. Not re-measured with the depth map yet.

What it still reports, and why it stays:
- the spikes are taller than the photo's small cones (Sam asked for bigger, meaner teeth)
- the driver's speaker sits lower and further out than the photo's (the steering column is in the way)
- the dash's bottom edge on the driver's side is lower than the photo's (it has to pass under that speaker)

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
| Screen surround (pulls out with the screen in it) | `rex_pod` | 278 x 204 x 72 | 431 g |
| Corner, driver side (speaker box, 20.1 L) | `rex_jaw_L` | 297 x 305 x 321 | 2542 g |
| Corner, passenger side (speaker box, 12.0 L) | `rex_jaw_R` | 278 x 292 x 297 | 2026 g |
| Face, driver side | `rex_cheek_L` | 265 x 298 x 256 | 695 g |
| Face, passenger side | `rex_cheek_R` | 268 x 267 x 284 | 654 g |
| Top band inner, driver side | `rex_deck_in_L` | 202 x 119 x 256 | 384 g |
| Top band inner, passenger side | `rex_deck_in_R` | 193 x 119 x 284 | 389 g |
| Top band outer, driver side | `rex_deck_out_L` | 205 x 124 x 317 | 517 g |
| Top band outer, passenger side | `rex_deck_out_R` | 143 x 147 x 292 | 356 g |
| Screen clamp plate | `rex_screen_clamp` | 282 x 208 x 4 | 113 g |
| Grille plates | `rex_grille_L`, `rex_grille_R` | 236 across | 163 g each |
| Spikes | `teeth/tooth_top_*` | 21 to 77 long | 136 g the lot |
| Wheel cap | `rex_wheel_cap` | 132 across, 12 thick | 150 g |

- The two corners are also the **sealed speaker boxes**, printed in one: 12 mm baffle, 185 cut-out,
  6 x M4 insert holes on the 202 circle, M12 gland hole in the back.
- **Getting the screen out:** the screen surround is its own piece. The screen goes into the back of it,
  face against the leather flap, and the clamp plate (8 x M3 into inserts in the surround's top and bottom
  rails) holds it there. Four M5 bolts, two below the screen and one high up each side of it, hold the surround in the dash; they are
  reached from behind or under the dash. Undo them and the surround and screen come out into the cab.
  The dash is empty behind the surround. The opening assumes the picture is 217 x 136 mm and centred
  in the 273 x 192 frame (GUESS, to be measured on the screen).
- Every skin piece has a `_stitch` file: its red piping, in place, to print as the second colour.
- Each spike has a 9 mm root that glues into its joint.
- All pieces fit the Bambu H2C (300 x 320 x 325). The skin is about 8.0 kg at 4 mm. The driver's corner is 300 mm deep, right on the printer's 300 mm limit: check it in Bambu Studio before anything else.
- Joints: 4 mm flanges inside each cut with M5 bolt holes (61 in all). Bolts that go into a
  speaker box need a dab of sealant.
- Print joints you can see: a hairline across the upper face (lower on the driver's side; at the passenger corner it runs up the foot of the top band), one above and below the screen, and one round the screen surround, about 20 mm outside the red piping. They are tight butt joints, to be filled if wanted.

## Checks (`rex_parts.json`)

- every piece fits the H2C
- the spikes really are mixed sizes
- on the driver's side no spike reaches the driver's line of sight to the front of the bonnet (10 mm under it). On the passenger's side none stands over it now. The eye height is a guess
- speaker frame and magnet clear the steering column (14 mm and 21 mm, on the stock column's spot)
- each speaker box has 8 L of air or more

The STL files are closed solids with the right volume. The big ones have some pinched edges
(two surfaces touching along a line). Nothing has been sliced or test printed.

## Guesses, until Sam scans the bare frame with the dash off

- where the firewall is (x 612) and how low the dash can come: y 700 under the driver's speaker, 782 in the middle, 800 under the passenger speaker
- the frame and its bolt points: **nothing holds the dash to the car yet**
- the steering column: drawn where the stock one is. The Aqua EPS column and its motor may sit
  differently, and the driver's speaker box has a tunnel for the column through it
- the cowl strip under the windscreen: the dash stops at its front edge (x 445) and never stands higher than y 1139. The strip (top y 1129 as the body model draws it) shows as a thin red line above the band from a normal eye height; from the reference picture's low camera the band hides it. The top back corner of the screen's case comes within a few mm of the strip's front: check on the car
- the driver's side stands 40 mm further out towards the knees (knee room not measured)
- where the lit picture sits in the screen's frame, and M5 hole sizes
- legs: no knee check yet
- the driver's eye point used for the spike check
- the wheel cap: its size, how far it stands off the hub, and how it fixes on are not worked out.
  It needs the real wheel centre measured

## 23 Dec: shape only, from the reference's depth map

Sam, 23 Dec: match the shape and the stitch lines first; leather texture and teeth come later. So for now:

- `LEATHER = False` in `rex_sculpt.py` builds a plain smooth finish (`--leather` turns the scales back on) and
  `JOINTS = False` leaves the tooth joints off the top edge. `rex_render.py --no-teeth` leaves the teeth out of a picture.
- `REF_FACE = True`: the dash face round the screen, under it and across to the passenger end is the reference
  picture's own surface. `ref_map.py` turns the MoGe point cloud of the reference into a height map in the screen's
  axes, `ref_face.py` cleans it (spikes taken off, smoothed) into `ref_face.npz`, and `field()` uses it wherever it is
  trusted. The reference's screen is taller than ours, so its heights are squeezed to line its frame up with our picture.
- `rex_render.py ref` renders from the reference's own camera (the checker's solved one). Use it for every side by
  side: the old `driver` view looked from 115 mm higher.
- Top: the face ends on a shelf in one rounded edge, the black band stands upright in front of the car's cowl strip
  and leans back above it (`DECK_LEAN`), with the red cap behind. The reference's shelf is about 85 mm deep; ours is
  58 mm, all the car allows with the face where it is.
- Screen frame: the leather climbs from the picture's edge to the crest of the roll, where the piping runs, and the
  roll carries on about 20 mm above it (`HOOD_HUMP`, `FRAME_BOOST`).
- Passenger speaker moved in 14 mm (`SPK_Z_PASS` 407.5), where the reference's sits.

Not done: nothing here was sliced or printed; the build pack still holds the textured version; the driver's side
left of the screen has no depth data (the steering wheel hides it in the reference) and is still the old shape.
