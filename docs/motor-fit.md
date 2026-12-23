# Fitting the motor: the parts model and fit check

Made by `python -m teryx model` from `config/teryx-model.yaml`. Don't edit this file by hand:
change the YAML (put real measurements in it as they come) and run the command again.
The Blender model (`teryx/web/virtual/blender/build_parts.py`) and the /model/ viewer read the
same numbers, so the motor sits in the same place everywhere.

## The Blender model

`python teryx/web/virtual/blender/build_parts.py --blend teryx-parts.blend` (needs `pip install
bpy==5.2.4`) builds the Teryx as about 100 separate parts: frame, arms, knuckles, shocks and
springs, wheels, half shafts, diffs, prop shafts, the motor unit and its mount, the bodywork
(one piece per material), the tray on its hinge, and our parts (pack, controller, Pi box,
control box, screen, winch, EPS column, actuators, lights). Each has a `layer` property and,
for our parts, `mass_kg` and a note. Three animations: **Articulate** (each corner through its
full travel, diagonal twist then all up and down), **Steer** (lock to lock) and **Tray**. The
suspension moves on its real pivots, solved from the hard points, not just slid up and down.
It also writes `dash/web/model/data/teryx-parts.glb` for the [3D model page](https://electrumnz.github.io/TERYXDACTL/model/).
With `--scan` and `--motor-scan` it adds Sam's scans as see-through ghosts to the .blend only
(`tools/scan/motor_square.py` squares the motor scan up in the motor's own frame without bending it). The drawn motor
matches its scan to within 5 mm over about nine tenths of the faces you can see, and every mount hole sits on the scan's hole.

## What the motor unit is

Measured off Sam's scan of it (5 Dec 2026), squared up without bending it, and checked against the photos:

- Finned AC motor can about 197 mm across and 262 mm long, with a round end bell 209 mm across.
- Reduction box on one end, about 106 mm thick at the output and about 350 mm long, with the **output shaft parallel to the motor, 160 mm to one side, at the same height**.
- The output has a splined bore on **both faces** of the box (one beside the motor, one on the
  far face). So it can drive forwards and backwards at once, like a transfer case. That's how it
  fits a Teryx: rear face to the rear final drive, front face to the front prop shaft.
- Whole unit about 530 x 320 x 250 mm, about 40 kg (Shinegle listing).
- **Still to find out** (none of this shows in a scan): the spline size and count in the bores,
  the bolt holes on the feet, and the ratio. Turn the output one turn by hand and count the
  motor turns. Also check whether both outputs turn the same way at the same speed (a straight
  through shaft) or opposite ways (a diff inside).

## Best place for it

**Motor towards the back, on the driver side (left), rolled up 26.5 deg**, output shaft on the centre line, 424 mm off the ground, rear face of the box at x = -0.191 m.

| Check | Result | OK? |
|---|---|---|
| Motor unit clearance to the bay | 10 mm (gearbox to skid plate (top face)) | yes |
| Prop shaft gap to the motor can | 35 mm | yes |
| Rear shaft angle at the output knuckle | 2.2 deg | yes |
| Front shaft angle at the output knuckle | 4.2 deg | yes |
| Motor over mount beams A and B | 11 mm of air | yes |
| Lowest point of the motor unit | 315 mm off the ground | yes |
| Front CV angles (inner / outer), full travel + lock | 16.8 / 35.3 deg | yes |
| Rear CV angles (inner / outer), full travel | 16.3 / 16.9 deg | yes |
| Custom rear shaft, knuckle at the output to the rear final's input | 553 mm between joint centres | |
| Custom front shaft, knuckle at the output to the front final's input | 877 mm between joint centres | |

Both outputs are splined bores, so both shafts need a male spline at the box end to match it,
and a yoke or spline at the other end to match the Kawasaki parts. A driveline shop can make
those once the splines are measured.

### Every way round we tried

For each one the script slides the unit along the bay and up and down to find its best spot.
Left and right come out the same while the bay is drawn the same both sides, so each is shown once.
The box can only sit feet down one way round for each end: motor on the right if it points
forward, on the left if it points back. The mirror image means the box upside down (check
the breather and drain plug before doing that).

| Option | Fits? | Clearance | Shaft gap to can | Shaft angle rear / front | Lowest point |
|---|---|---|---|---|---|
| motor towards the back, on the driver side (left), rolled up 26.5 deg | yes | 10 mm | 35 mm | 2.2 / 4.2 deg | 315 mm |
| motor towards the front, on the passenger side (right), rolled up 40 deg | yes | 10 mm | 39 mm | 3.4 / 3.4 deg | 315 mm |
| motor towards the back, on the passenger side (right), rolled up 40 deg | yes | 10 mm | 12 mm | 3.3 / 3.4 deg | 315 mm |
| motor towards the back, on the passenger side (right), rolled up 20 deg | yes | 17 mm | 20 mm | 1.4 / 3.7 deg | 331 mm |
| motor towards the front, on the passenger side (right), rolled up 20 deg | yes | 10 mm | 39 mm | 1.5 / 3.7 deg | 331 mm |
| motor towards the front, on the passenger side (right) | yes | 25 mm | 39 mm | 6.9 / 7.0 deg | 383 mm |
| motor towards the back, on the passenger side (right) | yes | 21 mm | 39 mm | 7.1 / 7.0 deg | 383 mm |

## Suspension and half shafts

Both ends are double wishbones. The diffs are bolted to the frame, so the prop shafts don't move
with the suspension; only the half shafts do.

| | Front | Rear |
|---|---|---|
| Wheel travel | 190 mm | 190 mm |
|   of which bump | 86 mm | 86 mm |
|   of which droop | 104 mm | 104 mm |
| Shock motion ratio | 0.67 | 0.68 |
| Sprung mass per corner | 126 kg | 180 kg |
| Spring rate it needs | 24.8 N/mm | 41.4 N/mm |
| Static sag | 110 mm | 91 mm |
| Worst CV angle, inner / outer | 16.8 / 35.3 deg (full travel and full lock) | 16.3 / 16.9 deg |

Weight with the motor where it's placed above and two people aboard: 715 kg, 41% on the front. Centre of gravity 705 mm up.

## Gearing

Rear final drive 4.375:1 (Kawasaki). Shinegle sells the reduction box from 6:1 to 12:1 and we
don't know which this one is (the YAML guesses 10:1). Speeds at 6000 rpm (top) and 3000 rpm (rated):

| Box ratio | Overall | Top speed | Speed at rated rpm | Pull at the tyres (peak) |
|---|---|---|---|---|
| 6:1 | 26.25:1 | 27.4 km/h | 13.7 km/h | 8717 N |
| 8:1 | 35.0:1 | 20.6 km/h | 10.3 km/h | 11623 N |
| 10:1 | 43.75:1 | 16.4 km/h | 8.2 km/h | 14528 N |
| 12:1 | 52.5:1 | 13.7 km/h | 6.9 km/h | 17434 N |

## Guesses to measure

These set where the motor goes. Measure them on the Teryx, put them in `config/teryx-model.yaml`,
run `python -m teryx model`, and the fit, the Blender model and the viewer all update.

1. **Rear final input**: how high its centre is, and left/right of centre (now
   [-0.84, 0.445, 0.0]). The shafts are custom-made, so its place along the
   vehicle only sets the shaft length.
2. **Front final input**: same (now [0.84, 0.36, 0.0]). Do both inputs
   point level, straight along the vehicle?
3. **Frame rails in the bay**: size and position of the lower rails and the cross members at the
   front and back of the seat bay, and the skid plate height.
4. **Seat bases**: how low they sit over the bay.
5. **Motor unit**: spline size, foot bolt holes, ratio (see above).
6. Suspension pick-up points are drawn to match the wheels and body in the scan, not measured.

## Sources

- Teryx 750 FI 4x4 service manual: final reduction 4.375 (35/8), transmission high 3.549, low
  5.536, primary 3.200 to 0.721. [lenmoto copy](https://files.lenmoto.ru/manuals/documents/1/3/14/144.pdf)
- Spec sheet (wheelbase, tracks, tyres, ground clearance, double A-arms):
  [totalmotorcycle](https://www.totalmotorcycle.com/ATV-Quad/2013ATVmodels/2013-Kawasaki-Teryx750FI4x4)
- Shinegle 7.5 kW 72 V AC motor (about 40 kg, 120 Nm peak, 3000/6000 rpm) and its 6:1 to 12:1
  boxes: [Alibaba listing](https://www.alibaba.com/product-detail/SHINEGLE-7-5KW-72V-AC-Motor_1600084919810.html),
  [E Smart Way](https://e-smartway.com/products/shinegle-15kw-96v-72v-60v-ac-motors-electric-motor-controller-axle-gearbox-vw-beetle-electric-conversion-kit-for-boat-utv-electric-vehicle)
- Motor unit and bay sizes: Sam's scans and photos, 5 Dec 2026 (not in the repo).
