"""quick looks: ray-render a set of parts (verts, faces, colour) square-on, same scale as the scan views; compare depth."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys, numpy as np; sys.path.insert(0, HERE)
from vlib import *
SPEC={"top":((0,1.0,0),3.6,2.0,3.3),"right":((0,1.0,0),3.6,2.1,1.02),"left":((0,1.0,0),3.6,2.1,1.02),
      "front":((0,1.0,0),2.0,2.1,1.85),"rear":((0,1.0,0),2.0,2.1,1.85),"under":((0,1.0,0),3.6,2.0,1.02)}
class Scene:
    def __init__(s, parts):
        """parts: list of (name, V, F, rgb)"""
        vs=[];fs=[];cols=[];pid=[];n=0; s.names=[]
        for k,(name,V,F,col) in enumerate(parts):
            vs.append(V); fs.append(F+n); n+=len(V); cols.append(np.tile(np.array(col,float),(len(F),1))); pid.append(np.full(len(F),k)); s.names.append(name)
        s.m=trimesh.Trimesh(np.vstack(vs),np.vstack(fs),process=False); s.fc=np.vstack(cols); s.pid=np.concatenate(pid)
        s.c=Caster(s.m); s.vn=s.m.vertex_normals
    def view(s, v, px=0.002, smooth=True):
        cen,w,h,start=SPEC[v]; look,right,up=(np.array(a,float) for a in VIEWS[v])
        W,H=int(round(w/px)),int(round(h/px)); ii,jj=np.meshgrid(np.arange(W),np.arange(H))
        O=np.array(cen)+((ii.ravel()-W/2+.5)*px)[:,None]*right+((H/2-jj.ravel()-.5)*px)[:,None]*up-look*start
        t,ti,P=s.c.cast(O,np.tile(look,(len(O),1))); ok=ti>=0
        f=s.m.faces[ti[ok]]
        if smooth:
            b=trimesh.triangles.points_to_barycentric(s.m.vertices[f],P[ok]); n=np.einsum("ij,ijk->ik",b,s.vn[f]); n/=np.linalg.norm(n,axis=1)[:,None]+1e-12
        else: n=s.m.face_normals[ti[ok]]
        n=n*np.where((n@look)>0,-1.0,1.0)[:,None]
        L=-look*0.55+up*0.60+right*0.55; L/=np.linalg.norm(L)
        sh=0.18+0.82*np.clip(n@L,0,1)**1.5
        img=np.zeros((H*W,3)); img[ok]=s.fc[ti[ok]]*sh[:,None]
        axis=np.argmax(np.abs(look)); d=P[:,axis].reshape(H,W)
        pid=np.full(H*W,-1); pid[ok]=s.pid[ti[ok]]
        return img.reshape(H,W,3).clip(0,255).astype(np.uint8), d, pid.reshape(H,W)
def compare(scan_dir, sc, views, out_prefix, px=0.002, tol=(0.005,0.010,0.020)):
    res={}
    for v in views:
        S=np.load(f"{scan_dir}/{v}_d.npy"); rgb,M,pid=sc.view(v,px)
        both=np.isfinite(S)&np.isfinite(M); d=np.abs(M-S)[both]
        res[v]=dict(area=float(both.sum()*px*px), med=float(np.median(d)*1000) if len(d) else None, **{f"in{int(t*1000)}":float((d<t).mean()*100) if len(d) else None for t in tol})
        Image.fromarray(rgb).save(f"{out_prefix}_{v}.png")
    return res
