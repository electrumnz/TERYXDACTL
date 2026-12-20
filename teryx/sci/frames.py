"""Capture files and frame splitting.

A capture is a JSON-lines file:

    {"meta": {"baud": 9600, "parity": "N", "channels": {"C": "J1-28 controller Tx", ...}}}
    {"t": 0.0123, "ch": "C", "hex": "5a0b..."}     bytes heard on one line, as read
    {"t": 3.2, "mark": "throttle full"}             a note typed during the capture

Channel C is what the controller sends (J1-28), channel H is what the handheld sends (J1-29).
A gap longer than `gap_s` (default 20 ms) on one channel ends a frame.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

CHANNELS = {"C": "controller Tx (J1-28)", "H": "handheld Tx (J1-29)"}


@dataclass
class Frame:
    t: float
    ch: str
    data: bytes
    mark: str = ""          # the last note typed before this frame


@dataclass
class Capture:
    meta: dict = field(default_factory=dict)
    chunks: list[tuple[float, str, bytes]] = field(default_factory=list)
    marks: list[tuple[float, str]] = field(default_factory=list)

    def frames(self, gap_s: float | None = None) -> list[Frame]:
        """Split each channel into frames at idle gaps."""
        baud = self.meta.get("baud") or 9600
        # USB adapters hand bytes over in bursts up to ~16 ms apart, so a frame gap is at least 20 ms.
        gap = gap_s if gap_s is not None else max(0.02, 30 / baud)
        out: list[Frame] = []
        for ch in sorted({c for _, c, _ in self.chunks}):
            cur, start, last = bytearray(), 0.0, None
            for t, c, data in self.chunks:
                if c != ch or not data:
                    continue
                if last is not None and t - last > gap and cur:
                    out.append(Frame(start, ch, bytes(cur)))
                    cur = bytearray()
                if not cur:
                    start = t
                cur += data
                last = t
            if cur:
                out.append(Frame(start, ch, bytes(cur)))
        out.sort(key=lambda f: f.t)
        mi = 0
        note = ""
        for f in out:
            while mi < len(self.marks) and self.marks[mi][0] <= f.t:
                note = self.marks[mi][1]
                mi += 1
            f.mark = note
        return out


def save(cap: Capture, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"meta": cap.meta}]
    rows += [{"t": round(t, 6), "ch": ch, "hex": d.hex()} for t, ch, d in cap.chunks]
    rows += [{"t": round(t, 6), "mark": m} for t, m in cap.marks]
    rows[1:] = sorted(rows[1:], key=lambda r: r["t"])
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def load(path: str | Path) -> Capture:
    cap = Capture()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if "meta" in r:
            cap.meta = r["meta"]
        elif "mark" in r:
            cap.marks.append((float(r["t"]), str(r["mark"])))
        else:
            cap.chunks.append((float(r["t"]), str(r["ch"]), bytes.fromhex(r["hex"])))
    cap.chunks.sort(key=lambda c: c[0])
    cap.marks.sort()
    return cap
