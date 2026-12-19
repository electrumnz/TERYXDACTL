"""Export the printed-dash looks as small GLBs for the phone viewer (dash/web/printed-dash/).

    python cad/dash/trex_dash.py && python cad/dash/export_web.py

Each look is the same geometry as the renders (render_concepts.build_look), smoothed and thinned out
so a phone can spin it. The car around it comes from the site's own body model (model/data/teryx-parts.glb).
"""
import os, sys
import bpy
import trimesh
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
WEB = os.path.join(ROOT, "dash", "web", "printed-dash")
os.makedirs(WEB, exist_ok=True)

# a small copy of the screen art for the GLBs
art = os.environ.get("TERYX_SCREEN_ART", "/mnt/project-files/dash-dino/img/trex-art/mockups/mockup-1-predator.png")
small = os.path.join(HERE, "out", "screen_small.jpg")
if os.path.exists(art):
    Image.open(art).convert("RGB").resize((768, 480)).save(small, quality=82)
    os.environ["TERYX_SCREEN_ART"] = small

import render_concepts as rc   # noqa: E402
rc.SCREEN_ART = small if os.path.exists(small) else rc.SCREEN_ART

TRIS = {"DashShell": 30000, "Speaker": 4000}


def thin(ob, target):
    n = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    if n > target:
        d = ob.modifiers.new("dec", "DECIMATE"); d.ratio = target / n


def main(looks):
    for look in looks:
        rc.reset()
        rc.build_look(look)
        for ob in bpy.data.objects:
            if ob.type != "MESH":
                continue
            if ob.name == "DashShell":
                # remesh + smooth first, then thin
                dg = bpy.context.evaluated_depsgraph_get()
                me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
                ob.modifiers.clear(); ob.data = me
                for poly in me.polygons:
                    poly.use_smooth = True       # one normal per vertex, so the GLB stays small
                thin(ob, TRIS["DashShell"])
            elif ob.name.startswith("Speaker"):
                thin(ob, TRIS["Speaker"])
                for poly in ob.data.polygons:
                    poly.use_smooth = True
            elif ob.name.startswith("Grille_"):
                # the hex field is ~33k flat-shaded tris a side: the viewer gets the slashes-only plate instead
                lite = trimesh.load(os.path.join(rc.OUT, f"armour_view_platelite_{ob.name[7:]}.stl"))
                me = bpy.data.meshes.new(ob.name + "_lite")
                me.from_pydata(lite.vertices.tolist(), [], lite.faces.tolist())
                me.materials.append(ob.data.materials[0]); ob.data = me
                thin(ob, 8000)
            else:
                thin(ob, 8000)
        # the hide/stone/scale textures are Blender nodes the GLB can't carry: give each material its plain colour
        for m in bpy.data.materials:
            if not m.node_tree:
                continue
            b = m.node_tree.nodes.get("Principled BSDF")
            mix = next((n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeMix"), None)
            if b and mix and b.inputs["Base Color"].is_linked:
                col = {i.identifier: i for i in mix.inputs}["A_Color"].default_value[:]
                for l in list(b.inputs["Base Color"].links):
                    m.node_tree.links.remove(l)
                b.inputs["Base Color"].default_value = col
        for ob in bpy.data.objects:
            ob.select_set(ob.type == "MESH" and not ob.hide_render)
        path = os.path.join(WEB, f"{look}.glb")
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                                  export_yup=True, export_image_format="JPEG")
        print("wrote", path, os.path.getsize(path) // 1024, "KB", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or ["jaws", "fossil", "armour", "layout"])
