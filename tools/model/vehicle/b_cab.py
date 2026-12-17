"""Dash, drawn from the seats' side: the fascia, the slope under it and the firewall as three plain faces fitted to the scan,
then what sits in the fascia, each placed from the scan's square-on colour picture of the dash:
the gauge recess and its screen, the open cubby under it, the glovebox door (seam and pull), ignition, switches and knob.
Parts: Dash, DashCubby, GaugePod (bezel), GaugeScreen, DashIgnition, DashSwitches, DashKnob"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
p=Panel("Dash","rear",np.arange(-0.70,0.7001,0.002),np.arange(0.42,1.20,0.002))        # u = z (right +), v = y, x = -r
p.sample(lambda col,r,X: (~is_red(col))&(r>-0.78)&(r<-0.25), far=0.30, peel=3, lr_tol=0.06); p.colour_view(0.30)
Z,Y=p.U,p.V; X=-p.R; ok=np.isfinite(X)
rrect=lambda z0,z1,y0,y1,r: sg.box(z0,y0,z1,y1).buffer(-r).buffer(r,32)
# what is in the fascia (z0, z1, y0, y1), off the colour picture
GAUGE=rrect(-0.076,0.062,1.034,1.136,0.018); CUBBY=rrect(-0.116,0.136,0.874,0.986,0.014); DOOR=rrect(0.226,0.585,0.912,1.124,0.022)
PULL=(0.400,1.088,0.070,0.014)                                    # glovebox pull: centre z, y, half length, half height
inpoly=lambda g: shapely.contains_xy(g,Z,Y)
feat=inpoly(GAUGE.buffer(0.02))|inpoly(CUBBY.buffer(0.025))|((np.abs(Z)>0.22)&(np.abs(Z)<0.48)&(Y>0.93))   # last: steering column (the scan mirrors it)
# the three faces. Fascia: bowed and leaning (curve in height, even in z). Under it a flat slope running forward, then the firewall.
fF=Poly2(3,2,even=True,u0=1.0).fit(Y[ok&~feat&(Y>0.915)&(Y<1.125)&(np.abs(Z)<0.59)],Z[ok&~feat&(Y>0.915)&(Y<1.125)&(np.abs(Z)<0.59)],X[ok&~feat&(Y>0.915)&(Y<1.125)&(np.abs(Z)<0.59)],tol=0.006)
mS=ok&(Y>0.71)&(Y<0.87)&(np.abs(Z)<0.55); fS=Poly2(1,2,even=True,u0=0.8,total=2).fit(Y[mS],Z[mS],X[mS],tol=0.008)
mW=ok&(Y>0.47)&(Y<0.66)&(np.abs(Z)<0.60); fW=Poly2(1,4,even=True,u0=0.55).fit(Y[mW],Z[mW],X[mW],tol=0.010)   # the firewall comes back toward the seats at its sides (wheel arch boxes)
for nm,f,m in (("fascia",fF,ok&~feat&(Y>0.915)&(Y<1.125)&(np.abs(Z)<0.59)),("slope",fS,mS),("firewall",fW,mW)):
    e=np.abs(f(Y[m],Z[m])-X[m])*1000; print(f"[Dash] {nm} face: {m.sum()*4e-2:.0f} cm2, off the scan median {np.median(e):.1f} mm, p90 {np.percentile(e,90):.1f}")
smax=lambda a,b,k: 0.5*(a+b+np.sqrt((a-b)**2+k*k)); smin=lambda a,b,k: 0.5*(a+b-np.sqrt((a-b)**2+k*k))
F=fF(np.clip(Y,0.86,1.16),Z); S=fS(Y,Z); W=fW(Y,Z)
Xd=smin(smax(F,S,0.012),W,0.02)                                    # fascia's lower lip where the slope takes over, then the firewall
print("[Dash] fascia x at the centre line (y: x cm):",[(round(y,2),round(float(fF(y,0.0))*100,1)) for y in (0.92,0.98,1.04,1.10,1.13)])
# the gauge sits in a recess: its face is a plane fitted to the scan inside the recess, walls 14 mm wide
gi=inpoly(GAUGE.buffer(-0.022))&ok; fGa=Poly2(1,1,u0=1.08).fit(Y[gi],Z[gi],X[gi],tol=0.006)
edge_d=lambda g: np.where(inpoly(g),cKDTree(resample(np.array(g.exterior.coords)[:-1],0.001)).query(p.G)[0].reshape(Z.shape),0.0)
dG=edge_d(GAUGE); Xd=Xd+np.maximum(fGa(Y,Z)-Xd,0.0)*sm(dG/0.014)
print("[Dash] gauge face %.0f mm behind the fascia at its centre"%(1000*float(fGa(1.085,-0.007)-fF(1.085,-0.007))))
# glovebox door: a seam round it (drawn 8 mm wide so it reads) and a scooped pull near the top
door=resample(np.array(DOOR.exterior.coords)[:-1],0.003); dD=cKDTree(resample(door,0.0008)).query(p.G)[0].reshape(Z.shape)
Xd=Xd+0.004*np.clip(1-dD/0.004,0,1)
q=np.hypot((Z-PULL[0])/PULL[2],(Y-PULL[1])/PULL[3]); Xd=Xd+0.010*sm(np.clip(1-q,0,1)/0.6)
# outline: the fascia's rounded top corners, straight sides, down to the floor line
top=np.array([[-0.605,0.42],[-0.605,1.00],[-0.585,1.07],[-0.53,1.125],[-0.44,1.138],[0.44,1.138],[0.53,1.125],[0.585,1.07],[0.605,1.00],[0.605,0.42]])
OUT=sg.Polygon(top).buffer(-0.02).buffer(0.02,32); p.polyU=resample(np.array(OUT.exterior.coords)[:-1],0.004); p.mU=p.raster(p.polyU)
p.ring=resample(p.polyU,0.006); p.open=np.ones(len(p.ring),bool)
cub=resample(np.array(CUBBY.exterior.coords)[:-1],0.004); p.hole(cub)
p.H=-Xd; e=np.abs(Xd-X)[p.mU&ok&~feat]*1000
print("[Dash] drawn vs scan (away from the steering column): median %.1f mm, within 5 mm %.0f%%, within 10 mm %.0f%%, within 20 mm %.0f%%"%(np.median(e),100*(e<5).mean(),100*(e<10).mean(),100*(e<20).mean()))
if "table" in sys.argv:
    zs=np.arange(-0.60,0.61,0.06); print("drawn - scan (mm); rows y, cols z:"," ".join(f"{z:5.2f}" for z in zs))
    for y in np.arange(1.13,0.44,-0.03):
        j=np.argmin(abs(p.vs-y)); print("%.2f  "%y," ".join((f"{(Xd-X)[np.argmin(abs(p.us-z)),j]*1000:5.0f}" if ok[np.argmin(abs(p.us-z)),j] else "   . ") for z in zs))
lines=[resample(np.array(GAUGE.buffer(-k).exterior.coords)[:-1],0.004) for k in (0.0,0.005,0.010,0.014)]+[resample(np.array(DOOR.buffer(k).exterior.coords)[:-1],0.004) for k in (-0.004,0.0,0.004)]
V3,T3=p.mesh(step=0.012,W=0.0,skirt=False,extra=lines,steep=0.03)
save_part("Dash",V3,T3,DARK)
f=RegularGridInterpolator((p.us,p.vs),Xd,bounds_error=False,fill_value=None); xat=lambda z,y: float(f([[z,y]])[0])
# the cubby: an open box 12 cm deep behind its hole in the fascia
front=np.array([[xat(z,y),y,z] for z,y in cub]); back=front+[0.12,0,0]; back[:,0]=back[:,0].mean()
Vc,Tc=join(curtain(front,back),fill_poly(back)); cen=front.mean(0)+[0.06,0,0]
nrm=np.cross(Vc[Tc[:,1]]-Vc[Tc[:,0]],Vc[Tc[:,2]]-Vc[Tc[:,0]]); flip=((cen-Vc[Tc].mean(1))*nrm).sum(1)<0; Tc[flip]=Tc[flip][:,::-1]   # faces look into the box
save_part("DashCubby",Vc,Tc,(14,14,15))
# gauge: bezel and screen lying on the recess face
gx=lambda z,y: float(fGa(y,z)); tilt=np.arctan2(gx(-0.007,1.12)-gx(-0.007,1.05),0.07)
save_part("GaugePod",*rbox((gx(-0.007,1.085)-0.004,1.085,-0.007),(0.010,0.070,0.106),r=0.004,rot=rotz(-tilt)),BLACK)
save_part("GaugeScreen",*box((gx(-0.010,1.076)-0.010,1.076,-0.010),(0.003,0.040,0.080),rot=rotz(-tilt)),(120,132,112))
# ignition barrel, two switch blanks and the round knob: straight out of the fascia along its own lean
def out_dir(z,y):
    n=np.array([-1.0,(xat(z,y+0.01)-xat(z,y-0.01))/0.02,(xat(z+0.01,y)-xat(z-0.01,y))/0.02]); return n/np.linalg.norm(n)
c=np.array([xat(-0.185,1.062),1.062,-0.185]); n=out_dir(-0.185,1.062)
save_part("DashIgnition",*join(lathe([(-0.004,0.030),(0.004,0.030),(0.006,0.021),(0.016,0.019),(0.016,0.0)],c,n,n=24),),STEEL)
sw=[rbox((xat(z,y)-0.002,y,z),(0.008,h,w),r=0.002) for z,y,w,h in ((-0.135,1.066,0.024,0.040),(-0.110,1.046,0.020,0.040))]
save_part("DashSwitches",*join(*sw),BLACK)
c=np.array([xat(0.135,1.055),1.055,0.135]); n=out_dir(0.135,1.055)
save_part("DashKnob",*lathe([(-0.002,0.022),(0.014,0.020),(0.020,0.016),(0.020,0.0)],c,n,n=24),BLACK)
p.picture(WORK+'/p/b_dash_plan.jpg')
