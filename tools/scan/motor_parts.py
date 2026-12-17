"""Turn the motor scan into the model's motor: one piece per real part, textured from the scan.

    python3.13 tools/scan/motor_align.py motor_scan.glb /tmp/motor_local.glb      # first: into the motor frame
    python3.13 tools/scan/motor_parts.py /tmp/motor_local.glb teryx/web/virtual/blender/assets/motor-scan-parts.glb

Runs on Blender's Python (bpy), plus numpy and opencv. What it does:
- squares the scan up: it sat about 5 deg off the motor frame (found from the mount bosses, which
  are machined flat: P1-P4 and M1-M9 each lie on one plane)
- drops loose bits (wire strands, ground) and thins it to about 40k triangles
- blanks every texel of the texture the motor doesn't use, so none of the yard around it is kept
- cuts it into parts by where they sit along the motor (frame in config/teryx-model.yaml):
  MotorGearbox (reduction box / transfer case), MotorCan (finned body), MotorEndBell (square cast
  tail block with the M holes), MotorEndCover (round cover on the tail), MotorTerminals (U V W
  terminal box and wiring on top)
build_parts.py hangs these on the Motor object in place of the drawn stand-in.
"""
import sys

import bpy
import cv2
import numpy as np
from mathutils import Matrix

SQUARE = Matrix(((1, 0.015, -0.094, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))   # x -= 0.094 y + 0.015 z
GEARBOX_X1, BELL_X0, COVER_X0 = 0.165, 0.37, 0.447


def region(c):
    x, y, z = c.x, c.z, -c.y          # Blender local -> motor frame
    if x >= COVER_X0:
        return "MotorEndCover"
    if x >= BELL_X0:
        return "MotorEndBell"
    if x >= GEARBOX_X1:
        return "MotorTerminals" if y > 0.098 else "MotorCan"
    if y > 0.095 and z > 0.08 and x > 0.10:
        return "MotorTerminals"
    return "MotorGearbox"


def main(src, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    o = next(x for x in bpy.context.scene.objects if x.type == "MESH")
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    o.matrix_basis = SQUARE
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.mesh.select_loose()
    bpy.ops.mesh.delete(type="VERT")
    bpy.ops.object.mode_set(mode="OBJECT")
    mod = o.modifiers.new("thin", "DECIMATE")
    mod.ratio = 0.15
    bpy.ops.object.modifier_apply(modifier="thin")
    img = next(i for i in bpy.data.images if i.size[0] > 0)
    if img.size[0] > 2048:
        img.scale(2048, 2048)
    w, h = img.size
    uv = o.data.uv_layers.active.data
    mask = np.zeros((h, w), np.uint8)
    for p in o.data.polygons:
        pts = np.array([[uv[i].uv[0] * w, (1 - uv[i].uv[1]) * h] for i in p.loop_indices], np.int32)
        cv2.fillConvexPoly(mask, pts, 255)
    mask = cv2.dilate(mask, np.ones((7, 7), np.uint8))
    px = np.array(img.pixels[:]).reshape(h, w, 4)
    px[..., :3] *= (mask[::-1] > 0)[..., None]
    img.pixels[:] = px.ravel()
    img.update()
    for name in ("MotorCan", "MotorEndBell", "MotorEndCover", "MotorTerminals"):
        bpy.ops.object.select_all(action="DESELECT")
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        for p in o.data.polygons:
            p.select = region(p.center) == name
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.separate(type="SELECTED")
        bpy.ops.object.mode_set(mode="OBJECT")
        part = next(x for x in bpy.context.selected_objects if x is not o)
        part.name = name
    o.name = "MotorGearbox"
    for x in bpy.context.scene.objects:
        print(x.name, len(x.data.polygons), "faces")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_image_format="JPEG",
                              export_jpeg_quality=85, use_selection=True)
    print("wrote", out)


if __name__ == "__main__":
    main(*sys.argv[-2:])
