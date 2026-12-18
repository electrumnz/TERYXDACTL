import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.environ.get("TERYX_FIT_DIR", "/tmp/teryx-fit")   # work dir: ph/ photos, poses.json, renders
sys.path.insert(0, HERE)
import sys; from lib import *
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy.ndimage import gaussian_filter
glb=sys.argv[1]; out=sys.argv[2]
d=np.load(W+"/hf_scan.npz")
B=bvh(load_model(glb)); S=0.01
top,ux,uz=depth(B,(0,-1,0),(1,0,0),(0,0,1),(0.3,1.5),(-0.85,0.86),S); top=4-top
fr,fz,fy=depth(B,(-1,0,0),(0,0,1),(0,1,0),(-0.85,0.86),(0.06,1.3),S); fr=4-fr
def sm(a):
    m=~np.isnan(a); v=gaussian_filter(np.nan_to_num(a),1.2); w=gaussian_filter(m.astype(float),1.2)
    r=v/np.maximum(w,1e-6); r[~m]=np.nan; return r
st=sm(d["top"]); sf=sm(d["fr"])
fig,axs=plt.subplots(3,4,figsize=(32,20))
for ax,x in zip(axs[0],[0.6,0.8,1.0,1.2]):
    i=np.argmin(abs(ux-x)); ax.plot(uz,st[:,i],"k",lw=2,label="scan"); ax.plot(uz,top[:,i],"r",lw=1.5,label="model")
    ax.set_title(f"top height across, x={x}"); ax.set_ylim(0.55,1.2); ax.grid(alpha=.4); ax.legend(); ax.set_aspect("equal")
for ax,z in zip(axs[1],[0.0,0.3,0.5,0.65]):
    i=np.argmin(abs(uz-z)); ax.plot(ux,st[i,:],"k",lw=2); ax.plot(ux,top[i,:],"r",lw=1.5)
    i=np.argmin(abs(fz-z)); ax.plot(sf[:,i],d["fy"],"k--",lw=1.5); ax.plot(fr[:,i],fy,"r--",lw=1)
    ax.set_title(f"side profile z={z}: solid top-down, dashed front-on"); ax.set_xlim(0.3,1.5); ax.set_ylim(0.2,1.2); ax.grid(alpha=.4); ax.set_aspect("equal")
for ax,y in zip(axs[2],[0.45,0.6,0.75,0.9]):
    i=np.argmin(abs(fy-y)); ax.plot(fz,sf[i,:],"k",lw=2); ax.plot(fz,fr[i,:],"r",lw=1.5)
    ax.set_title(f"plan: x of front face at height y={y}"); ax.set_ylim(0.6,1.5); ax.grid(alpha=.4); ax.set_aspect("equal")
plt.tight_layout(); plt.savefig(out,dpi=45)
