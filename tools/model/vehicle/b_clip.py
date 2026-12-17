"""FrontClip: the red front moulding (bonnet top, guard decks, nose), seen from above"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
REAR=0.600
p=Panel("FrontClip","top",np.arange(0.30,1.40,0.002),np.arange(-0.80,0.8001,0.002))
import json as _j; _sh=_j.load(open(WORK+'/p/shoulder.json'))
def _top(col,r,X):
    # along the guard's side the top only owns what is above the shoulder line; the band below it is the apron's
    side=(np.abs(X[...,2])>0.62)&(X[...,0]<_sh['x1'])
    return is_red(col)&(r<1.3)&(r>0.3)&~(side&(r<np.polyval(_sh['k'],np.clip(X[...,0],_sh['x0'],_sh['x1']))-0.035))
p.sample(_top, far=1.6, peel=3)
p.colour_view(1.6)
U,V,R=p.U,p.V,p.R; front=(U>=REAR)|((np.abs(V)>0.585)&(U>=0.50))   # the guards run on back past the cowl, beside it
fnP,memP,polP=p.datum((np.abs(V)<0.30)&(U>0.65)&(U<1.10),du=4,dv=4,even=True,tol=0.007,limit=front)
polyP=p.face(fnP,memP,hull=True,close=0)[0]
p.outline(p.seen&front)
# the outline as drawn: the cage's front foot stands on the guard and hides the red under it (a bite in the scan), so the
# guard carries on under the foot; the back edge is the straight cowl line, with the stub of guard running on beside the cowl
U0=sg.Polygon(p.polyU).buffer(0)
U1=U0.union(sg.box(REAR,0.48,0.72,0.67)).union(sg.box(REAR,-0.67,0.72,-0.48)).difference(sg.box(0.0,-0.615,REAR+0.012,0.615)).difference(sg.box(0.0,-1,0.50,1))
U1=U1.buffer(-0.012,join_style=1).buffer(0.024,join_style=1).buffer(-0.012,join_style=1)
if hasattr(U1,'geoms'): U1=max(U1.geoms,key=lambda g:g.area)
p.polyU=resample(np.array(U1.exterior.coords)[:-1],0.004); p.mU=p.raster(p.polyU)
# headlight pockets: the dark insert seen from above, in the step between bonnet and guard
dark=is_dark(p.first_all)&p.mU&(np.abs(V)>0.36)&(np.abs(V)<0.60)&(U>0.66)&(U<1.20)
for k in p.rings(p.tidy(dark,close=9,open_=7,fill=True,keep=2),tol=0.004): p.hole(k)
# guard decks: everything between the foot of the step wall (a fixed 50 mm out from the bonnet top's edge) and the rolled edge
WW=0.050
band=U1.buffer(-0.035,join_style=1).difference(sg.Polygon(polyP).buffer(WW,join_style=1)).intersection(sg.box(0.45,-1,1.07,1))
band=band.difference(shapely.unary_union([sg.Polygon(h).buffer(0.015) for h in p.holes]))
band=band.buffer(-0.015,join_style=1).buffer(0.030,join_style=1).buffer(-0.015,join_style=1)
band=band.union(U1.buffer(-0.003).intersection(sg.box(0.45,0.60,0.66,1).union(sg.box(0.45,-1,0.66,-0.60)))).buffer(0.002).buffer(-0.002)   # the stub beside the cowl is all deck
dpol=[resample(np.array(g.exterior.coords)[:-1],0.004) for g in sorted(band.geoms,key=lambda g:-g.area)[:2]]
dm=np.zeros(U.shape,bool)
for q in dpol: dm|=p.raster(q)
fnD,memD,polD=p.datum(dm&(U>0.62),du=3,dv=3,tol=0.012,limit=dm,connect=False)
_fnD=fnD; fnD=lambda u,v: _fnD(np.maximum(u,0.64),v)-0.09*np.clip((0.585-u)/0.085,0,1.3)**2   # the stub rolls down toward the door opening (scan: 0.98 at x 0.58, 0.89 at x 0.50)
#   # behind x 0.64 the deck runs on level (scan: 0.98-0.99), no polynomial run-away
p.faces.append(dict(fn=fnD,polys=dpol))
p.compose(open_edge=lambda ring: ((ring[:,0]<REAR+0.020)&(np.abs(ring[:,1])<0.635))|(ring[:,0]<0.512), crisp=0.2)   # the bonnet's edge is a sharp line in Sam's photos; the scan rounds it off
p.edge_depth(lambda col,X: is_red(col)&(X[:,0]>0.34)&(X[:,1]>0.55)&(X[:,1]<1.25))
# along the guard's side the top only rolls over the shoulder line (measured by b_guardside.py); the band below is the ribbon
_side=(np.abs(p.ring[:,1])>0.62)&(p.ring[:,0]>_sh['x0']-0.06)&(p.ring[:,0]<_sh['x1'])
p.rU[_side]=np.maximum(p.rU[_side],np.polyval(_sh['k'],np.clip(p.ring[_side,0],_sh['x0'],_sh['x1']))-0.015)
# round the nose the top only rolls over the leading line, the lip (measured by b_nose.py); the return below is the ribbon
_lip=_j.load(open(WORK+'/p/lip.json')); _fr=(p.ring[:,0]>0.95)
p.rU[_fr]=np.maximum(p.rU[_fr],np.interp(np.abs(p.ring[_fr,1]),_lip['z'],_lip['y'])-0.012)
p.rU=ndi.gaussian_filter1d(p.rU,3.0,mode='wrap')
p.rim(W=0.13,med=31,sig=20.0,across=0.010)
_dP=cKDTree(resample(np.asarray(polyP),0.001)).query(p.G)[0].reshape(p.U.shape)
_keep=np.where(p.fmask[0],sm(1-(_dP-0.004)/0.008),sm(1-(_dP-WW-0.002)/0.010))*sm((1.09-p.U)/0.04)   # leave the step wall and its two edges as drawn
p.relax(sig=0.014,keep_edge=0.028,keep=_keep)
p.stats("drawn vs scan (before ribs)")
def ribs(p):
    # the two raised ridges along the bonnet. Their lines are read off the scan's own colour picture; the scan's mesh is too
    # coarse to hold their shape (it shows a 2 to 3 mm ripple), so the section is from Sam's front photo: a flat-topped bar
    # about 44 mm wide and 11 mm tall with sharp edges that runs from the cowl and dies away before the nose
    zc=0.200-0.214*(p.U-0.62); s_=np.abs(p.V)-zc
    prof=0.011*np.clip((0.022-np.abs(s_))/0.008,0,1)        # flat top 28 mm wide, straight flanks 8 mm wide: sharp edges, as in the photo
    iP=ndi.distance_transform_edt(p.fmask[0])*p.px
    return prof*sm((p.U-0.63)/0.05)*sm((1.15-p.U)/0.14)*sm(iP/0.03)*p.fmask[0]
p.add(ribs)
def strakes(p):
    # five slanted strakes on each guard deck. Their lines are read off the scan's own colour picture (the scan mesh is too
    # coarse to hold them); the section (a 6 mm step with a long run-out behind it) is from Sam's front photos
    L=[((0.716,0.676),(0.752,0.588)),((0.776,0.672),(0.852,0.572)),((0.872,0.652),(0.932,0.564)),((0.956,0.644),(1.032,0.516)),((1.052,0.620),(1.116,0.516))]
    out=np.zeros(p.U.shape); A_=np.abs(p.V)
    for (xa,za),(xb,zb) in L:
        t=np.array([xb-xa,zb-za]); Ls=np.hypot(*t); t/=Ls; n=np.array([-t[1],t[0]])
        if n[0]<0: n=-n                                   # n points to the front
        a=(p.U-xa)*t[0]+(A_-za)*t[1]; s_=(p.U-xa)*n[0]+(A_-za)*n[1]
        prof=np.where(s_>0,np.clip(1-s_/0.008,0,1),sm(1+s_/0.050))   # short straight face toward the front (a sharp crest), long run-out behind
        out=np.maximum(out,0.012*prof*sm((a+0.004)/0.02)*sm((Ls+0.004-a)/0.02))
    return out*sm((p.dOut-0.05)/0.025)*sm(p.inside/0.012)*p.fmask[1]
p.add(strakes)
p.picture(WORK+'/p/b_clip_plan.jpg')
# the guard sides, the legs behind the arches and the return under the nose hang below the top's edge: one ribbon,
# carried on from the top's own edge points, so the red front is ONE moulding with no seams
p.apron(lambda col,X: is_red(col), y_lo=0.40, where=lambda r: (np.abs(r[:,1])>0.66)|(r[:,0]>0.95))
N_=len(p.ring); raw=p.apron_yL_raw.copy(); cl=~p.open
hgt=np.where(np.isfinite(raw),p.rU-raw,np.nan); hgt[~cl]=np.nan
jm=cKDTree(p.ring).query(p.ring*[1,-1])[1]
with np.errstate(all='ignore'):
    import warnings
    with warnings.catch_warnings(): warnings.simplefilter("ignore"); hgt=np.nanmean(np.stack([hgt,hgt[jm]]),0)
hgt=np.where(np.isfinite(hgt)&(hgt>0.025),hgt,0.014)           # nothing seen below the edge: a plain 14 mm rolled lip
hgt=ndi.gaussian_filter1d(ndi.median_filter(hgt,9,mode="wrap"),2.5,mode="wrap"); yLd=np.where(cl,p.rU-hgt,np.nan)
pickle.dump(dict(chart=p.apron_chart,ys=p.apron_ys,yL=p.apron_yL_raw,yLd=yLd,ring=p.ring,rU=p.rU,open=p.open,n=p.apron_n),open(WORK+'/p/apron.pkl','wb'))
p.apron_draw(yLd,order=3,sig=8.0,K=12,flange=0.010)
_sl=[]
for (xa,za),(xb,zb) in [((0.716,0.676),(0.752,0.588)),((0.776,0.672),(0.852,0.572)),((0.872,0.652),(0.932,0.564)),((0.956,0.644),(1.032,0.516)),((1.052,0.620),(1.116,0.516))]:
    t=np.array([xb-xa,zb-za]); t/=np.hypot(*t); n=np.array([-t[1],t[0]]); n=n if n[0]>0 else -n
    for off in (-0.025,-0.0015,0.0095):          # just inside the crest and just past the foot, so the points sit on clean faces
        for sg_ in (1,-1): _sl.append(np.array([(xa+off*n[0],sg_*(za+off*n[1])),(xb+off*n[0],sg_*(zb+off*n[1]))]))
_rl=[np.array([(x_,sg_*(0.200-0.214*(x_-0.62)+off)) for x_ in np.arange(0.63,1.16,0.006)]) for off in (-0.0235,-0.0125,0.0,0.0125,0.0235) for sg_ in (1,-1)]   # just inside the flat top and just outside the foot
V3,T3=p.mesh(extra=[np.vstack([polyP,polyP[:1]])]+_sl+_rl,W=0.05,M=16,line_step=0.004,line_clear=0.0055)
save_part("FrontClip",V3,T3,RED,note=json.dumps(p.stat) if False else "")
pickle.dump(dict(holes=p.hole_rings,polyK=p.holes,stat=p.stat,H=p.H,us=p.us,vs=p.vs,R=p.R,first=p.first_all,mU=p.mU),open(WORK+'/p/b_clip.pkl','wb'))
