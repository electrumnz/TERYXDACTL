"""Smaller measured parts: floor pan, steering wheel, mudflaps."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
# floor pan: one section across (z, y) measured off the scan from above (median along the footwell), swept x 0.02..0.45
half=[(0.0,0.295),(0.05,0.304),(0.09,0.335),(0.17,0.350),(0.25,0.354),(0.60,0.353),(0.65,0.372),(0.70,0.385)]
sec=[(-z,y) for z,y in half[::-1]][:-1]+half; x0,x1=0.02,0.45; n=len(sec)
V=np.array([(x,y-t,z) for t in (0.0,0.02) for x in (x0,x1) for (z,y) in sec]); T=[]
def q(a,b,c,d): T.extend([(a,b,c),(a,c,d)])
for i in range(n-1):
    q(i,i+1,n+i+1,n+i); q(2*n+i,3*n+i,3*n+i+1,2*n+i+1)                 # top, bottom
    q(i,2*n+i,2*n+i+1,i+1); q(n+i,n+i+1,3*n+i+1,3*n+i)                 # rear and front edges
q(0,n,3*n,2*n); q(n-1,3*n-1,4*n-1,2*n-1)
save_part("FloorPan",V,np.array(T),DARK,"cab")
# steering wheel: centre, size and tilt read off the scan's side and dash pictures (left-hand seat)
C=np.array([0.175,1.155,-0.39]); nrm=np.array([0.857,-0.514,0.0]); nrm/=np.linalg.norm(nrm); a=np.array([0,0,1.0]); b=np.cross(nrm,a)
RW=0.160; ang=np.linspace(0,2*np.pi,40,endpoint=False); ring=C+RW*(np.cos(ang)[:,None]*a+np.sin(ang)[:,None]*b)
parts=[tube(ring,0.015,n=10,closed=True)]
hubc=C+nrm*0.035
for th in (np.pi/2-2.2, np.pi/2+2.2, -np.pi/2):                       # three spokes (dash photo)
    parts.append(tube([hubc,C+RW*(np.cos(th)*a+np.sin(th)*b)],0.011,n=8))
parts.append(lathe([(0.0,0.0),(0.0,0.045),(0.03,0.05),(0.05,0.035)],C+nrm*0.01,nrm,n=20))
save_part("SteeringWheel",*join(*parts),BLACK,"cab")
save_part("SteeringColumn",*tube([C+nrm*0.05,C+nrm*0.30],0.024,n=12),BLACK,"cab")
# mudflaps behind the rear wheels: flat rubber sheets, lean and size measured off the scan
mf=[]
for sgn in (1,-1):
    y0,y1=0.08,0.70; xa=lambda y: -1.421+0.164*(y-0.10)
    cen=((xa(y0)+xa(y1))/2,(y0+y1)/2,sgn*0.54); L=np.hypot(xa(y1)-xa(y0),y1-y0)
    mf.append(box(cen,(0.008,L,0.36),rot=rotz(-np.arctan2(xa(y1)-xa(y0),y1-y0))))
save_part("Mudflaps",*join(*mf),(18,18,18),"body")
# inner guards (black arch liners): radius about the axle by angle, read off the scan's dark points under the guards.
# A liner is the underside of the panel above it, so every point is then tucked 8 mm under whatever is drawn above it
# (front clip, headlight pockets, bed floor and wheel humps): it can never poke up through a guard deck or the bed floor.
import trimesh
_cv=[(V_,T_) for nm_,V_,T_,_c in load_parts(["FrontClip","HeadlightPockets","BedFloor","BedWheelBoxes"])]
_cm=trimesh.Trimesh(*join(*_cv),process=False); _ci=trimesh.ray.ray_pyembree.RayMeshIntersector(_cm)
def tuck(V, gap=0.008):
    """returns the tucked points and which of them have a panel above"""
    V=np.array(V,float); cov=np.ones(len(V),bool)
    for sg_ in (1,-1):                                   # the liner is mirrored to the other side: clear both
        O=np.c_[V[:,0],np.full(len(V),0.30),sg_*np.abs(V[:,2])]
        _,ray,loc=_ci.intersects_id(O,np.tile([0,1.0,0],(len(O),1)),multiple_hits=False,return_locations=True)
        V[ray,1]=np.minimum(V[ray,1],loc[:,1]-gap); hit=np.zeros(len(V),bool); hit[ray]=True; cov&=hit
    return V,cov
def liner(cx, cy, table, z0, z1, n=40, nz=12, trim_ahead=None):
    """trim_ahead: ahead of this x the liner stops at the edge of the panel above it (points with nothing above are
    pulled back to the nearest point that has), so no black shelf shows past the guard's outer lip or nose"""
    ang=np.radians(np.linspace(table[0][0],table[-1][0],n)); r=np.interp(np.degrees(ang),[t[0] for t in table],[t[1] for t in table])
    r=ndi.gaussian_filter1d(r,2.0,mode='nearest'); V=[]; T=[]
    for z in np.linspace(z0,z1,nz):
        for a,rr in zip(ang,r): V.append((cx+rr*np.cos(a),cy+rr*np.sin(a),z))
    for k in range(nz-1):
        for i in range(n-1): T+=[(k*n+i,k*n+i+1,(k+1)*n+i+1),(k*n+i,(k+1)*n+i+1,(k+1)*n+i)]
    V,cov=tuck(V)
    if trim_ahead is not None:
        bad=~cov&(V[:,0]>trim_ahead); good=np.nonzero(cov)[0]
        _,j=cKDTree(V[good]).query(V[bad]); V[bad]=V[good[j]]
    V=list(V)
    # inner end wall (toward the centre line) down to a smaller radius, so it reads as a tub
    k=len(V)
    for i,(a,rr) in enumerate(zip(ang,r)): V.append((cx+(rr-0.10)*np.cos(a),min(cy+(rr-0.10)*np.sin(a),V[i][1]-0.02),z0))
    for i in range(n-1): T+=[(i,k+i,k+i+1),(i,k+i+1,i+1)]
    V=np.array(V); T=np.array(T); ar=np.linalg.norm(np.cross(V[T[:,1]]-V[T[:,0]],V[T[:,2]]-V[T[:,0]]),axis=1)
    return V,T[ar>1e-9]
F=liner(0.965,0.282,[(58,0.52),(90,0.55),(120,0.53),(150,0.45),(172,0.44)],0.33,0.66,nz=23,trim_ahead=0.80)
R=liner(-0.965,0.279,[(8,0.50),(40,0.55),(70,0.55),(100,0.52),(130,0.55),(160,0.45),(172,0.43)],0.33,0.69)
save_part("ArchLinerFR",*F,(14,14,15),"body"); save_part("ArchLinerFL",*mirz(*F),(14,14,15),"body")
save_part("ArchLinerRR",*R,(14,14,15),"body"); save_part("ArchLinerRL",*mirz(*R),(14,14,15),"body")
# wall behind the seats = front of the bed box (scan from the cab: face at x -0.590 from y 0.90 up, set back to -0.633 at y 0.80)
sec=[(-0.660,0.70),(-0.575,0.70),(-0.633,0.78),(-0.633,0.84),(-0.590,0.89),(-0.590,1.050),(-0.660,1.050)]   # (x, y), swept across z
n=len(sec); V=np.array([(x,y,z) for z in (-0.60,0.60) for (x,y) in sec]); T=[]
for i in range(n):
    j=(i+1)%n; T+=[(i,n+j,j),(i,n+i,n+j)]
for i in range(1,n-1): T+=[(0,i,i+1),(n,n+i+1,n+i)]
save_part("BedFrontWall",V,np.array(T),BLACK,"body")
# what the scan sees through the nose opening: a wall well back at x 0.70 (radiator / bulkhead)
# and dark inner walls each side of it (frame and suspension live there; not drawn), so nothing shows through under the guards
def inner_wall(z, x0=0.69, x1=1.21, y0=0.41, y1=0.83, th=0.01, n=53):
    """a thin dark wall standing fore and aft; its top edge is tucked under the red panel above it, station by station,
    so it never pokes out through the guard where the guard falls away to its front tip"""
    xs=np.linspace(x0,x1,n); top=np.minimum(tuck(np.c_[xs,np.full(n,y1),np.full(n,z-th/2)],gap=0.012)[0][:,1],tuck(np.c_[xs,np.full(n,y1),np.full(n,z+th/2)],gap=0.012)[0][:,1])
    top=np.maximum(ndi.minimum_filter1d(top,3),y0+0.02)
    V=np.vstack([np.c_[xs,np.full(n,y0),np.full(n,z-th/2)],np.c_[xs,top,np.full(n,z-th/2)],np.c_[xs,top,np.full(n,z+th/2)],np.c_[xs,np.full(n,y0),np.full(n,z+th/2)]]); T=[]
    for i in range(n-1):
        for a in range(4):
            p0,p1,q0,q1=a*n+i,a*n+i+1,((a+1)%4)*n+i,((a+1)%4)*n+i+1; T+=[(p0,p1,q1),(p0,q1,q0)]
    for i in (0,n-1): T+=[(i,n+i,2*n+i),(i,2*n+i,3*n+i)]
    return V,np.array(T)
save_part("NoseBackPanel",*join(box((0.695,0.66,0.0),(0.01,0.50,0.80)),inner_wall(0.40),inner_wall(-0.40)),(10,10,11),"body")
# hitch: the scan only catches the stub (x -1.40..-1.44, y 0.30-0.41, 6 cm wide); tongue and ball are from Sam's rear photo
h=[box((-1.44,0.355,0.0),(0.16,0.06,0.06)),box((-1.555,0.335,0.0),(0.11,0.018,0.06)),
   lathe([(0.0,0.012),(0.03,0.012),(0.038,0.022),(0.058,0.025),(0.074,0.018),(0.080,0.0)],(-1.585,0.344,0.0),(0,1,0),n=16)]
save_part("Hitch",*join(*h),(150,150,150),"body")

# cowl strip: the red band along the foot of the windscreen (rear of the bonnet moulding). The scan from above cannot see
# under the windscreen; the dash view shows it at y 1.10-1.13 across the cab, and the side view gives its ends.
sec=[(0.612,1.092),(0.560,1.116),(0.470,1.130),(0.452,1.118),(0.447,1.085)]   # (x, y) swept across z
zs=np.linspace(-0.59,0.59,9); n=len(sec); V=np.array([(x,y,z) for z in zs for (x,y) in sec]); T=[]
for k in range(len(zs)-1):
    for i in range(n-1):
        a=k*n+i; T+=[(a,a+n,a+n+1),(a,a+n+1,a+1)]
save_part("CowlStrip",V,np.array(T),RED,"body")
