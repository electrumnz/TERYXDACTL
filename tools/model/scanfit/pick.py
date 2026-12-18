# Photo pixel -> 3D point on the scan, using the solved camera for that photo.
# usage: python3.13 pick.py PHOTO u,v [u,v ...]   (pixels in the 900-long-side working image)
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.environ.get("TERYX_FIT_DIR", "/tmp/teryx-fit")   # work dir: ph/ photos, poses.json, renders
sys.path.insert(0, HERE)
import sys, json, numpy as np
from lib import load, SCAN, bvh
from mathutils import Vector
B=bvh(load(SCAN)); p=json.load(open(W+"/poses.json"))[sys.argv[1]]
R=np.array(p["R"]); eye=np.array(p["eye"]); f=p["f"]; w,h=p["w"],p["h"]
for a in sys.argv[2:]:
    u,v=map(float,a.split(",")); d=R.T@np.array([(u-w/2)/f,(v-h/2)/f,1.0]); d/=np.linalg.norm(d)
    hit=B.ray_cast(Vector(eye),Vector(d),20)
    print(a, None if hit[0] is None else tuple(round(c,3) for c in hit[0]))
