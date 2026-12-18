"""Teryx driving physics (dash/web/js/vehicle3d/physics.js), run in Node."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("node") is None and not os.environ.get("TERYX_RIG_REQUIRED"),
                    reason="needs node")
def test_physics_js():
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "physics.test.mjs")], capture_output=True, text=True,
                       timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


def test_live_3d_teryx_names_real_glb_nodes():
    """rig/view3d.js poses and lights GLB nodes by name: they must all be in the parts model."""
    import json
    import re
    import struct
    glb = (ROOT / "dash" / "web" / "model" / "data" / "teryx-parts.glb").read_bytes()
    n = struct.unpack("<I", glb[12:16])[0]
    names = {nd.get("name") for nd in json.loads(glb[20:20 + n])["nodes"]}
    js = (ROOT / "dash" / "web" / "rig" / "view3d.js").read_text() + (ROOT / "dash" / "web" / "js" / "vehicle3d" / "live.js").read_text()
    used = set(re.findall(r'"((?:LightBar|Light|Flood|Body_|Tray|BayLimits|Final|Prop|Coupler|HalfShaft)[A-Za-z0-9_]*)"', js))
    assert used and used <= names, sorted(used - names)
    for tag in ("FL", "FR", "RL", "RR"):
        assert f"Wheel{tag}_0" in names and f"Knuckle{tag}" in names
    page = (ROOT / "dash" / "web" / "rig" / "index.html").read_text()
    assert 'src="view3d.js"' in page and "../vendor/three/three.module.min.js" in page
    dash = (ROOT / "dash" / "web" / "index.html").read_text()
    assert "./vendor/three/three.module.min.js" in dash      # importmap for live.js on the dash
