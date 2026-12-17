"""Cargo bed, drawn the way it is made: straight rails and flat faces, one section along each edge, sizes off the scan.
BedSide (x2), Tailgate with corner posts, BedRail, BedLiner, BedFloor, wheel boxes, tail lamps, latches"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
from scipy.interpolate import UnivariateSpline
which=sys.argv[1:] or ["side","gate","rail"]
if "side" in which:
    p=Panel("BedSide","right",np.arange(-1.66,-0.44,0.002),np.arange(0.50,1.12,0.002))
    p.sample(lambda col,r,X: is_red(col)&(r>0.5)&(r<0.85), far=1.02, peel=2, lr_tol=0.08); p.colour_view(1.02)
    U,V,R=p.U,p.V,p.R
    p.outline(p.seen,close=31,open_=11,tol=0.006,s_mm=5.0,straight=0.016)
    # a drawn outline: straight runs, every corner rounded to 15 mm
    g=sg.Polygon(p.polyU).buffer(0).buffer(-0.015,join_style=1).buffer(0.030,join_style=1).buffer(-0.015,join_style=1)
    p.polyU=resample(np.array(g.exterior.coords)[:-1],0.004); p.mU=p.raster(p.polyU)
    OUT=sg.Polygon(p.polyU).buffer(0)
    dE=cKDTree(resample(p.polyU,0.001)).query(p.G)[0].reshape(U.shape); inn=p.mU&(dE>0.035)
    # two flat faces, as on the real panel: the upper face, and the flare (an eyebrow band over the wheel arch that stands
    # 2 to 4.5 cm proud of it). Each is a low-order datum fitted to the scan where the scan lies on it.
    # (the upper face leans out more near the top than lower down, so it gets a curve in its height; the strip behind the
    # flare's rear end is part of the same face and pins that curve low down)
    def flatfit(seed,cols,tol=0.008,limit=None,name=""):
        """a face from a few plain terms (no twist term, so it cannot run away outside the area it was fitted on)"""
        m=seed&np.isfinite(R)
        for _ in range(5):
            c=np.linalg.lstsq(cols(U[m],V[m]),R[m],rcond=None)[0]; fn=lambda u,v,c=c: cols(np.asarray(u,float),np.asarray(v,float))@c
            m=np.isfinite(R)&(np.abs(R-fn(U,V))<tol)&(seed if limit is None else limit)
        e=np.abs(R[m]-fn(U[m],V[m]))*1000; print(f"[BedSide] {name} face: {m.sum()*p.px**2*1e4:.0f} cm2, off the scan median {np.median(e):.1f} mm, p90 {np.percentile(e,90):.1f}")
        return fn,m
    seedA=(inn&(V>0.93)&(V<1.01)&(U>-1.45)&(U<-0.65))|(p.mU&(dE>0.025)&(U<-1.47)&(V>0.74)&(V<0.95))
    vlow=lambda v: 0.84+0.02*np.logaddexp(0.0,(v-0.84)/0.02)      # below y 0.84 the face is upright (the scan strip at the rear shows it)
    fnA,memA=flatfit(seedA,lambda u,v: np.stack([np.ones_like(u),u+1.0,vlow(v)-0.9,(vlow(v)-0.9)**2],-1),limit=seedA|inn,name="upper")
    fnB,memB=flatfit(inn&(R-fnA(U,V)>0.035),lambda u,v: np.stack([np.ones_like(u),u+1.0,(u+1.0)**2,v-0.8],-1),limit=p.mU&(dE>0.02)&(R-fnA(U,V)>0.02),name="flare")
    # the crease between them: ONE smooth line, where the scan is half way from one face to the other
    tt=(R-fnA(U,V))/np.maximum(fnB(U,V)-fnA(U,V),1e-3); cx=[]; cy=[]
    for i in range(0,len(p.us),3):
        if not (-1.452<p.us[i]<-0.76): continue
        k=np.where(p.mU[i]&np.isfinite(tt[i]))[0]; t_=ndi.median_filter(tt[i,k],9,mode="nearest"); c=np.where((t_[:-1]>=0.5)&(t_[1:]<0.5)&(p.vs[k[:-1]]>0.74)&(p.vs[k[:-1]]<0.95))[0]
        if len(c): cx.append(p.us[i]); cy.append(p.vs[k[c[-1]]])
    cx=np.array(cx); cy=np.array(cy)
    print("[BedSide] crease traced:",[(round(float(a),2),round(float(b),3)) for a,b in zip(cx[::8],cy[::8])])
    print("[BedSide] faces at (x,y): upper / flare (cm)",[(x,y,round(float(fnA(x,y))*100,1),round(float(fnB(x,y))*100,1)) for x,y in ((-1.4,0.95),(-1.4,0.75),(-1.0,0.95),(-1.0,0.88),(-0.7,0.95),(-0.7,0.75),(-0.6,0.70))])
    sp=UnivariateSpline(cx,cy,k=3,s=len(cx)*0.005**2)
    x0,x1=-1.44,-0.78; s0=max(float(sp.derivative()(x0)),1.6); s1=min(float(sp.derivative()(x1)),-0.45)   # past x1 the line runs down into the latch pocket
    xx=np.arange(p.us[0],p.us[-1],0.004)
    yy=np.where(xx<x0,sp(x0)+s0*(xx-x0),np.where(xx>x1,sp(x1)+s1*(xx-x1),sp(np.clip(xx,x0,x1))))
    print("[BedSide] flare crease (x, y):",[(round(float(a),2),round(float(b),3)) for a,b in zip(xx[::25],yy[::25])])
    WALL=0.035                                               # the scan goes from one face to the other over about 35 mm
    under=sg.Polygon(np.vstack([np.c_[xx,yy],[[xx[-1],0.0],[xx[0],0.0]]])).buffer(0)
    Bg=OUT.intersection(under.buffer(-WALL/2,32)); Ag=OUT.difference(under.buffer(WALL/2,32))
    big=lambda g: max(g.geoms,key=lambda q:q.area) if hasattr(g,"geoms") else g
    ringof=lambda g: resample(np.array(big(g).exterior.coords)[:-1],0.004)
    p.faces.append(dict(fn=fnA,polys=[ringof(Ag)])); p.faces.append(dict(fn=fnB,polys=[ringof(Bg)]))
    p.compose()
    # the latch pocket scooped out of the front end of the flare: flat floor (a plane fitted to the scan), walls 28 mm wide,
    # open toward the front edge where the floor climbs back out. Corners read off the scan's square-on colour picture.
    PK=sg.Polygon([(-0.700,0.932),(-0.40,0.932),(-0.40,0.627),(-0.675,0.850)]).buffer(-0.012,32).buffer(0.012,32)
    pk=resample(np.array(PK.exterior.coords)[:-1],0.001); inP=Path(pk).contains_points(p.G).reshape(U.shape)&p.mU
    dP=np.where(inP,cKDTree(pk).query(p.G)[0].reshape(U.shape),0.0)
    fnC,memC,_=p.datum(inP&(dP>0.035)&(U<-0.60),du=1,dv=1,total=1,tol=0.006,limit=inP&(dP>0.02)&(U<-0.59),connect=False)
    up=np.maximum(U+0.600,0.0); floor=fnC(U,V)+0.85*up*up/(up+0.02)
    pocket=lambda H: np.where(inP,H+np.minimum(floor-H,0.0)*sm(dP/0.028),H)
    p.Hd=pocket(p.Hd)
    # on top of the faces, each edge gets ONE section swept along it: the median of (scan - faces) against distance in
    # from that edge. The lower run = every edge that faces down (bottom edges and the arch), carried on level past both
    # bottom corners so the distance from it has no rounded ends inside the panel; the rest (top, front, rear) likewise
    # carried on downward. Adding the sections (instead of switching between them) leaves no crease where two meet.
    dense=resample(p.polyU,0.001); tg=np.roll(dense,-1,0)-np.roll(dense,1,0); tg/=np.linalg.norm(tg,axis=1)[:,None]; nr=np.c_[tg[:,1],-tg[:,0]]
    if Path(p.polyU).contains_point(dense[0]+0.005*nr[0]): nr=-nr
    lm=ndi.median_filter((nr[:,1]<-0.35).astype(np.uint8),41,mode='wrap').astype(bool)
    rm=ndi.median_filter(((nr[:,0]<-0.7)&(dense[:,0]<-1.3)).astype(np.uint8),41,mode='wrap').astype(bool)&~lm   # the rear edge
    k=np.where(lm)[0]; xa,xb=dense[k,0].min(),dense[k,0].max(); ya=dense[k][np.argmin(dense[k,0]),1]; yb=dense[k][np.argmax(dense[k,0]),1]
    ext=np.linspace(0.001,0.4,400)
    lowpts=np.vstack([dense[lm],np.c_[xa-ext,np.full(400,ya)],np.c_[xb+ext,np.full(400,yb)]])
    othpts=np.vstack([dense[~lm&~rm],np.c_[np.full(400,xb),yb-ext]])
    xr=float(np.median(dense[rm,0])); dr=np.abs(U-xr)                         # the rear edge is a straight upright line
    dl=cKDTree(lowpts).query(p.G)[0].reshape(U.shape); do=cKDTree(othpts).query(p.G)[0].reshape(U.shape)
    res=R-p.Hd
    def section(d,other,W,step=0.002):
        k=np.arange(0,W+step,step); out=np.zeros(len(k))
        for i,d0 in enumerate(k):
            m=p.mU&~inP&np.isfinite(res)&(np.abs(d-d0)<step)&(other>np.minimum(d+0.02,0.06))
            out[i]=np.median(res[m]) if m.sum()>30 else np.nan
        g_=np.isfinite(out); out=np.interp(k,k[g_],out[g_]); out=ndi.gaussian_filter1d(ndi.median_filter(out,5,mode="nearest"),2.0,mode="nearest")
        return k,out*sm((W-k)/0.02)
    kF,F=section(dl,np.minimum(do,dr),0.05); kG,G=section(do,np.minimum(dl,dr),0.04)
    print("[BedSide] lower edge section (mm, every 4 mm in):",np.round(F[::2]*1000,1)); print("[BedSide] roll section (mm, every 4 mm in):",np.round(G[::2]*1000,1))
    p.H=pocket(p.Hd+np.interp(dl,kF,F,right=0.0)+np.interp(do,kG,G,right=0.0))
    print("[BedSide] drawn face sits between z %.3f and %.3f"%(p.H[p.mU].min(),p.H[p.mU].max()))
    p.stats()
    p.picture(WORK+'/p/b_bedside_plan.jpg')
    # The side does not end at the back: on the real bed it wraps round the corner into the post that holds the tail lamp.
    # So the flat part is cut off straight at XS, where the scan starts to turn (plan slices of the corner), and the corner
    # and post are carried on from that cut edge further down, once the rear face has been measured.
    XS=-1.470
    gS=big(OUT.intersection(sg.box(XS,0.0,0.0,2.0))); p.polyU=np.array(gS.exterior.coords)[:-1]; p.mU=p.raster(p.polyU)
    p.ring,p.open,runs=ring_with_cuts(gS,lambda c: c[:,0]<XS+1e-6,step=0.004)
    pin=resample(np.array(PK.buffer(-0.028,32).exterior.coords)[:-1],0.004); pmid=resample(np.array(PK.buffer(-0.014,32).exterior.coords)[:-1],0.004)
    V3,T3=p.mesh(step=0.006,W=0.05,M=18,skirt=False,lip_in=0.012,extra=[pk[::4],pmid,pin])
    edge=runs[0]; edge=edge if V3[edge[0],1]<V3[edge[-1],1] else edge[::-1]
    fS=RegularGridInterpolator((p.us,p.vs),ndi.gaussian_filter(p.H,1.5),bounds_error=False,fill_value=None)
    ye=V3[edge,1]; side=dict(V=V3,T=T3,edge=edge,XS=XS,lean=(fS(np.c_[np.full(len(ye),XS+0.008),ye])-fS(np.c_[np.full(len(ye),XS),ye]))/0.008)
    print("[BedSide] cut at x %.3f: edge from y %.3f to %.3f, face there z %.3f..%.3f"%(XS,ye.min(),ye.max(),V3[edge,2].min(),V3[edge,2].max()))
    # the bed latch lever: a slim black bar lying along the pocket's lower wall (ends read off the scan's colour picture)
    e0,e1=np.array([-0.655,0.842]),np.array([-0.585,0.797]); c=(e0+e1)/2; L=float(np.linalg.norm(e1-e0)); ang=np.arctan2(e1[1]-e0[1],e1[0]-e0[0])
    zf=float(fnC(c[0],c[1])); lv=[rbox((c[0],c[1],sgn*(zf+0.010)),(L,0.020,0.020),r=0.006,rot=rotz(ang)) for sgn in (1,-1)]
    save_part("BedLatches",*join(*lv),BLACK)
if "gate" in which:
    p=Panel("Tailgate","rear",np.arange(-0.85,0.8501,0.002),np.arange(0.55,1.12,0.002))
    p.sample(lambda col,r,X: is_red(col)&(r>1.35)&(r<1.65), far=1.85, peel=2); p.colour_view(1.85)
    U,V,R=p.U,p.V,p.R
    fn,mem,pol=p.datum((np.abs(U)<0.40)&(V>0.74)&(V<0.98),du=4,dv=3,even=True,tol=0.009,connect=False)
    p.outline(np.isfinite(R)&(R>1.44),close=21,open_=9,straight=0.008)
    p.face(fn,mem,close=21,open_=7,keep=1)
    p.compose()
    p.rim(W=0.12,med=15,sig=8.0,uniform=[lambda r: (r[:,1]>1.0)&(np.abs(r[:,0])<0.55), lambda r: (r[:,1]<0.72)&(np.abs(r[:,0])<0.50), lambda r: (r[:,0]>0.6)&(r[:,1]>0.75)&(r[:,1]<0.98), lambda r: (r[:,0]<-0.6)&(r[:,1]>0.75)&(r[:,1]<0.98)])
    p.stats()
    # the two long ribs across the lower gate. The scan's mesh blurs them to a 3 to 5 mm swell; its colour picture shows
    # where they are (y 0.805 and 0.753, out to 0.467 either side of the centre, 16 mm tall). Drawn 5 mm proud.
    RIBS=(0.805,0.753); RZ,RH,RP=0.459,0.008,0.005
    dseg=lambda p,yc: np.hypot(np.maximum(np.abs(p.U)-RZ,0.0),p.V-yc)
    p.add(lambda p: sum(RP*sm(np.clip(1-dseg(p,yc)/(RH+0.003),0,1)/0.55) for yc in RIBS))
    rib_lines=[resample(np.array(sg.LineString([(-RZ,yc),(RZ,yc)]).buffer(k,16).exterior.coords)[:-1],0.006) for yc in RIBS for k in (0.003,0.007,0.011)]
    p.picture(WORK+'/p/b_gate_plan.jpg')
    # the rear face as measured, posts included: x = -fG(z, y)
    fG=RegularGridInterpolator((p.us,p.vs),ndi.gaussian_filter(p.H,0.8),bounds_error=False,fill_value=None)
    gate_full=sg.Polygon(p.polyU).buffer(0)
    np.savez(WORK+'/p/b_gate_map.npz',us=p.us,vs=p.vs,H=p.H,poly=p.polyU)
    # the gate itself stops at the seams the scan's picture shows 0.505 out from the centre; the posts beyond belong to the sides
    ZS=0.503
    gG=sg.Polygon(p.polyU).buffer(0).intersection(sg.box(-ZS,0.0,ZS,2.0)); gG=max(gG.geoms,key=lambda q:q.area) if hasattr(gG,"geoms") else gG
    p.polyU=np.array(gG.exterior.coords)[:-1]; p.mU=p.raster(p.polyU); p.ring,p.open,runs=ring_with_cuts(gG,lambda c: np.abs(c[:,0])>ZS-1e-6)
    V3,T3=p.mesh(W=0.04,M=14,skirt=False,lip_in=0.02,extra=rib_lines)       # a narrow edge strip: a wide one folds over itself at the notch in the lower edge
    for r_ in runs:                                           # the gate's two end faces: 22 mm back into the seam
        e=V3[r_]; rows=np.stack([e+[0.004,0,0],e+[0.022,0,0]],1); sgn=np.sign(e[0,2])
        V3,T3,_=ribbon(V3,T3,r_,rows,out=lambda c,sgn=sgn: np.tile([0,0,sgn],(len(c),1)))
    save_part("Tailgate",V3,T3,RED)
    lamps=[];lat=[]
    for sg_ in (-1,1):
        z0,y0=sg_*0.561,0.784; xa,x,xb=(-float(fG([[0.490,y_]])[0]) for y_ in (y0-0.04,y0,y0+0.04))   # the post's face line (it leans)
        lamps.append(rbox((x+0.008,y0,z0),(0.022,0.112,0.050),r=0.005,rot=rotz(np.arctan2(-(xb-xa),0.08))))   # lens (50 x 112 off the scan's picture) lies on the post, 3 mm proud
        z1,y1=sg_*0.43,0.990; x1=-float(fG([[z1,y1]])[0]); lat.append(box((x1-0.006,y1,z1),(0.022,0.030,0.170)))
    save_part("TailLens",*join(*lamps),(150,10,14),layer="lights")
    save_part("TailgateLatches",*join(*lat),BLACK)
if "side" in which and "gate" in which:
    # The rear corner and lamp post, carried on from the side's cut edge. At every height: a rounded corner that leaves the
    # side along the side's own slope and arrives square on the rear face at ZG (where the scan's plan slices show the
    # corner ending), then the post's rear face as measured, then 22 mm back into the seam beside the gate.
    ZG,ZP,KB=0.595,0.507,10
    V3,T3,edge=side["V"],side["T"],side["edge"]; E=V3[edge]; XS=side["XS"]; rows=[]
    yb=[q[1] for q in np.array(gate_full.exterior.coords) if abs(q[0])>0.52]
    print("[BedCorner] side edge y %.3f..%.3f, post on the rear face y %.3f..%.3f"%(E[:,1].min(),E[:,1].max(),min(yb),max(yb)))
    zp=np.linspace(ZG,ZP,12)[1:]; t=np.linspace(0,1,KB+1)[1:,None]
    # the post's rear face is flat across its width (plan slices of the scan): it takes the gate's own face line at the seam
    xpost=ndi.gaussian_filter1d(-fG(np.c_[np.full(len(E),0.490),E[:,1]]),3.0,mode="nearest")
    lean=np.clip(ndi.gaussian_filter1d(side["lean"],4.0,mode="nearest"),0.0,1.2)
    for (x0,y,zs),m,xg in zip(E,lean,xpost):
        K=np.array([xg,max(zs-m*(XS-xg),ZG+0.02)]); S=np.array([x0,zs]); G=np.array([xg,ZG])
        P1=S+0.552*(K-S); P2=G+0.552*(K-G); bz=(1-t)**3*S+3*(1-t)**2*t*P1+3*(1-t)*t**2*P2+t**3*G
        xp=np.full(len(zp),xg); post=np.c_[xp,zp]; wall=np.array([[xp[-1]+0.004,ZP-0.003],[xp[-1]+0.022,ZP-0.003]])
        q=np.vstack([bz,post,wall]); rows.append(np.c_[q[:,0],np.full(len(q),y),q[:,1]])
    rows=np.array(rows); cen=np.array([XS+0.06,0.0,ZG-0.06])
    V3,T3,new=ribbon(V3,T3,edge,rows,out=lambda c: (c-cen)*[1,0,1])
    # the lower edge of the corner and post turns in 12 mm, like the side's own lower edge
    low=np.r_[edge[0],new[0]]; q=V3[low]; tg=np.gradient(q[:,[0,2]],axis=0); nin=np.c_[tg[:,1],-tg[:,0]]; nin/=np.linalg.norm(nin,axis=1)[:,None]
    if (nin*(np.array([XS+0.1,ZG-0.1])-q[:,[0,2]])).sum(1).mean()<0: nin=-nin
    lip=q+np.c_[0.012*nin[:,0],np.full(len(q),-0.003),0.012*nin[:,1]]
    V3,T3,_=ribbon(V3,T3,low,lip[:,None,:],out=lambda c: np.tile([0,-1.0,0],(len(c),1)))
    # check the corner against the scan (red points behind the cut, outside the gate), both sides laid on top of each other
    pts,col=cloud(); Pm=pts*[1,1,1]; Pm[:,2]=np.abs(Pm[:,2]); k=is_red(col)&(Pm[:,0]<XS)&(Pm[:,2]>ZP+0.005)&(Pm[:,1]>E[:,1].min()+0.02)&(Pm[:,1]<E[:,1].max()-0.04)&(Pm[:,0]>-1.56)
    dm=np.abs(trimesh.proximity.closest_point(trimesh.Trimesh(V3,T3,process=False),Pm[k][::5])[1])*1000
    print("[BedCorner] drawn vs scan: median %.1f mm, within 5 mm %.0f%%, within 10 mm %.0f%%, within 20 mm %.0f%% over %d scan points"%(np.median(dm),100*(dm<5).mean(),100*(dm<10).mean(),100*(dm<20).mean(),len(dm)))
    save_part("BedSideR",V3,T3,RED); save_part("BedSideL",*mirz(V3,T3),RED)
if "rail" in which:
    p=Panel("BedRail","top",np.arange(-1.70,-0.44,0.002),np.arange(-0.85,0.8501,0.002))
    p.sample(lambda col,r,X: (r>0.6)&(r<1.2), far=1.45, peel=1, lr_tol=0.05); p.colour_view(1.45)
    U,V,R=p.U,p.V,p.R
    inner=p.tidy(np.isfinite(R)&(R<0.93)&(U>-1.50)&(U<-0.62)&(np.abs(V)<0.56),close=21,open_=15,fill=True,keep=1)
    ringI=straighten(p.rings(inner,tol=0.005,s_mm=4)[0],tol=0.012,min_len=0.15); ringI=resample(ringI,0.008); N=len(ringI)
    floor=inner&np.isfinite(R)&(R<0.83)
    fl=Poly2(1,0,u0=-1.0).fit(U[floor],V[floor],R[floor],tol=0.006)
    # the rail's section, measured outward from the inner edge: one section each for the sides, the rear and the front
    t=np.roll(ringI,-1,0)-np.roll(ringI,1,0); n=np.c_[t[:,1],-t[:,0]]; n/=np.linalg.norm(n,axis=1)[:,None]
    if np.median(((ringI-ringI.mean(0))*n).sum(1))<0: n=-n
    n=ndi.gaussian_filter1d(n,2.0,axis=0,mode='wrap'); n/=np.linalg.norm(n,axis=1)[:,None]
    d=np.arange(-0.004,0.100,0.002); f=RegularGridInterpolator((p.us,p.vs),np.where(np.isfinite(R),R,np.nan),bounds_error=False,fill_value=np.nan)
    A=np.stack([f(ringI+dd*n) for dd in d],1); A[A>1.09]=np.nan      # anything higher is the cab's back wall, not the rail
    kinds={"side":(np.abs(n[:,1])>0.9)&(ringI[:,0]>-1.38)&(ringI[:,0]<-0.74),"rear":(n[:,0]<-0.9)&(np.abs(ringI[:,1])<0.42),"front":(n[:,0]>0.9)&(np.abs(ringI[:,1])<0.42)}
    prof={}
    for k,mk in kinds.items():
        with np.errstate(all='ignore'): pr=np.nanmedian(A[mk],0)
        g=np.isfinite(pr); pr=np.interp(d,d[g],pr[g]); top=pr.max(); j=int(np.argmax(pr))
        # past the crest the rail only goes down; stop 6 cm below the top
        pr[j:]=np.minimum.accumulate(pr[j:]); pr=np.maximum(pr,top-0.06); pr[0]=min(pr[0],top-0.02); prof[k]=pr
        print("rail section %-5s: top y %.3f at %.0f mm out from the inner edge, %.0f mm wide at 1 cm below the top"%(k,top,d[j]*1000,(d[pr>top-0.01].max()-d[pr>top-0.01].min())*1000))
    w=np.stack([ndi.gaussian_filter1d(kinds[k].astype(float),6.0,mode='wrap') for k in kinds],1)
    # corners: nearest kind by direction of the outward normal
    ws=np.stack([np.abs(n[:,1])**2*1.0,np.clip(-n[:,0],0,1)**2,np.clip(n[:,0],0,1)**2],1); ws/=ws.sum(1)[:,None]
    P_=ws@np.stack([prof[k] for k in kinds])
    # The rail sits ON the sides and gate: flat top as measured, a rounded outer corner, then a short skirt that hangs
    # 3 mm proud of the panel below it (the step line under the rail in the photos). Where the outer panel is, at each
    # point round the rail, is found by sighting the drawn sides, corners and gate from outside, level with the skirt's foot.
    skin=load_parts(["BedSideR","BedSideL","Tailgate"]); SKIRT,RC=0.035,0.012
    top=P_.max(1); ylow=top-SKIRT; dsk=np.full(N,np.nan)
    if skin:
        Vs,Ts=join(*[(v,t) for _,v,t,_ in skin]); tm=trimesh.Trimesh(Vs,Ts,process=False)
        O=np.c_[ringI[:,0]+0.30*n[:,0],ylow-0.004,ringI[:,1]+0.30*n[:,1]]; D=np.c_[-n[:,0],np.zeros(N),-n[:,1]]
        loc,ri,_=tm.ray.intersects_location(O,D,multiple_hits=True); dist=np.linalg.norm(loc-O[ri],axis=1)
        for i_ in np.unique(ri): dsk[i_]=0.30-dist[ri==i_].min()
        dsk[(dsk<0.015)|(dsk>0.13)|(n[:,0]>0.5)]=np.nan
    own=np.array([d[np.where(P_[i]>=top[i]-0.012)[0].max()] for i in range(N)]).clip(0.03,0.09)   # the rail's own measured outer edge
    has=np.isfinite(dsk); front=n[:,0]>0.5; k_=np.arange(N)
    if has.any():
        fill=np.interp(k_,k_[has],dsk[has],period=N); dsk=np.where(has|~front,fill,np.nan); has=np.isfinite(dsk)
        dsk[has]=ndi.median_filter(np.where(has,dsk,fill),5,mode="wrap")[has]
    print("rail: outer panel found at %d of %d points round the rail, %.0f to %.0f mm out from the inner edge"%(has.sum(),N,np.nanmin(dsk)*1000 if has.any() else 0,np.nanmax(dsk)*1000 if has.any() else 0))
    ds=np.where(has,dsk+0.003,own); rows=[]
    for i in range(N):
        dk=np.linspace(d[0],ds[i]-RC,16); yk=np.interp(dk,d,P_[i]); yk=np.where(dk>0.012,np.maximum(yk,top[i]-0.006),yk); ye_=yk[-1]
        th=np.radians([18,36,54,72,90]); da=np.r_[dk,ds[i]-RC+RC*np.sin(th),ds[i],(dsk[i]-0.004) if has[i] else ds[i]-0.010]
        ya=np.r_[yk,ye_-RC+RC*np.cos(th),ylow[i],ylow[i]-0.001]
        rows.append(np.c_[ringI[i,0]+da*n[i,0],ya,ringI[i,1]+da*n[i,1]])
    rows=np.array(rows)
    nd=rows.shape[1]; idx=np.arange(N*nd).reshape(N,nd); T=[]
    for i in range(N):
        j=(i+1)%N; a,b,c,e=idx[i,:-1],idx[j,:-1],idx[i,1:],idx[j,1:]; T+=[np.c_[a,c,b],np.c_[b,c,e]]
    Vr,Tr=rows.reshape(-1,3),np.vstack(T)
    if np.cross(Vr[Tr[0,1]]-Vr[Tr[0,0]],Vr[Tr[0,2]]-Vr[Tr[0,0]])[1]<0: Tr=Tr[:,::-1]
    save_part("BedRail",Vr,Tr,RED)
    print("bed floor y = %.3f at x -1.0 (slope %.4f); inner opening x %.3f..%.3f, half width %.3f"%(fl.c[0],fl.c[1],ringI[:,0].min(),ringI[:,0].max(),np.abs(ringI[:,1]).max()))
    hi=rows[:,0,:].copy()
    ins=np.array(sg.Polygon(ringI).buffer(-0.012,join_style=1).exterior.coords)[:-1]
    tr=cKDTree(ins); _,j=tr.query(ringI); lo2=ins[j]; lo=np.c_[lo2[:,0],fl(lo2[:,0],lo2[:,1]),lo2[:,1]]
    Vw,Tw=curtain(hi,lo); c=np.array([hi[:,0].mean(),0.9,0.0]); n0=np.cross(Vw[Tw[0,1]]-Vw[Tw[0,0]],Vw[Tw[0,2]]-Vw[Tw[0,0]])
    if n0@(c-Vw[Tw[0,0]])<0: Tw=Tw[:,::-1]
    Vf,Tf=fill_poly(lo)
    if np.cross(Vf[Tf[0,1]]-Vf[Tf[0,0]],Vf[Tf[0,2]]-Vf[Tf[0,0]])[1]<0: Tf=Tf[:,::-1]
    save_part("BedLiner",Vw,Tw,BLACK); save_part("BedFloor",Vf,Tf,(70,58,50))
    # wheel boxes: low rounded humps in the floor against each side wall. Height along the bed (A) and the ramp across it (B)
    # are read off the scan's top view, left and right averaged (the scan has the two sides 2-4 cm out of step with each other)
    from scipy.interpolate import PchipInterpolator
    zw=np.abs(ringI[:,1]).max()
    Ax=PchipInterpolator([-1.215,-1.16,-1.12,-1.08,-1.04,-1.00,-0.96,-0.92,-0.88,-0.84,-0.80,-0.755],np.array([0,18,33,44,50,52,51,46,38,24,8,0.0])/52,extrapolate=False)
    sm_=lambda t: (lambda q: q*q*(3-2*q))(np.clip(t,0,1))
    xs=np.linspace(-1.215,-0.755,36); zs=np.r_[np.linspace(0.405,0.50,14),np.linspace(0.51,zw+0.006,3)]
    Xg,Zg=np.meshgrid(xs,zs,indexing="ij"); Hh=0.052*np.nan_to_num(Ax(Xg))*(sm_((Zg-0.412)/0.075)+0.10*np.clip((Zg-0.487)/0.04,0,1))
    boxes=[]; nx,nz=Xg.shape; idx=np.arange(nx*nz).reshape(nx,nz)
    Tq=np.vstack([np.c_[idx[:-1,:-1].ravel(),idx[:-1,1:].ravel(),idx[1:,:-1].ravel()],np.c_[idx[1:,:-1].ravel(),idx[:-1,1:].ravel(),idx[1:,1:].ravel()]])
    for sg_ in (1,-1):
        Vq=np.c_[Xg.ravel(),fl(Xg.ravel(),sg_*Zg.ravel())+0.0006+Hh.ravel(),sg_*Zg.ravel()]; Tq_=Tq if sg_>0 else Tq[:,::-1]
        if np.cross(Vq[Tq_[0,1]]-Vq[Tq_[0,0]],Vq[Tq_[0,2]]-Vq[Tq_[0,0]])[1]<0: Tq_=Tq_[:,::-1]
        boxes.append((Vq,Tq_))
    save_part("BedWheelBoxes",*join(*boxes),BLACK)
