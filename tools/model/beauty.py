"""Shaded renders of the Teryx model (Cycles), for checking how it looks.

    python tools/model/beauty.py model.glb out_dir [--views front34,rear34,side,front] [--samples 48]

Studio light, a grey floor that takes the shadow, orthographic side/front and two 3/4 views.
"""
import argparse
import math
import os
import sys

import bpy  # noqa: I001
from mathutils import Vector

ap = argparse.ArgumentParser()
ap.add_argument("glb")
ap.add_argument("out")
ap.add_argument("--views", default="front34,rear34,side,front")
ap.add_argument("--samples", type=int, default=48)
ap.add_argument("--size", default="1400x900")
ap.add_argument("--hide", default="BayLimits,Motor,MotorMount")
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.abspath(a.glb))
for o in list(bpy.context.scene.objects):
    if any(o.name.startswith(h) for h in a.hide.split(",") if h):
        o.hide_render = True
sc = bpy.context.scene
# teryx.glb keeps one wheel of each kind at the origin (the sim places them): put four on the ground
for nm, x, tr, wy in (("WheelF", 0.965, 1.220, 0.282), ("WheelR", -0.965, 1.226, 0.279)):
    wo = bpy.data.objects.get(nm)
    if wo and wo.location.length < 1e-3 and not wo.parent:
        for side in (1, -1):
            o = wo if side == 1 else wo.copy()
            if side == -1:
                sc.collection.objects.link(o)
                o.scale = (1, -1, 1)
            o.location = (x, -side * tr / 2, wy)
sc.render.engine = "CYCLES"
sc.cycles.samples = a.samples
sc.cycles.use_denoising = True
w, h = map(int, a.size.split("x"))
sc.render.resolution_x, sc.render.resolution_y = w, h
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
# world: soft sky
world = bpy.data.worlds.new("W")
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
sky = world.node_tree.nodes.new("ShaderNodeTexSky")
try:
    sky.sky_type = "HOSEK_WILKIE"
except Exception:
    pass
world.node_tree.links.new(sky.outputs[0], bg.inputs[0])
bg.inputs[1].default_value = 0.6
# key and fill lights
for name, loc, energy, size in (("Key", (4, -5, 7), 900, 4), ("Fill", (-5, 4, 4), 350, 6), ("Rim", (-6, -2, 3), 250, 3)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy, ld.size = energy, size
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    lo.rotation_euler = (Vector((0, 0, 0.6)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(lo)
# floor
bpy.ops.mesh.primitive_plane_add(size=40)
floor = bpy.context.object
fm = bpy.data.materials.new("Floor")
fm.use_nodes = True
p = fm.node_tree.nodes["Principled BSDF"]
p.inputs["Base Color"].default_value = (0.32, 0.31, 0.3, 1)
p.inputs["Roughness"].default_value = 0.8
floor.data.materials.append(fm)

cam_d = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cam_d)
sc.collection.objects.link(cam)
sc.camera = cam
VIEWS = {   # Blender frame: x forward, y left, z up
    "front34": ((5.2, -4.4, 2.2), (0.0, 0, 0.8), 34),
    "rear34": ((-5.4, -4.2, 2.6), (-0.1, 0, 0.8), 34),
    "front34l": ((5.0, 4.6, 1.8), (0.0, 0, 0.8), 34),
    "side": ((0, -9, 1.0), (0, 0, 1.0), None),
    "front": ((9, 0, 1.0), (0, 0, 1.0), None),
    "rear": ((-9, 0, 1.0), (0, 0, 1.0), None),
    "top": ((0, 0, 9), (0, 0, 0), None),
    # roughly where Sam stood for his photos (phone held high), to compare like for like
    "photofront": ((2.75, 0.04, 2.0), (1.0, 0, 0.74), 50),
    "photo34": ((2.55, -2.75, 1.85), (0.25, 0.1, 0.70), 58),
    # close-ups for checking panel work
    "guard": ((2.7, -2.1, 1.6), (1.0, -0.45, 0.75), 30),
    "lowfront": ((3.1, 0.15, 0.95), (1.0, 0, 0.72), 40),               # crouched in front (photo 36_13): nose face and mouth
    "front34r": ((2.6, -1.3, 1.25), (1.0, -0.1, 0.75), 40),            # front right corner, low (photo 36_16)
    "front34l": ((2.3, 1.7, 1.2), (1.0, 0.35, 0.78), 38),              # front left corner, low (photo 36_18): cheek and headlight
    "bed": ((-0.2, -3.0, 1.35), (-1.0, -0.6, 0.85), 26),             # close on the bed side: flare crease and latch pocket
    "bedrear": ((-2.5, -2.5, 1.95), (-1.05, -0.45, 0.80), 30),         # about where photo 37_10 was taken
    "dash": ((-0.55, -0.80, 1.55), (0.42, 0.12, 0.93), 50),              # from the passenger side, like the dash photos
    "seats": ((0.1, -2.7, 2.5), (-0.2, 0, 0.85), 38),
    "step": ((0.6, -3.1, 1.0), (-0.05, -0.6, 0.55), 38),
    "battery": ((1.5, -2.4, 2.4), (-0.27, 0, 0.8), 36),               # battery box between the seats, high from the driver's front corner
    "batteryside": ((-0.27, -9, 0.85), (-0.27, 0, 0.85), None),       # side on, close: box, seats and motor (hide the near side to see in)
}
os.makedirs(a.out, exist_ok=True)
for v in a.views.split(","):
    loc, at, fov = VIEWS[v]
    cam.location = loc
    cam.rotation_euler = (Vector(at) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if fov:
        cam_d.type = "PERSP"
        cam_d.angle = math.radians(fov)
    else:
        cam_d.type = "ORTHO"
        cam_d.ortho_scale = 3.6 if v == "side" else 2.4 if v in ("front", "rear") else 1.9 if v == "batteryside" else 3.6
    sc.render.filepath = os.path.join(a.out, f"{v}.png")
    bpy.ops.render.render(write_still=True)
    print("wrote", sc.render.filepath)
