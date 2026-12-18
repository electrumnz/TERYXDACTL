"""Work out the shape of the SCI messages from a capture, and write a plain report.

It doesn't need to know the protocol. It groups frames into kinds (channel, length, first
byte), finds which bytes never change, which bytes change and how, whether the last byte is a
checksum, whether the controller only talks after the handheld asks, and which bytes move with
the notes typed during the capture (throttle, forward/reverse, ...).
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .frames import CHANNELS, Capture, Frame, load

CHECKSUMS = {
    "sum of bytes (8 bit)": lambda d: sum(d) & 0xFF,
    "two's complement of the sum": lambda d: (-sum(d)) & 0xFF,
    "XOR of bytes": lambda d: _xor(d),
    "inverted sum": lambda d: (~sum(d)) & 0xFF,
}


def _xor(d: bytes) -> int:
    x = 0
    for b in d:
        x ^= b
    return x


@dataclass
class Kind:
    ch: str
    length: int
    first: int
    frames: list[Frame] = field(default_factory=list)
    constant: dict[int, int] = field(default_factory=dict)
    varying: dict[int, tuple[int, int, int]] = field(default_factory=dict)   # pos -> (min, max, distinct)
    checksum: str = ""
    checksum_from: int = 0
    period_ms: float | None = None
    by_mark: dict[str, dict[int, float]] = field(default_factory=dict)        # mark -> pos -> median
    moves_with: dict[int, list[str]] = field(default_factory=dict)            # pos -> marks it changed at

    @property
    def name(self) -> str:
        return f"{self.ch}-{self.length}-{self.first:02X}"


@dataclass
class Result:
    meta: dict
    kinds: list[Kind]
    other: int                    # frames that fit no kind with 3+ members
    request_response: str         # plain words, or ""
    marks: list[str]


def _checksum(frames: list[Frame]) -> tuple[str, int]:
    for start in (0, 1, 2):
        for name, fn in CHECKSUMS.items():
            if all(fn(f.data[start:-1]) == f.data[-1] for f in frames):
                return name, start
    return "", 0


def _kinds(frames: list[Frame]) -> tuple[list[Kind], int]:
    groups: dict[tuple, list[Frame]] = defaultdict(list)
    for f in frames:
        if f.data:
            groups[(f.ch, len(f.data), f.data[0])].append(f)
    kinds, other = [], 0
    for (ch, n, first), fs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if len(fs) < 3:
            other += len(fs)
            continue
        k = Kind(ch, n, first, fs)
        for i in range(n):
            vals = [f.data[i] for f in fs]
            if len(set(vals)) == 1:
                k.constant[i] = vals[0]
            else:
                k.varying[i] = (min(vals), max(vals), len(set(vals)))
        if len(fs) >= 3 and n >= 3 and k.varying:
            k.checksum, k.checksum_from = _checksum(fs)
        if len(fs) >= 4:
            gaps = [b.t - a.t for a, b in zip(fs, fs[1:])]
            k.period_ms = round(statistics.median(gaps) * 1000, 1)
        kinds.append(k)
    return kinds, other


def _by_mark(k: Kind, marks: list[str]) -> None:
    last_byte = k.length - 1 if k.checksum else None
    for m in marks:
        fs = [f for f in k.frames if f.mark == m]
        if not fs:
            continue
        k.by_mark[m] = {i: statistics.median(f.data[i] for f in fs) for i in k.varying if i != last_byte}
    seq = [m for m in marks if m in k.by_mark]
    for i in k.varying:
        if i == last_byte:
            continue
        moved = [b for a, b in zip(seq, seq[1:]) if k.by_mark[a].get(i) != k.by_mark[b].get(i)]
        if moved:
            k.moves_with[i] = moved


def _request_response(frames: list[Frame]) -> str:
    hs = [f for f in frames if f.ch == "H"]
    cs = [f for f in frames if f.ch == "C"]
    if not hs or not cs:
        return ""
    answered = 0
    for c in cs:
        before = [h for h in hs if h.t <= c.t]
        if before and c.t - before[-1].t < 0.05:
            answered += 1
    share = answered / len(cs)
    if share > 0.9:
        return (f"The controller only talks right after the handheld sends something ({share:.0%} of its "
                "frames follow a handheld frame within 50 ms). So it's ask-and-answer: to read live data "
                "the Pi must send the same request the handheld sends.")
    if share < 0.3:
        return ("The controller talks on its own, not just when asked. A listen-only reader may be "
                "enough for live data.")
    return f"Mixed: {share:.0%} of the controller's frames follow a handheld frame within 50 ms."


def analyse(capture: Capture | str | Path) -> Result:
    cap = load(capture) if not isinstance(capture, Capture) else capture
    frames = cap.frames()
    marks = list(dict.fromkeys(m for _, m in cap.marks))
    kinds, other = _kinds(frames)
    for k in kinds:
        _by_mark(k, marks)
    return Result(cap.meta, kinds, other, _request_response(frames), marks)


def report(res: Result) -> str:
    L = ["# Shinegle SCI capture report", ""]
    b = res.meta.get("baud")
    L.append(f"Read at **{b} baud**, parity {res.meta.get('parity', 'N')}. "
             f"{sum(len(k.frames) for k in res.kinds)} frames in {len(res.kinds)} kinds, {res.other} odd ones out.")
    if res.meta.get("demo"):
        L += ["", "> This is the **practice capture** from a made-up protocol, not the real Shinegle."]
    if res.request_response:
        L += ["", res.request_response]
    for k in res.kinds:
        L += ["", f"## {k.name}: {CHANNELS.get(k.ch, k.ch)}, {k.length} bytes, starts 0x{k.first:02X}", ""]
        L.append(f"{len(k.frames)} frames" + (f", every {k.period_ms} ms" if k.period_ms else "") + ".")
        L.append("Example: `" + k.frames[0].data.hex(" ") + "`")
        if k.checksum:
            L.append(f"Last byte checks as the **{k.checksum}** of bytes {k.checksum_from} to {k.length - 2}.")
        elif k.varying:
            L.append("No simple checksum found on the last byte.")
        if k.constant:
            L.append("Never changes: " + ", ".join(f"byte {i} = 0x{v:02X}" for i, v in sorted(k.constant.items())) + ".")
        if k.varying:
            L += ["", "| Byte | Min | Max | Values seen | Changed when you noted |", "|---|---|---|---|---|"]
            for i, (lo, hi, n) in sorted(k.varying.items()):
                note = "checksum" if (k.checksum and i == k.length - 1) else ", ".join(k.moves_with.get(i, [])) or ""
                L.append(f"| {i} | {lo} | {hi} | {n} | {note} |")
        if k.by_mark and k.varying:
            cols = [i for i in sorted(k.varying) if not (k.checksum and i == k.length - 1)]
            if cols:
                L += ["", "Median of each changing byte during each note:", "",
                      "| Note | " + " | ".join(f"b{i}" for i in cols) + " |",
                      "|---|" + "---|" * len(cols)]
                for m, vals in k.by_mark.items():
                    L.append(f"| {m or '(before the first note)'} | " + " | ".join(f"{vals.get(i, ''):g}" for i in cols) + " |")
    L += ["", "## What to do with this", "",
          "* A byte that rises with the throttle notes is the throttle (0-1023 is two bytes: look for a pair "
          "where one byte steps slowly and the next one runs through 0-255).",
          "* Compare the numbers to what the handheld's screen showed at the time (battery volts, RPM).",
          "* Nothing in this kit sends to the controller. Sending the handheld's request from the Pi is a "
          "separate step that needs Sam's OK."]
    return "\n".join(L) + "\n"


def write_report(res: Result, out: str | Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report(res), encoding="utf-8")
    return out


def kind_summary(res: Result) -> list[str]:
    return [f"{k.name}: {len(k.frames)} frames" + (f", checksum {k.checksum}" if k.checksum else "")
            for k in res.kinds]


