"""parts drawn so far beside the scan, same straight-on views; and the depth difference"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
from quick import Scene, SPEC
from PIL import Image
def sheet(path, names=None, views=("top","front","right"), boxes=None, scale=0.8, diff=False):
    parts=load_parts(names); sc=Scene(parts); rows=[]
    for v in views:
        rgb,dm,pid=sc.view(v); ref=np.asarray(Image.open(f'{WORK}/ref/{v}.png').convert('RGB')); box=(boxes or {}).get(v)
        tiles=[ref,rgb]
        if diff:
            S=np.load(f'{WORK}/ref/{v}_d.npy'); e=(dm-S)*1000; both=np.isfinite(S)&np.isfinite(dm)&(np.abs(e)<60)
            im=np.zeros_like(ref); c=np.clip(np.abs(e)/20,0,1); im[...,0]=np.where(both,255*c,0); im[...,1]=np.where(both,255*(1-c),0); im[...,2]=40*both; tiles.append(im)
        if box: tiles=[np.asarray(Image.fromarray(t).crop(box)) for t in tiles]
        rows.append(np.hstack(tiles))
    W=max(r.shape[1] for r in rows); rows=[np.pad(r,((0,0),(0,W-r.shape[1]),(0,0))) for r in rows]
    im=Image.fromarray(np.vstack(rows)); im=im.resize((int(im.width*scale),int(im.height*scale))); im.save(path,quality=88); print(path,im.size)
if __name__=="__main__":
    FRONT={"top":(1000,150,1650,850),"front":(150,350,850,800),"right":(1000,350,1700,800)}
    sheet(sys.argv[1], names=sys.argv[2].split(',') if len(sys.argv)>2 and sys.argv[2]!='all' else None, boxes=FRONT if len(sys.argv)>3 and sys.argv[3]=='front' else None, diff=True)
