# Find the camera pose of each photo against the textured scan: SIFT matches between photo and scan renders,
# 3D points from ray casts into the scan, then solvePnP RANSAC. Repeats from the found pose to tighten it.
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.environ.get("TERYX_FIT_DIR", "/tmp/teryx-fit")   # work dir: ph/ photos, poses.json, renders
sys.path.insert(0, HERE)
import sys, os, json, glob, numpy as np, cv2

from camlib import look_R, render
from lib import load, SCAN, bvh
from mathutils import Vector
B=bvh(load(SCAN))
L=900   # working long side
def intr(w,h): return np.diag([24/43.27*np.hypot(w,h)]*2+[1.0]) + np.array([[0,0,w/2],[0,0,h/2],[0,0,0]])
sift=cv2.SIFT_create(4000)
def feats(img): 
    g=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY); return sift.detectAndCompute(g,None)
def pts3d(c,kp):
    K=intr(c["w"],c["h"]); K[0,0]=K[1,1]=c["f"]; R=np.array(c["R"]); eye=np.array(c["eye"])
    out=[]
    for k in kp:
        u,v=k.pt; d=np.linalg.inv(K)@[u,v,1]; dw=R.T@d; dw/=np.linalg.norm(dw)
        h=B.ray_cast(Vector(eye),Vector(dw),20)
        out.append(np.array(h[0]) if h[0] is not None and h[0][1]>0.03 else None)
    return out
def solve(photo, rimg, c):
    kp1,d1=feats(photo); kp2,d2=feats(rimg)
    if d1 is None or d2 is None: return None
    m=cv2.BFMatcher().knnMatch(d2,d1,k=2); good=[a for a,b in m if a.distance<0.8*b.distance]
    if len(good)<12: return None
    P=pts3d(c,[kp2[g.queryIdx] for g in good])
    obj=[];img=[]
    for g,p in zip(good,P):
        if p is not None: obj.append(p); img.append(kp1[g.trainIdx].pt)
    if len(obj)<12: return None
    h,w=photo.shape[:2]; K=intr(w,h)
    ok,rv,tv,inl=cv2.solvePnPRansac(np.array(obj,np.float64),np.array(img,np.float64),K,None,reprojectionError=6,iterationsCount=3000)
    if not ok or inl is None: return None
    R=cv2.Rodrigues(rv)[0]; eye=(-R.T@tv).ravel()
    return len(inl), R, eye
def cam(name,R,eye,w,h): return {"name":name,"R":np.asarray(R).tolist(),"eye":np.asarray(eye).tolist(),"f":float(intr(w,h)[0,0]),"w":w,"h":h}
photos={os.path.basename(p)[:-4]:p for p in sorted(glob.glob(W+"/ph/*.jpg"))}
only=sys.argv[1].split(",") if len(sys.argv)>1 else list(photos)
# coarse ring
ring=[]
for ori,(w,h) in (("L",(480,360)),("P",(360,480))):
    for az in range(0,360,20):
        for hh in (1.0,1.6):
            for dist,tgt in ((2.0,(0.9,0.75,0)),(3.6,(0.1,0.9,0)),(2.0,(-1.0,0.8,0))):
                a=np.radians(az); eye=np.array(tgt)+[dist*np.cos(a),0,dist*np.sin(a)]; eye[1]=hh
                ring.append(cam(f"{ori}_{az}_{hh}_{dist}_{tgt[0]}",look_R(eye,tgt),eye,w,h))
if not os.path.exists(W+"/ring/done"):
    render(ring,W+"/ring"); open(W+"/ring/done","w").write("1")
res={}
for nm in only:
    ph=cv2.imread(photos[nm]); s=L/max(ph.shape[:2]); ph=cv2.resize(ph,None,fx=s,fy=s,interpolation=cv2.INTER_AREA)
    h,w=ph.shape[:2]; ori="L" if w>h else "P"
    small=cv2.resize(ph,(480,360) if ori=="L" else (360,480),interpolation=cv2.INTER_AREA)
    best=None
    for c in ring:
        if c["name"][0]!=ori: continue
        r=solve(small,cv2.imread(f"{W}/ring/{c['name']}.png"),c)
        if r and (best is None or r[0]>best[0]): best=r
    if best is None: print(nm,"no coarse match"); continue
    print(nm,"coarse inliers",best[0],"eye",np.round(best[2],2))
    n,R,eye=best
    for it in range(3):
        c=cam(f"{nm}_it{it}",R,eye,w,h); render([c],W+"/ref")
        r=solve(ph,cv2.imread(f"{W}/ref/{c['name']}.png"),c)
        if not r: break
        n,R,eye=r; print("  refine",it,"inliers",n,"eye",np.round(eye,2))
    res[nm]=cam(nm,R,eye,w,h); res[nm]["inliers"]=int(n)
old=json.load(open(W+"/poses.json")) if os.path.exists(W+"/poses.json") else {}
old.update(res); json.dump(old,open(W+"/poses.json","w"),indent=1)
