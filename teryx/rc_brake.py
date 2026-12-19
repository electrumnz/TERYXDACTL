"""RC brake puller: the rules the RC box follows to work the brake pedal.

See docs/rc-brake.md. A fast IP66 linear actuator (Progressive Automations
PA-ST1, 4 in stroke) up front pulls a steel cable through a 2:1 pulley block
to the brake pedal arm. It only ever PULLS: your foot can always push the pedal
further, the cable just goes slack. Retracted, the cable is slack and the pedal
works exactly as stock.

What the RC box knows:

* ``pedal`` 0..1 from an AS5600 on the pedal pivot (0 = pedal up at rest).
  It reads wherever the pedal is, whether the cable or a foot moved it.
* ``amps`` from the BTS7960's current sense. The PA-ST1 draws about 1.8 A
  free and 9.5 A at its full 249 N, so current is a rough force gauge.
* ``switch`` the stock brake light switch (via the main Pico on CAN).
* ``retracted`` the actuator's own end limit (current drops to 0 at the end).

This file is the readable spec. The RC box firmware has to behave the same,
and tests/test_rc_brake.py checks it. Numbers marked GUESS wait on Sam
measuring the pedal (bathroom scales, docs/rc-brake.md section 2).
"""

from __future__ import annotations

from dataclasses import dataclass

OFF = "off"          # not in RC: actuator retracted, power relay open
TESTING = "testing"  # self-test running (pull, check, release, check)
READY = "ready"      # passed, following the brake request
FAULT = "fault"      # something's wrong: RC must stop and not re-arm until fixed

DEFAULTS = {
    "contact": 0.15,       # GUESS: pedal reading where the pads start to bite (brake light on)
    "full": 0.60,          # GUESS: pedal reading for a hard stop (about 300 N at the pad)
    "rest_max": 0.05,      # pedal reading counts as "up" below this
    "sensor_lo": -0.05,    # pedal reading outside lo..hi = wire off or magnet gone. The AS5600 is set up
                           # so pedal up is about 20% of its output and floor about 80%, so 0 V or 5 V = broken
    "sensor_hi": 1.05,
    "deadband": 0.02,      # close enough to the target, stop the motor (the screw holds)
    "gain": 8.0,           # drive per unit of pedal error
    "amps_limit": 7.0,     # relay 2 keeps loads under about 7 A. About 170 N at the actuator, 340 N at the pedal
    "amps_trip": 9.0,      # this much for trip_s = jammed or the pedal is at the floor
    "trip_s": 0.3,
    "stuck_s": 1.0,        # pulling this long with the pedal not moving = fault
    "test_s": 1.5,         # each half of the self-test must finish inside this
}


@dataclass
class Sense:
    pedal: float | None      # 0..1, None = no reading
    amps: float = 0.0
    switch: bool = False     # stock brake light switch
    retracted: bool = True   # actuator at its retracted end


@dataclass
class Drive:
    power: bool = False      # main Pico relay 2: actuator gets 12 V
    drive: float = 0.0       # -1 release .. 0 hold .. +1 pull (BTS7960 PWM)
    state: str = OFF
    reason: str = ""


class BrakePuller:
    def __init__(self, settings: dict | None = None):
        self.s = dict(DEFAULTS, **(settings or {}))
        self.state = OFF
        self.reason = ""
        self.phase = ""          # self-test: "pull" then "release"
        self.phase_t = 0.0
        self.stuck_for = 0.0
        self.trip_for = 0.0
        self.last_pedal: float | None = None
        self.limit_at: float | None = None   # pedal reading where we hit amps_limit. The screw holds
                                             # with no current, so remember it or we'd hunt

    @property
    def ok(self) -> bool:
        """What rc_mode.Vehicle.brake_ok wants: fitted and passed its self-test."""
        return self.state == READY

    def start_test(self) -> None:
        """Called when RC is switched on, before rc_mode.RcBox.arm()."""
        self.state, self.reason, self.phase, self.phase_t = TESTING, "", "pull", 0.0
        self.stuck_for = self.trip_for = 0.0
        self.limit_at = None

    def stop(self) -> None:
        """RC off: let the pedal go. power stays on until it's back at rest (released())."""
        if self.state != FAULT:
            self.state, self.reason = OFF, ""

    def released(self, sn: Sense) -> bool:
        """Safe to hand the Teryx back to the driver: pedal up, brake light off, actuator home."""
        return (sn.pedal is not None and sn.pedal <= self.s["rest_max"]
                and not sn.switch and sn.retracted)

    def _fault(self, why: str) -> Drive:
        self.state, self.reason = FAULT, why
        # Hold where it is. If it's holding the Teryx on a slope that's the safe way to fail.
        return Drive(power=True, drive=0.0, state=FAULT, reason=why)

    def _towards(self, target: float, sn: Sense) -> float:
        db = self.s["deadband"]
        if self.limit_at is not None and target < self.limit_at - 2 * db:
            self.limit_at = None                 # asking for less now: forget the limit
        err = target - sn.pedal
        if abs(err) <= db:
            return 0.0
        d = max(-1.0, min(1.0, err * self.s["gain"]))
        if d > 0 and sn.amps >= self.s["amps_limit"]:
            self.limit_at = sn.pedal             # pulling as hard as we're allowed: hold here
        if d > 0 and self.limit_at is not None and sn.pedal >= self.limit_at - db:
            d = 0.0
        return d

    def tick(self, dt: float, want: float, sn: Sense) -> Drive:
        """want: 0..1 brake from rc_mode (Out.brake). Returns what to send to the BTS7960."""
        s = self.s
        if self.state == OFF:
            # Let go and stay powered until home, then drop the relay.
            home = sn.retracted and (sn.pedal is None or sn.pedal <= s["rest_max"])
            return Drive(power=not home, drive=0.0 if home else -1.0, state=OFF)
        if self.state == FAULT:
            return Drive(power=True, drive=0.0, state=FAULT, reason=self.reason)

        if sn.pedal is None or not (s["sensor_lo"] <= sn.pedal <= s["sensor_hi"]):
            return self._fault("pedal_sensor")

        self.trip_for = self.trip_for + dt if sn.amps >= s["amps_trip"] else 0.0
        if self.trip_for >= s["trip_s"]:
            return self._fault("overload")

        if self.state == TESTING:
            self.phase_t += dt
            if self.phase == "pull":
                if sn.pedal >= s["full"] - s["deadband"] and sn.switch:
                    self.phase, self.phase_t = "release", 0.0
                elif self.phase_t > s["test_s"]:
                    return self._fault("test_pull" if sn.switch or sn.pedal >= s["contact"] else "test_no_brake_light")
                else:
                    return Drive(True, self._towards(s["full"], sn) or 0.0, TESTING)
            if self.phase == "release":
                if sn.pedal <= s["rest_max"] and not sn.switch:
                    self.state, self.phase = READY, ""
                elif self.phase_t > s["test_s"]:
                    return self._fault("test_release")
                else:
                    return Drive(True, -1.0, TESTING)

        # READY: follow the request. 0 = back off to just short of contact so the next
        # pull bites fast, but never hold the pedal down.
        want = max(0.0, min(1.0, want))
        target = s["contact"] + want * (s["full"] - s["contact"]) if want > 0.01 else 0.0
        d = self._towards(target, sn)
        if target == 0.0 and sn.pedal <= s["rest_max"]:
            d = -1.0 if not sn.retracted else 0.0
        moved = self.last_pedal is not None and abs(sn.pedal - self.last_pedal) > 0.002
        self.last_pedal = sn.pedal
        if d > 0.3 and not moved and sn.amps < 0.9 * s["amps_limit"]:
            self.stuck_for += dt
            if self.stuck_for >= s["stuck_s"]:
                return self._fault("cable")      # motor pulling, nothing holding it back, pedal not moving
        else:
            self.stuck_for = 0.0
        return Drive(True, d, READY)
