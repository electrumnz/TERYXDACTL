"""FrontNose: the red face of the nose seen from the front: everything below the nose's leading line (the 'lip'),
down to the fangs beside the grille opening and the lower edges of the guard fronts. FrontClip (top view) rolls
over the lip and stops; this panel carries on down, drawn in the view that sees it square-on."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys, json; sys.path.insert(0, HERE)
from mesalib import *
p=Panel("FrontNose","front",np.arange(-0.80,0.8001,0.002),np.arange(0.55,1.15,0.002))
p.sample(lambda col,r,X: is_red(col)&(r>0.9)&(r<1.6), far=1.9, peel=1, lr_tol=0.06); p.colour_view(1.9)
U,V,R=p.U,p.V,p.R; ok=np.isfinite(R)
# leading line: for each z the height where the red surface is furthest forward
Rf=ndi.gaussian_filter(np.where(ok,R,-9.0),2.0); col_ok=ok.sum(1)>12
ytip=np.array([p.vs[np.argmax(Rf[i])] if col_ok[i] else np.nan for i in range(len(p.us))])
g=np.isfinite(ytip); half=np.abs(p.us); tab_z=np.arange(0,0.72,0.02)
tab_y=np.array([np.nanmedian(ytip[g&(np.abs(half-z)<0.015)]) if (g&(np.abs(half-z)<0.015)).sum()>2 else np.nan for z in tab_z])
gg=np.isfinite(tab_y); tab_y=np.interp(tab_z,tab_z[gg],tab_y[gg]); tab_y=ndi.gaussian_filter1d(tab_y,1.5,mode='nearest')
print("lip height by |z|:"," ".join("%.2f:%.3f"%(z,y) for z,y in zip(tab_z[::3],tab_y[::3])))
json.dump(dict(z=tab_z.tolist(),y=tab_y.tolist()),open(WORK+'/p/lip.json','w'))
lip=np.interp(np.abs(U),tab_z,tab_y)
face=ok&(V<lip+0.004)
p.outline(p.tidy(face,close=15,open_=5,keep=1),close=15,open_=5,tol=0.004,s_mm=3.0,straight=0.006)
fn,mem,_=p.datum(face&p.mU,du=6,dv=2,even=True,tol=0.008,limit=face&p.mU,connect=False,iters=5)
p.faces.append(dict(fn=fn,polys=[p.polyU]))
top_open=lambda ring: ring[:,1]>np.interp(np.abs(ring[:,0]),tab_z,tab_y)-0.012
p.compose(open_edge=top_open)
p.rim(W=0.03,med=15,sig=8.0,face_in=0.012,uniform=[lambda r: ~top_open(r)])
p.stats(); p.picture(WORK+'/p/b_nose_plan.jpg')
p.rU=fn(p.ring[:,0],p.ring[:,1])-0.03
V3,T3=p.mesh(step=0.006,W=0.027,M=10,skirt=True,lip_in=0.0)
# measurement only: the lip line it writes is used by b_clip.py, which draws the nose return itself as part of the one-piece front
