# Listening to the SG1810 programmer link (SCI serial)

This is step 1 of the plan in
[`shinegle-sg1810-programmer.md`](shinegle-sg1810-programmer.md#leaving-the-pi-on-j3-instead-of-the-programmer):
record what the handheld and the controller say to each other, without changing
anything, so we learn the baud rate, the message layout, and where each live
value sits. **Nothing in this kit can send to the controller.** The adapters
only have their RX pin connected, and the software opens the ports read-only
(`teryx/sci/capture.py`, `ListenPort` has no write).

## What we know so far

| Item | Value | Source |
|---|---|---|
| Programmer cores | J1-25 +12 V, J1-28 controller Tx, J1-29 controller Rx, J1-7 ground | SG12X2 manual, Fig. 2 |
| J1 plug | AMP35, mating plug TE 776164-1 | SG12X2 manual, p6 |
| Where the handheld plugs in | J3, 6-pin 5557-6P (probably the same 4 signals) | SG1810 manual, **TBC** |
| Handheld's USB-A plug | Not USB. Windows sees a failed device (code 43, VID 0000 PID 0002) | Tried 2026-12-19 |
| Baud rate, logic level, framing, message layout | **Unknown**, this kit finds them | |
| CAN | Optional on SG12X2; not known if Sam's has it | SG12X2 manual |

## What you need

* **Two USB to TTL serial adapters** with a 3.3 V / 5 V jumper, FT232RL type
  (about $10 each). One listens to each direction. One adapter is enough to start:
  it hears the controller's side.
* A **laptop on battery**, not on its charger, so there's no path from the
  laptop's mains earth into the vehicle.
* A multimeter, and a way to tap the 4 cores without cutting them: back-probe
  pins in the plug, or a short Y lead.
* Stands under the driven wheels for the throttle steps.

## 1. Meter the lines first (key on, nothing else connected)

Measure each core to J1-7 (ground):

| Core | Expect |
|---|---|
| J1-25 | about +12 V. **Never connect this to an adapter, the Pi or the Pico.** |
| J1-28 (controller Tx) | idles steady at 3.3 V or 5 V |
| J1-29 (controller Rx) | idles at 3.3 V or 5 V once the handheld is plugged in |

* 3.3 V or 5 V: set the adapter's jumper to match.
* Near 12 V, or it swings below 0 V: it's RS-232 or similar, **not** TTL. Stop
  and send the readings; it needs a different adapter.

## 2. Wire listen-only

| Adapter A (controller side) | Adapter B (handheld side) |
|---|---|
| GND to J1-7 | GND to J1-7 |
| RX to J1-28 | RX to J1-29 |
| TX **not connected** | TX **not connected** |
| VCC **not connected** | VCC **not connected** |

The handheld stays plugged in as normal: we only listen alongside it. Plug the
adapters into the laptop and find their ports (Device Manager, "Ports (COM &
LPT)"), e.g. COM5 and COM6.

## 3. Set up the laptop

```bash
git clone https://github.com/electrumnz/TERYXDACTL.git
cd TERYXDACTL
python -m venv .venv
# Windows: .venv\Scripts\activate     Mac/Linux: source .venv/bin/activate
pip install -e .
```

Practise first, no Teryx needed:

```bash
python -m teryx sci demo
python -m teryx sci analyse captures/sci-demo/capture.jsonl
```

That makes a capture from a **made-up** protocol and writes
`captures/sci-demo/capture.md`, so you can see what a good report looks like.

## 4. Find the baud rate (Mode B)

Get the handheld showing live status (Mode B, from the SG1810 manual): handheld
unplugged, key on, wait 5 s, plug the handheld in, wait 5 s.

```bash
python -m teryx sci baud --controller COM5 --handheld COM6
```

It listens 2 s at each common rate and scores each one. At the wrong rate the
messages come out garbled and at varying lengths; at the right rate messages
that start the same are all the same length, and checksums check. It prints the
best guess and the command for the next step. If nothing scores well, try
`--parity E`.

## 5. Record, one thing at a time

```bash
python -m teryx sci record --baud 9600 --controller COM5 --handheld COM6 --out captures/sci/modeb.jsonl
```

(Use the rate step 4 found.) While it records, type a short note and press
Enter each time you change something, then hold it for 3 seconds:

1. `idle` (neutral, foot off)
2. `forward`
3. `throttle quarter`, `throttle half`, `throttle full` (wheels off the ground)
4. `throttle off`
5. `reverse`
6. `page 2` when you flip the handheld to its second status page
7. Note what the handheld screen shows too, e.g. `volts 74 rpm 1800`

Empty line to stop.

Optional, **Mode A** (parameter screens): handheld plugged in *before* key-on,
then key on and scroll through the pages with ▲ ▼ PgUp PgDn, noting each page.
**Don't press + or −, and never press Enter**: Enter then Enter again writes a
parameter. Record it to `captures/sci/modea.jsonl`.

## 6. Analyse

```bash
python -m teryx sci analyse captures/sci/modeb.jsonl
```

It writes `captures/sci/modeb.md`: each kind of message, which bytes never
change, which bytes move with which note, whether the last byte is a checksum,
and whether the controller only answers when asked. Send that file and the
`.jsonl` and we'll turn it into the decoder.

## Later: the Pi in the Teryx

Project rule: no plug-in USB on the Pi in the vehicle. So the Pi end is the
Pi's own UART pins through Sam's shifter boards. **GPIO 14/15 (UART0) is
already taken by the 4G modem** (`config/wiring.yaml`), so the proposal is
**UART4 on GPIO 12 (TX, pin 32) and GPIO 13 (RX, pin 33)**, enabled with
`dtoverlay=uart4-pi5` (it appears as `/dev/ttyAMA4`). Nothing else in
`wiring.yaml` uses GPIO 12/13. Not added to `wiring.yaml` yet: it waits on the
voltage reading and on the choice between the Pi and the Pico control box (the
programmer doc leans to the Pico, behind an isolator).

Before anything on the Teryx side ever transmits:

* It must stay quiet at key-on, or the controller starts in parameter mode.
* It only ever sends the exact Mode B request recorded from the handheld.
* Sam OKs it first.
