"""measure one skin off the squared scan: sample, pick the surface by colour/place, average with the mirror image,
fit smooth, trace the outline."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys, time; sys.path.insert(0, HERE)
from skin import *
import cv2
_c={}
def caster(mirror=False, path=WORK+'/whole_sq.glb'):
    k=(mirror,path)
    if k not in _c:
        g,uv,tex=load(path)
        if mirror:
            g=g.copy(); g.vertices=g.vertices*[1,1,-1]; g.faces=g.faces[:,::-1]; 
            uv2=uv; c=Caster(g,uv2,tex)
            # faces were reversed: uv lookup uses vertex ids so it still holds
        else: c=Caster(g,uv,tex)
        _c[k]=c
    return _c[k]
def measure(name, P, us, vs, far, want, peel=2, sym=True, du=0.06, dv=0.03, lam=0.3, lam_v=None, rmean=1.0,
            close=7, open_=7, smooth=6, eps=0.5, hole_min=150, vdeg=False, keep="largest", inward=True, fill_holes=False,
            prev=True, clip=0.012, pano=False, mask_fn=None, min_area=400):
    t0=time.time()
    r,rgb,n,X,first=sample(caster(),P,us,vs,far,want=want,peel=peel,inward=inward)
    ok=np.isfinite(r)
    if sym:
        rm,rgbm,_,_,_=sample(caster(True),P,us,vs,far,want=want,peel=peel,inward=inward); okm=np.isfinite(rm)
    else: rm=r; okm=ok
    both=ok&okm
    rs=np.where(both,(r+rm)/2,np.where(ok,r,np.where(okm,rm,np.nan)))
    dlr=np.abs(r-rm)[both]*1000
    m=(ok|okm).astype(np.uint8)
    if mask_fn is not None: m=mask_fn(m,us,vs,rs).astype(np.uint8)
    if close: m=cv2.morphologyEx(m,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(close,close)))
    if open_: m=cv2.morphologyEx(m,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(open_,open_)))
    if fill_holes: m=ndi.binary_fill_holes(m).astype(np.uint8)
    w=np.where(np.isfinite(rs),1.0,0.0)
    f,ww=robust_fit(us,vs,rs,w,du=du,dv=dv,lam=lam,lam_v=lam_v,clip=clip)
    e=np.abs(rs-f)[w>0]*1000
    rings=trace(m,us,vs,smooth=smooth,eps=eps,hole_min=hole_min,which=keep)
    if keep!="largest": rings=[q for q in rings if (not q['outer']) or poly_area(q['uv'],us,vs)>min_area]
    print(f"{name}: {r.shape} samples, wanted {ok.mean()*100:.0f}%, L/R diff median {np.median(dlr) if len(dlr) else float('nan'):.1f} mm p90 {np.percentile(dlr,90) if len(dlr) else float('nan'):.1f}; fit vs scan median {np.median(e):.1f} mm, within 5 mm {(e<5).mean()*100:.0f}%, within 10 mm {(e<10).mean()*100:.0f}%; rings {[(q['outer'],len(q['uv'])) for q in rings]}  ({time.time()-t0:.1f}s)",flush=True)
    np.savez(f'{WORK}/skins/{name}.npz',us=us,vs=vs,f=f.astype(np.float32),rs=rs.astype(np.float32),mask=m,rgb=rgb,first=first,
             rings=np.array([q['uv'] for q in rings]+[None],dtype=object)[:-1],outer=np.array([q['outer'] for q in rings]),param=json.dumps(P.to_json()),rmean=rmean)
    if prev:
        lines=[(np.vstack([q['uv'],q['uv'][:1]]),(0,255,0)) for q in rings]
        zoom=max(1,int(round((1400 if pano else 800)/max(len(us),len(vs)))))
        preview(f'{WORK}/skins/{name}_prev.jpg',us,vs,first,np.where(m>0,f,np.nan),zoom=zoom,lines=lines,vdeg=vdeg,pano=pano)
    return dict(us=us,vs=vs,f=f,rings=rings,P=P,rmean=rmean,rs=rs,mask=m,rgb=rgb)
def poly_area(uv,us,vs):
    a=uv[:,0]/(us[1]-us[0]); b=uv[:,1]/(vs[1]-vs[0]); return 0.5*abs(np.dot(a,np.roll(b,1))-np.dot(b,np.roll(a,1)))
def mesh(sk, step=0.01):
    outer=[q['uv'] for q in sk['rings'] if q['outer']]; holes=[q['uv'] for q in sk['rings'] if not q['outer']]
    Vs=[];Fs=[];n=0
    for o in outer:
        hs=[h for h in holes if inside(o,h[:1])[0]]
        pts,tri,ids=grid_mesh(sk['us'],sk['vs'],o,hs,step_u=step,step_v=step,vscale=sk['rmean'])
        R=bilerp(sk['us'],sk['vs'],sk['f'],pts[:,0],pts[:,1]); V=sk['P'].point(pts[:,0],pts[:,1],R)
        _,dd=sk['P'].dirs(pts[:,0],pts[:,1]); fn=np.cross(V[tri[:,1]]-V[tri[:,0]],V[tri[:,2]]-V[tri[:,0]])
        if (fn*dd[tri[:,0]]).sum()<0: tri=tri[:,::-1]
        Vs.append(V); Fs.append(tri+n); n+=len(V)
    return np.vstack(Vs),np.vstack(Fs)
