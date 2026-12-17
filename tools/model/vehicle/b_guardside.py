"""FrontGuardSide: the red side of the front guard seen from the right: the band over the wheel arch, the leg behind
the wheel, and the sloping cowl face beside the A pillar foot. (The top of the guard is part of FrontClip.)"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys, json; sys.path.insert(0, HERE)
from mesalib import *
p=Panel("FrontGuardSide","right",np.arange(0.30,1.32,0.002),np.arange(0.55,1.20,0.002))
p.sample(lambda col,r,X: is_red(col)&(r>0.45), far=1.02, peel=1, lr_tol=0.06); p.colour_view(1.02)
U,V,R=p.U,p.V,p.R
side=np.isfinite(R)&(R>0.665)
cowl=np.isfinite(R)&(R<=0.665)&(U<0.58)&(V>0.84)
p.outline(p.tidy(side|cowl,close=15,open_=7,keep=1),close=15,open_=7,tol=0.005,s_mm=4.0,straight=0.008)
fnS,memS,_=p.datum(side,du=3,dv=2,tol=0.008,limit=side,connect=False,total=3)
fnC,memC,_=p.datum(cowl,du=1,dv=1,tol=0.010,limit=cowl,connect=False)
p.faces.append(dict(fn=fnS,polys=p.rings(p.tidy(side&p.mU,close=9,open_=5,keep=1),tol=0.005)))
p.faces.append(dict(fn=fnC,polys=p.rings(p.tidy(cowl&p.mU,close=9,open_=5,keep=1),tol=0.005)))
# shoulder: the top edge of the side band, where it turns over into the guard's top (FrontClip carries on from there)
xs=p.us[(side&p.mU).any(1)]; sh=np.array([[x,p.vs[(side&p.mU)[i]].max()] for i,x in enumerate(p.us) if (side&p.mU)[i].sum()>3])
k=np.polyfit(sh[:,0],sh[:,1],3); print("shoulder y(x) fit:",np.round(k,4).tolist(),"x %.2f..%.2f"%(sh[0,0],sh[-1,0]))
json.dump(dict(k=[float(v) for v in k],x0=float(sh[0,0]),x1=float(sh[-1,0])),open(WORK+'/p/shoulder.json','w'))
top_open=lambda ring: (ring[:,1]>np.polyval(k,ring[:,0])-0.012)&(ring[:,0]>0.60)
p.compose(a=0.2,open_edge=top_open)
p.rim(W=0.035,med=15,sig=8.0,face_in=0.015,uniform=[lambda r: ~top_open(r)&(r[:,0]>0.66)])
p.stats(); p.picture(WORK+'/p/b_guardside_plan.jpg')
p.rU=np.array([float(min(fnS(u,v),0.74)) for u,v in p.ring])-0.035
V3,T3=p.mesh(step=0.006,W=0.03,M=10,skirt=True,lip_in=0.0)
# measurement only: the shoulder line it writes is used by b_clip.py, which draws the guard side itself as part of the one-piece front
