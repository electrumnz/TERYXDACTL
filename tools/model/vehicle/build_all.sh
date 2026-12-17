#!/bin/bash
# Draw every bodywork part from the scan and pack them for the Blender build.
#   tools/model/vehicle/build_all.sh /path/to/1-whole-teryx.glb [bundle.npz]
# Then build the GLBs (build_teryx.py, build_parts.py) and check: partcheck.py, proof.py, facecheck.py <glb> (README.md).
# Work files (squared scan, reference views, drawn parts, check pictures) go in $TERYX_VEHICLE_WORK (default /tmp/vb).
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
export TERYX_VEHICLE_WORK=${TERYX_VEHICLE_WORK:-/tmp/vb}
W=$TERYX_VEHICLE_WORK
mkdir -p "$W/p" "$W/parts"
[ -f "$W/whole_sq.glb" ] || python3.13 "$HERE/../../scan/vehicle_square.py" "$1" "$W/whole_sq.glb"
[ -f "$W/ref/top.png" ] || python3.13 "$HERE/refviews.py" "$W/whole_sq.glb" "$W/ref"
# b_guardside and b_nose only measure (shoulder and lip lines) for b_clip; b_pockets needs b_clip's height map
for s in b_guardside b_nose b_clip b_pockets b_bumper b_bed b_cage b_roof b_screen b_wheels b_side b_cab b_misc; do
  echo "== $s"; python3.13 "$HERE/$s.py" 2>&1 | grep -v "Warning\|warn" || true
done
python3.13 "$HERE/bundle.py" ${2:+--out "$2"}
