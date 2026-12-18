#!/bin/bash
W=${TERYX_FIT_DIR:-/tmp/teryx-fit}; HERE=$(cd "$(dirname "$0")" && pwd)
# look.sh model.glb tag [photo...] : clay renders from each photo's solved camera + blend with photo
G=$1; T=$2; shift 2
cd "$W"
python3 -c "
import json,sys; p=json.load(open('poses.json')); json.dump([p[k] for k in sys.argv[1:]],open('_l.json','w'))" "$@"
python3.13 "$HERE/render_shape.py" -- "$G" _l.json "$W/look_$T" >/dev/null 2>&1
python3 - "$W" "$T" "$@" <<'PY'
import cv2,numpy as np,sys
W=sys.argv[1]; T=sys.argv[2]; outs=[]
for k in sys.argv[3:]:
    ph=cv2.imread(f"{W}/ph/{k}.jpg"); s=900/max(ph.shape[:2]); ph=cv2.resize(ph,None,fx=s,fy=s)
    r=cv2.imread(f"{W}/look_{T}/{k}.png",cv2.IMREAD_UNCHANGED); r=cv2.resize(r,(ph.shape[1],ph.shape[0]))
    a=r[:,:,3:4]/255.0; rgb=r[:,:,:3]
    blend=(ph*(1-0.6*a)+rgb*0.6*a).astype(np.uint8)
    edges=cv2.Canny(cv2.cvtColor(rgb,cv2.COLOR_BGR2GRAY),40,120); e2=ph.copy(); e2[edges>0]=(0,255,255)
    outs.append(np.hstack([e2,blend]))
w=max(o.shape[1] for o in outs); outs=[cv2.copyMakeBorder(o,0,0,0,w-o.shape[1],cv2.BORDER_CONSTANT) for o in outs]
cv2.imwrite(f"{W}/look_{T}.jpg",np.vstack(outs),[cv2.IMWRITE_JPEG_QUALITY,85])
PY
