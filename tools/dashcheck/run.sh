#!/usr/bin/env bash
# Whole check, repeatable: python tools/dashcheck/run.sh OUTDIR [--sculpt]
#   --sculpt   rebuild cad/dash/out/rex_*.ply and the printed pieces first (about 10 minutes)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../.." && pwd)"
OUT="${1:?OUTDIR}"; shift || true
if [[ "${1:-}" == "--sculpt" ]]; then
  # smooth copy first (no leather grain) for the shape-edge check, then the real one
  python3 "$ROOT/cad/dash/rex_sculpt.py" --plain > /dev/null
  rm -rf "$OUT/plain_ply"; mkdir -p "$OUT/plain_ply"; cp "$ROOT"/cad/dash/out/rex_*.ply "$OUT/plain_ply/"
  python3 "$ROOT/cad/dash/rex_sculpt.py" > /dev/null
  # the printed pieces (about 4 minutes), so clash.py tests the car against what is printed, cuts and all
  python3 "$ROOT/cad/dash/rex_parts.py" > "$OUT/parts.log"
fi
REF="$HERE/reference.json"
TAG="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo local)"
mkdir -p "$OUT/render"
NO_VEHICLE=1 python3 "$HERE/render.py" "$REF" "$OUT/render" | grep -E "camera|wrote"
PLAIN="${PLAIN_PLY:-$OUT/plain_ply}"
if [[ -f "$PLAIN/rex_body.ply" ]]; then SHAPE_ONLY=1 PLY_DIR="$PLAIN" python3 "$HERE/render.py" "$REF" "$OUT/render" | grep -E "wrote"; fi
python3 "$HERE/compare.py" "$REF" "$OUT/render" "$OUT" > "$OUT/compare.log"
python3 "$HERE/sections.py" "$OUT"
python3 "$HERE/clash.py" "$OUT" "$OUT/render"
MOGE="${MOGE_DIR:-/mnt/project-files/printed-dash/check/moge}"
if [[ -f "$MOGE/point_cloud.ply" ]]; then python3 "$HERE/depth.py" "$MOGE" "$OUT/render" "$OUT" > /dev/null; python3 "$HERE/steps.py" "$MOGE" "$OUT/render" "$OUT" > /dev/null; fi
python3 "$HERE/lines_mm.py" "$OUT/render" "$OUT" > /dev/null
for f in 0.85 1.15; do      # how much the answers lean on the focal length (4 corners pin it to about +-15%)
  FOCAL_SCALE=$f NO_VEHICLE=1 python3 "$HERE/render.py" "$REF" "$OUT/render_f$f" > /dev/null
  python3 "$HERE/compare.py" "$REF" "$OUT/render_f$f" "$OUT/focal_$f" > /dev/null
done
python3 "$HERE/report.py" "$REF" "$OUT/render" "$OUT" "($TAG)"
python3 - "$OUT" <<'PY'
import json, sys, os
o = sys.argv[1]
a = json.load(open(os.path.join(o, "report.json")))
rng = {}
for f in ("0.85", "1.15"):
    for m in json.load(open(os.path.join(o, f"focal_{f}", "report.json")))["misses"]:
        rng.setdefault(m["what"], []).append(abs(m["px"]))
with open(os.path.join(o, "report.md"), "a") as fh:
    fh.write("\n## Same misses with the focal length 15% shorter / longer (px)\n\n| what | px | -15% | +15% |\n|---|---|---|---|\n")
    for m in a["misses"]:
        r = rng.get(m["what"], ["-", "-"])
        fh.write(f"| {m['what']} | {abs(m['px'])} | {r[0]} | {r[1] if len(r) > 1 else '-'} |\n")
PY
echo "done: $OUT/report.md"
