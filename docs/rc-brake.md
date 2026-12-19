# RC brake puller

How the Teryx brakes in RC mode (reversing the jet ski trailer at the beach or a
ramp). The RC box won't arm without it ([`rc-beach-launch.md`](rc-beach-launch.md)
section 6, `brake_ok` in [`teryx/rc_mode.py`](../teryx/rc_mode.py)).

**Pick: a Progressive Automations PA-ST1 fast actuator (IP66, 12 V, 4 in stroke)
up front, pulling the brake pedal arm with a stainless cable through a 2:1 pulley
block.** About NZ$560 plus shipping, and about NZ$85 of cable, pulleys and small
bits.

## 1. How it works

```
 RC box Pico ── BTS7960 10 ── PA-ST1 actuator (front, IP66)
     │              ▲               │
     │      12 V via main Pico      │ rod
     │      relay 2 (RC permit)     ▼
     │                         moving pulley ── cable ── brake pedal arm
     │                         (2:1 block)          (snap shackle here)
     └── ADS1115 A3 ── AS5600 on the pedal pivot
```

- **Regen does most of the slowing.** Pull the stick back and the RC box cuts
  drive, so the Shinegle's own regen slows you. The puller is for stopping
  properly, holding on a wet ramp, and every "stop" in `rc_mode.py` (link lost,
  dead-man let go, water probe, wheelspin).
- **It only ever pulls.** The cable can pull the pedal down but can't hold it
  up. Your foot can always push the pedal further, the cable just goes slack.
  Retracted, the cable is slack and the pedal works exactly as stock. That's the
  "fails back to the normal pedal" part. The hydraulics aren't touched.
- **Two Picos have to agree.** The actuator only gets 12 V through the main
  Pico's relay 2, which the main Pico only closes while it's sending the RC
  permit. So a stuck RC box can't pull the brake while you're driving normally.
- **It holds with no power.** The PA-ST1 is rated 1000 N static, so if anything
  dies while it's holding the Teryx on a ramp, it stays held. (Bench check: make
  sure it really doesn't back-drive.)
- **Quick release:** a snap shackle where the cable meets the pedal. If it ever
  jams with the brake on, pull the shackle pin and the pedal is yours again.

## 2. Pedal force: our guess, please measure it

We haven't measured the Teryx pedal, so these are guesses:

| | Guess | Why |
|---|---|---|
| Force at the pedal pad for a hard stop | **300 N** (about 30 kg on scales) | Car studies aim for no more than about 400 N for near-full braking ([Mortimer 1974, via TRID](https://trid.trb.org/View/26393)). An unboosted UTV pedal is probably near that, and at 3 km/h we don't need full braking |
| Force to hold the Teryx + trailer on a ramp | less than that | Guess |
| Pedal travel from rest to hard | **about 50 mm** at the pad | Guess |
| Where the brake light comes on | **about 15 %** of that travel | Guess |

**Sam, can you measure it?** Bathroom scales on a bit of wood against the pedal
pad, push with your hand (or foot) until the brakes are properly hard, read the
kg. Also measure how far the pad moves (ruler against the floor) from rest to
where the brake light comes on, and to hard. Three numbers: **kg, mm to the brake
light, mm to hard.**

If it's over about 34 kg (340 N) we either let the firmware pull harder (relay 2
is the limit, see section 5) or go to the bigger actuator in section 3.

## 3. What we looked at

What we needed: at least about 300 N at the pedal, at least about 50 mm/s (so
full brake in under a second), position feedback somewhere, splash and salt
proof, 12 V, no USB, and it must never stop the foot working.

| Option | Force | Speed | Water | Price | Verdict |
|---|---|---|---|---|---|
| **PA-ST1, 4 in, 12 V** ([PA](https://www.progressiveautomations.com/products/PA-ST1)) | 249 N (56 lbf), 1000 N static | 120 mm/s (4.72 in/s) at full load, 150 no load | IP66 | US$251-264 | **Picked.** With a 2:1 pulley: about 500 N and 60 mm/s at the pedal. 9.5 A full load, built-in end limits, 15 % duty (fine: it moves for a second then holds with no current). No feedback, so the pedal gets its own sensor |
| Thomson Electrak HD12B017 ([Thomson datasheet](https://s3.amazonaws.com/www.motionusa.com/nook/2026/HD_Actuators.pdf)) | 1700 N | 58 mm/s at full load | IP66 moving, IP67/IP69K still, 500 h salt spray | about US$770-1,070 ([MROSupply](https://www.mrosupply.com/linear-motion/96710454_hd12b026-0100lxp2mms_thomson-linear/)) | The "if the pedal is heavy" option. Built like a tank and has a pot output (LXP), but 6.5 kg, about 300 mm long at the shortest, and can't be PWM'd (Thomson says not to) |
| Kar-Tech CAN actuator ([AutonomouStuff](https://platformselect.autonomoustuff.com/product/kar-tech-can-actuator/)) | 400 N (90 lbf) moving, 1330 N static | not published | IP67 | not published | Made for self-driving brake pedals and has a clutch so the pedal is free with power off. But it talks J1939 at 250 kbit/s (our bus is 500k), no price or speed published, likely over US$1,000 |
| PA-14P with pot ([PA](https://www.progressiveautomations.ca/products/linear-actuator-with-potentiometer)) | 156 N (35 lbf) | 35 mm/s at full load | IP54 | cheap | Too weak and not splash proof |
| ASMC-04B big servo ([listing](https://funduinoshop.com/en/electronic-modules/electric-motors-and-accessories/servo-motors/high-power-servo-asmc-04b-180kgcm)) | 90 kg.cm at 12 V | 1 s per 60° at 12 V | none | cheap | Too slow at 12 V, not sealed, no position out |
| Cheap AliExpress feedback actuators (earlier research, [`power-steering-rc.md`](power-steering-rc.md)) | 600 N | 27 mm/s | varies | cheap | Too slow. The fast ones (160 mm/s) were 48 V only |

Student self-driving go-kart teams mostly used a linear actuator on the pedal
too, sized around 300-400 N ([UCSD reports](https://docs.google.com/document/d/1505eg_IGlT-naYny8VqbZNw5983L8n6t/export?format=pdf)).

## 4. Fitting it (to work out on the Teryx)

- **Where:** up front, in line with the pedal arm, so the cable runs forward
  through the firewall with as few bends as possible. 427 mm pin to pin
  retracted, 529 mm out, 2.1 kg. Keep it clear of the master cylinder.
- **2:1 block:** cable A runs from a fixed anchor on the frame, round a moving
  pulley, to the actuator rod end. Cable B runs from that moving pulley's axle to
  the pedal arm (via a fixed pulley if it needs to turn a corner). The pedal gets
  twice the actuator's pull and half its travel (100 mm stroke → 50 mm at the
  pedal).
- **At the pedal:** a printed or steel clamp on the pedal arm just under the pad,
  with the snap shackle. The cable must not rub the floor or catch your boot.
- **Slack:** a few mm when retracted, so the pedal is free in normal driving.
  When RC arms, the self-test finds the bite point anyway.
- **Pedal sensor:** AS5600 board 1-2 mm off a magnet in a printed cap on the
  pedal pivot bolt. Set its analogue output so pedal up reads about 20 % and the
  floor about 80 %, so a broken wire (0 V or 5 V) is spotted as a fault.

## 5. The rules (teryx/rc_brake.py)

The rules are in [`teryx/rc_brake.py`](../teryx/rc_brake.py) and tested in
[`tests/test_rc_brake.py`](../tests/test_rc_brake.py). The RC box firmware has to
do the same.

- **Self-test every time RC is switched on:** pull to the "hard" mark, check the
  pedal sensor moved and the stock brake light switch came on (the main Pico
  reads it, `in.brake`), then let go and check the pedal's back up and the light
  is off. Each half has 1.5 s. Fail = no RC (`brake_ok` false).
- **Follows the request:** `Out.brake` 0..1 from `rc_mode.py` maps from the bite
  point to the hard mark. 0 lets it right off, never holds the pedal down.
- **Force limit:** the actuator draws about 1.8 A free and 9.5 A at full force,
  so current is a rough force gauge. It stops pulling at **7 A** (relay 2 keeps
  loads under about 7 A), which is about 170 N at the actuator, **about 340 N at
  the pedal**. It remembers where it hit the limit, since the screw holds with no
  current.
- **Faults** (RC stops, actuator holds where it is, re-arm needed): pedal
  sensor reading lost or out of range, over 9 A for 0.3 s (jammed), pulling for
  1 s with the pedal not moving (cable off or snapped), self-test failed.
- **Handing back:** when RC is switched off it pulls right back to its end stop,
  and the Teryx isn't handed back until the pedal is up and the brake light is
  off. Then relay 2 opens.
- **Never fights your foot:** if the pedal is further down than it wants, it
  just lets the cable go slack.

## 6. Wiring

In [`config/wiring.yaml`](../config/wiring.yaml) (RC sheet), wires RC34-RC46,
G62 and L20:

| From | To | What |
|---|---|---|
| Fuse block feed stud, 10 A inline fuse | Relay 2 COM | 1.5 mm² |
| Relay 2 NO | BTS7960 10 B+ | `rc.brake_power` from the main Pico (MCP1 A1). Not in the firmware yet |
| BTS7960 10 M+ / M- | Actuator | 1.5 mm², M+ positive = pull |
| RC Pico GP11 / GP12 / GP13 | BTS10 RPWM (pull) / LPWM (release) / EN | 10k from EN to ground |
| BTS10 IS | RC Pico GP26 (ADC0) | Current, about 1.1 V at 9.5 A |
| AS5600 OUT | RC ADS1115 A3 | Screened lead from the pedal |

The sim (`/rig/`) has the actuator on BTS7960 10 like the diff and 4WD ones. It
sits still for now, since there's no RC box firmware yet.

## 7. What's still a guess

- Pedal force, travel and bite point (section 2). The settings `contact` and
  `full` in `rc_brake.py` change once Sam measures them.
- Shipping cost from Progressive Automations to NZ, and the exchange rate
  (1 US$ ≈ 1.85 NZ$ in mid December 2026).
- Whether the PA-ST1 back-drives under a 300 N pull with no power (it shouldn't).
- Where it fits up front, and the cable path through the firewall.
- BTS7960 IS volts per amp on our boards (check against a meter on the bench).
- A full power loss while moving still means the Teryx coasts with drive cut. A
  spring-applied brake would fix that but isn't in this design.
