"""Renders of the sculpted T. rex dash sat in the rebuilt Teryx (Blender as a Python module).

    pip install bpy trimesh manifold3d
    python cad/dash/rex_sculpt.py
    python cad/dash/rex_render.py [view ...] [--samples 64] [--clay] [--out DIR]

Everything drawn here is the same geometry rex_sculpt.py writes: nothing is a texture trick.
"""
import math, os, sys
import numpy as np
import bpy
import trimesh
import manifold3d as mf

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, "cad", "sculpt"))
import rex_sculpt as rx            # noqa: E402
import kenwood_kfc2053mrb as kw    # noqa: E402

OUT = os.path.join(HERE, "out")
GLB = os.path.join(ROOT, "dash", "web", "model", "data", "teryx-parts.glb")
SCREEN_ART = os.environ.get("TERYX_SCREEN_ART", "/mnt/project-files/dash-dino/img/trex-art/mockups/mockup-1-predator.png")
STOCK = {"Body_Dash", "Body_DashCubby", "Body_GaugePod", "Body_GaugeScreen", "Body_DashIgnition",
         "Body_DashSwitches", "Body_DashKnob", "Screen", "PiBox", "ControlBox", "EpsColumn", "EpsMotor"}

VIEWS = {
    "cab": ((-560, 1400, 0), (420, 985, 0), 20),
    "driver": ((-320, 1310, -350), (410, 1005, 40), 22),
    "passenger34": ((-230, 1230, 520), (420, 985, -150), 22),
    "face": ((-140, 1150, 60), (400, 1050, 20), 24),            # close on the screen, brow and eyes
    "corner": ((-70, 1120, 200), (400, 960, 400), 26),          # passenger mouth corner: teeth + speaker
    "top": ((60, 1560, 300), (420, 1060, 60), 24),
    "ref": None,                                                # the reference picture's own camera (REF_CAM below)
}
# The reference picture's camera, solved from the four corners of its screen picture (the checker's camfit, 21 Dec):
# eye (mm, vehicle frame), rotation rows = camera right / down / forward, focal length in px for a 1600 x 992 frame.
REF_CAM = dict(eye=(-319.1, 1193.6, -446.2), f_px=1376.76, size=(1600, 992),
               R=((-0.540, 0.080, 0.838), (-0.256, -0.964, -0.072), (0.802, -0.254, 0.541)))


def bl(p):
    p = np.asarray(p, float) / 1000.0
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)


def mesh_obj(name, V, F, mat=None, smooth=True):
    me = bpy.data.meshes.new(name)
    V = bl(V); F = np.asarray(F)[:, ::-1]
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.astype(np.float32).ravel())
    me.loops.add(F.size); me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(F), 3, np.int32))
    me.polygons.foreach_set("use_smooth", np.full(len(F), smooth))
    me.update(); me.validate()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if mat:
        ob.data.materials.append(mat)
    return ob


def mf_obj(name, m, mat, R=None, t=None, smooth=False):
    me = m.to_mesh()
    V = np.asarray(me.vert_properties)[:, :3]
    if R is not None:
        V = V @ np.asarray(R).T + np.asarray(t)
    ob = mesh_obj(name, V, np.asarray(me.tri_verts)[:, ::-1], mat, smooth)
    return ob


def mat(name, col, rough=0.5, metal=0.0, emit=None, coat=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
    if emit:
        b.inputs["Emission Color"].default_value = (*emit[0], 1)
        b.inputs["Emission Strength"].default_value = emit[1]
    return m


def image_mat(name, path, strength=2.6):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.01, 0.01, 0.01, 1)
    b.inputs["Roughness"].default_value = 0.08
    if os.path.exists(path):
        im = nt.nodes.new("ShaderNodeTexImage"); im.image = bpy.data.images.load(path)
        nt.links.new(im.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = strength
    return m


def reset(clay):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 1600, 1000
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = -2.5 if clay else -1.3
    sc.render.image_settings.file_format = "JPEG"; sc.render.image_settings.quality = 90
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    nt = w.node_tree
    sky = nt.nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "NISHITA"
    except Exception:
        pass
    sky.sun_elevation = math.radians(38); sky.sun_rotation = math.radians(float(os.environ.get("REX_SUN", 125)))
    nt.links.new(sky.outputs["Color"], nt.nodes["Background"].inputs["Color"])
    nt.nodes["Background"].inputs["Strength"].default_value = 0.3

    def area(name, loc, rot, energy, size, col=(1, 1, 1)):
        l = bpy.data.lights.new(name, "AREA"); l.energy = energy; l.size = size; l.color = col
        o = bpy.data.objects.new(name, l); sc.collection.objects.link(o)
        o.location = loc; o.rotation_euler = [math.radians(a) for a in rot]
    # soft key from over the driver's shoulder and a low rim from the passenger side: black armour needs highlights
    area("key", (-0.75, 0.55, 1.75), (0, -62, -28), 85, 1.0)
    area("rim", (-0.1, -0.95, 1.25), (0, -78, 70), 18, 0.9, (1.0, 0.93, 0.85))
    area("under", (-0.2, 0.0, 0.75), (0, -120, 0), 8, 0.9)
    # ground
    g = mesh_obj("ground", np.array([[-9e3, 0, -9e3], [9e3, 0, -9e3], [9e3, 0, 9e3], [-9e3, 0, 9e3]], float),
                 np.array([[0, 2, 1], [0, 3, 2]]), mat("ground", (0.10, 0.13, 0.04), 0.9), False)
    return sc


def load_vehicle():
    bpy.ops.import_scene.gltf(filepath=GLB)
    for ob in list(bpy.data.objects):
        if ob.type == "MESH" and (ob.name.split(".")[0] in STOCK or ob.name.startswith("Body_WindscreenGlass")):
            bpy.data.objects.remove(ob)
        elif "--no-wheel" in sys.argv and any(k in ob.name.lower() for k in ("steer", "column", "eps")):
            bpy.data.objects.remove(ob)            # a clear look at the driver's side of the dash


def _best(name):
    """The mesh with the fine patch round the screen when the sculpt wrote one (rex_sculpt.py --fine), else the plain one."""
    f = os.path.join(OUT, name + "_fine.ply")
    return f if os.path.exists(f) else os.path.join(OUT, name + ".ply")


def read_ply(path):
    t = trimesh.load(path, process=False)
    return np.asarray(t.vertices), np.asarray(t.faces)


from rex_trim import grille      # noqa: E402


def build(clay):
    sc = reset(clay)
    if clay:
        mats = {k: mat(k, (0.3, 0.3, 0.3), 0.55) for k in ("black", "red", "eye", "black_gloss", "plate", "cloth")}
        mats["red"] = mat("clay_red", (0.6, 0.12, 0.1), 0.5); mats["cloth"] = mats["red"]; mats["thread"] = mats["red"]
        load_vehicle()
    else:
        mats = dict(black=mat("leather_black", (0.012, 0.012, 0.013), 0.5),
                    thread=mat("thread_red", (0.36, 0.012, 0.01), 0.42),
                    red=mat("asa_red", (0.36, 0.008, 0.008), 0.3, coat=0.3),
                    eye=mat("eye_red", (0.75, 0.03, 0.01), 0.15, emit=((1.0, 0.08, 0.02), 0.6), coat=1.0),
                    black_gloss=mat("gloss", (0.004, 0.004, 0.004), 0.1),
                    plate=mat("plate", (0.012, 0.012, 0.013), 0.5),
                    cloth=mat("cloth", (0.28, 0.008, 0.008), 0.9))
        load_vehicle()
    V, F = read_ply(_best("rex_body"))
    mesh_obj("rex_body", V, F, mats["black"])
    if "--no-teeth" not in sys.argv:        # shape-only pictures (Sam, 23 Dec: shape and stitch lines first)
        V, F = read_ply(os.path.join(OUT, "rex_teeth.ply"))
        mesh_obj("rex_teeth", V, F, mats["red"])
    V, F = read_ply(_best("rex_stitch"))
    mesh_obj("rex_stitch", V, F, mats["thread"])
    for side in (-1, 1):
        c, n, r, u = rx.spk_frame(side)
        R = np.column_stack([r * side, u, -n])
        mf_obj("kenwood", kw.build(), mat("spk", (0.02, 0.02, 0.02), 0.5) if not clay else mats["black"], R, c)
        plate, cloth, R, c, ring = grille(side, split=True)
        mf_obj("grille", plate, mats["plate"], R, c)
        mf_obj("grille_ring", ring, mats["black"], R, c, smooth=True)
        mf_obj("cloth", cloth, mats["cloth"], R, c)
    if "--no-wheel" not in sys.argv:
        from rex_wheel import cap
        body, Rc, cc = cap()
        mf_obj("wheel_cap", body, mats["plate"], Rc, cc)
    # screen
    w, h, dp = rx.SCR
    scr = mf.Manifold.cube([w, h, dp], center=True).translate([0, 0, dp / 2])
    Rs = np.column_stack([[0, 0, 1.0], rx.SCR_V, -rx.SCR_M])
    mf_obj("bezel", scr, mat("bezel", (0.008, 0.008, 0.008), 0.3) if not clay else mats["black"], Rs, rx.SCR_C)
    gw, gh = 217.0, 135.6
    P = np.array([[-gw / 2, -gh / 2, -0.4], [gw / 2, -gh / 2, -0.4], [gw / 2, gh / 2, -0.4], [-gw / 2, gh / 2, -0.4]])
    Pw = P @ Rs.T + rx.SCR_C
    g = mesh_obj("glass", Pw, np.array([[0, 1, 2], [0, 2, 3]]), None, False)
    uv = g.data.uv_layers.new()
    for li, vi in enumerate([l.vertex_index for l in g.data.loops]):
        uv.data[li].uv = [(0, 0), (1, 0), (1, 1), (0, 1)][vi]
    g.data.materials.append(image_mat("ui", SCREEN_ART) if not clay else mats["black"])
    return sc


def build_parts(back):
    """Exploded sheet of the print pieces, each its own colour."""
    import colorsys, glob
    sc = reset(True)
    sc.view_settings.exposure = -2.6
    files = sorted(glob.glob(os.path.join(OUT, "parts", "rex_*.stl")))
    mid = np.array([450.0, 960.0, 0.0])
    for i, f in enumerate(files):
        t = trimesh.load(f, process=False)
        V = np.asarray(t.vertices); c = (V.min(0) + V.max(0)) / 2
        off = (c - mid) * np.array([0.0, 0.45, 0.42])
        red = "stitch" in f or "teeth" in f
        col = (0.5, 0.03, 0.02) if red else colorsys.hsv_to_rgb((i * 0.37) % 1.0, 0.5, 0.32)
        if "_stitch" in f:           # stitches ride with their own piece
            t0 = trimesh.load(f.replace("_stitch", ""), process=False)
            V0 = np.asarray(t0.vertices); off = ((V0.min(0) + V0.max(0)) / 2 - mid) * np.array([0.0, 0.45, 0.42])
        mesh_obj(os.path.basename(f), V + off, np.asarray(t.faces), mat(f"p{i}", col, 0.6), False)
    for o in bpy.data.objects:
        if o.name == "ground":
            o.location.z = 0.45
    return sc


PART_VIEWS = {"parts_front": ((-1250, 1500, 500), (450, 960, 0), 30), "parts_back": ((2100, 1650, -700), (450, 960, 0), 30)}


def camera_ref():
    """The reference picture's own camera, so a render lines up with it pixel for pixel."""
    from mathutils import Matrix
    for ob in [o for o in bpy.data.objects if o.name.startswith("cam")]:
        bpy.data.objects.remove(ob)
    R = np.array(REF_CAM["R"]); w, h = REF_CAM["size"]
    b = lambda q: (q[0], -q[2], q[1])
    cam = bpy.data.cameras.new("cam"); cam.sensor_width = 36.0; cam.lens = REF_CAM["f_px"] / w * 36.0; cam.clip_start = 0.02
    co = bpy.data.objects.new("cam", cam); bpy.context.scene.collection.objects.link(co)
    m = Matrix((b(R[0]), b(-R[1]), b(-R[2]))).transposed().to_4x4()
    m.translation = bl(REF_CAM["eye"]).tolist()
    co.matrix_world = m
    sc = bpy.context.scene; sc.camera = co; sc.render.resolution_x, sc.render.resolution_y = w, h


def camera(loc, tgt, lens):
    from mathutils import Vector
    for ob in [o for o in bpy.data.objects if o.name.startswith("cam")]:
        bpy.data.objects.remove(ob)
    cam = bpy.data.cameras.new("cam"); cam.lens = lens; cam.clip_start = 0.02
    co = bpy.data.objects.new("cam", cam); bpy.context.scene.collection.objects.link(co)
    co.location = bl(loc).tolist()
    co.rotation_euler = Vector((bl(tgt) - bl(loc)).tolist()).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = co


def main():
    args = sys.argv[1:]
    samples, out, scale = 64, OUT, 100
    if "--samples" in args:
        i = args.index("--samples"); samples = int(args[i + 1]); del args[i:i + 2]
    if "--out" in args:
        i = args.index("--out"); out = args[i + 1]; del args[i:i + 2]
    if "--pct" in args:
        i = args.index("--pct"); scale = int(args[i + 1]); del args[i:i + 2]
    clay = "--clay" in args
    args = [a for a in args if not a.startswith("--")]
    if args and args[0].startswith("parts"):
        sc = build_parts(False); VIEWS.update(PART_VIEWS)
    else:
        sc = build(clay)
    sc.cycles.samples = samples
    sc.render.resolution_percentage = scale
    os.makedirs(out, exist_ok=True)
    for v in args or list(VIEWS):
        if v == "ref":
            camera_ref()
            if "key_ref" not in bpy.data.objects:      # the reference is lit from the passenger side, over the dash: a big soft lamp there so the forms read
                from mathutils import Vector
                l = bpy.data.lights.new("key_ref", "AREA"); l.energy = 40; l.size = 0.9
                o = bpy.data.objects.new("key_ref", l); bpy.context.scene.collection.objects.link(o)
                p0, p1 = Vector(bl((60.0, 1420.0, 520.0))), Vector(bl((400.0, 1010.0, 80.0)))
                o.location = p0; o.rotation_euler = (p1 - p0).to_track_quat("-Z", "Y").to_euler()
        else:
            sc.render.resolution_x, sc.render.resolution_y = 1600, 1000
            camera(*VIEWS[v])
        sc.render.filepath = os.path.join(out, f"rex_{v}{'_clay' if clay else ''}.jpg")
        bpy.ops.render.render(write_still=True)
        print("wrote", sc.render.filepath, flush=True)


if __name__ == "__main__":
    main()
