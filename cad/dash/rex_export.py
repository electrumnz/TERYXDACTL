"""Phone viewer model of the sculpted dash: thins the sculpt down and writes dash/web/printed-dash/rex.glb.

    python cad/dash/rex_sculpt.py && python cad/dash/rex_export.py [--ratio 0.12]
"""
import os, sys
import numpy as np
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rex_render as rr            # noqa: E402
import rex_sculpt as rx            # noqa: E402
from rex_trim import grille       # noqa: E402
from rex_wheel import cap          # noqa: E402

WEB = os.path.join(rr.ROOT, "dash", "web", "printed-dash")


def main():
    args = sys.argv[1:]
    ratio = float(args[args.index("--ratio") + 1]) if "--ratio" in args else 0.12
    bpy.ops.wm.read_factory_settings(use_empty=True)
    black = rr.mat("leather_black", (0.012, 0.012, 0.013), 0.38)
    red = rr.mat("red", (0.55, 0.012, 0.01), 0.4)
    V, F = rr.read_ply(os.path.join(rr.OUT, "rex_body.ply"))
    body = rr.mesh_obj("rex_body", V, F, black)
    m = body.modifiers.new("d", "DECIMATE"); m.ratio = ratio
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier="d")
    V, F = rr.read_ply(os.path.join(rr.OUT, "rex_stitch.ply"))
    st = rr.mesh_obj("rex_stitch", V, F, red)
    m = st.modifiers.new("d", "DECIMATE"); m.ratio = 0.5
    bpy.context.view_layer.objects.active = st
    bpy.ops.object.modifier_apply(modifier="d")
    V, F = rr.read_ply(os.path.join(rr.OUT, "rex_teeth.ply"))
    rr.mesh_obj("rex_teeth", V, F, red)
    for side in (-1, 1):
        plate, cloth, R, c, ring = grille(side, split=True)
        rr.mf_obj("rex_grille", plate, rr.mat("plate", (0.015, 0.015, 0.016), 0.5), R, c)
        rr.mf_obj("rex_grille_ring", ring, rr.mat("ring_leather", (0.012, 0.012, 0.013), 0.5), R, c)
        rr.mf_obj("rex_cloth", cloth, red, R, c)
    body_c, Rc, cc = cap()
    rr.mf_obj("rex_wheel_cap", body_c, rr.mat("plate", (0.015, 0.015, 0.016), 0.5), Rc, cc)
    # screen: bezel + glass with the dash picture
    import manifold3d as mf
    w, h, dp = rx.SCR
    Rs = np.column_stack([[0, 0, 1.0], rx.SCR_V, -rx.SCR_M])
    rr.mf_obj("rex_bezel", mf.Manifold.cube([w, h, dp], center=True).translate([0, 0, dp / 2]), rr.mat("bezel", (0.008, 0.008, 0.008), 0.3), Rs, rx.SCR_C)
    gw, gh = 217.0, 135.6
    P = np.array([[-gw / 2, -gh / 2, -0.4], [gw / 2, -gh / 2, -0.4], [gw / 2, gh / 2, -0.4], [-gw / 2, gh / 2, -0.4]]) @ Rs.T + rx.SCR_C
    g = rr.mesh_obj("rex_glass", P, np.array([[0, 1, 2], [0, 2, 3]]), None, False)
    uv = g.data.uv_layers.new()
    for li, vi in enumerate([l.vertex_index for l in g.data.loops]):
        uv.data[li].uv = [(0, 0), (1, 0), (1, 1), (0, 1)][vi]
    small = os.path.join(rr.OUT, "ui_small.jpg")
    if os.path.exists(rr.SCREEN_ART):
        from PIL import Image
        Image.open(rr.SCREEN_ART).convert("RGB").resize((960, 600)).save(small, quality=82)
    g.data.materials.append(rr.image_mat("ui", small, 1.0))
    os.makedirs(WEB, exist_ok=True)
    out = os.path.join(WEB, "rex.glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=True, export_yup=True)
    print("wrote", out, round(os.path.getsize(out) / 1e6, 1), "MB", len(body.data.polygons), "body faces")


if __name__ == "__main__":
    main()
