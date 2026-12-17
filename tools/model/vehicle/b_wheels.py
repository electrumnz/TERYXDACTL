"""Wheels: 26x8-12 front, 26x10-12 rear on black 12 in steel wheels (sizes read off the tyre walls in the scan picture).
Profiles measured off the squared scan about each axle (left + right together): the outer face of each wheel (side wall,
rim flange, disc, centre cap) is the scan's side-view depth at each radius, left and right averaged; the tread
radius is the scan's side-view outline (lug tips about 0.317: the tyres measure nearer 25 in than the 26 on the wall). Built about the axle:
z along the axle, outer face +z, centre = tyre mid-plane.  Stored local; WHEEL_POS says where they sit."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
import json
RUBBER=(22,22,23); STEELBLK=(16,16,18); NUT=(200,200,195); HUB=(96,62,44)
SPEC=dict(
 F=dict(x=0.965,y=0.282,mid=0.610,disc=0.0235,bowl=(0,2,5,10,20,35,40), prof=[(0.085,0.156),(0.091,0.162),(0.095,0.180),(0.098,0.200),(0.100,0.228),(0.098,0.252),(0.090,0.270),(0.079,0.281),(0.062,0.293),(0.045,0.299),(0.0,0.303)]),
 R=dict(x=-0.965,y=0.279,mid=0.613,disc=0.031,bowl=(0,3,8,17,30,43,47), prof=[(0.100,0.156),(0.107,0.162),(0.113,0.180),(0.118,0.200),(0.121,0.229),(0.118,0.255),(0.108,0.270),(0.090,0.283),(0.072,0.293),(0.055,0.299),(0.0,0.303)]))
def sweep(prof_sr, a0, a1, lift, skew=0.0, na=3):
    """a raised block following the tyre profile between two angles (lug); prof_sr = [(s, r)] across the tread"""
    pr=np.asarray(prof_sr,float); m=len(pr); V=[]
    for top in (1,0):
        for j,a in enumerate(np.linspace(a0,a1,na)):
            for (s,r) in pr:
                aa=a+skew*s; rr=r+(lift if top else -0.002); V.append((rr*np.cos(aa),rr*np.sin(aa),s))
    V=np.array(V); idx=np.arange(2*na*m).reshape(2,na,m); T=[]
    def quad(a,b,c,d): T.extend([(a,b,c),(a,c,d)])
    for j in range(na-1):
        for i in range(m-1): quad(idx[0,j,i],idx[0,j+1,i],idx[0,j+1,i+1],idx[0,j,i+1])          # top
    for i in range(m-1):
        quad(idx[0,0,i],idx[0,0,i+1],idx[1,0,i+1],idx[1,0,i]); quad(idx[0,na-1,i+1],idx[0,na-1,i],idx[1,na-1,i],idx[1,na-1,i+1])
    for j in range(na-1):
        quad(idx[0,j+1,0],idx[0,j,0],idx[1,j,0],idx[1,j+1,0]); quad(idx[0,j,m-1],idx[0,j+1,m-1],idx[1,j+1,m-1],idx[1,j,m-1])
    return V,np.array(T)
def ring_in_plane(poly, z, thick):
    m=trimesh.creation.extrude_polygon(poly,thick); V=np.array(m.vertices)+[0,0,z]; return V,np.array(m.faces)
def wheel(tag, sp):
    I=[(sp['x'],sp['y'],sp['mid'],1),(sp['x'],sp['y'],-sp['mid'],-1)]
    pr=sp['prof']; full=[(-s,r) for s,r in pr][:-1]+[(s,r) for s,r in pr[::-1]]            # inner bead -> crown -> outer bead
    tyre=[lathe(full,(0,0,0),(0,0,1),n=56)]
    hw=pr[4][0]; N=20; pitch=2*np.pi/N
    sh=[(s,r) for s,r in pr[::-1] if 0.012<s<=pr[6][0]+1e-9]                                 # crown side to shoulder
    sh=[(0.012,np.interp(0.012,[p[0] for p in pr[::-1]],[p[1] for p in pr[::-1]]))]+sh
    wall=[(s,r) for s,r in pr[::-1] if pr[6][0]<=s] ; wall=[w for w in wall if w[1]>=0.25]
    for i in range(N):
        for side in (1,-1):
            a=(i+(0.5 if side<0 else 0))*pitch
            blk=sweep(sh,a,a+0.40*pitch,0.014,skew=2.2*side*1.0)
            V,T=blk
            if side<0: V=V*[1,1,-1]; T=T[:,::-1]
            tyre.append((V,T))
            wb=sweep(wall,a+0.04*pitch,a+0.36*pitch,0.009)                                    # shoulder block down the wall
            V,T=wb
            if side<0: V=V*[1,1,-1]; T=T[:,::-1]
            tyre.append((V,T))
    save_part(f"Wheel{tag}Tyre",*join(*tyre),RUBBER,"wheels",inst=I)
    # steel wheel: barrel with rolled flanges, flat disc with 16 round vent holes, raised centre
    hb=pr[0][0]-0.004; rr=0.152
    barrel=lathe([(-hb,rr+0.014),(-hb+0.006,rr+0.014),(-hb+0.012,rr),(-0.02,rr-0.008),(0.02,rr-0.008),(hb-0.012,rr),(hb-0.006,rr+0.014),(hb,rr+0.014),(hb,rr+0.008),(hb-0.008,rr-0.006)],(0,0,0),(0,0,1),n=48)
    zd=sp['disc']
    # the disc is a bowl: flat round the nuts, then it curves out to meet the rim flange (scan side view, depth by radius,
    # left and right averaged: `bowl` = mm proud of the flat at r 100, 105, 115, 125, 135, 145, 148). 16 round vent holes in it.
    zf=zd+0.008; rk=np.array([0.100,0.105,0.115,0.125,0.135,0.145,0.148]); gk=np.array(sp['bowl'])/1000.0
    hc=[(0.128*np.cos((k+0.5)/16*2*np.pi),0.128*np.sin((k+0.5)/16*2*np.pi)) for k in range(16)]
    holes=shapely.unary_union([sg.Point(c).buffer(0.0065,resolution=4) for c in hc])
    ann=sg.Point(0,0).buffer(0.148,resolution=32).difference(sg.Point(0,0).buffer(0.100,resolution=32)).difference(holes)
    th=np.linspace(0,2*np.pi,96,endpoint=False); pts=[np.c_[r_*np.cos(th),r_*np.sin(th)] for r_ in np.linspace(0.100,0.148,13)]
    g_=np.vstack(pts); dh=np.min([np.hypot(g_[:,0]-c[0],g_[:,1]-c[1]) for c in hc],0); g_=g_[(dh>0.0085)|(np.abs(np.hypot(*g_.T)-0.100)<1e-6)|(np.abs(np.hypot(*g_.T)-0.148)<1e-6)]
    hp=np.vstack([np.c_[c[0]+0.0065*np.cos(th[::6]),c[1]+0.0065*np.sin(th[::6])] for c in hc]); P2=np.vstack([g_,hp])
    from scipy.spatial import Delaunay
    tri=Delaunay(P2).simplices; cen=P2[tri].mean(1); tri=tri[shapely.contains_xy(ann.buffer(1e-5),cen[:,0],cen[:,1])]
    a_,b_,c_=P2[tri[:,0]],P2[tri[:,1]],P2[tri[:,2]]; flip=((b_[:,0]-a_[:,0])*(c_[:,1]-a_[:,1])-(b_[:,1]-a_[:,1])*(c_[:,0]-a_[:,0]))<0; tri[flip]=tri[flip][:,::-1]
    dV=np.c_[P2,zf+np.interp(np.hypot(*P2.T),rk,gk)]; dT=tri
    hat=lathe([(zf+gk[-1],0.148),(hb-0.008,rr-0.006)],(0,0,0),(0,0,1),n=96)                                   # bowl edge to the flange
    flat=lathe([(zf,0.100),(zf,0.058),(zd+0.003,0.053),(zd-0.004,0.053)],(0,0,0),(0,0,1),n=96)                # flat round the nuts, 110 mm centre bore (4/137 wheel)
    cap=lathe([(zd+0.003,0.026),(zd+0.012,0.024),(zd+0.017,0.020),(zd+0.019,0.012),(zd+0.019,0.0)],(0,0,0),(0,0,1),n=20)   # dark nut cover in the middle (scan: about 1 cm proud of the disc)
    dish=flat
    back=lathe([(zd-0.012,0.0),(zd-0.012,rr-0.01)],(0,0,0),(0,0,1),n=24)                       # dark wall behind the vent holes
    save_part(f"Wheel{tag}Rim",*join(barrel,(dV,dT),hat,dish,cap),STEELBLK,"wheels",inst=I)
    save_part(f"Wheel{tag}Back",*back,(6,6,6),"wheels",inst=I)
    nuts=[]
    for k in range(4):
        a=k/4*2*np.pi+np.pi/4; c=(0.0685*np.cos(a),0.0685*np.sin(a),zd+0.008)
        nuts.append(lathe([(0,0.0105),(0.014,0.0105),(0.019,0.007),(0.019,0.0)],c,(0,0,1),n=6))
    save_part(f"Wheel{tag}Nuts",*join(*nuts),NUT,"wheels",inst=I)
    hub=lathe([(zd+0.003,0.053),(zd+0.003,0.0)],(0,0,0),(0,0,1),n=28)   # rusty hub face seen through the centre bore (colour from the scan picture)
    save_part(f"Wheel{tag}Hub",*hub,HUB,"wheels",inst=I)
for tag,sp in SPEC.items(): wheel(tag,sp)
json.dump({k:dict(x=v['x'],y=v['y'],mid=v['mid']) for k,v in SPEC.items()},open(WORK+'/parts/wheel_pos.json','w'))
