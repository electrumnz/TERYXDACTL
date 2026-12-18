"""Parts sheet for the printed dash: every print piece pulled apart, seen from the seats and from the firewall side.

    python cad/dash/trex_dash.py && python cad/dash/render_parts.py
"""
import colorsys, glob, os, sys
import bpy
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render_concepts as rc   # noqa: E402

OUT = rc.OUT
IMG = rc.IMG


def offset(nm):
    if nm.startswith("tub"):
        side = -1 if "driver" in nm else 1
        return [160, 110 if "high" in nm else -40, side * 260]
    bay = int(nm.split("_")[1])
    top = nm.startswith("top")
    return [0, 130 if top else 0, (bay - 2.5) * 70]


def main():
    rc.reset()
    sc = bpy.context.scene
    sc.cycles.samples = 24
    sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.3
    files = sorted(glob.glob(os.path.join(OUT, "piece_*.stl")))
    for i, f in enumerate(files):
        nm = os.path.basename(f)[6:-4]
        t = trimesh.load(f)
        t.apply_translation(offset(nm))
        if nm.startswith("tub"):
            rgb = (0.12, 0.12, 0.13) if "low" in nm else (0.25, 0.25, 0.27)
        else:
            bay = int(nm.split("_")[1])
            rgb = colorsys.hsv_to_rgb((bay / 6.0 + (0.5 if nm.startswith("top") else 0.0)) % 1.0, 0.45, 0.8)
        rc.tm_obj(nm, t, rc.principled(f"m{i}", rgb, rough=0.55))
    for s, nm in ((-1, "driver"), (1, "passenger")):
        t = trimesh.load(os.path.join(OUT, f"speaker_{nm}.stl"))
        t.apply_translation([160, -40, s * 260])
        rc.tm_obj(f"spk{nm}", t, rc.principled(f"k{nm}", (0.02, 0.02, 0.02), 0.5))
    ground = trimesh.creation.box([3000, 4, 3000]); ground.apply_translation([400, 680, 0])
    rc.tm_obj("ground", ground, rc.principled("g", (0.12, 0.12, 0.13), 0.8))
    os.makedirs(IMG, exist_ok=True)
    for v, (loc, tgt, lens) in {
        "parts_seats": ((-900, 1700, -650), (420, 960, 0), 28),
        "parts_firewall": ((1700, 1750, 700), (420, 960, 0), 28),
    }.items():
        for ob in [o for o in bpy.data.objects if o.name == "cam"]:
            bpy.data.objects.remove(ob)
        rc.camera(loc, tgt, lens)
        sc.render.filepath = os.path.join(IMG, f"{v}.jpg")
        bpy.ops.render.render(write_still=True)
        print("wrote", sc.render.filepath, flush=True)


if __name__ == "__main__":
    main()
