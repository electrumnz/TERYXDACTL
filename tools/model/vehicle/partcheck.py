"""Every drawn part against the raw scan, in every straight-on view that sees it: area, middle gap, signed gap (+ = the
model's depth coordinate is bigger), share within 5 / 10 / 20 mm, and the share of the part where the scan has a surface
within 60 mm at all. A part that is off the same way on BOTH sides is drawn wrong; off opposite ways is the scan's own
left/right drift (the model is symmetric).   usage: partcheck.py [name prefix ...]"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
sys.path.insert(0, HERE)
from mesalib import *
from quick import Scene
parts=load_parts(None); sc=Scene(parts); acc={}
for v in ("right","left","top","rear","front"):
    if not os.path.exists(f'{WORK}/ref/{v}_d.npy'): continue
    rgb,dm,pid=sc.view(v); S=np.load(f'{WORK}/ref/{v}_d.npy'); e=(dm-S)*1000
    fin=np.isfinite(S)&np.isfinite(dm)
    for k,name in enumerate(sc.names):
        m=fin&(pid==k)
        if m.sum()<200: continue
        a=e[m]; acc.setdefault(name,{})[v]=a
print("%-22s %-6s %8s %7s %6s %5s %5s %5s %6s"%("part","view","area cm2","med","signed","<5","<10","<20","near%"))
pre=sys.argv[1:]
for name in sorted(acc):
    if pre and not any(name.startswith(q) for q in pre): continue
    for v,a in acc[name].items():
        near=np.abs(a)<60; b=np.abs(a[near])
        if near.sum()<100: print("%-22s %-6s %8.0f   (scan surface not near: %.0f%% within 60)"%(name,v,len(a)*0.04,100*near.mean())); continue
        print("%-22s %-6s %8.0f %7.1f %6.1f %5.0f %5.0f %5.0f %6.0f"%(name,v,len(a)*0.04,np.median(b),np.median(a[near]),100*(b<5).mean(),100*(b<10).mean(),100*(b<20).mean(),100*near.mean()))
