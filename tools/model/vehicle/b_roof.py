"""Roof: black moulded hard top. Outline, crown and edge roll measured off the scan; the scan cannot see the
pocket pattern on top (it comes out as mush), so the pockets are laid out from Sam's roof photos."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
p=Panel("Roof","top",np.arange(-0.90,0.45,0.002),np.arange(-0.85,0.8501,0.002))
p.sample(lambda col,r,X: (r>1.80)&(r<2.1), far=2.3, peel=1, lr_tol=0.06)
U,V,R=p.U,p.V,p.R
seen=p.tidy(p.seen&(U<0.26),close=61,open_=21,keep=1)
# designed outline: straight sides (half width a line in x), square ends, rounded corners
xs=p.us[seen.any(1)]; x0,x1=np.percentile(xs,1),np.percentile(xs,99)
hw=np.array([[x,0.5*(p.vs[seen[i]].max()-p.vs[seen[i]].min())] for i,x in enumerate(p.us) if seen[i].sum()>50 and x0+0.25<x<x1-0.12])
print(np.round(hw[::40],3).tolist())
k=np.polyfit(hw[:,0],hw[:,1],1); print("roof x %.3f..%.3f, half width %.3f at rear, %.3f at front"%(x0,x1,np.polyval(k,x0),np.polyval(k,x1)))
half=lambda x: np.minimum(np.polyval(k,x),0.715)   # sides run parallel over the rear part
xm=float((0.715-k[1])/k[0])
trap=sg.Polygon([(x0,-0.715),(xm,-0.715),(x1,-half(x1)),(x1,half(x1)),(xm,0.715),(x0,0.715)])
rc=0.07; out=trap.buffer(-rc).buffer(rc,resolution=12)
p.polyU=np.array(out.exterior.coords)[:-1]; p.mU=p.raster(p.polyU)
fn,mem,pol=p.datum(p.mU&np.isfinite(R)&(R>1.88),du=2,dv=2,even=True,tol=0.012,limit=p.mU,connect=False)
p.faces.append(dict(fn=fn,polys=[np.array(out.buffer(-0.05).exterior.coords)[:-1]]))
p.compose()
p.rim(W=0.09,med=21,sig=12.0,face_in=0.03,uniform=[lambda r: np.ones(len(r),bool)])
p.stats("roof before pockets")
def pockets(p):
    # 6 channels across, 3 pockets along each (count and sizes read off the roof photos, not the scan)
    H=np.zeros(p.U.shape); depth=0.014; wall=0.012
    xa,xb=x0+0.13,x1-0.16; L=(xb-xa-2*0.05)/3
    for i in range(6):
        for j in range(3):
            xc=xa+L/2+j*(L+0.05); wch=(half(p.U)-0.075)*2/6; zc=(i-2.5)*wch
            dx=L/2-np.abs(p.U-xc); dz=(wch/2-0.018)-np.abs(p.V-zc)
            H=np.minimum(H,-depth*sm(np.minimum(dx,dz)/wall))
    return H
p.add(pockets)
p.rU=fn(p.ring[:,0],p.ring[:,1])-0.075
V3,T3=p.mesh(step=0.007,W=0.07,M=14,skirt=True,lip_in=0.015)
save_part("Roof",V3,T3,BLACK,"cab")
# knob on the centre rib near the front (seen in the photos)
kn=lathe([(0.0,0.0),(0.022,0.0),(0.022,0.012),(0.012,0.03),(0.0,0.03)],(x1-0.22,float(fn(x1-0.22,0.0)),0.0),(0,1,0),n=16,cap_end=True)
save_part("RoofKnob",*kn,(150,150,150),"cab")
