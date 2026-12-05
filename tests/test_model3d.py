"""The Teryx parts model (config/teryx-model.yaml) and the motor fit check."""
import copy
import math

import pytest

from teryx import model3d as M


@pytest.fixture(scope="module")
def model():
    return M.load()


@pytest.fixture(scope="module")
def built(model):
    return M.build(copy.deepcopy(model))


def test_yaml_has_no_problems(model):
    assert M.check_model(model) == []


def test_outputs_up_to_date(built):
    for path, text in M.outputs(built).items():
        assert path.exists(), f"{path.name} missing: run python -m teryx model"
        assert path.read_text(encoding="utf-8") == text, f"{path.name} is stale: run python -m teryx model"


@pytest.mark.parametrize("end", ["front", "rear"])
def test_corner_sits_at_ride_height_and_moves_up_and_down(built, end):
    c = built["corners"][end]
    p0 = c.pose(0.0)
    assert p0["wheel"] == pytest.approx(c.w0, abs=1e-6)
    sweep = c.sweep(9)
    assert sweep[0]["travel"] == pytest.approx(-c.droop, abs=2e-3)
    assert sweep[-1]["travel"] == pytest.approx(c.bump, abs=2e-3)
    # wheel stays near its track through the travel (sensible arm geometry)
    for p in sweep:
        assert abs(p["wheel"][2] - c.w0[2]) < 0.04
        assert abs(p["camber"]) < 6
    # the shock gets shorter as the wheel goes up
    assert sweep[-1]["shock_len"] < sweep[0]["shock_len"]


def test_knuckle_length_held(built):
    c = built["corners"]["front"]
    for p in c.sweep(7):
        assert M.norm(M.sub(p["upper_out"], p["lower_out"])) == pytest.approx(c.kp_len, abs=1e-4)


def test_steering_turns_the_wheel(built):
    c = built["corners"]["front"]
    p = c.pose(0.0, c.steer_max)
    yaw = math.degrees(math.atan2(-p["spin"][0], p["spin"][2]))
    assert abs(abs(yaw) - math.degrees(c.steer_max)) < 3


def test_springs_are_sensible(built):
    for end in ("front", "rear"):
        s = built["springs"][end]
        assert 0.4 < s["motion_ratio"] < 1.0
        assert 5 < s["spring_rate_n_mm"] < 120
        assert s["static_sag"] < s["droop"] + 0.02


def test_best_motor_place_clears_the_bay(built):
    b = built["best"]
    assert b["ok"], b
    assert b["clear"] >= 0.01
    assert b["shaft_gap"] >= 0.01
    assert b["lowest"] >= M.v(built["model"]["vehicle"]["ground_clearance"])


def test_fit_check_catches_a_motor_too_big(model):
    m = copy.deepcopy(model)
    m["motor_unit"]["can"]["r"] = 0.20            # a motor 400 mm across can't fit
    m["motor_unit"]["gearbox"]["lobes"][1][2] = 0.18
    opts = M.fit_all(m)
    assert not any(o["ok"] for o in opts)


def test_gearing_numbers(built):
    g = {row["ratio"]: row for row in built["gearing"]}
    # 6000 rpm / (6 x 4.375) x 2 pi x 0.318 m -> about 27 km/h
    assert g[6]["top_kmh"] == pytest.approx(27.4, abs=0.3)


def test_physics_json_is_complete(built):
    ph = M.physics_json(built)
    assert len(ph["wheels"]) == 4
    assert ph["sprung_mass"] > 300
    assert all(w["k"] > 0 and w["c"] > 0 for w in ph["wheels"])


def test_unknown_wiring_device_is_caught(model):
    m = copy.deepcopy(model)
    m["parts"].append({"id": "x", "mass": 1, "pos": [0, 0, 0], "wiring": "NOPE"})
    assert any("NOPE" in p for p in M.check_model(m))
