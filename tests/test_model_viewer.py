"""Checks for the online 3D model page (dash/web/model) and the site menu.

The parts build publishes into dash/web/model/data/, which goes up on the public site,
so this also guards against scans or photos of Sam's place ending up there.
"""
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "dash" / "web"
DATA = WEB / "model" / "data"
MAX_BYTES = 25 * 1024 * 1024


def test_every_online_page_has_the_site_menu():
    pages = {
        WEB / "index.html": "js/site-nav.js",
        WEB / "remote.html": "js/site-nav.js",
        WEB / "rig" / "index.html": "../js/site-nav.js",
        WEB / "model" / "index.html": "../js/site-nav.js",
        WEB / "printed-dash" / "index.html": "../js/site-nav.js",
        ROOT / "docs" / "wiring" / "index.html": "../js/site-nav.js",
    }
    for page, src in pages.items():
        assert f'src="{src}"' in page.read_text(encoding="utf-8"), page


def test_site_menu_stays_off_the_real_dash():
    js = (WEB / "js" / "site-nav.js").read_text(encoding="utf-8")
    # only on github.io (or ?nav=1), and never in frames, kiosk, rig or the Android app
    for bit in ("github\\.io", "window.top", '"kiosk"', '"rig"', "TeryxApp"):
        assert bit in js, bit


def test_pages_build_ships_three_and_the_fallback_model():
    wf = (ROOT / ".github" / "workflows" / "dash-site.yml").read_text(encoding="utf-8")
    assert "teryx/web/vendor/three _site/vendor/three" in wf
    assert "teryx/web/virtual/teryx.glb _site/model/teryx.glb" in wf
    imap = (WEB / "model" / "index.html").read_text(encoding="utf-8")
    assert "../vendor/three/three.module.min.js" in imap


def _glb_json(path: Path) -> dict:
    b = path.read_bytes()
    assert b[:4] == b"glTF", f"{path.name} is not a GLB"
    n = struct.unpack("<I", b[12:16])[0]
    return json.loads(b[20:20 + n])


def test_published_model_is_sane():
    if not DATA.exists():
        return
    for f in DATA.rglob("*"):
        if f.is_file():
            low = f.name.lower()
            assert f.stat().st_size <= MAX_BYTES, f"{f.name} is too big for the site"
            assert f.suffix.lower() not in (".jpg", ".jpeg", ".png", ".heic", ".ply", ".usdz"), \
                f"{f.name}: no photos or scans on the public site"
            assert "scan" not in low and "photo" not in low, f"{f.name}: no scans on the public site"
    man_path = DATA / "manifest.json"
    if not man_path.exists():
        return
    man = json.loads(man_path.read_text(encoding="utf-8"))
    glb = DATA / man["glb"]
    assert glb.exists(), man["glb"]
    names = {n.get("name") for n in _glb_json(glb).get("nodes", [])}
    fit = man.get("fit") or {}
    for n in [fit.get("focus")] + [i.get("focus") for i in fit.get("items", [])]:
        assert not n or n in names, f"fit points at {n}, which isn't in {glb.name}"
    runs = man.get("physics") or []
    for run in [runs] if isinstance(runs, str) else runs:
        file = run if isinstance(run, str) else run["file"]
        d = json.loads((DATA / file).read_text(encoding="utf-8"))
        assert all(len(f) == 7 * len(d["nodes"]) for f in d["frames"]), file
