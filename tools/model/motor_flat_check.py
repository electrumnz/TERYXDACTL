# In the full parts GLB: is every mount boss top dead flat (all shading normals along the shaft) and is its
# hole open? usage: python3.13 tools/model/motor_flat_check.py dash/web/model/data/teryx-parts.glb config/teryx-model.yaml
import bpy, sys, yaml, numpy as np
from mathutils import Vector, Matrix
glb,cfg=sys.argv[-2:]
mu=yaml.safe_load(open(cfg))["motor_unit"]; H=mu["mount_holes"]; SZ=H["sizes"]
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=glb)
B2M=Matrix(((1,0,0),(0,0,1),(0,-1,0)))      # Blender-local (x,-z,y) -> motor (x,y,z)
holes=[(k,v,SZ["P"],1) for k,v in H["P"].items() if k!="face"]+[(k,v,SZ["E"],-1) for k,v in H["E"].items() if k!="face"]
holes+=[("E1",H["extra"]["E1"]["at"],SZ["E1"],-1)]+[(k,v,dict(SZ["M"],boss_r=SZ["M"]["hole_r"]+0.006),1) for k,v in H["M"].items() if k!="face"]
obs={n:bpy.data.objects[n] for n in ("Motor","GearCover","MotorEndBell")}
dg=bpy.context.evaluated_depsgraph_get()
bad=0
for name,(hx,hy,hz),s,face in holes:
    worst=1.0; n=0; area=0
    for on,o in obs.items():
        me=o.data; cn=me.corner_normals
        for p in me.polygons:
            c=B2M@p.center
            r=np.hypot(c.y-hy,c.z-hz)
            if abs(c.x-hx)<0.0002 and s["hole_r"]*1.05<r<s["boss_r"]*0.95:
                for li in p.loop_indices:
                    nn=B2M@Vector(cn[li].vector); worst=min(worst,nn.x*face); n+=1
                area+=p.area
    # hole open? cast down the hole axis from outside, in the motor frame, through the object's local space
    o=obs["MotorEndBell" if name.startswith("M") else ("GearCover" if name=="E1" else "Motor")]
    org=B2M.inverted()@Vector((hx+face*0.05,hy,hz)); d=B2M.inverted()@Vector((-face,0,0))
    depth=None
    for q in obs.values():
        ok,loc,nrm,fi=q.ray_cast(org,d)
        if ok:
            dd=abs((B2M@loc).x-hx)
            depth=dd if depth is None else min(depth,dd)
    ok_flat=worst>0.999 and n>0; ok_hole=depth is not None and depth>0.008
    bad+=(not ok_flat)+(not ok_hole)
    print(f"{name:4s} top faces {n:3d} loops, flattest-to-worst normal {worst:.4f} {'FLAT' if ok_flat else 'NOT FLAT'} | hole depth {depth*1000 if depth else 0:.1f} mm {'OPEN' if ok_hole else 'CLOSED'}")
print("problems:",bad)
