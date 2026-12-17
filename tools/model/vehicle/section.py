"""Section cut: the scan (white) against the drawn parts (one colour each) on the same plane, with a grid.
The quickest way to see WHY a part is off.   usage: section.py axis value u0 u1 v0 v1 out.png [axis value ... out.png]
axis z: plot x (horizontal) against y; axis x: plot z against y; axis y: plot x against z"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
sys.path.insert(0, HERE)
from mesalib import *
from PIL import Image, ImageDraw
import trimesh
_scan=None
def scan():
    global _scan
    if _scan is None:
        m=trimesh.load(WORK+'/whole_sq.glb',force='mesh',process=False); _scan=trimesh.Trimesh(m.vertices,m.faces,process=False)
    return _scan
_parts=None
def parts():
    global _parts
    if _parts is None: _parts=load_parts(None)
    return _parts
AX={'z':(2,0,1),'x':(0,2,1),'y':(1,0,2)}
def section(axis,val,u0,u1,v0,v1,out,scale=1500,only=None):
    a,iu,iv=AX[axis]; n=np.zeros(3); n[a]=1; o=n*val
    W,H=int((u1-u0)*scale),int((v1-v0)*scale); im=Image.new('RGB',(W,H),(18,18,18)); d=ImageDraw.Draw(im)
    def P(p): return ((p[iu]-u0)*scale,(v1-p[iv])*scale)
    g=0.05 if (u1-u0)<1.2 else 0.1
    for t in np.arange(np.ceil(u0/g)*g,u1,g): d.line([((t-u0)*scale,0),((t-u0)*scale,H)],fill=(45,45,45)); d.text(((t-u0)*scale+2,H-12),"%.2f"%t,fill=(120,120,120))
    for t in np.arange(np.ceil(v0/g)*g,v1,g): d.line([(0,(v1-t)*scale),(W,(v1-t)*scale)],fill=(45,45,45)); d.text((2,(v1-t)*scale+1),"%.2f"%t,fill=(120,120,120))
    segs=trimesh.intersections.mesh_plane(scan(),n,o)
    for s in segs: d.line([P(s[0]),P(s[1])],fill=(255,255,255),width=2)
    cols=[(255,80,80),(80,200,255),(120,255,120),(255,200,60),(255,120,255),(160,160,255),(255,160,100),(100,255,220)]; k=0; leg=[]
    for name,V,F,col in parts():
        if only and not any(name.startswith(o_) for o_ in only): continue
        lo=V.min(0); hi=V.max(0)
        if not (lo[a]<=val<=hi[a]) or hi[iu]<u0 or lo[iu]>u1 or hi[iv]<v0 or lo[iv]>v1: continue
        try: sg_=trimesh.intersections.mesh_plane(trimesh.Trimesh(V,F,process=False),n,o)
        except Exception: continue
        if len(sg_)==0: continue
        c=cols[k%len(cols)]; k+=1; leg.append((name,c))
        for s in sg_: d.line([P(s[0]),P(s[1])],fill=c,width=1)
    for i,(nm,c) in enumerate(leg): d.text((W-150,4+11*i),nm,fill=c)
    d.text((4,2),f"{axis}={val}",fill=(255,255,0)); im.save(out); return im
if __name__=="__main__":
    a=sys.argv[1:]
    while a:
        section(a[0],float(a[1]),*map(float,a[2:6]),a[6]); a=a[7:]
