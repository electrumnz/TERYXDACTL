# Dash checker

An independent check of the printed T. rex dash (`cad/dash/`) against the one reference picture Sam
confirmed, `armour_driver.jpg` (driver's-seat view). It does not change the design.

```
pip install numpy scipy scikit-image trimesh manifold3d bpy opencv-python-headless pillow rtree
python cad/dash/rex_sculpt.py                  # if cad/dash/out/ is stale
tools/dashcheck/run.sh OUTDIR                  # about 2 minutes
```

How it works:

1. `camfit.py` solves the photo's camera (position, aim and focal length) from the screen picture's four
   corners only. Nothing else is nudged to fit, so everything off the screen lands in true perspective.
2. `render.py` renders the dash from that camera in flat test colours (one per leather panel, red piping,
   spikes, speaker plates, screen), plus surface direction, depth and a plain grey clay picture.
3. `compare.py` compares with the photo: dash outline, every stretch of red line (heat map), spikes,
   speaker rings, shape edges (hood sides, bulge under the screen) and a rough shading map. Misses are in
   photo pixels and in mm at the dash surface, ranked biggest first.
4. `sections.py` cuts the model through the screen and under it (hood wall angle, how far the bulge stands out).
5. `report.py` writes zoomed side-by-sides and `report.md`. `run.sh` also reruns the compare with the
   focal length 15% shorter and longer, to show which misses depend on the camera guess.

6. `depth.py` (needs `run_moge.py` once, fal key) compares depth in front of the glass and the facing
   angle of the surface per zone against MoGe's 3D estimate of the photo. `steps.py` finds hard steps in the model the photo doesn't have (14_steps.jpg). `clash.py` flags car parts in or within 2.5 mm of the printed pieces (cad/dash/out/parts, built by `--sculpt`), and in the 4 mm skin of the solid sculpt.

`reference.json` holds what was traced off the photo by hand (screen corners, dash outline, steering
wheel to ignore, shape edges, names for each stretch of red line). Red lines and spikes are picked out of
the photo automatically by colour.
