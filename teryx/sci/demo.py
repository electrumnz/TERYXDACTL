"""A practice capture from a MADE-UP programmer protocol, to try the kit without the Teryx.

The real Shinegle protocol is unknown. This one only looks like what such links usually are:
the handheld asks for a status page about every 100 ms and the controller answers with a
header, the page's values and a sum checksum. It's here so the analyser and its tests have
something with a known answer.
"""

from __future__ import annotations

import random
from pathlib import Path

from . import uart
from .frames import CHANNELS, Capture, save

BAUD = 9600

# (note, seconds, state)
SCRIPT = [
    ("key on, programmer plugged in after 5 s", 3.0, dict(dir=0, pedal=0, sw=0, rpm=0)),
    ("forward", 2.0, dict(dir=1, pedal=0, sw=0, rpm=0)),
    ("throttle half", 3.0, dict(dir=1, pedal=512, sw=1, rpm=1800)),
    ("throttle full", 3.0, dict(dir=1, pedal=1023, sw=1, rpm=4200)),
    ("throttle off", 2.0, dict(dir=1, pedal=0, sw=0, rpm=0)),
    ("reverse", 2.0, dict(dir=2, pedal=0, sw=0, rpm=0)),
]

EXPECTED = {
    "handheld request": "H-3-A5, last byte = sum of bytes 1-1",
    "page 1": "C-8-5A: byte 2 error, byte 3 direction, bytes 4-5 throttle (big endian), byte 6 throttle switch",
    "page 2": "C-9-5A: bytes 2-3 RPM, byte 4 motor temp, byte 5 battery volts, byte 6 motor on",
}


def _cs(d: bytes) -> int:
    return sum(d[1:]) & 0xFF


def request(page: int) -> bytes:
    d = bytes([0xA5, page])
    return d + bytes([_cs(d)])


def reply(page: int, s: dict, volts: int, temp: int) -> bytes:
    if page == 1:
        d = bytes([0x5A, 0x01, 0, s["dir"], s["pedal"] >> 8, s["pedal"] & 0xFF, s["sw"]])
    else:
        d = bytes([0x5A, 0x02, s["rpm"] >> 8, s["rpm"] & 0xFF, temp, volts, 1 if s["rpm"] else 0, 0])
    return d + bytes([_cs(d)])


def make_capture(seed: int = 7, read_baud: int = BAUD) -> Capture:
    """The practice capture. `read_baud` other than 9600 gives what a wrongly set adapter hears."""
    rng = random.Random(seed)
    cap = Capture(meta={"baud": read_baud, "parity": "N", "demo": True,
                        "channels": dict(CHANNELS)})
    t, page = 0.2, 1
    volts = 74
    for note, secs, state in SCRIPT:
        cap.marks.append((t - 0.01, note))
        end = t + secs
        while t < end:
            temp = 31 + int(t / 6)
            v = volts - (2 if state["pedal"] > 600 else 0)
            for ch, data, at in (("H", request(page), t), ("C", reply(page, state, v, temp), t + 0.008)):
                heard = data if read_baud == BAUD else uart.resample([(0.0005, data)], BAUD, read_baud)
                # USB adapters hand bytes over in chunks a millisecond or two apart.
                i = 0
                while i < len(heard):
                    n = rng.randint(1, 4)
                    cap.chunks.append((at + i * 10 / BAUD, ch, heard[i:i + n]))
                    i += n
            page = 2 if page == 1 else 1
            t += 0.1 + rng.uniform(-0.004, 0.004)
    cap.chunks.sort(key=lambda c: c[0])
    return cap


def make_demo(folder: str | Path = "captures/sci-demo") -> Path:
    return save(make_capture(), Path(folder) / "capture.jsonl")
