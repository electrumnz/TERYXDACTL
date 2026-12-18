import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys,pickle; sys.path.insert(0, HERE)
import numpy as np
from PIL import Image
d=pickle.load(open(WORK+'/p/b_clip.pkl','rb')); us,vs,H,mU,R=d['us'],d['vs'],d['H'],d['mU'],d['R']
gu,gv=np.gradient(H,us[1]-us[0]); n=np.dstack([-gu,-gv,np.ones_like(H)]); n/=np.linalg.norm(n,axis=2)[...,None]
L=np.array([0.5,0.3,0.6]); L/=np.linalg.norm(L); a=(255*np.where(mU,np.clip(n@L,0,1),0)).astype(np.uint8)
sel=vs>=-0.02; im=a[:,sel][::-1]; Image.fromarray(im).resize((im.shape[1]*2,im.shape[0]*2)).save(WORK+'/p/hill.png')
