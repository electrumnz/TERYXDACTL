"""The listen-only SCI kit: UART model, capture files, baud finder, analyser, and that it can't send."""

import time

import pytest

from teryx.sci import BAUDS, uart
from teryx.sci.analyse import analyse, report
from teryx.sci.capture import ListenPort, find_baud, record, score
from teryx.sci.demo import BAUD, make_capture, request
from teryx.sci.frames import Capture, load, save


def test_uart_round_trip_at_the_right_rate():
    data = bytes(range(256))
    assert uart.resample([(0.001, data)], 9600, 9600) == data


def test_uart_wrong_rate_garbles():
    data = bytes([0x5A, 0x01, 0x00, 0x7F, 0x80, 0xFF])
    assert uart.resample([(0.001, data)], 9600, 19200) != data


def test_capture_file_round_trip(tmp_path):
    cap = make_capture()
    again = load(save(cap, tmp_path / "c.jsonl"))
    assert again.meta == cap.meta
    assert [(c, d) for _, c, d in again.chunks] == [(c, d) for _, c, d in cap.chunks]
    assert all(abs(a[0] - b[0]) < 1e-5 for a, b in zip(again.chunks, cap.chunks))
    assert [m for _, m in again.marks] == [m for _, m in cap.marks]


def test_analyser_finds_the_practice_protocol():
    res = analyse(make_capture())
    names = {k.name: k for k in res.kinds}
    assert set(names) == {"H-3-A5", "C-8-5A", "C-9-5A"}
    assert res.other == 0
    assert all(k.checksum == "sum of bytes (8 bit)" and k.checksum_from == 1 for k in res.kinds)
    assert "ask-and-answer" in res.request_response
    page1 = names["C-8-5A"]
    assert page1.constant[0] == 0x5A
    # throttle high byte moves with the throttle notes, direction byte with forward/reverse
    assert {"throttle half", "throttle full", "throttle off"} <= set(page1.moves_with[4])
    assert set(page1.moves_with[3]) == {"forward", "reverse"}
    assert page1.by_mark["throttle full"][4] == 3 and page1.by_mark["throttle full"][5] == 255
    text = report(res)
    assert "practice capture" in text and "C-9-5A" in text


def test_score_picks_the_right_rate():
    scores = {b: score(make_capture(read_baud=b)) for b in BAUDS}
    best = max(scores, key=scores.get)
    assert best == BAUD
    assert scores[BAUD] > 0.8


class FakeSerial:
    """Plays the practice protocol back, garbled as an adapter at the wrong rate would hear it."""
    opened: list = []

    def __init__(self, port, baud, parity):
        self.port, self.baud = port, baud
        ch = "C" if port == "COMC" else "H"
        cap = make_capture(read_baud=baud)
        self.data = [(t, d) for t, c, d in cap.chunks if c == ch]
        self.t0 = time.monotonic()
        self.i = 0
        FakeSerial.opened.append(self)

    def read(self, n):
        now = time.monotonic() - self.t0
        out = bytearray()
        while self.i < len(self.data) and self.data[self.i][0] <= now:
            out += self.data[self.i][1]
            self.i += 1
        time.sleep(0.001)
        return bytes(out)

    def write(self, data):  # a real port can write; ListenPort must never reach this
        raise AssertionError("the kit tried to transmit")

    def close(self):
        pass


def test_listen_port_cannot_transmit():
    lp = ListenPort("COMC", 9600, opener=FakeSerial)
    for name in ("write", "writelines", "send_break"):
        with pytest.raises(AttributeError):
            getattr(lp, name)
    assert not hasattr(ListenPort, "write")


def test_find_baud_with_a_fake_adapter():
    res = find_baud({"C": "COMC", "H": "COMH"}, seconds=0.8, opener=FakeSerial,
                    bauds=(4800, 9600, 19200), log=lambda *_: None)
    assert res[0][0] == 9600


def test_record_writes_a_capture(tmp_path):
    out = tmp_path / "rec.jsonl"
    record({"C": "COMC", "H": "COMH"}, 9600, str(out), seconds=0.8, opener=FakeSerial, notes=["key on"])
    cap = load(out)
    assert cap.meta["baud"] == 9600 and cap.marks[0][1] == "key on"
    frames = cap.frames()
    assert any(f.ch == "H" and f.data == request(1) for f in frames)
    assert any(f.ch == "C" and f.data[:1] == b"\x5a" for f in frames)


def test_empty_capture_is_harmless():
    res = analyse(Capture(meta={"baud": 9600}))
    assert res.kinds == [] and res.request_response == ""
    assert score(Capture()) == 0.0
