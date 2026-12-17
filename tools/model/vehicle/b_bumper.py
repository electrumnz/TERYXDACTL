"""FrontBumper: the black moulded bull bar. Drawn from its measured sizes as rounded bars blended into one moulding, because the scan of it
is rough (left and right differ by 11 mm median, 60 mm at worst) and a surface fitted to that comes out lumpy.
Every number is read off the squared scan's front view (front-most dark surface, x by height and |z|):
  top bar      y 0.57-0.65, face x 1.370-1.375 across |z| < 0.30
  bar ends     carry on outward as one bar that sweeps up and back: face x 1.318 at |z| 0.40 (y 0.70), 1.28 at 0.48 (y 0.72),
               tip at |z| 0.63, y 0.75, x 1.23 (also seen in the top view as a 7 cm band)
  pillars      |z| 0.18-0.33, y 0.43-0.57, face x 1.345-1.375
  opening      |z| < 0.18, y 0.44-0.56
  lower bar    y 0.34-0.43, face x 1.30-1.31, sloping back under to x 1.17 at y 0.32
Corner radii and the round section of the bar ends are from Sam's front photos.
It is ONE moulding in the photos (bars run into each other through big soft fillets), so the bars are not left as
separate boxes: they are joined as one skin with a rounded blend where they meet (a distance field and a smooth union)."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
from scipy.interpolate import CubicSpline
from skimage import measure
H=0.004; xs=np.arange(1.04,1.44,H); ys=np.arange(0.27,0.81,H); zs=np.arange(0.0,0.69,H)      # right half only; mirrored after
X,Y,Z=(a.astype(np.float32) for a in np.meshgrid(xs,ys,zs,indexing="ij")); P=np.stack([X,Y,Z],-1)
def sbox(cen,size,r,rot=None):
    q=P-np.array(cen,np.float32)
    if rot is not None: q=q@np.asarray(rot,np.float32)            # into the box's own axes
    d=np.abs(q)-(np.array(size,np.float32)/2-r); return np.linalg.norm(np.maximum(d,0),axis=-1)+np.minimum(d.max(-1),0)-r
def scap(a,b,ra,rb):
    a=np.array(a,np.float32); b=np.array(b,np.float32); ab=b-a; t=np.clip(((P-a)@ab)/(ab@ab),0,1)
    return np.linalg.norm(P-a-t[...,None]*ab,axis=-1)-(ra+(rb-ra)*t)
def smin(a,b,k):
    h=np.maximum(k-np.abs(a-b),0)/k; return np.minimum(a,b)-h*h*k*0.25
top=sbox((1.321,0.612,0.0),(0.100,0.088,0.60),0.030)                      # top bar
low=sbox((1.255,0.385,0.0),(0.100,0.095,0.62),0.030)                      # lower bar
pil=sbox((1.296,0.500,0.255),(0.105,0.270,0.135),0.030,rot=rotz(np.radians(-8)))   # pillar, leaning back to the lower bar
key=np.array([(1.332,0.612,0.20),(1.330,0.622,0.27),(1.316,0.652,0.33),(1.288,0.695,0.40),(1.257,0.715,0.46),(1.240,0.733,0.52),(1.232,0.745,0.58),(1.227,0.751,0.625)])
rad=np.array([0.044,0.044,0.042,0.036,0.031,0.030,0.030,0.030])           # bar end: fat where it leaves the top bar, 6 cm at the tip
t=np.r_[0,np.cumsum(np.linalg.norm(np.diff(key,axis=0),axis=1))]; q=np.linspace(0,t[-1],15); path=CubicSpline(t,key)(q); rr=np.interp(q,t,rad)
arm=None
for i in range(len(q)-1):
    c=scap(path[i],path[i+1],rr[i],rr[i+1]); arm=c if arm is None else np.minimum(arm,c)
D=smin(smin(top,pil,0.035),low,0.030); D=smin(D,arm,0.045)                  # big soft fillet where the bar end leaves the pillar
D=smin(D,sbox((1.215,0.322,0.0),(0.200,0.014,0.46),0.006,rot=rotz(np.radians(14))),0.012)   # skid lip sloping back under
D=np.concatenate([D[:,:,:0:-1],D],axis=2); zf=np.r_[-zs[:0:-1],zs]          # mirror to the left
V,T,_,_=measure.marching_cubes(D,0.0,spacing=(H,H,H)); V=V+[xs[0],ys[0],zf[0]]
m=trimesh.Trimesh(V,T,process=False)
if m.volume<0: m.invert()
trimesh.smoothing.filter_taubin(m,iterations=12)          # take the grid's facets out of the skin
V,T=np.asarray(m.vertices),np.asarray(m.faces)
print("bumper: one skin, %d triangles, %.1f litres, x %.3f..%.3f, y %.3f..%.3f, half width %.3f"%(len(T),abs(m.volume)*1000,V[:,0].min(),V[:,0].max(),V[:,1].min(),V[:,1].max(),np.abs(V[:,2]).max()))
save_part("FrontBumper",V,T,DARK)
