# Printed T. rex dash

A whole new dash to print, replacing the stock plastic one. It follows the Armour photo Sam picked:
a padded loaf in **black Jurassic leather with red stitching**, a raised screen pod with a pointed
chin, a round claw-slashed plate over each Kenwood 8, big hide plates along the top, and red teeth
of mixed sizes along the shoulder, each gripped by a **jagged black spike joint**.

![Photo Sam picked (top) and the model (bottom)](../img/dash/compare_cab.jpg)
![From the driver's seat](../img/dash/compare_driver.jpg)
![The print pieces](../img/dash/rex_parts_front.jpg)

Everything you see is real shape that prints: the leather grain, the cracks between scales, the
stitches, the tooth joints. Nothing is a paint or render effect. The first go (PR #117) was a
flat-sided box with the look bolted on, and is replaced by this.

## How it is made

The dash is sculpted as a solid on a fine grid (1.25 mm) and then turned into a mesh, in the vehicle
model's own frame (x forward, y up, z right, mm), against `dash/web/model/data/teryx-parts.glb`.

| File | What it does |
|---|---|
| `rex_sculpt.py` | The sculpt: body, pod, speaker rings, leather grain, stitches, teeth and their joints. Writes `out/rex_body.ply`, `rex_stitch.ply`, `rex_teeth.ply` |
| `rex_parts.py` | Hollows it (4 mm wall), cuts it into printer-sized pieces, adds joints, speaker boxes and holes, checks it. Writes `out/parts/*.stl` and `out/rex_parts.json` |
| `rex_trim.py` | Speaker grille plates |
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

Every cut you can see runs beside a row of red stitching, like a seam between two leather panels.

| Piece | Count | What it is |
|---|---|---|
| `pod` | 1 | Screen surround: 6 mm recess for the bezel, 218.5 x 136.5 cut-out, the screen's own clips grip the 4 mm panel |
| `jaw_L`, `jaw_R` | 2 | Outer corners. Each is also the **sealed speaker box**, printed in one: 12 mm baffle, 185 cut-out, 6 x M4 insert holes on the 202 circle, M12 gland hole in the back. About 14 L (driver) and 15 L (passenger) of air |
| `cheek_L`, `cheek_R` | 2 | Face panels between the pod and the corners |
| `deck_in_*`, `deck_out_*` | 4 | The top: hide plates, the shoulder and the tooth sockets. A lid over the car's cowl strip |
| teeth | 21 | Red, 25 to 65 mm, each its own print with a 9 mm root that glues into its joint |
| grilles | 2 | Near-flat black plates with three claw slashes, on six legs that take the speaker's own screws. Red speaker cloth goes behind |
| `*_stitch.stl` | 6 | The red stitches of each stitched skin piece, in place, to print as the second colour with the AMS |

All of them fit the Bambu H2C (300 x 320 x 325). The skin is about 8.7 kg of ASA at 4 mm.
Joints: 4 mm flanges inside each cut with M5 bolt holes about every 75 mm (58 in all).
Bolts that go into a speaker box need a dab of sealant.

## Checks (`rex_parts.json`)

- every piece fits the H2C
- teeth really are mixed sizes, and none stands above the top of the dash
- speaker frame and magnet clear the steering column (10 mm and 16 mm, on the stock column's spot)
- each speaker box has 8 L of air or more

## Guesses, until Sam scans the bare frame with the dash off

- where the firewall is (x 612) and how low the dash can come (y 748 at the corners)
- the frame and its bolt points: **nothing holds the dash to the car yet**
- the steering column: drawn where the stock one is. The Aqua EPS column and its motor may sit
  differently, and the driver's speaker box has a tunnel for the column through it
- the cowl strip under the windscreen: the top deck is drawn as a lid over it
- the screen's bezel thickness (6 mm) and M5 hole sizes
- legs: no knee check yet, the bottom edge is close to the stock dash's
