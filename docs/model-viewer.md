# 3D model viewer and the site menu

## The site menu

Every page on the online site (dash, simulator, wiring, 3D model, phone remote) has a slim tab on
the left edge, half way down. Tap it for a list of the pages. Code: `dash/web/js/site-nav.js`.

It only shows on `*.github.io` (or with `?nav=1` for testing). It never shows on the real Teryx
(the Pi serves from localhost), inside the simulator's dash and wiring frames, with `?kiosk` or
`?rig`, in the Android remote app, or in the remote saved to a phone's home screen. `?nav=0` hides
it, and "Hide tab" in the menu hides it until the page reloads.

## The 3D model page

Online at https://electrumnz.github.io/TERYXDACTL/model/ (locally at `/model/` when the dash
server runs with the full UI). Spin, zoom and pan the Teryx, turn parts on and off, see-through
mode, tap a part to see what it is, the motor fit results and the physics runs.

It shows whatever the parts and physics build last put in `dash/web/model/data/`. Until
`data/manifest.json` exists it shows the current bodywork (`teryx/web/virtual/teryx.glb`, copied in
by the Pages build).

### What to put in `dash/web/model/data/`

`manifest.json` (every key but `glb` is optional):

```json
{
  "title": "Teryx parts model",
  "built": "2026-12-05",
  "note": "Shown on the About tab.",
  "glb": "teryx-parts.glb",
  "layers": [
    {"id": "chassis", "label": "Chassis", "on": true},
    {"id": "motor", "label": "Motor", "note": "Shinegle 7.5 kW + reduction box"},
    {"id": "body", "label": "Body", "nodes": ["Bonnet", "Bed"]}
  ],
  "fit": {
    "focus": "Motor",
    "items": [
      {"label": "Motor to frame rail", "value": "18 mm", "ok": true, "focus": "Motor"},
      {"label": "Prop shaft angle at full droop", "value": "14°", "ok": false, "note": "over 12°"}
    ]
  },
  "physics": "physics.json"
}
```

- The GLB: metres, Y up, x forward, origin on the ground at mid-wheelbase (the same frame as the sim).
- A mesh joins a layer if it or a parent has the Blender custom property `layer` (exported as glTF
  extras) equal to the layer id, or is named in the layer's `nodes`, or its (or a parent's) name
  starts with the layer id. Anything left over goes in "Everything else". With no `layers` list,
  each top-level node is its own toggle.
- Custom properties `mass_kg` and `note` on a node show when you tap it.
- Any glTF animations in the GLB (suspension travel, tray lift, a baked rigid body run) show on
  the Physics tab by name, with play, pause, loop, speed and a time slider.
- `physics` can be one file name or a list of `{"file": "...", "label": "...", "note": "..."}`.
  Each file is a recorded run: `{"dt": 0.02, "nodes": ["Body", "WheelFL"], "frames": [[x, y, z, qx, qy, qz, qw, ...7 numbers per node], ...]}`
  with local positions and rotations for nodes named in the GLB.
- Fit items with `"ok": false` show red, `true` green. `focus` zooms to that node and, with
  See-through on, keeps it solid while everything else fades.

### Rules

- This folder goes on the public site: **no scans or photos** (they show Sam's place), and keep
  each file under 25 MB. `tests/test_model_viewer.py` checks both, and that fit and physics only
  name nodes that are in the GLB.
- Pages redeploys on every merge to main that touches `dash/web`.
