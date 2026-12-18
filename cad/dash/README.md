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
python cad/dash/trex_dash.py          # layout + checks -> cad/dash/out/info.json (+ STLs)
python cad/dash/render_concepts.py    # concept renders -> cad/img/dash/
```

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

These renders are rough 3D blocks to show the layout and the idea. Once a look
is picked it gets properly sculpted (and Higgsfield can dress it up as a
photo-real concept when there are credits again: the account has under 1
credit right now).

## Layout and what it checks

![layout](../img/dash/layout_cab.jpg)
![layout](../img/dash/layout_front34.jpg)

Blue = sealed air behind each speaker, green = Pi box + AI HAT room, orange =
rough legs (hip, knee, ankle, both legs, both seats).

From `out/info.json` (this run):

| Check | Result |
|---|---|
| Driver speaker pocket | **10.7 L** net (13.2 L gross, less 8% for ribs and wadding), kept clear of the steering column and the Aqua EPS column and motor |
| Passenger speaker pocket | **11.8 L** net (14.3 L gross) |
| Speaker aim | 18 deg up, 9 deg in, face centre 935 mm up, 458 mm out from the middle |
| Speaker outline vs its pocket | passenger 0, driver 26 cm3 within 10 mm of the EPS motor (the motor's place is itself a guess) |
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

## Part split for the H2C

![split](../img/dash/split_cab.jpg)

Six bays across the car, cut at the style lines (the cheek seams beside the
speakers and the edges of the screen brow), each split into a **face** piece
and a **top deck** piece at 1060 mm. All 12 pieces fit 300 x 320 x 325 (both
nozzles, so the AMS colours work), checked by turning each piece every 15 deg:

| Piece | Size (mm) | ASA (g) |
|---|---|---|
| face 0 / 5 (outer corners, speaker) | 281 x 302 x 320 | 809 each |
| face 1 / 4 (inner cheeks) | 222 x 287 x 320 | 516 each |
| face 2 / 3 (screen brow halves) | 238-261 x ~300 x 320 | 527 / 573 |
| top 0-5 | up to 200 x 227 x 247 | 208-317 each |

About **5.4 kg of ASA** for the skin (3 mm walls + 15% for ribs and bosses),
plus the two speaker tubs and the bolt-on teeth/ribs/spikes. The outer
corners use the whole 320 of the bed, so they may get one more cut once the
real shape is in.

How it goes together (plan):

- **Backbone**: one aluminium cross-car bar (25 x 25 box, same stock as the
  Pi heat bridge) bolted to the stock dash mounting points. Every printed
  piece bolts to it. A 1.15 m printed beam on its own would sag in the sun.
- **Joints**: 12 mm flanges inside every cut, M5 heat-set inserts about every
  80 mm, two pins per joint to line it up, seams hidden under the teeth row,
  the brow edge and the cheek seams.
- **Speaker pockets**: sealed tubs printed on their own, 12 mm baffle with
  the 185 mm cut-out and 6 x M4 inserts on the 202 mm circle, TPU gasket,
  wadding inside. They bolt into the corner pieces from behind, so a speaker
  can come out without pulling the dash.
- **Dressing** (teeth, ribs, spikes, grille plates): separate multi-colour
  prints (bone, red, charcoal) that screw on from behind.
- **Materials**: ASA for everything that sees sun, TPU for seals. No PLA.
- **AI HAT+ 2**: the Pi box room behind the screen is sized for the HAT stack
  and its cooler; the screen brow piece unbolts for access.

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
