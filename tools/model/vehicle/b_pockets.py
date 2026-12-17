"""HeadlightPockets (black inserts in the step of the red front) + HeadLens"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
c=pickle.load(open(WORK+'/p/b_clip.pkl','rb')); us,vs,H=c['us'],c['vs'],c['H']
p=Panel("Pocket","top",us,vs)
p.sample(lambda col,r,X: is_dark(col)&(r<1.2)&(r>0.6), far=1.6, peel=2)
U,V,R=p.U,p.V,p.R
Vp=[];Tp=[]; Vl=[];Tl=[]
f=RegularGridInterpolator((us,vs),H,bounds_error=False,fill_value=None)
for k,ring3 in zip(c['polyK'],c['holes']):
    m=p.raster(k)&np.isfinite(R)
    pol=Poly2(2,2,absv=True,u0=0.95,v0=0.46).fit(U[m],V[m],R[m],tol=0.008)
    e=np.abs(R[m]-pol(U[m],V[m]))*1000; print("pocket floor: %d cm2 of dark surface, floor fit median %.1f mm, p90 %.1f; depth below the red edge median %.0f mm"%(m.sum()*4e-2,np.median(e),np.percentile(e,90),np.median((H[m]-R[m]))*1000))
    # floor patch a little wider than the hole, kept below the red surface
    big=np.array(sg.Polygon(k).buffer(0.006,join_style=1).exterior.coords)[:-1]; big=resample(big,0.008)
    Pg=sg.Polygon(big); gx=np.arange(us[0],us[-1],0.01); gz=np.arange(-0.8,0.8,0.01); G=np.stack(np.meshgrid(gx,gz,indexing='ij'),-1).reshape(-1,2); G=G[shapely.contains_xy(Pg.buffer(-0.005),G[:,0],G[:,1])]
    P2=np.vstack([big,G]); tri=Delaunay(P2).simplices; cen=P2[tri].mean(1); tri=tri[shapely.contains_xy(Pg,cen[:,0],cen[:,1])]
    y=np.minimum(pol(P2[:,0],P2[:,1]),f(P2)-0.004); V3=np.c_[P2[:,0],y,P2[:,1]]
    a=V3[tri[:,1]]-V3[tri[:,0]]; b=V3[tri[:,2]]-V3[tri[:,0]]; fl=np.cross(a,b)[:,1]<0; tri[fl]=tri[fl][:,::-1]
    # wall from the red hole edge down to the floor
    r2=ring3.copy(); r2[:,1]=np.minimum(pol(r2[:,0],r2[:,2]),r2[:,1]-0.004)
    Vc,Tc=curtain(ring3,r2)
    Vp.append(join((V3,tri),(Vc,Tc)))
    # lamp: lens centre read off the scan's front picture (|z| 0.46, y 0.925), at the back of the pocket
    sgn=np.sign(k[:,1].mean()); o=(0.885,0.925,sgn*0.46)
    Vl.append(lathe([(0.0,0.052),(0.012,0.052),(0.012,0.045),(0.020,0.040),(0.026,0.028),(0.029,0.0001)],o,(1,0,0),n=28,cap_start=True))
    Vb=lathe([(-0.03,0.058),(0.012,0.058),(0.012,0.052)],o,(1,0,0),n=28,cap_start=True); Vp.append(Vb)
Vk,Tk=join(*Vp); save_part("HeadlightPockets",Vk,Tk,BLACK)
Vv,Tt=join(*Vl); save_part("HeadLens",Vv,Tt,(225,225,215),layer="lights")
