"""RC brake puller rules (teryx/rc_brake.py, docs/rc-brake.md)."""

from teryx.rc_brake import FAULT, OFF, READY, TESTING, BrakePuller, Sense
from teryx.rc_mode import RcBox, Radio, Permit, Vehicle

DT = 0.02


class Pedal:
    """Actuator + 2:1 cable + pedal. pos 0..1 of the cable's pull, pedal follows the
    cable or a foot, whichever pushes further. Force (and amps) rise past contact."""

    def __init__(self, full_s=0.85, contact=0.15, switch_at=0.12):
        self.cable = 0.0          # how far the cable has pulled the pedal (0..1 pedal units)
        self.foot = 0.0
        self.full_s, self.contact, self.switch_at = full_s, contact, switch_at
        self.snapped = False
        self.sensor_dead = False
        self.drive = 0.0

    @property
    def pedal(self):
        return max(self.foot, 0.0 if self.snapped else self.cable)

    def amps(self):
        if abs(self.drive) < 0.05:
            return 0.0
        if self.drive < 0 or self.snapped:
            return 1.8 * abs(self.drive)
        load = max(0.0, self.cable - self.contact) * 10.0     # amps rise as the pads bite
        return 1.8 + load

    def step(self, d):
        self.drive = d.drive if d.power else 0.0
        if self.drive > 0 and self.amps() >= 9.5:
            return                                            # stalled
        self.cable = max(0.0, min(1.0, self.cable + self.drive * DT / self.full_s))

    def sense(self):
        return Sense(pedal=None if self.sensor_dead else self.pedal, amps=self.amps(),
                     switch=self.pedal >= self.switch_at, retracted=self.cable <= 0.0)


def run(b, p, want, secs):
    d = None
    for _ in range(int(secs / DT)):
        d = b.tick(DT, want, p.sense())
        p.step(d)
    return d


def _tested():
    b, p = BrakePuller(), Pedal()
    b.start_test()
    run(b, p, 0.0, 3.0)
    return b, p


def test_self_test_passes_and_lets_go():
    b, p = _tested()
    assert b.state == READY and b.ok
    assert p.pedal <= 0.05


def test_no_brake_light_fails_the_test():
    b, p = BrakePuller(), Pedal(switch_at=2.0)      # switch never comes on
    b.start_test()
    run(b, p, 1.0, 3.0)
    assert b.state == FAULT and b.reason == "test_pull"
    assert not b.ok


def test_rc_will_not_arm_without_a_passed_brake():
    b, p = BrakePuller(), Pedal(switch_at=2.0)
    b.start_test()
    run(b, p, 1.0, 3.0)
    rc = RcBox()
    radio = Radio(t=0.0)
    why = rc.arm(0.0, radio, Permit(t=0.0), Vehicle(brake_ok=b.ok))
    assert why == "no_brake"


def test_follows_the_request():
    b, p = _tested()
    run(b, p, 1.0, 1.5)
    assert abs(p.pedal - b.s["full"]) < 0.05
    run(b, p, 0.5, 1.5)
    mid = b.s["contact"] + 0.5 * (b.s["full"] - b.s["contact"])
    assert abs(p.pedal - mid) < 0.05
    run(b, p, 0.0, 1.5)
    assert p.pedal <= 0.05


def test_full_brake_inside_a_second():
    b, p = _tested()
    t = 0.0
    while p.pedal < b.s["full"] - 0.03 and t < 3:
        p.step(b.tick(DT, 1.0, p.sense()))
        t += DT
    assert t < 1.0


def test_foot_always_wins():
    b, p = _tested()
    run(b, p, 0.3, 1.0)
    p.foot = 0.9                                       # driver stamps on it
    d = run(b, p, 0.3, 0.5)
    assert p.pedal == 0.9                              # cable only pulls, the foot goes further
    assert b.state == READY and d.drive <= 0           # it doesn't fight the foot


def test_snapped_cable_is_a_fault():
    b, p = _tested()
    p.snapped = True
    run(b, p, 1.0, 2.0)
    assert b.state == FAULT and b.reason == "cable"


def test_sensor_lost_is_a_fault_and_holds():
    b, p = _tested()
    run(b, p, 1.0, 1.0)
    held = p.pedal
    p.sensor_dead = True
    d = run(b, p, 0.0, 1.0)
    assert b.state == FAULT and b.reason == "pedal_sensor"
    assert d.drive == 0.0 and p.pedal == held          # holds the Teryx where it is


def test_current_limit_caps_the_pull():
    b, p = _tested()
    b.s["full"] = 0.95                                 # pedal stiffer than the guess
    run(b, p, 1.0, 2.0)
    assert p.amps() < b.s["amps_trip"]
    assert b.state == READY


def test_off_lets_go_then_drops_power():
    b, p = _tested()
    run(b, p, 1.0, 1.0)
    b.stop()
    d = run(b, p, 1.0, 2.0)
    assert b.state == OFF and not d.power
    assert b.released(p.sense())


def test_starts_off():
    b = BrakePuller()
    assert b.state == OFF and not b.ok
    b.start_test()
    assert b.state == TESTING
