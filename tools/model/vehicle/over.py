"""model outlines drawn over the scan's straight-on picture (for thin parts where depth compare is no use)"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
from quick import Scene
from PIL import Image
from scipy import ndimage as ndi
def over(path, names, view, box=None, scale=1.0, col=(0,255,255)):
    sc=Scene(load_parts(names)); rgb,dm,pid=sc.view(view); ref=np.asarray(Image.open(f'{WORK}/ref/{view}.png').convert('RGB')).copy()
    m=np.isfinite(dm); e=m^ndi.binary_erosion(m,iterations=1)
    pe=np.zeros_like(m)
    for a in (0,1): pe|=np.abs(np.diff(np.where(m,pid,-1),axis=a,prepend=-1))>0
    ref[pe|e]=col
    im=Image.fromarray(ref)
    if box: im=im.crop(box)
    im=im.resize((int(im.width*scale),int(im.height*scale))); im.save(path,quality=90); print(path,im.size)
if __name__=="__main__":
    a=sys.argv; over(a[1],a[2].split(',') if a[2]!='all' else None,a[3],box=tuple(int(v) for v in a[4].split(',')) if len(a)>4 else None,scale=float(a[5]) if len(a)>5 else 1.0)
