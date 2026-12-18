"""quick look at a view: colour + height map with a grid. usage: look.py name view u0 u1 v0 v1 far rmin rmax [colour]"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
def look(name, view, u0,u1,v0,v1, far, rmin, rmax, colour="any", peel=1, origin=(0,0,0), px=0.003, tick=0.1):
    p=Panel(name,view,np.arange(u0,u1,px),np.arange(v0,v1,px),origin=origin)
    cf={"any":lambda col: np.ones(len(col),bool),"red":is_red,"dark":is_dark,"notred":lambda col: ~is_red(col)}[colour]
    p.sample(lambda col,r,X: cf(col)&(r>rmin)&(r<rmax), far=far, peel=peel); p.colour_view(far)
    wide=(u1-u0)>1.6*(v1-v0)
    fig,ax=plt.subplots(2,1,figsize=(13,13*(v1-v0)/(u1-u0)*2+1)) if wide else plt.subplots(1,2,figsize=(18,18*(v1-v0)/(u1-u0)/2+1))
    ext=(p.us[0],p.us[-1],p.vs[0],p.vs[-1])
    ax[0].imshow(np.transpose(p.first_all,(1,0,2))[::-1],extent=ext); 
    R=np.where(np.isfinite(p.R),p.R,np.nan); im=ax[1].imshow(R.T[::-1],extent=ext,cmap='nipy_spectral',vmin=np.nanpercentile(R,2),vmax=np.nanpercentile(R,98)); plt.colorbar(im,fraction=0.03)
    for a in ax: a.set_xticks(np.arange(np.ceil(u0/tick)*tick,u1,tick)); a.set_yticks(np.arange(np.ceil(v0/tick)*tick,v1,tick)); a.grid(color='y',lw=0.3); a.tick_params(labelsize=7)
    plt.tight_layout(); plt.savefig(f'{WORK}/p/look_{name}.png',dpi=75); plt.close(); return p
if __name__=="__main__":
    a=sys.argv; look(a[1],a[2],*[float(x) for x in a[3:10]],colour=a[10] if len(a)>10 else "any",peel=int(a[11]) if len(a)>11 else 1)
