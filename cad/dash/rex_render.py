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
    "driver": ((-330, 1250, -360), (400, 1000, 40), 22),
    "passenger34": ((-230, 1230, 520), (420, 985, -150), 22),
    "face": ((-140, 1150, 60), (400, 1050, 20), 24),            # close on the screen, brow and eyes
    "corner": ((-70, 1120, 200), (400, 960, 400), 26),          # passenger mouth corner: teeth + speaker
    "top": ((60, 1560, 300), (420, 1060, 60), 24),
}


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
    sc.view_settings.exposure = -1.6 if clay else -1.3
    sc.render.image_settings.file_format = "JPEG"; sc.render.image_settings.quality = 90
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    nt = w.node_tree
    sky = nt.nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "NISHITA"
    except Exception:
        pass
    sky.sun_elevation = math.radians(38); sky.sun_rotation = math.radians(215)
    nt.links.new(sky.outputs["Color"], nt.nodes["Background"].inputs["Color"])
    nt.nodes["Background"].inputs["Strength"].default_value = 0.22

    def area(name, loc, rot, energy, size, col=(1, 1, 1)):
        l = bpy.data.lights.new(name, "AREA"); l.energy = energy; l.size = size; l.color = col
        o = bpy.data.objects.new(name, l); sc.collection.objects.link(o)
        o.location = loc; o.rotation_euler = [math.radians(a) for a in rot]
    # soft key from over the driver's shoulder and a low rim from the passenger side: black armour needs highlights
    area("key", (-0.75, 0.55, 1.75), (0, -62, -28), 150, 1.1)
    area("rim", (-0.1, -0.95, 1.25), (0, -78, 70), 120, 0.7, (1.0, 0.93, 0.85))
    area("under", (-0.2, 0.0, 0.75), (0, -120, 0), 30, 0.9)
    # ground
    g = mesh_obj("ground", np.array([[-9e3, 0, -9e3], [9e3, 0, -9e3], [9e3, 0, 9e3], [-9e3, 0, 9e3]], float),
                 np.array([[0, 2, 1], [0, 3, 2]]), mat("ground", (0.20, 0.17, 0.13), 0.9), False)
    return sc


def load_vehicle():
    bpy.ops.import_scene.gltf(filepath=GLB)
    for ob in list(bpy.data.objects):
        if ob.type == "MESH" and ob.name.split(".")[0] in STOCK:
            bpy.data.objects.remove(ob)


def read_ply(path):
    t = trimesh.load(path, process=False)
    return np.asarray(t.vertices), np.asarray(t.faces)


def grille(side):
    """Domed armour grille plate with three claw slashes; red cloth shows through from behind."""
    c, n, r, u = rx.spk_frame(side)
    R = np.column_stack([r * side, u, -n])            # local x, y, z(into the dash)
    plate = mf.Manifold.cylinder(4.0, 106.0, 106.0, 128).translate([0, 0, -33.0])
    dome = mf.Manifold.sphere(400.0, 256).translate([0, 0, 400.0 - 36.0])
    plate = (mf.Manifold.cylinder(40.0, 106.0, 106.0, 128).translate([0, 0, -40.0]) ^ dome) - \
        (mf.Manifold.cylinder(60.0, 106.0, 106.0, 128).translate([0, 0, -50.0]) ^ mf.Manifold.sphere(400.0, 256).translate([0, 0, 400.0 - 32.0]))
    rng = np.random.default_rng(5 + (side > 0))
    cut = mf.Manifold()
    for i, off in enumerate((-46.0, 0.0, 46.0)):
        L = (150.0, 178.0, 140.0)[i]
        slash = mf.Manifold.cube([L, 15.0, 60.0], center=True)
        tip = mf.Manifold.cylinder(60.0, 7.5, 7.5, 24).translate([0, 0, -30.0])
        slash = mf.Manifold.batch_hull([tip.scale([2.5, 1, 1]).translate([-L / 2 + 8, 0, 0]),
                                        tip.scale([0.25, 0.25, 1]).translate([L / 2, 0, 0]),
                                        tip.translate([-L / 6, 0, 0])])
        cut = cut + slash.rotate([0, 0, 58.0 + rng.uniform(-4, 4)]).translate([off, rng.uniform(-10, 10), -25.0])
    plate = plate - cut
    cyl = mf.Manifold.cylinder(60.0, 104.0, 104.0, 128).translate([0, 0, -50.0])
    cloth = (cyl ^ mf.Manifold.sphere(400.0, 256).translate([0, 0, 400.0 - 30.5])) - (cyl ^ mf.Manifold.sphere(400.0, 256).translate([0, 0, 400.0 - 29.5]))
    return plate, cloth, R, c


def eyes(mats):
    for sgn in (-1, 1):
        c = rx.scr_world(sgn * rx.EYE[0], rx.EYE[1], rx.EYE[2] + 6.0)
        ball = mf.Manifold.sphere(rx.EYE_R, 64)
        mf_obj("eye", ball, mats["eye"], np.eye(3), c, True)
        # slit pupil, looking at the driver's seat
        look = rx.unit(np.array([-300.0, 1150.0, -120.0 * 1]) - c)
        up = rx.unit(np.array([0, 1.0, 0]) - look * look[1])
        rt = np.cross(up, look)
        pupil = mf.Manifold.sphere(1.0, 32).scale([2.6, 10.5, 2.0]).translate([0, 0, rx.EYE_R - 0.9])
        mf_obj("pupil", pupil, mats["black_gloss"], np.column_stack([rt, up, look]), c, True)


def build(clay):
    sc = reset(clay)
    if clay:
        mats = {k: mat(k, (0.3, 0.3, 0.3), 0.55) for k in ("black", "red", "eye", "black_gloss", "plate", "cloth")}
        mats["red"] = mat("clay_red", (0.6, 0.12, 0.1), 0.5); mats["cloth"] = mats["red"]; mats["eye"] = mats["red"]
        load_vehicle()
    else:
        mats = dict(black=mat("asa_black", (0.012, 0.012, 0.013), 0.42),
                    red=mat("asa_red", (0.55, 0.012, 0.01), 0.36, coat=0.3),
                    eye=mat("eye_red", (0.75, 0.03, 0.01), 0.15, emit=((1.0, 0.08, 0.02), 0.6), coat=1.0),
                    black_gloss=mat("gloss", (0.004, 0.004, 0.004), 0.1),
                    plate=mat("plate", (0.012, 0.012, 0.013), 0.5),
                    cloth=mat("cloth", (0.5, 0.01, 0.01), 0.9))
        load_vehicle()
    V, F = read_ply(os.path.join(OUT, "rex_body.ply"))
    mesh_obj("rex_body", V, F, mats["black"])
    V, F = read_ply(os.path.join(OUT, "rex_teeth.ply"))
    mesh_obj("rex_teeth", V, F, mats["red"])
    eyes(mats)
    for side in (-1, 1):
        c, n, r, u = rx.spk_frame(side)
        R = np.column_stack([r * side, u, -n])
        mf_obj("kenwood", kw.build(), mat("spk", (0.02, 0.02, 0.02), 0.5) if not clay else mats["black"], R, c)
        plate, cloth, R, c = grille(side)
        mf_obj("grille", plate, mats["plate"], R, c)
        mf_obj("cloth", cloth, mats["cloth"], R, c)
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
    sc = build(clay)
    sc.cycles.samples = samples
    sc.render.resolution_percentage = scale
    os.makedirs(out, exist_ok=True)
    for v in args or list(VIEWS):
        camera(*VIEWS[v])
        sc.render.filepath = os.path.join(out, f"rex_{v}{'_clay' if clay else ''}.jpg")
        bpy.ops.render.render(write_still=True)
        print("wrote", sc.render.filepath, flush=True)


if __name__ == "__main__":
    main()
