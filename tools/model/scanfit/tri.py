# Triangulate one point seen in two photos: tri.py A u,v B u,v
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.environ.get("TERYX_FIT_DIR", "/tmp/teryx-fit")   # work dir: ph/ photos, poses.json, renders
sys.path.insert(0, HERE)
import sys,json,numpy as np
P=json.load(open(W+"/poses.json"))
def ray(k,uv):
    p=P[k]; R=np.array(p["R"]); e=np.array(p["eye"]); f=p["f"]; w,h=p["w"],p["h"]
    u,v=map(float,uv.split(",")); d=R.T@np.array([(u-w/2)/f,(v-h/2)/f,1.0]); return e,d/np.linalg.norm(d)
args=sys.argv[1:]
for i in range(0,len(args),4):
    e1,d1=ray(args[i],args[i+1]); e2,d2=ray(args[i+2],args[i+3])
    A=np.stack([d1,-d2],1); t,*_=np.linalg.lstsq(A,e2-e1,rcond=None)
    p1=e1+t[0]*d1; p2=e2+t[1]*d2; print(args[i+1],args[i+3],np.round((p1+p2)/2,3),"gap",round(float(np.linalg.norm(p1-p2)),3))
