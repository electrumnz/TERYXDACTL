# Fitting the body model to the scan and the photos

These scripts check `teryx/web/virtual/teryx.glb` against Sam's 3D scan and his photos. The scan
and the photos stay out of the repo, so point the scripts at them:

    export TERYX_SCAN=/path/to/teryx-scan-aligned.glb   # scan in the sim frame (x fwd, y up, z right)
    export TERYX_FIT_DIR=/tmp/teryx-fit                 # work dir: put upright photos in $TERYX_FIT_DIR/ph/

They run on Blender's Python (`python3.13` with `bpy`, plus `trimesh rtree scipy matplotlib
opencv-python-headless`).

| script | what it does |
|---|---|
| `hf.py` | height maps of the scan's front from above, the front and the side (`hf_scan.npz`) |
| `hfcmp.py model.glb out.png` | the model's sections over the scan's (across, along, and in plan) |
| `match.py [photo,...]` | finds the camera for each photo: SIFT matches between the photo and renders of the textured scan, 3D points by ray casting into the scan, then solvePnP RANSAC. Writes `poses.json` |
| `pick.py PHOTO u,v ...` | a pixel in a photo to the 3D point on the scan |
| `tri.py A u,v B u,v` | one point seen in two photos to a 3D point (for parts the scan lost, like shiny red edges) |
| `look.sh model.glb tag PHOTO ...` | renders the model from each photo's camera and lays it over the photo (outline and see-through) |
| `render_scan.py`, `render_shape.py` | the renderers the others use |

How the front was rebuilt on 16 Dec 2026: sizes and curves measured off the scan (`hf.py`), then
the parts the scan lost (outer guard edges, headlight pockets) placed from the photos with `pick.py`
and `tri.py`, and the result checked with `look.sh` from every photo spot that `match.py` could solve.
