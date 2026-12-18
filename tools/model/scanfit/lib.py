import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.environ.get("TERYX_FIT_DIR", "/tmp/teryx-fit")   # work dir: ph/ photos, poses.json, renders
sys.path.insert(0, HERE)
import sys, numpy as np, trimesh
from slice_load import load
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
SCAN=os.environ.get("TERYX_SCAN", "scan.glb")
def load_model(p):
    sc=trimesh.load(p); ms=[]
    for n in sc.graph.nodes_geometry:
        T,g=sc.graph[n]; m=sc.geometry[g].copy(); m.apply_transform(T)
        if n.startswith(("WheelF","WheelR")) and abs(T[:3,3]).max()<1e-3 and np.abs(m.bounds).max()<0.5:
            x,tr=(0.965,1.22) if n.startswith("WheelF") else (-0.965,1.24)
            for s in (1,-1):
                mm=m.copy(); 
                if s==-1: mm.apply_transform(np.diag([1,1,-1,1])); mm.invert()
                mm.apply_translation([x,0.33,s*tr/2]); ms.append(mm)
            continue
        ms.append(m)
    return trimesh.util.concatenate(ms)
def bvh(m): return BVHTree.FromPolygons([Vector(v) for v in m.vertices],[tuple(f) for f in m.faces])
def depth(B,d,ua,va,ur,vr,S=0.01,miny=0.06):
    d=np.array(d,float); ua=np.array(ua,float); va=np.array(va,float)
    us=np.arange(*ur,S); vs=np.arange(*vr,S); D=np.full((len(vs),len(us)),np.nan)
    for j,v in enumerate(vs):
        for i,u in enumerate(us):
            o=ua*u+va*v-d*4; h=B.ray_cast(Vector(o),Vector(d),10)
            if h[0] is not None and h[0][1]>miny: D[j,i]=h[3]
    return D,us,vs
