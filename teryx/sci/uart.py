"""A tiny UART model: what a receiver at one baud rate hears from a sender at another.

Used to test the baud finder and to build the practice capture without hardware. 8 data bits,
LSB first, 1 start bit, optional parity, 1 stop bit; the line idles high.
"""

from __future__ import annotations

from bisect import bisect_right


def _bits(data: bytes, parity: str = "N") -> list[int]:
    out: list[int] = []
    for b in data:
        d = [(b >> i) & 1 for i in range(8)]
        frame = [0] + d
        if parity == "E":
            frame.append(sum(d) & 1)
        elif parity == "O":
            frame.append(1 - (sum(d) & 1))
        frame.append(1)
        out += frame
    return out


def line_levels(data: bytes, baud: int, gap_s: float = 0.0, parity: str = "N") -> list[tuple[float, int]]:
    """The line as (time the level starts, level) edges for `data` sent at `baud`, after `gap_s` idle."""
    t, bit = gap_s, 1.0 / baud
    edges = [(0.0, 1)]
    for v in _bits(data, parity):
        if v != edges[-1][1]:
            edges.append((t, v))
        t += bit
    if edges[-1][1] != 1:
        edges.append((t, 1))
    return edges


def receive(edges: list[tuple[float, int]], baud: int, end: float, parity: str = "N") -> bytes:
    """Bytes a receiver at `baud` decodes from the line, like a real UART (framing errors dropped)."""
    times = [et for et, _ in edges]

    def level(t: float) -> int:
        i = bisect_right(times, t) - 1
        return edges[i][1] if i >= 0 else 1

    bit = 1.0 / baud
    nbits = 10 + (parity != "N")
    out = bytearray()
    falls = [et for et, v in edges if v == 0]
    t_free = 0.0
    for f in falls:
        if f < t_free:
            continue
        # A start bit can also begin mid-way through a low run the receiver missed; real UARTs
        # resync on the next falling edge, which is what we do here.
        if level(f + bit / 2) != 0:
            continue
        b = 0
        for i in range(8):
            b |= level(f + bit * (1.5 + i)) << i
        stop = level(f + bit * (nbits - 0.5))
        t_free = f + bit * (nbits - 0.5)
        if stop == 1:
            out.append(b)
        if t_free > end:
            break
    return bytes(out)


def resample(frames: list[tuple[float, bytes]], true_baud: int, read_baud: int, parity: str = "N") -> bytes:
    """Bytes heard at `read_baud` from frames [(start time, bytes)] sent at `true_baud`."""
    edges: list[tuple[float, int]] = [(0.0, 1)]
    end = 0.0
    for start, data in frames:
        for t, v in line_levels(data, true_baud, parity=parity)[1:]:
            if v != edges[-1][1]:
                edges.append((start + t, v))
        end = start + len(data) * (10 + (parity != "N")) / true_baud
    return receive(edges, read_baud, end + 1.0 / true_baud * 12, parity)
