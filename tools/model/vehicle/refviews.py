# square-on colour + depth pictures of the squared scan (or a model GLB), all to one scale
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys, os, numpy as np; sys.path.insert(0, HERE)
from vlib import *
src,out=sys.argv[1:3]; PX=float(sys.argv[3]) if len(sys.argv)>3 else 0.002
os.makedirs(out,exist_ok=True)
SPEC={"top":((0,1.0,0),3.6,2.0,2.3),"right":((0,1.0,0),3.6,2.1,1.02),"left":((0,1.0,0),3.6,2.1,1.02),
      "front":((0,1.0,0),2.0,2.1,1.85),"rear":((0,1.0,0),2.0,2.1,1.85),"under":((0,1.0,0),3.6,2.0,1.02)}
def load_model(path):
    s=trimesh.load(path,process=False); ms=[]; cols=[]
    for n in s.graph.nodes_geometry:
        T,gn=s.graph[n]; m=s.geometry[gn].copy(); m.apply_transform(T)
        try: c=np.array(m.visual.material.main_color[:3],float)
        except Exception: c=np.array([150,150,150.])
        ms.append(m); cols.append(np.tile(c,(len(m.faces),1)))
    g=trimesh.util.concatenate([trimesh.Trimesh(m.vertices,m.faces,process=False) for m in ms]); return g,np.vstack(cols)
is_scan = "--model" not in sys.argv
if is_scan:
    g,uv,tex=load(src); c=Caster(g,uv,tex)
else:
    g,fc=load_model(src); c=Caster(g)
for v,(cen,w,h,start) in SPEC.items():
    look,right,up=(np.array(a,float) for a in VIEWS[v])
    rgb,d,P=ortho(c,v,cen,w,h,PX,start=start+ (1.0 if v=="top" else 0) - (0 if v!="under" else 0))
    if not is_scan:
        W,H=int(round(w/PX)),int(round(h/PX))
        ii,jj=np.meshgrid(np.arange(W),np.arange(H))
        O=np.array(cen)+((ii.ravel()-W/2+.5)*PX)[:,None]*right+((H/2-jj.ravel()-.5)*PX)[:,None]*up-look*(start+(1.0 if v=="top" else 0))
        t,ti,PP=c.cast(O,np.tile(look,(len(O),1))); ok=ti>=0
        n=g.face_normals[ti[ok]]; L=np.array([0.3,0.5,0.2]) ; L=-look*0.8+up*0.5+right*0.3; L/=np.linalg.norm(L)
        sh=0.35+0.65*np.clip(np.abs(n@L),0,1)
        img=np.zeros((H*W,3)); img[ok]=fc[ti[ok]]*sh[:,None]; rgb=img.reshape(H,W,3).clip(0,255).astype(np.uint8)
    Image.fromarray(rgb).save(f"{out}/{v}.png"); np.save(f"{out}/{v}_d.npy",d.astype(np.float32))
    print(v,rgb.shape,"hit %.0f%%"%(100*np.isfinite(d).mean()))
