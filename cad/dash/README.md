# Printed T. rex dash (concept stage, 18 Dec 2026)

A brand-new dash printed on the Bambu H2C to replace the stock plastic one. It
doesn't follow the stock shape. It holds:

- both **Kenwood KFC-2053MRB 8in** speakers in sealed pockets in the outer
  corners, firing back and up at the seats
- the **10.1in screen** in the middle, under a brow that is its sun hood,
  tipped up to the eyes and turned a little to the driver
- the **Pi box** behind the screen, with room kept for the **AI HAT+ 2** later
- a switch strip under the screen and a glovebox spot on the passenger side

It is built in the frame of the rebuilt body model (PR #113,
`dash/web/model/data/teryx-parts.glb`), so every number is checked against the
real cab as scanned. The scan had the stock dash **in**, so the frame, the
brackets and the bolt points behind it are not known yet. That is what Sam's
scan with the dash off fixes (list at the bottom).

```
pip install numpy trimesh manifold3d rtree shapely scipy bpy
python cad/dash/trex_dash.py          # layout, print pieces + checks -> cad/dash/out/ (info.json, piece_*.stl)
python cad/dash/render_concepts.py    # concept renders -> cad/img/dash/
python cad/dash/render_parts.py       # parts sheet -> cad/img/dash/parts_*.jpg
python cad/dash/export_web.py         # phone viewer GLBs -> dash/web/printed-dash/
```

**On the phone:** once merged, the looks spin in 3D at
https://electrumnz.github.io/TERYXDACTL/printed-dash/ (Jaws, Fossil, Armour, Layout; Cab, Driver, Side,
Outside cameras; Car on/off). Flat colours only there: the skin textures are Blender-only.

## Three looks on the same layout

Same shell, same speaker spots, same screen; only the dressing changes. All
original art: no film logos, fonts or props.

| Jaws | Fossil | Armour |
|---|---|---|
| ![](../img/dash/jaws_cab.jpg) | ![](../img/dash/fossil_cab.jpg) | ![](../img/dash/armour_cab.jpg) |
| ![](../img/dash/jaws_driver.jpg) | ![](../img/dash/fossil_driver.jpg) | ![](../img/dash/armour_driver.jpg) |

- **Jaws**: charcoal hide. The outer bays are an open mouth: upper teeth hang
  off the top lip, lower teeth along the bottom, and each speaker sits in a
  red gum ring with teeth round it. Matches the pod heads (charcoal, red,
  bone).
- **Fossil**: sandstone with bone. Rib bones run across each speaker as the
  grille, and a row of vertebrae runs along the top edge.
- **Armour**: black scales, red spikes along the top (none over the screen,
  so the view stays clear), and a grille plate over each speaker with three
  claw slashes cut through it, glowing red behind.

### Photo-real versions (fal.ai, GPT Image 2 edit, 19 Dec)

Each render above went in as the reference image (`cad/dash/fal_concepts.py`, needs `FAL_KEY`), so the
screen, speakers, wheel and cage stay where the layout puts them, and the AI reshaped the dash around them.
They are art, not CAD: the fossil driver view invents an extra grille under the wheel, and the armour
driver view puts a dino badge on the wheel hub that isn't part of the design.

| Jaws | Fossil | Armour |
|---|---|---|
| ![](../img/dash/ai_jaws_cab.jpg) | ![](../img/dash/ai_fossil_cab.jpg) | ![](../img/dash/ai_armour_cab.jpg) |
| ![](../img/dash/ai_jaws_driver.jpg) | ![](../img/dash/ai_fossil_driver.jpg) | ![](../img/dash/ai_armour_driver.jpg) |

The plain renders are rough 3D blocks to show the layout and the idea. Once a look
is picked it gets properly sculpted.

## Armour, the pick (Sam, 19 Dec)

Black and red only, straight off the AMS, no paint. `python cad/dash/armour.py` (after `trex_dash.py`) writes the bolt-on parts to `out/armour_*.stl` and `out/armour.json`.

![corner](../img/dash/armour_corner.jpg)

| Part | Colour | Prints | What it is |
|---|---|---|---|
| `spikes_L0/L1/R0/R1` | red | 4, ~60-120 g | rail (44 x 7 mm) with 5-6 curved teeth each, 3 M4 holes into the top deck. Heights 19-61 mm, big next to small, odd short one, uneven gaps, each leans a bit differently (seeded, so it rebuilds the same). None over the screen. |
| `grille_plate_*` | black | 2, ~105 g | dome that follows the Kenwood's own grille 3 mm in front of it, 4 mm thick, hex holes over the cone (71% open) and three claw slashes. Prints dome up. 4 M4 button heads. Red speaker cloth glued behind it so the slashes show red. |
| `grille_rim_*` | red | 2, ~80 g | hollow 3 mm ring from the plate back to the skin, 4 bosses for M4 inserts. Plate and rim are trimmed to the dash edge and under the hood over the speaker. |

Checks (in `armour.json`): teeth tips stay 64+ mm under the line from your eye to the front of the bonnet (eye height is a GUESS: 1620 mm off the ground, hip + 760), 100+ mm off the windscreen, 35 mm off the cowl. Grilles don't touch the speakers. Grille dome is 2 mm into the rough leg guess: check with the real knee measurements.

Photo-real versions (fal, from the renders): `../img/dash/ai_armour_cab.jpg`, `ai_armour_driver.jpg`.

## Layout and what it checks

![layout](../img/dash/layout_cab.jpg)
![layout](../img/dash/layout_front34.jpg)

Blue = sealed air behind each speaker, green = Pi box + AI HAT room, orange =
rough legs (hip, knee, ankle, both legs, both seats).

From `out/info.json` (this run):

| Check | Result |
|---|---|
| Driver speaker tub | **9.6 L** of air less the speaker's back (4 mm walls, 12 mm baffle), shaped round the steering column and the Aqua EPS column and motor. Bracing takes ~3%, wadding gives about that back |
| Passenger speaker tub | **10.7 L** |
| Speaker aim | 18 deg up, 9 deg in, face centre 935 mm up, 458 mm out from the middle |
| Speaker outline vs its tub | passenger 5 cm3 (touching), driver 77 cm3: the magnet runs into the wall that dodges the EPS motor. The motor's spot in the model is a guess: the real column position (scan) decides, and the driver speaker may move up 20-30 mm |
| Steering wheel | 119 mm clear. From the driver's seat the left speaker sits behind the lower half of the wheel (see the driver views); the sound gets through the open wheel fine, but it is mostly hidden from the driver |
| Windscreen lower bar / glass | 22 mm / 122 mm clear |
| Cowl strip | butts it (2.6 mm overlap: the joint is a rubber seal line, set from the scan) |
| Bonnet (front clip) | 2 mm clear at the firewall line (guess) |
| Cage side tubes | 7 mm clear each side (room for a rubber strip) |
| Rough legs | 15 mm clear of the dash, 6 mm clear of the speaker grilles. Rough legs, so this needs Sam sitting in it with a tape |
| Pi box + AI HAT room (200 x 170 x 160) | fits, 4 mm to the firewall line |
| Control box (model spot) | inside the new dash's driver corner. It was only parked there in the model: it moves under the bonnet or into the aux box |

The steering column, the EPS column and its motor pass **through** the dash,
just like the stock one. The pockets are cut round them.

## Print parts (overnight pass, 18-19 Dec)

![parts](../img/dash/parts_seats.jpg)
![parts](../img/dash/parts_firewall.jpg)

**16 prints, all checked to fit the H2C** (300 x 320 x 325, both nozzles, turned every 15 deg to find a way):

| Piece | Size (mm) | ASA (g) |
|---|---|---|
| face 0 / 5 (outer corners, speaker opening) | 281 x 302 x 320 | 772 each |
| face 1 / 4 (inner cheeks) | 222 x 287 x 320 | 533 each |
| face 2 / 3 (screen brow halves, with the screen panel) | 239-261 x ~300 x 320 | 535 / 505 |
| top 0-5 (top deck) | up to 200 x 227 x 247 | 283-398 each |
| speaker tub, lower half (x2) | 191 x 213 x 238 | 1086 / 891 |
| speaker tub, upper half (x2) | 176 x 213 x 223 | 662 / 653 |

About **9.1 kg of ASA** in all: 5.8 kg of skin (3 mm walls + 10% for ribs) and 3.3 kg of
speaker tubs (4 mm walls, solid, which is what you want round a speaker). The outer corners use the
full 320 of the bed, so they may get one more cut once the real shape is in. Teeth, ribs, spikes and
grille plates come on top of this once a look is picked.

How it goes together:

- **Skin**: six bays across the car (cut at the cheek seams and the brow edges, all on style lines)
  and a face/top split at 1060 mm. Every cut has a 4 mm lip on each side, 13 mm deep, bolted back
  to back: **49 x M5 bolts + nyloc nuts and 44 x 4 mm pins**, taking turns every 40 mm. The back is
  open against the firewall (20 mm return all round) so the loom and the Pi box can be reached.
- **Speaker tubs**: sealed boxes that sit inside the corner pieces. 12 mm baffle with the 185 mm
  cut-out and **6 x M4 heat-set inserts on the 202 mm circle** for the speaker, 4 x M5 inserts to
  bolt the tub to the skin from behind, M12 gland at the bottom for the lead. Too tall for the bed,
  so each tub is cut level through the speaker centre with an inner lip, 9 x M4 inserts, and a TPU
  gasket (or a bead of sealant) between the halves. A speaker comes out from the front without
  pulling the dash.
- **Screen**: a recess round the bezel, then a flat 4 mm panel with the listing's 217 x 135 cut-out
  for the screen's own clips to clamp, like the stock-style panel in `cad/parts/dash_panel.scad`. The
  screen is 2.8 kg, so its VESA back plate (`cad/parts/back_plate.scad`) takes the weight onto the
  backbone, and the Pi box bolts to that plate as before, inside the 200 x 170 x 160 room that keeps
  space for the AI HAT+ 2.
- **Backbone**: still to place. A 25 x 25 aluminium bar across the car can't go straight through:
  the speaker tubs fill the corners and the screen + Pi fill the middle. Once the scan shows the stock
  mount points, the plan is short aluminium brackets from those points to the skin's open back
  return and the tub bolts, plus clamps at each end onto the cage (no drilling).
- **Materials**: ASA for everything, TPU for gaskets and seals. No PLA.

### Split at a glance

![split](../img/dash/split_cab.jpg)

## What Sam needs to scan and measure with the dash off

Scan (Scaniverse like before, slow passes, good light):

1. **The whole bare dash area** from both seats: cage A-pillars down to the
   floor, firewall, cowl under the windscreen, steering column, pedals and
   the loom. Tape a **steel rule or a sheet of A4** flat on the firewall and
   one on the cowl so the scan has a true scale (the old scans had none).
2. **Close scans of every dash mounting point** (bracket, captive nut or
   hole), with the rule in shot.

Measure with a tape (mm) and photo each with the tape in shot:

3. Every dash fixing: bolt size and thread, and its distance from (a) the
   centre of the nearest cage tube at the dash corner and (b) the floor.
4. Inside width between the cage tubes at the stock dash top height and at
   knee height. Tube diameter at the dash corners.
5. Firewall to the front edge of each seat, at dash-top height and at knee
   height, middle and both sides.
6. How the dash top meets the cowl / windscreen bottom (clips, seal, gap).
7. **After the Aqua column is in**: where the column passes the dash line
   (height, distance from the left cage tube), its angle, the column bracket
   bolts, and the wheel centre.
8. Pedals: throttle, brake, park brake pedal and its switch (height, side
   position, distance from the firewall).
9. **Knee room**: sit in each seat as you drive (and the tallest person who
   rides), measure from the front of each knee and shin to where the stock
   dash face was, and the height of the top of each knee off the floor.
10. What lives behind the stock dash and must stay or move: loom runs, fuses,
    relays, the old gauge plug, key switch, any 12 V socket, vents.

Things only Sam can pick:

- Which look (or a mix: e.g. Jaws mouths with the Armour spikes).
- Keep a key switch on the dash, or PIN lock only?
- Glovebox on the passenger side: yes or no?

## Guesses still in the numbers

All in the GUESSES block at the top of `trex_dash.py`, plus:

- firewall line x 610 mm, dash bottom edge 740 mm, cowl joint (2.6 mm overlap)
- leg zones (hip, knee, ankle) for both seats
- where the Aqua EPS column and motor end up (they're the model's guess)
- screen bezel thickness 6 mm and panel thickness 4 mm (the clips' range isn't in the listing)
- M5 heat-set insert hole 6.4 mm (check the packet in Sam's insert kit)
- speaker Thiele-Small numbers (Kenwood don't publish them), so ~10 L is a target, not a tuned number
