# Render any GLB (sim coords) with plain grey clay + matcap-ish lighting from a cams.json list. Shape only.
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.environ.get("TERYX_FIT_DIR", "/tmp/teryx-fit")   # work dir: ph/ photos, poses.json, renders
sys.path.insert(0, HERE)
import bpy, json, sys, os
from mathutils import Matrix, Vector
glb,cj,out=sys.argv[-3:]; cams=json.load(open(cj)); os.makedirs(out,exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
clay=bpy.data.materials.new("clay"); clay.use_nodes=True
clay.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value=(0.6,0.6,0.62,1)
clay.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value=0.5
for o in bpy.context.scene.objects:
    if o.type=="MESH":
        o.data.materials.clear(); o.data.materials.append(clay)
sc=bpy.context.scene; sc.render.engine="CYCLES"; sc.cycles.samples=16; sc.cycles.use_denoising=True
sc.world=bpy.data.worlds.new("w"); sc.world.use_nodes=True; sc.world.node_tree.nodes["Background"].inputs[1].default_value=0.6
for loc,e in (((3,-4,5),3),((-3,4,3),1.5)):
    ld=bpy.data.lights.new("s","SUN"); ld.energy=e; lo=bpy.data.objects.new("s",ld); sc.collection.objects.link(lo)
    lo.rotation_euler=(Vector((0,0,0))-Vector(loc)).to_track_quat("-Z","Y").to_euler()
cd=bpy.data.cameras.new("c"); co=bpy.data.objects.new("c",cd); sc.collection.objects.link(co); sc.camera=co
S2B=Matrix(((1,0,0),(0,0,-1),(0,1,0)))
for c in cams:
    w,h,f=c["w"],c["h"],c["f"]; sc.render.resolution_x=w; sc.render.resolution_y=h
    cd.sensor_fit="HORIZONTAL"; cd.sensor_width=36; cd.lens=f*36/w; cd.clip_start=0.05
    Rb=S2B@Matrix(c["R"]).transposed()@Matrix(((1,0,0),(0,-1,0),(0,0,-1)))
    M=Rb.to_4x4(); M.translation=S2B@Vector(c["eye"]); co.matrix_world=M
    sc.render.film_transparent=True
    sc.render.filepath=os.path.join(out,c["name"]+".png"); bpy.ops.render.render(write_still=True)
