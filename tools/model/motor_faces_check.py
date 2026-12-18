# Look at the motor-only GLB (motor_unit.py --glb) from six sides and report any face that is inside out.
# Inside-out faces vanish in the web viewer. usage: python3.13 tools/model/motor_faces_check.py -- motor.glb
import bpy, sys, numpy as np
from mathutils import Vector
from collections import Counter, defaultdict
a=sys.argv[sys.argv.index("--")+1:]
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=a[0])
dg=bpy.context.evaluated_depsgraph_get()
def B(x,y,z): return Vector((x,-z,y))
obs=[o for o in bpy.context.scene.objects if o.type=="MESH"]
views={"far":(Vector((1,0,0)),lambda u,v:B(-1,u,v),(-0.14,0.14),(-0.14,0.30)),
       "tail":(Vector((-1,0,0)),lambda u,v:B(1.5,u,v),(-0.14,0.14),(-0.14,0.30)),
       "top":(Vector((0,0,-1)),lambda u,v:Vector((u,-v,1.0)),(-0.02,0.48),(-0.14,0.30)),
       "bottom":(Vector((0,0,1)),lambda u,v:Vector((u,-v,-1.0)),(-0.02,0.48),(-0.14,0.30)),
       "outend":(Vector((0,-1,0)),lambda u,v:Vector((u,1.0,v)),(-0.02,0.48),(-0.14,0.14)),
       "motend":(Vector((0,1,0)),lambda u,v:Vector((u,-1.0,v)),(-0.02,0.48),(-0.14,0.14))}
tot=0
for k,(d,org,(u0,u1),(v0,v1)) in views.items():
    bad=Counter(); where=defaultdict(list); n=0
    for u in np.arange(u0,u1,0.001):
        for v in np.arange(v0,v1,0.001):
            best=None
            for o in obs:
                ok,loc,nrm,fi=o.ray_cast(org(u,v),d,depsgraph=dg)
                if ok:
                    t=(loc-org(u,v)).dot(d)
                    if best is None or t<best[0]: best=(t,o,nrm,fi)
            if best:
                n+=1
                if best[2].dot(d)>0.05:
                    o=best[1]; key=(o.name,o.data.materials[o.data.polygons[best[3]].material_index].name)
                    bad[key]+=1; where[key].append((round(u*1000),round(v*1000)))
    tot+=sum(bad.values())
    print(k,"seen",n,"flipped",sum(bad.values()))
    for key,c in bad.most_common(12):
        w=np.array(where[key]); print("   ",key,c,"mm2, around",w.mean(0).round(),"range",w.min(0),w.max(0))
print("TOTAL flipped mm2",tot)
