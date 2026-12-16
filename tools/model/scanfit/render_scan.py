# Render the textured scan (flat, texture colour only) from given cameras. Used for photo matching.
# usage: python3.13 render_scan.py cams.json outdir   (cams: list of {name, eye[3], R[3x3] world->cam (OpenCV), f, w, h} in SIM coords)
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.environ.get("TERYX_FIT_DIR", "/tmp/teryx-fit")   # work dir: ph/ photos, poses.json, renders
sys.path.insert(0, HERE)
import bpy, json, sys, os, math, numpy as np
from mathutils import Matrix, Vector
cams=json.load(open(sys.argv[-2])); out=sys.argv[-1]; os.makedirs(out,exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.environ.get("TERYX_SCAN", "scan.glb"))
for m in bpy.data.materials:
    if not m.use_nodes: continue
    nt=m.node_tree; tex=[n for n in nt.nodes if n.type=="TEX_IMAGE"]
    if not tex: continue
    outn=[n for n in nt.nodes if n.type=="OUTPUT_MATERIAL"][0]
    em=nt.nodes.new("ShaderNodeEmission"); nt.links.new(tex[0].outputs[0],em.inputs[0]); nt.links.new(em.outputs[0],outn.inputs[0])
sc=bpy.context.scene; sc.render.engine="CYCLES"; sc.cycles.samples=4; sc.cycles.use_denoising=False
sc.world=bpy.data.worlds.new("w"); sc.world.color=(0.5,0.5,0.5)
sc.view_settings.view_transform="Standard"
cd=bpy.data.cameras.new("c"); co=bpy.data.objects.new("c",cd); sc.collection.objects.link(co); sc.camera=co
S2B=Matrix(((1,0,0),(0,0,-1),(0,1,0)))     # sim -> blender
for c in cams:
    w,h,f=c["w"],c["h"],c["f"]
    sc.render.resolution_x=w; sc.render.resolution_y=h
    cd.sensor_fit="HORIZONTAL"; cd.sensor_width=36; cd.lens=f*36/w; cd.clip_start=0.05
    R=Matrix(c["R"])   # world(sim)->cam(opencv)
    Rcw=R.transposed() # cam->world
    # opencv cam axes: x right, y down, z forward ; blender cam: x right, y up, -z forward
    Rb=S2B@Rcw@Matrix(((1,0,0),(0,-1,0),(0,0,-1)))
    M=Rb.to_4x4(); M.translation=S2B@Vector(c["eye"]); co.matrix_world=M
    sc.render.filepath=os.path.join(out,c["name"]+".png"); bpy.ops.render.render(write_still=True)
