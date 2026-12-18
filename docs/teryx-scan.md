# 3D scan of the real Teryx (5 Dec 2026)

A phone scan (Scaniverse, one textured GLB, 172k triangles, 8k texture, 16 MB)
of the real 2013 Teryx 750 two seater. The scan itself is **not** in the repo
(size, and it shows the yard around the vehicle). It lives in the project
files; `tools/scan/align.py` lines it up with the sim's frame and crops it to
the vehicle, and `tools/scan/render.mjs` draws it with the virtual model's
wireframe and a 10 cm grid on top.

Frame used below: metres, origin on the ground half way between the axles,
x forward, y up, z to the right (the driver sits on the left, z minus).

## How good is it

- **Scale is right.** Wheelbase 1.93 m (spec 1.930), front track 1.22 m (spec
  1.22), width over the body 1.47 m (spec 1.486), roof 1.93 to 1.96 m (spec
  1.925). So numbers off the scan are good to about **plus or minus 2 cm**
  on the body and about 1 cm on flat dash parts. Not caliper accurate: measure
  before cutting or printing anything tight.
- Outside, the paint, bed, cage, wheels and dash face came out well.
- Weak spots: glass and the roof are smeared, the floor and seat bases are
  rough, nothing under the vehicle or behind the dash was seen, and the
  front brush guard is only partly there. Tyres look about 0.60 to 0.62 m
  across because the scan rounds off the tread (they're 26 in).

## Body (used for the virtual model)

| What | Scan | Model before | Now |
|---|---|---|---|
| Paint | red, about `#a01e26` | green | red is the default paint |
| Bed top rail | 0.99 m | 1.14 m | 0.99 m (tray hinge 0.84 -> 0.69) |
| Bed side skirt bottom | 0.58 m | 0.74 m | 0.58 m |
| Rear arch over tyre | tight, top about 0.75 m | 0.88 m | 0.76 m |
| Tail lights | centre 0.69 m up, z +-0.58 | same | same (kept) |
| Tailgate face | red, "Kawasaki" pressed in, two black latches at the top corners | ribbed black plastic | red, two latches |
| Cage behind seats | X brace crossing at about 1.16 m | two side braces to the bed | X brace |
| Wheelbase, track, roof, bonnet, steering wheel, seats | match the model within 2 to 3 cm | | unchanged |

## Dash (for the screen mount and Pi box)

Measured on the dash face, looking forward from the seats. "Right" is the
passenger side. Heights are off the ground.

| Part | Size (w x h) | Centre across | Height |
|---|---|---|---|
| Dash fascia (black panel) | about 1240 mm wide | about 25 mm right of centre | top edge about 1.135 m; red cowl above it to 1.19 m |
| Stock gauge (the small LCD the screen covers) | about 135 x 100 mm | about 20 mm right | 1.07 m |
| Ignition key | | about 155 to 175 mm left | 1.055 m |
| Old switch holes | | 210 to 260 mm left | about 1.05 m |
| Centre cubby (open shelf under the gauge) | about 260 x 135 mm opening | about 35 mm right | 0.845 to 0.98 m |
| Passenger glovebox lid | about 385 x 235 mm | 250 to 635 mm right | 0.875 to 1.11 m |
| Steering wheel | about 340 mm across | about 340 mm left | centre about 1.13 m, about 250 mm behind the dash face |

The dash face near the gauge is close to upright (any lean is inside the
scan's noise, so check it with a level or angle app).

**Screen fit check.** The screen's bezel is 273 x 192 mm. Centred on the
stock gauge it covers from about 117 mm left to 157 mm right, and from 0.974
to 1.166 m up. Two things to check on the vehicle:

1. Its left edge ends up only about 40 mm from the ignition key, so a big key
   head or keyring could foul it. Sliding the screen 20 to 25 mm right
   (towards the passenger) gives more room and still covers the gauge.
2. Its bottom edge lands right on the top of the centre cubby, and the top
   stands about 3 cm above the fascia's top edge (still under the cowl).

The centre cubby sits straight under the gauge, so it is the natural way
down for the screen and Pi cables. The Pi box (about 210 x 113 mm outside,
plus the heatsink) is smaller than the cubby opening, but the scan can't see
how deep the cubby is or what's behind the fascia, so measure that before
moving the box there.

## Motor and the detail scans

Sam added four more scans and about 40 photos the same evening (project
files, `scans/2026-12-05-all/`, kept out of the repo).

**Shinegle motor with its reduction box** (scanned lying on gravel, good
quality, about +-1 cm):

| What | Size |
|---|---|
| Motor can (finned, round) | about 210 to 220 mm across, about 330 mm long |
| Motor and reduction box together | about 530 mm long, 320 mm wide (where the box sticks out sideways), 250 mm tall |
| Phase and sensor wiring | comes out of the far end of the can from the box, on top as scanned |

Leave at least 30 mm round that envelope for cables, movement on its mounts
and air. The scan can't give the mounting bolt pattern or the output shaft
spline: measure those with a tape and calipers.

**Detail scans** (rear under the tray, the seat bay and floor, the front low
down under the bonnet) only came out in patches: dark frame paint, tight
spaces and wiring confuse the phone. They're fine for seeing how things sit,
not for sizes. Use the photos alongside them. What they and the photos show:

- The petrol engine is out. The seat bay is open, about 650 x 650 mm seen
  from above (rough). The stock rear transaxle, its shift linkage and the front
  prop shaft are still in.
- The rear frame under the tray (shocks, hitch, cross members) has room
  between the rails, but the scan is too patchy to size a box from it.
- The front under the bonnet shows the front diff and frame through the
  grille gap. There's no usable size for an aux box there yet.

## Redoing it with a new scan

    pip install trimesh pillow
    python tools/scan/align.py scan.glb teryx_scan.glb --yaw .. --centre .. --shift .. --ground ..
    node tools/scan/render.mjs teryx_scan.glb out/        # side/front/rear/top/dash views

Tune the align numbers until the top view is square and the side view's
axles sit on x = -0.965 and +0.965 with the tyres on the red ground line.
That is good enough for a look. `align.py` only turns the scan about the
upright axis, so it leaves a 3.2 degree lean in: do not measure from it.

## Bodywork drawn from the scan (17 Dec 2026)

The bodywork in `teryx.glb` is now drawn part by part from this scan. The
scan is squared with a rigid turn and shift (`tools/scan/vehicle_square.py`),
every size is measured off it, and each part is drawn clean as its own piece.
The scan mesh itself is never used as geometry. How it works, how to run it
and how it is checked: [tools/model/vehicle/README.md](../tools/model/vehicle/README.md).

    tools/model/vehicle/build_all.sh /path/to/1-whole-teryx.glb
    python3.13 teryx/web/virtual/blender/build_teryx.py

How close it is (drawn surface against the mean of the scan's two sides):
all red panels together 1.7 mm in the middle, 77% of the surface within
5 mm and 97% within 20 mm. Tailgate 93% within 5 mm, bed floor 96%, front
clip 81%, bed sides 64% (the scan's own two sides differ by 7 mm there).
Seen from the front, the nose and guard fronts sit 6 mm from the scan in
the middle (they were 11 mm out before the 18 Dec fix).
The roof, windscreen and cage tubes scan as thick lumps, so those follow
the scan's outline and the photos. Seats were out when the scan was made.
