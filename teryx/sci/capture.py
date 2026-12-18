"""Listen to the SCI link through USB serial adapters, never sending a byte.

`ListenPort` wraps a pyserial port and exposes only reading, so no code path here can transmit.
The guide also says to leave each adapter's TX pin unconnected, so it can't physically either.
"""

from __future__ import annotations

import sys
import threading
import time
from collections import Counter

from . import BAUDS
from .frames import CHANNELS, Capture, save


class ListenPort:
    """A serial port that can only be read. There is deliberately no write()."""

    def __init__(self, port: str, baud: int, parity: str = "N", opener=None):
        if opener is None:
            import serial
            par = {"N": serial.PARITY_NONE, "E": serial.PARITY_EVEN, "O": serial.PARITY_ODD}[parity]
            self._s = serial.Serial(port, baud, parity=par, timeout=0.002)
            # Don't drive DTR/RTS either: some adapters wire them to pins.
            self._s.dtr = False
            self._s.rts = False
        else:
            self._s = opener(port, baud, parity)
        self.port = port

    def read(self) -> bytes:
        return self._s.read(4096)

    def close(self) -> None:
        self._s.close()

    def __getattr__(self, name):
        if name.startswith("write") or name in ("send_break", "sendBreak"):
            raise AttributeError("ListenPort never transmits")
        raise AttributeError(name)


def _reader(lp: ListenPort, ch: str, t0: float, out: list, stop: threading.Event) -> None:
    while not stop.is_set():
        d = lp.read()
        if d:
            out.append((time.monotonic() - t0, ch, d))


def listen(ports: dict[str, str], baud: int, seconds: float, parity: str = "N", opener=None) -> Capture:
    """Read `ports` ({"C": "COM5", "H": "COM6"}) for `seconds`."""
    cap = Capture(meta={"baud": baud, "parity": parity, "ports": ports,
                        "channels": {k: CHANNELS[k] for k in ports}})
    lps = {ch: ListenPort(p, baud, parity, opener) for ch, p in ports.items()}
    stop = threading.Event()
    t0 = time.monotonic()
    th = [threading.Thread(target=_reader, args=(lp, ch, t0, cap.chunks, stop), daemon=True)
          for ch, lp in lps.items()]
    for t in th:
        t.start()
    try:
        time.sleep(seconds)
    finally:
        stop.set()
        for t in th:
            t.join(1)
        for lp in lps.values():
            lp.close()
    cap.chunks.sort(key=lambda c: c[0])
    return cap


def score(cap: Capture) -> float:
    """How likely `cap` was read at the right baud: 0..1.

    At the wrong rate a UART splits each real byte into a number of bytes that depends on the
    data, so frames that start the same come out at different lengths, and checksums fail. At the
    right rate frames that start with the same byte have one length, and if the protocol has a
    simple checksum it checks. Score: 0.6 x share of frames in a same-start group of 3+ that has
    the group's usual length (3+ bytes), plus 0.4 x share whose last byte checks as a checksum.
    """
    frames = [f for f in cap.frames() if f.data]
    if len(frames) < 3:
        return 0.0
    groups: dict[tuple, list[bytes]] = {}
    for f in frames:
        groups.setdefault((f.ch, f.data[0]), []).append(f.data)
    good = 0
    for ds in groups.values():
        if len(ds) < 3:
            continue
        modal, n = Counter(len(d) for d in ds).most_common(1)[0]
        if modal >= 3:
            good += n
    cs = sum(1 for d in (f.data for f in frames) if len(d) >= 3 and _checks(d))
    return 0.6 * good / len(frames) + 0.4 * cs / len(frames)


def _checks(d: bytes) -> bool:
    for start in (0, 1, 2):
        body = d[start:-1]
        if (sum(body) & 0xFF) == d[-1] or (-sum(body)) & 0xFF == d[-1] or _xor(body) == d[-1]:
            return True
    return False


def _xor(d: bytes) -> int:
    x = 0
    for b in d:
        x ^= b
    return x


def find_baud(ports: dict[str, str], seconds: float = 2.0, parity: str = "N", opener=None,
              bauds=BAUDS, log=print) -> list[tuple[int, float, int]]:
    """Listen at each rate; return [(baud, score, bytes heard)] best first."""
    res = []
    for b in bauds:
        cap = listen(ports, b, seconds, parity, opener)
        n = sum(len(d) for _, _, d in cap.chunks)
        s = score(cap)
        res.append((b, s, n))
        log(f"  {b:>6} baud: {n:>5} bytes, score {s:.2f}")
    res.sort(key=lambda r: (-r[1], -r[2]))
    return res


def record(ports: dict[str, str], baud: int, out: str, parity: str = "N", seconds: float | None = None,
           opener=None, notes=None) -> Capture:
    """Record until Enter on an empty line (or `seconds`). Each line typed is saved as a mark."""
    cap = Capture(meta={"baud": baud, "parity": parity, "ports": ports,
                        "channels": {k: CHANNELS[k] for k in ports}})
    lps = {ch: ListenPort(p, baud, parity, opener) for ch, p in ports.items()}
    stop = threading.Event()
    t0 = time.monotonic()
    th = [threading.Thread(target=_reader, args=(lp, ch, t0, cap.chunks, stop), daemon=True)
          for ch, lp in lps.items()]
    for t in th:
        t.start()
    try:
        if seconds is not None:
            for note in notes or ():
                cap.marks.append((time.monotonic() - t0, note))
            time.sleep(seconds)
        else:
            print("Recording. Type a note and press Enter each time you do something "
                  "(e.g. 'throttle full'). Empty line to stop.")
            for line in sys.stdin:
                line = line.strip()
                if not line:
                    break
                cap.marks.append((time.monotonic() - t0, line))
                print(f"  marked: {line}")
    finally:
        stop.set()
        for t in th:
            t.join(1)
        for lp in lps.values():
            lp.close()
    cap.chunks.sort(key=lambda c: c[0])
    save(cap, out)
    return cap
