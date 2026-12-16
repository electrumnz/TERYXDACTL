import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.environ.get("TERYX_FIT_DIR", "/tmp/teryx-fit")   # work dir: ph/ photos, poses.json, renders
sys.path.insert(0, HERE)
import sys, numpy as np, trimesh, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
def load(p):
    sc=trimesh.load(p); ms=[]
    for n in sc.graph.nodes_geometry:
        T,g=sc.graph[n]; m=sc.geometry[g].copy(); m.apply_transform(T); ms.append(m)
    return trimesh.util.concatenate(ms)
