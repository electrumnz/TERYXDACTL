"""Windscreen: a framed flat screen standing in front of the A pillars. Plane fitted to the scan (front view, both
sides averaged): glass lies within 5 mm of it from y 1.30 to 1.72; the lower black panel and the bar above it
stand 20-40 mm proud at the bar, the panel below it running back to flush at the bonnet; frame half width 0.63."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
Y0=1.4897; X0=0.3766; K=-0.6198          # x = X0 + K (y - Y0)
n=np.array([1,-K,0.0]); n/=np.linalg.norm(n); b=np.array([K,1,0.0]); b/=np.linalg.norm(b); a=np.array([0,0,1.0]); ROT=np.c_[n,b,a]
def at(y,z=0.0,off=0.0): return np.array([X0+K*(y-Y0),y,z])+n*off
def slab(y0,y1,z0,z1,t,off=0.0,r=0.0):
    cen=at((y0+y1)/2,(z0+z1)/2,off); size=(t,(y1-y0)/abs(b[1]),z1-z0)
    return rbox(cen,size,r=r,rot=ROT) if r else box(cen,size,rot=ROT)
HW=0.630; YB,YD,YT=1.055,1.265,1.800     # bottom, divider bar, top (y)
save_part("WindscreenGlass",*slab(YD,YT-0.02,-HW+0.03,HW-0.03,0.005),GLASS,"cab")
fr=[slab(YB,YT,-HW,-HW+0.035,0.028,r=0.008),slab(YB,YT,HW-0.035,HW,0.028,r=0.008),      # side bars
    slab(YT-0.04,YT,-HW,HW,0.034,off=0.004,r=0.008),                                       # top bar
    slab(YD-0.025,YD+0.02,-HW,HW,0.050,off=0.016,r=0.010)]                                 # bar between panel and glass
save_part("WindscreenFrame",*join(*fr),BLACK,"cab")
save_part("WindscreenLower",*slab(YB,YD-0.02,-HW+0.03,HW-0.03,0.012,off=0.0,r=0.004),BLACK,"cab")   # flush with the glass (scan: 0 to 8 mm proud of the glass plane below the bar)
# wiper (place read off the front photo; the scan does not show it)
piv=at(YD+0.02,-0.30,0.045); tip=at(YD+0.075,0.05,0.022)
w=[lathe([(0,0.016),(0.03,0.016),(0.03,0.0)],at(YD+0.02,-0.30,0.016),n,n=12),tube([piv,tip],0.005,n=6),
   box(at(YD+0.075,0.05,0.014),(0.012,0.014/abs(b[1]),0.50),rot=ROT)]
save_part("Wiper",*join(*w),(25,25,25),"cab")
save_part("RearViewMirror",*join(rbox(at(YT-0.09,0.0,-0.06),(0.02,0.07,0.22),r=0.008,rot=ROT),tube([at(YT-0.03,0,-0.01),at(YT-0.08,0,-0.055)],0.006,n=6)),BLACK,"cab")
