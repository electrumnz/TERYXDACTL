"""a 3/4 picture of the parts so far (simple ray render), to judge the look"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
from vlib import Caster
from PIL import Image
def iso(path, names=None, eye=(3.2,2.2,2.6), target=(0,0.8,0), fov=28, size=(1400,900), scan=False):
    parts=load_parts(names); vs=[];fs=[];cols=[];n=0
    for nm,V,T,c in parts: vs.append(V); fs.append(T+n); n+=len(V); cols.append(np.tile(np.array(c,float),(len(T),1)))
    m=trimesh.Trimesh(np.vstack(vs),np.vstack(fs),process=False); fc=np.vstack(cols); c=Caster(m)
    eye=np.array(eye,float); tg=np.array(target,float); f=tg-eye; f/=np.linalg.norm(f); r=np.cross(f,[0,1,0]); r/=np.linalg.norm(r); u=np.cross(r,f)
    W,H=size; t=math.tan(math.radians(fov)/2); ii,jj=np.meshgrid(np.arange(W),np.arange(H))
    d=f+((ii.ravel()+.5)/W*2-1)[:,None]*t*W/H*r+(1-(jj.ravel()+.5)/H*2)[:,None]*t*u; d/=np.linalg.norm(d,axis=1)[:,None]
    tt,ti,P=c.cast(np.tile(eye,(len(d),1)),d); ok=ti>=0
    fa=m.faces[ti[ok]]; b=trimesh.triangles.points_to_barycentric(m.vertices[fa],P[ok]); nn=np.einsum("ij,ijk->ik",b,m.vertex_normals[fa]); nn/=np.linalg.norm(nn,axis=1)[:,None]+1e-12
    nn=nn*np.where((nn*d[ok]).sum(1)>0,-1.0,1.0)[:,None]
    L=np.array([0.35,0.85,0.4]); L/=np.linalg.norm(L); hv=L-d[ok]; hv/=np.linalg.norm(hv,axis=1)[:,None]
    sh=0.22+0.78*np.clip(nn@L,0,1)+0.25*np.clip((nn*hv).sum(1),0,1)**40
    img=np.full((H*W,3),235.0); img[ok]=np.clip(fc[ti[ok]]*sh[:,None],0,255)
    Image.fromarray(img.reshape(H,W,3).astype(np.uint8)).save(path,quality=90); print(path)
if __name__=="__main__":
    e={"fr":(3.4,1.9,2.4),"rr":(-3.6,2.1,2.4),"fl":(3.4,1.9,-2.4),"top":(0.3,5.5,0.1),"front":(4.5,1.2,0.0)}[sys.argv[2]]
    iso(sys.argv[1],eye=e,names=sys.argv[3].split(',') if len(sys.argv)>3 else None)
