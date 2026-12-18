import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.environ.get("TERYX_FIT_DIR", "/tmp/teryx-fit")   # work dir: ph/ photos, poses.json, renders
sys.path.insert(0, HERE)
import numpy as np, json, subprocess, cv2
def look_R(eye,tgt,up=(0,1,0)):
    eye,tgt,up=map(lambda a:np.array(a,float),(eye,tgt,up))
    z=tgt-eye; z/=np.linalg.norm(z); x=np.cross(z,up); x/=np.linalg.norm(x); y=np.cross(z,x)
    return np.stack([x,y,z])   # rows = cam axes in world: world->cam
def render(cams,out):
    json.dump(cams,open(W+"/_c.json","w"))
    subprocess.run(["python3.13",os.path.join(HERE, "render_scan.py"),"--",W+"/_c.json",out],check=True,capture_output=True)
