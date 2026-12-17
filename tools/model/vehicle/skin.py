"""Skins: a part's outer surface measured off the squared scan as a height map in a simple
parameterisation (a flat plane, or a cylinder about a line), then fitted smooth.
Coordinates: sim frame, x forward, y up, z right, metres."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import numpy as np, math, json, sys
sys.path.insert(0, HERE)
from vlib import *
from PIL import ImageDraw, ImageFont
import scipy.sparse as sp, scipy.sparse.linalg as spl
from scipy.interpolate import BSpline
from scipy import ndimage as ndi

# ---------------------------------------------------------------- parameterisations
class Param:
    """kind 'cylx': axis along x through (y0,z0); u = x, v = angle (rad) from +y toward +z
       kind 'cyly': axis along y through (x0,z0); u = y, v = angle (rad) from +x toward +z
       kind 'cylz': axis along z through (x0,y0); u = z, v = angle (rad) from +y toward +x
       kind 'plane': origin o, in-plane axes a (u) and b (v), height along n (outward)"""
    def __init__(s, kind, **k):
        s.kind=kind; s.k=k
        if kind=="plane":
            s.o=np.array(k["o"],float); s.a=np.array(k["a"],float); s.b=np.array(k["b"],float); s.n=np.array(k["n"],float)
    def dirs(s,U,V):
        """outward unit direction and the base point for each (u,v)"""
        k=s.k; Z=np.zeros_like(U,float)
        if s.kind=="cylx":
            return np.stack([Z+U, Z+k["y0"], Z+k.get("z0",0.0)],-1), np.stack([Z,np.cos(V),np.sin(V)],-1)
        if s.kind=="cyly":
            a0=math.radians(k.get("a0",0.0)); return np.stack([Z+k["x0"], Z+U, Z+k.get("z0",0.0)],-1), np.stack([np.cos(V+a0),Z,np.sin(V+a0)],-1)
        if s.kind=="cylz":
            return np.stack([Z+k["x0"], Z+k["y0"], Z+U],-1), np.stack([np.sin(V),np.cos(V),Z],-1)
        if s.kind=="plane":
            return s.o+U[...,None]*s.a+V[...,None]*s.b, np.broadcast_to(s.n,U.shape+(3,)).copy()
    def point(s,U,V,R):
        base,d=s.dirs(np.asarray(U,float),np.asarray(V,float)); return base+np.asarray(R,float)[...,None]*d
    def metric(s,rmean=0.5):
        """metres per unit of u and of v (v is an angle for the cylinders)"""
        return (1.0, rmean) if s.kind!="plane" else (1.0,1.0)
    def to_json(s): return dict(kind=s.kind, **{k:(list(map(float,v)) if isinstance(v,(list,tuple,np.ndarray)) else v) for k,v in s.k.items()})

def sample(c, P, us, vs, far, want=None, peel=1, inward=True):
    """cast from outside in (first thing the eye would see). want(rgb, r, X) -> bool picks the surface that counts;
    with peel > 1 a ray that first meets something else carries on through it (up to peel surfaces).
    returns r (nan = nothing wanted on this ray), rgb, normals, hit points"""
    U,V=np.meshgrid(us,vs,indexing="ij"); base,d=P.dirs(U,V); base=base.reshape(-1,3); d=d.reshape(-1,3)
    sg=-1.0 if inward else 1.0
    n=len(base); r=np.full(n,np.nan); rgb=np.zeros((n,3),np.uint8); nr=np.full((n,3),np.nan); X=np.full((n,3),np.nan)
    live=np.arange(n); start=np.full(n,float(far))
    for k in range(peel):
        O=base[live]+start[live,None]*d[live]
        t,ti,x=c.cast(O,sg*d[live]); hit=ti>=0
        rr=start[live]+sg*t; col=c.colour(ti,x)
        ok=hit&(want(col,rr,x) if want is not None else True)
        idx=live[ok]; r[idx]=rr[ok]; rgb[idx]=col[ok]; nr[idx]=c.m.face_normals[ti[ok]]; X[idx]=x[ok]
        if k==0:
            first=np.zeros((n,3),np.uint8); first[live[hit]]=col[hit]
        go=hit&~ok
        live=live[go]; start[live]=rr[go]+sg*0.004
        if len(live)==0: break
    sh=U.shape
    return r.reshape(sh), rgb.reshape(sh+(3,)), nr.reshape(sh+(3,)), X.reshape(sh+(3,)), first.reshape(sh+(3,))

# ---------------------------------------------------------------- colour classes
def hsv(rgb):
    a=rgb.astype(float)/255; mx=a.max(-1); mn=a.min(-1); d=mx-mn
    h=np.zeros_like(mx); m=d>1e-6
    r,g,b=a[...,0],a[...,1],a[...,2]
    i=m&(mx==r); h[i]=((g-b)[i]/d[i])%6
    i=m&(mx==g)&(mx!=r); h[i]=(b-r)[i]/d[i]+2
    i=m&(mx==b)&(mx!=r)&(mx!=g); h[i]=(r-g)[i]/d[i]+4
    return h*60, np.where(mx>0,d/np.maximum(mx,1e-6),0), mx
def is_red(rgb):
    h,s,v=hsv(rgb); return ((h<18)|(h>340))&(s>0.5)&(v>0.22)
def is_dark(rgb):
    h,s,v=hsv(rgb); return (v<0.42)&~is_red(rgb)

# ---------------------------------------------------------------- smooth fit (P-spline, cubic, tensor product)
def bbasis(x, lo, hi, n):
    """cubic B-spline design matrix with n evenly spaced intervals over [lo,hi]"""
    k=3; h=(hi-lo)/n; t=lo+h*np.arange(-k,n+k+1)
    B=BSpline.design_matrix(np.clip(x,lo,hi-1e-12),t,k)
    return sp.csr_matrix(B)
def pfit(us, vs, r, w, du, dv, lam=1.0, order=2, lam_v=None):
    """fit r(u,v) with weights w (0 = no data). du, dv = knot spacing in the units of us, vs. returns fitted grid"""
    nu=max(1,int(math.ceil((us[-1]-us[0])/du))); nv=max(1,int(math.ceil((vs[-1]-vs[0])/dv)))
    Bu=bbasis(us,us[0],us[-1]+1e-9,nu); Bv=bbasis(vs,vs[0],vs[-1]+1e-9,nv)
    W=np.where(np.isfinite(r),w,0.0); R=np.where(np.isfinite(r),r,0.0)
    # normal equations by rows of the tensor product: N = sum_ij w_ij (bu_i x bv_j)(..)^T, done with kron on masked rows
    idx=np.argwhere(W>0); 
    A=sp.vstack([sp.kron(Bu[i],Bv[j]) for i,j in idx[:0]]) if False else None
    # faster: build A = (Bu kron Bv)[rows]
    rows=idx[:,0]*len(vs)+idx[:,1]
    A=sp.kron(Bu,Bv,format="csr")[rows]
    wv=W[idx[:,0],idx[:,1]]; b=R[idx[:,0],idx[:,1]]
    Aw=A.multiply(wv[:,None]).tocsr()
    N=(A.T@Aw).tocsc(); rhs=A.T@(wv*b)
    def D(n):
        d=sp.eye(n,format="csr")
        for _ in range(order): d=d[1:]-d[:-1]
        return d
    Du=D(Bu.shape[1]); Dv=D(Bv.shape[1])
    lam_v=lam if lam_v is None else lam_v
    Pm=sp.kron(Du.T@Du,sp.eye(Bv.shape[1]))+(lam_v/lam)*sp.kron(sp.eye(Bu.shape[1]),Dv.T@Dv)
    scale=wv.sum()/max(1,N.shape[0])
    coef=spl.spsolve((N+lam*scale*Pm+1e-9*sp.eye(N.shape[0])).tocsc(),rhs)
    return (sp.kron(Bu,Bv)@coef).reshape(len(us),len(vs))
def robust_fit(us,vs,r,w,du,dv,lam=1.0,iters=3,clip=0.012,lam_v=None):
    f=pfit(us,vs,r,w,du,dv,lam,lam_v=lam_v); ww=w.copy()
    for _ in range(iters):
        e=np.abs(r-f); s=max(clip,1.4826*np.nanmedian(e[(w>0)&np.isfinite(e)])*3)
        ww=np.where(np.isfinite(e)&(e<s),w,0.0); f=pfit(us,vs,r,ww,du,dv,lam,lam_v=lam_v)
    return f,ww

# ---------------------------------------------------------------- outlines
def trace(mask, us, vs, smooth=5, eps=0.6, hole_min=30, which="largest"):
    """outline polygons of a mask in (u,v): outer ring(s) + holes; smoothed, simplified (eps in grid cells)"""
    import cv2
    m=mask.astype(np.uint8)
    cs,hier=cv2.findContours(m,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE)
    out=[]
    if hier is None: return out
    areas=[cv2.contourArea(c) for c in cs]
    big=int(np.argmax([a if hier[0][i][3]<0 else 0 for i,a in enumerate(areas)]))
    for i,cn in enumerate(cs):
        outer=hier[0][i][3]<0
        if outer and which=="largest" and i!=big: continue
        if not outer and (hier[0][i][3]!=big or areas[i]<hole_min): continue
        if outer and areas[i]<hole_min: continue
        p=cn[:,0,:].astype(float)                    # (col=v idx, row=u idx)
        if smooth>0 and len(p)>4*smooth:
            k=np.hanning(2*smooth+1); k/=k.sum(); q=np.vstack([p[-smooth:],p,p[:smooth]])
            p=np.c_[np.convolve(q[:,0],k,"valid"),np.convolve(q[:,1],k,"valid")]
        a=cv2.approxPolyDP(p.reshape(-1,1,2).astype(np.float32),eps,True)[:,0,:]
        uu=np.interp(a[:,1],np.arange(len(us)),us); vv=np.interp(a[:,0],np.arange(len(vs)),vs)
        out.append(dict(outer=bool(outer),uv=np.c_[uu,vv]))
    return out

# ---------------------------------------------------------------- preview with a labelled grid
def preview(path, us, vs, rgb, r=None, P=None, ustep=0.1, vstep=None, zoom=2, lines=(), vdeg=True, shade=True, pano=False):
    """picture: u to the right, v downward (pano: v to the right, u upward). colour beside shaded height, labelled grid"""
    if vstep is None: vstep=math.radians(10) if vdeg else 0.1
    def tile(a):            # a indexed [u,v]
        return a[::-1] if pano else np.transpose(a,(1,0)+tuple(range(2,a.ndim)))
    tiles=[Image.fromarray(tile(rgb))]
    if r is not None and shade:
        rr=np.where(np.isfinite(r),r,np.nanmedian(r)); du=us[1]-us[0]; dv=(vs[1]-vs[0])*(np.nanmedian(r) if vdeg else 1.0)
        rr=ndi.gaussian_filter(rr,0.01)
        gu=np.gradient(rr,axis=0)/du; gv=np.gradient(rr,axis=1)/dv
        sh=np.clip(0.55-0.45*gu-0.45*gv,0,1); sh[~np.isfinite(r)]=0
        tiles.append(Image.fromarray((tile(sh)*255).astype(np.uint8)).convert("RGB"))
    W,H=tiles[0].size
    def xy(a,b):
        iu=(a-us[0])/(us[1]-us[0])*zoom; iv=(b-vs[0])/(vs[1]-vs[0])*zoom
        return (iv,H*zoom-iu) if pano else (iu,iv)
    stack_v = pano
    out=Image.new("RGB",(W*zoom,len(tiles)*H*zoom+(len(tiles)-1)*8) if stack_v else (len(tiles)*W*zoom+(len(tiles)-1)*8,H*zoom),(0,0,0))
    lab=lambda vv: (f"{math.degrees(vv):.0f}" if vdeg else f"{vv:.1f}")
    for k,t in enumerate(tiles):
        t=t.resize((W*zoom,H*zoom),Image.BILINEAR); d=ImageDraw.Draw(t)
        for uu in np.arange(math.ceil(us[0]/ustep)*ustep,us[-1],ustep):
            p0=xy(uu,vs[0]); p1=xy(uu,vs[-1]); d.line([p0,p1],fill=(255,255,0),width=1); d.text((p0[0]+2,p0[1]+2) if not pano else (2,p0[1]+1),f"{uu:.1f}",fill=(255,255,0))
        for vv in np.arange(math.ceil(vs[0]/vstep)*vstep,vs[-1],vstep):
            p0=xy(us[0],vv); p1=xy(us[-1],vv); d.line([p0,p1],fill=(0,255,255),width=1); d.text((2,p0[1]+2) if not pano else (p1[0]+2,2),lab(vv),fill=(0,255,255))
        for ln,col in lines:
            d.line([xy(a,b) for a,b in ln],fill=col,width=2)
        out.paste(t,(0,k*(H*zoom+8)) if stack_v else (k*(W*zoom+8),0))
    out.save(path,quality=88); return out.size

# ---------------------------------------------------------------- mesh from a fitted grid + outline
def inside(poly, pts):
    from matplotlib.path import Path
    return Path(poly).contains_points(pts)
def resample(poly, step):
    p=np.vstack([poly,poly[:1]]); d=np.r_[0,np.cumsum(np.hypot(*np.diff(p,axis=0).T))]; n=max(8,int(d[-1]/step))
    t=np.linspace(0,d[-1],n,endpoint=False); return np.c_[np.interp(t,d,p[:,0]),np.interp(t,d,p[:,1])]
def grid_mesh(us, vs, outer, holes=(), step_u=0.01, step_v=0.01, vscale=1.0):
    """2D points (u,v) and triangles filling the outline with a regular grid inside and the outline's own points on the edge.
    vscale: metres per unit v (so spacing is even on the surface)"""
    from scipy.spatial import Delaunay
    S=np.array([1.0,vscale])
    rings=[resample(outer*S,min(step_u,step_v))]+[resample(h*S,min(step_u,step_v)) for h in holes]
    lo=rings[0].min(0); hi=rings[0].max(0)
    gu=np.arange(lo[0],hi[0]+step_u,step_u); gv=np.arange(lo[1],hi[1]+step_v,step_v)
    G=np.stack(np.meshgrid(gu,gv,indexing="ij"),-1).reshape(-1,2)
    from matplotlib.path import Path
    keep=Path(rings[0]).contains_points(G,radius=-0.6*min(step_u,step_v))
    for h in rings[1:]: keep&=~Path(h).contains_points(G,radius=0.6*min(step_u,step_v))
    # drop grid points too close to any ring point
    from scipy.spatial import cKDTree
    allr=np.vstack(rings); d,_=cKDTree(allr).query(G); keep&=d>0.55*min(step_u,step_v)
    pts=np.vstack([G[keep]]+rings); tri=Delaunay(pts).simplices
    cen=pts[tri].mean(1); ok=Path(rings[0]).contains_points(cen)
    for h in rings[1:]: ok&=~Path(h).contains_points(cen)
    tri=tri[ok]
    a=pts[tri[:,1]]-pts[tri[:,0]]; b=pts[tri[:,2]]-pts[tri[:,0]]; neg=(a[:,0]*b[:,1]-a[:,1]*b[:,0])<0; tri[neg]=tri[neg][:,::-1]
    nb=len(G[keep]); ring_ids=[]; k=nb
    for rg in rings: ring_ids.append(np.arange(k,k+len(rg))); k+=len(rg)
    return pts/S, tri, ring_ids
def bilerp(us, vs, F, u, v):
    from scipy.interpolate import RegularGridInterpolator
    return RegularGridInterpolator((us,vs),F,method="cubic",bounds_error=False,fill_value=None)(np.c_[u,v])

# ---------------------------------------------------------------- crease-keeping fit
def huber_fit(us, vs, r, w, mu, mv, lam=1.0, delta=0.15, iters=12, f0=None, verbose=False):
    """fit f to r (weights w, 0 = no data) keeping the surface smooth but letting it fold along crease lines:
    the bending penalty is quadratic for gentle curvature and only linear for sharp bends (Huber), so corners stay crisp.
    mu, mv: metres per grid step in u and v. delta: curvature (1/m) above which a bend counts as a crease."""
    nu,nv=r.shape; N=nu*nv
    idx=np.arange(N).reshape(nu,nv)
    def D2(axis,h):
        if axis==0: a,b,c=idx[:-2].ravel(),idx[1:-1].ravel(),idx[2:].ravel()
        else: a,b,c=idx[:,:-2].ravel(),idx[:,1:-1].ravel(),idx[:,2:].ravel()
        n=len(a); rows=np.repeat(np.arange(n),3)
        return sp.csr_matrix((np.tile([1,-2,1],n)/h**2,(rows,np.c_[a,b,c].ravel())),shape=(n,N))
    a,b,c,d=idx[:-1,:-1].ravel(),idx[1:,:-1].ravel(),idx[:-1,1:].ravel(),idx[1:,1:].ravel(); n=len(a)
    Duv=sp.csr_matrix((np.tile([1,-1,-1,1],n)/(mu*mv),(np.repeat(np.arange(n),4),np.c_[a,b,c,d].ravel())),shape=(n,N))
    Ds=[D2(0,mu),D2(1,mv),Duv*math.sqrt(2)]
    W=np.where(np.isfinite(r),w,0.0).ravel(); R=np.where(np.isfinite(r),r,0.0).ravel()
    f=(f0 if f0 is not None else np.where(np.isfinite(r),r,np.nanmedian(r))).ravel().astype(float).copy()
    A0=sp.diags(W); rhs=W*R
    wts=[np.ones(D.shape[0]) for D in Ds]
    for it in range(iters):
        M=A0+lam*sum((D.T@sp.diags(wt)@D) for D,wt in zip(Ds,wts))+1e-9*sp.eye(N)
        dg=M.diagonal(); 
        f,info=spl.cg(M.tocsr(),rhs,x0=f,M=sp.diags(1.0/dg),maxiter=400,rtol=1e-7)
        new=[np.minimum(1.0,delta/np.maximum(np.abs(D@f),1e-9)) for D in Ds]
        ch=max(np.abs(a_-b_).max() for a_,b_ in zip(new,wts)); wts=new
        if verbose: print("   irls",it,"crease frac %.3f"%np.mean(np.concatenate(wts)<1),"change %.3f"%ch)
    return f.reshape(nu,nv)
def clean_ring(uv, tol=0.003, corner_deg=38, vscale=1.0, s_mm=2.0):
    """tidy a traced outline: straight runs and smooth curves between true corners (in metres; v scaled by vscale)"""
    import cv2
    from scipy.interpolate import splprep, splev
    p=uv*np.array([1.0,vscale]); n=len(p)
    key=cv2.approxPolyDP(p.reshape(-1,1,2).astype(np.float32),tol,True)[:,0,:].astype(float)
    # corner test on the simplified polygon
    a=key-np.roll(key,1,0); b=np.roll(key,-1,0)-key
    ang=np.degrees(np.abs(np.arctan2(a[:,0]*b[:,1]-a[:,1]*b[:,0],(a*b).sum(1))))
    seglen=np.minimum(np.hypot(*a.T),np.hypot(*b.T))
    corners=key[(ang>corner_deg)&(seglen>0.012)]
    if len(corners)<2:
        tck,_=splprep([np.r_[p[:,0],p[0,0]],np.r_[p[:,1],p[0,1]]],s=len(p)*(s_mm/1000)**2,per=True)
        q=np.array(splev(np.linspace(0,1,max(40,int(len(p)/2)),endpoint=False),tck)).T
        return q/np.array([1.0,vscale]), np.zeros(len(q),bool)
    # split the dense ring at the corners
    ci=sorted(set(int(np.argmin(np.hypot(*(p-c).T))) for c in corners))
    out=[]; isc=[]
    for k in range(len(ci)):
        i0=ci[k]; i1=ci[(k+1)%len(ci)]
        seg=p[i0:i1+1] if i1>i0 else np.vstack([p[i0:],p[:i1+1]])
        L=np.r_[0,np.cumsum(np.hypot(*np.diff(seg,axis=0).T))]
        if len(seg)<6 or L[-1]<0.03:
            q=seg[:-1]
        else:
            keep=np.r_[True,np.diff(L)>1e-9]; seg=seg[keep]; L=L[keep]
            wgt=np.ones(len(seg)); wgt[[0,-1]]=1000
            tck,_=splprep([seg[:,0],seg[:,1]],u=L/L[-1],w=wgt,s=len(seg)*(s_mm/1000)**2,k=min(3,len(seg)-1))
            m=max(3,int(L[-1]/0.008)); q=np.array(splev(np.linspace(0,1,m,endpoint=False),tck)).T; q[0]=seg[0]
        out.append(q); isc.append(np.r_[True,np.zeros(len(q)-1,bool)])
    q=np.vstack(out); return q/np.array([1.0,vscale]), np.concatenate(isc)
