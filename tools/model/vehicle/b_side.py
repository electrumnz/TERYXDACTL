"""Cab side mouldings (dark plastic): seat-base side cover with its louvre ribs, sill, kick panel under the red guard.
Right view, both sides averaged. The scan's two sides disagree by ~2 cm here, so each piece is one smooth measured face
with a straightened outline and a uniform rolled edge."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
grey=lambda col: (~is_red(col))
def piece(name, us, vs, zlo, zhi, region, du=2, dv=2, tol=0.012, W=0.035, depth=0.04, straight=0.010, extra=None, close=21, open_=11, save=True, holes=()):
    p=Panel(name,"right",us,vs)
    p.sample(lambda col,r,X: grey(col)&(r>zlo)&(r<zhi), far=1.02, peel=1, lr_tol=0.25); p.colour_view(1.02)
    body=p.seen&region(p.U,p.V)
    p.outline(body,close=close,open_=open_,tol=0.006,s_mm=5.0,straight=straight)
    fn,mem,pol=p.datum(p.mU&np.isfinite(p.R),du=du,dv=dv,tol=tol,limit=p.mU,connect=False,total=max(du,dv))
    p.faces.append(dict(fn=fn,polys=[p.polyU]))
    for h in holes: p.hole(h)
    p.compose(); p.rim(W=W,med=15,sig=8.0,face_in=0.02,uniform=[lambda r: np.ones(len(r),bool)])
    if extra: p.add(extra)
    p.stats(); p.picture(f'{WORK}/p/b_{name}_plan.jpg')
    p.rU=fn(p.ring[:,0],p.ring[:,1])-depth
    V3,T3=p.mesh(step=0.007,W=W*0.9,M=10,skirt=True,lip_in=0.0)
    if save: save_part(name+"R",V3,T3,DARK,"body"); save_part(name+"L",*p.mirror(),DARK,"body")
    return p
def louvres(p):
    # three wedge ribs seen in the scan picture and Sam's side photo: flush at the top edge, 7 mm proud at the bottom
    H=np.zeros(p.U.shape)
    for (xa,ya,xb,yb) in ((-0.44,0.535,-0.10,0.575),(-0.42,0.465,-0.08,0.505),(-0.38,0.395,-0.05,0.430)):
        t=np.clip((p.U-xa)/(xb-xa),0,1); yl=ya+(yb-ya)*t; d=p.V-yl          # height above the rib's lower edge
        along=sm((p.U-xa)/0.03)*sm((xb-p.U)/0.03)
        H=np.maximum(H,0.007*np.clip(1-d/0.045,0,1)*sm(d/0.004+0.5)*along*(d>-0.004))
    return H
which=sys.argv[1:] or ["cover","sill","kick"]
if "cover" in which:
    piece("SeatSideCover",np.arange(-0.70,0.16,0.002),np.arange(0.28,0.72,0.002),0.60,0.80,
          lambda U,V: (U>-0.615)&(U<0.085)&(V>0.335)&(V<0.665),extra=louvres,
          holes=[np.c_[-0.235+0.032*np.cos(np.linspace(0,2*np.pi,24,endpoint=False)),0.598+0.032*np.sin(np.linspace(0,2*np.pi,24,endpoint=False))]])
if "kick" in which:
    piece("KickPanel",np.arange(0.20,0.70,0.002),np.arange(0.22,0.88,0.002),0.62,0.80,
          lambda U,V: (U>0.26)&(U<0.62)&(V>0.30)&(V<0.82)&(V<0.33+(U-0.24)*1.75+0.10),W=0.03)
if "sill" in which:
    # sill: one measured section (median over the sill's length, both sides) carried along x. The sill is not straight:
    # its outer face sits at z 0.69 at the back, tucks in to 0.67 under the seat base and steps out to 0.73 beside the
    # floor (scan's side view at y 0.31, left and right averaged, every 4 cm), so the section's outer points follow that line
    sec=[(0.600,0.215),(0.640,0.215),(0.700,0.290),(0.712,0.310),(0.714,0.332),(0.706,0.342),(0.600,0.345)]   # (z, y)
    xk=np.arange(-0.56,0.521,0.04)
    zk=np.array([0.693,0.693,0.695,0.691,0.685,0.677,0.669,0.667,0.669,0.672,0.675,0.677,0.699,0.708,0.716,0.723,0.725,0.728,0.729,0.730,0.729,0.728,0.728,0.728,0.727,0.727,0.728,0.728])
    xs_=np.linspace(-0.56,0.50,54); dz=ndi.gaussian_filter1d(np.interp(xs_,xk,zk),1.2,mode="nearest")-0.712
    n=len(sec); V=np.array([(x,y,z+(d if z>0.62 else 0.0)) for x,d in zip(xs_,dz) for (z,y) in sec]); T=[]
    for k in range(len(xs_)-1):
        for i in range(n):
            j=(i+1)%n; a=k*n; T+=[(a+i,a+j,a+n+j),(a+i,a+n+j,a+n+i)]
    e=(len(xs_)-1)*n
    for i in range(1,n-1): T+=[(0,i+1,i),(e,e+i,e+i+1)]
    V,T=V,np.array(T)[:,::-1]
    save_part("SillR",V,T,DARK,"body"); save_part("SillL",*mirz(V,T),DARK,"body")
