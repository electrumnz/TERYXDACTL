# Height fields of the scan's front (outer skin): top (y), front (x), side (z). Saved for fitting.
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.environ.get("TERYX_FIT_DIR", "/tmp/teryx-fit")   # work dir: ph/ photos, poses.json, renders
sys.path.insert(0, HERE)
import sys; from lib import *
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
B=bvh(load(SCAN)); S=0.01
top,ux,uz=depth(B,(0,-1,0),(1,0,0),(0,0,1),(0.3,1.5),(-0.85,0.86),S); top=4-top      # rows z, cols x
fr,fz,fy=depth(B,(-1,0,0),(0,0,1),(0,1,0),(-0.85,0.86),(0.06,1.3),S); fr=4-fr        # rows y, cols z : x of first hit
sd,sx,sy=depth(B,(0,0,1),(1,0,0),(0,1,0),(0.3,1.5),(0.06,1.3),S); sd=sd-4            # rows y, cols x : z of first hit from left (neg z side)
np.savez(W+"/hf_scan.npz",top=top,ux=ux,uz=uz,fr=fr,fz=fz,fy=fy,sd=sd,sx=sx,sy=sy)
fig,ax=plt.subplots(1,3,figsize=(30,10))
from matplotlib.colors import LightSource
ls=LightSource(315,45)
ax[0].imshow(ls.shade(np.nan_to_num(top,nan=0.3),plt.cm.gray,vert_exag=30),origin="lower",extent=[ux[0],ux[-1],uz[0],uz[-1]])
cs=ax[0].contour(ux,uz,top,levels=np.arange(0.5,1.25,0.025),cmap="jet",linewidths=0.7); ax[0].clabel(cs,fontsize=6,fmt="%.3f")
ax[0].set_title("scan top height (x fwd ->, z)")
ax[1].imshow(ls.shade(np.nan_to_num(fr,nan=0),plt.cm.gray,vert_exag=30),origin="lower",extent=[fz[0],fz[-1],fy[0],fy[-1]])
cs=ax[1].contour(fz,fy,fr,levels=np.arange(0.8,1.45,0.025),cmap="jet",linewidths=0.7); ax[1].clabel(cs,fontsize=6,fmt="%.3f"); ax[1].set_title("scan front: x of first surface")
ax[2].imshow(ls.shade(np.nan_to_num(sd,nan=0),plt.cm.gray,vert_exag=30),origin="lower",extent=[sx[0],sx[-1],sy[0],sy[-1]])
cs=ax[2].contour(sx,sy,sd,levels=np.arange(-0.85,-0.3,0.025),cmap="jet",linewidths=0.7); ax[2].clabel(cs,fontsize=6,fmt="%.3f"); ax[2].set_title("scan left side: z of first surface")
for a in ax: a.grid(alpha=.4); a.set_aspect("equal")
plt.tight_layout(); plt.savefig(W+"/hf_scan.png",dpi=48)
