"""Render the printed dash from the reference photo's camera, in test colours for the checker.

    python tools/dashcheck/render.py tools/dashcheck/reference.json OUTDIR

Needs cad/dash/out/rex_*.ply (python cad/dash/rex_sculpt.py). Writes into OUTDIR:
  cam.json      the camera solved from the screen picture's corners (camfit.py)
  classes.png   flat colours, one per part: leather panels, red piping, spikes, speaker plates, screen
  normals.png   surface direction seen from the camera (16 bit), for shape and crease checks
  depth.png     distance from the camera (16 bit, 0.1 mm a step), for outline checks
  clay.png      plain grey clay with one light, to look at by eye
"""
import json, os, sys
import numpy as np
import bpy
import trimesh
import manifold3d as mf  # noqa: F401  (rex_trim needs it)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "cad", "dash"))
sys.path.insert(0, os.path.join(ROOT, "cad", "sculpt"))
import camfit                       # noqa: E402
import rex_sculpt as rx             # noqa: E402
from rex_trim import grille         # noqa: E402
import rex_trim                     # noqa: E402

PLY = os.environ.get("PLY_DIR", os.path.join(ROOT, "cad", "dash", "out"))

# class colours (linear = what is written, the renders use the Raw view)
CLASSES = {
    "background": (0, 0, 0),
    "face": (0.0, 0.0, 1.0),        # leather panel 0: big plates, upper face
    "hood": (0.0, 1.0, 0.0),        # panel 1: screen hood / padded surround
    "chin": (0.5, 0.5, 1.0),        # panel 2: between the screen and the roll
    "roll": (1.0, 0.0, 1.0),        # panel 3: the lower roll
    "under": (0.0, 1.0, 1.0),       # panel 4: below the roll
    "piping": (1.0, 0.0, 0.0),
    "teeth": (1.0, 1.0, 0.0),
    "plate": (1.0, 0.5, 0.0),       # speaker grille plates
    "picture": (1.0, 1.0, 1.0),
    "bezel": (0.5, 0.5, 0.5),
}
PANELS = ["face", "hood", "chin", "roll", "under"]


def m2b(p):
    p = np.asarray(p, float)
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)


def mesh(name, V, F, cols=None):
    me = bpy.data.meshes.new(name)
    V = m2b(V) / 1000.0
    F = np.asarray(F)[:, ::-1]
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.astype(np.float32).ravel())
    me.loops.add(F.size); me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(F), 3, np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(len(F), bool))
    me.update(); me.validate()
    if cols is not None:
        a = me.color_attributes.new("cls", "FLOAT_COLOR", "POINT")
        c = np.ones((len(cols), 4), np.float32); c[:, :3] = cols
        a.data.foreach_set("color", c.ravel())
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def mf_mesh(name, m, R, t, col):
    me = m.to_mesh()
    V = np.asarray(me.vert_properties)[:, :3] @ np.asarray(R).T + t
    F = np.asarray(me.tri_verts)[:, ::-1]
    return mesh(name, V, F, np.tile(col, (len(V), 1)))


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    t = trimesh.load(os.path.join(PLY, "rex_body.ply"), process=False)
    V = np.asarray(t.vertices); F = np.asarray(t.faces)
    pan = rx.panel_of(V[:, 0], V[:, 1], V[:, 2])
    pal = np.array([CLASSES[p] for p in PANELS], np.float32)
    mesh("body", V, F, pal[pan])
    if os.environ.get("SHAPE_ONLY"):          # smooth body only: for the shape-edge check
        return finish(bpy.context.scene)
    for nm, cls in (("rex_stitch", "piping"), ("rex_teeth", "teeth")):
        if nm == "rex_teeth" and os.environ.get("NO_TEETH"):   # Sam, 23 Dec: shape and stitch lines only, no teeth
            continue
        t = trimesh.load(os.path.join(PLY, nm + ".ply"), process=False)
        mesh(nm, t.vertices, t.faces, np.tile(CLASSES[cls], (len(t.vertices), 1)))
    for side in (-1, 1):
        plate, cloth, R, c = grille(side)
        mf_mesh("plate", plate, R, c, CLASSES["plate"])
        mf_mesh("cloth", cloth, R, c, CLASSES["plate"])
        if hasattr(rex_trim, "BEAD_R"):        # 24 Dec: the ring's red bead lives on the trim piece, not in rex_stitch
            a = np.linspace(0, 2 * np.pi, 16, endpoint=False)
            bead = rex_trim._revolve([(rex_trim.BEAD_R + 1.7 * np.cos(t), rex_trim.BEAD_H + 1.7 * np.sin(t)) for t in a])
            mf_mesh("bead", bead, R, c, CLASSES["piping"])
    w, h, dp = rx.SCR
    Rs = np.column_stack([[0, 0, 1.0], rx.SCR_V, -rx.SCR_M])
    scr = mf.Manifold.cube([w, h, dp], center=True).translate([0, 0, dp / 2])
    mf_mesh("bezel", scr, Rs, rx.SCR_C, CLASSES["bezel"])
    pw, ph = rx.PICTURE
    P = np.array([[-pw / 2, -ph / 2, -0.4], [pw / 2, -ph / 2, -0.4], [pw / 2, ph / 2, -0.4], [-pw / 2, ph / 2, -0.4]])
    mesh("picture", P @ Rs.T + rx.SCR_C, [[0, 1, 2], [0, 2, 3]], np.tile(CLASSES["picture"], (4, 1)))
    return finish(sc)


def finish(sc):
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.view_settings.view_transform = "Raw"
    sc.world = bpy.data.worlds.new("w"); sc.world.color = (0, 0, 0)
    return sc


def node_mat(kind):
    m = bpy.data.materials.new(kind); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if kind == "clay":
        b = nt.nodes.new("ShaderNodeBsdfDiffuse"); b.inputs["Color"].default_value = (0.35, 0.35, 0.35, 1)
        nt.links.new(b.outputs[0], out.inputs[0]); return m
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(em.outputs[0], out.inputs[0])
    if kind == "classes":
        at = nt.nodes.new("ShaderNodeVertexColor"); at.layer_name = "cls"
        nt.links.new(at.outputs["Color"], em.inputs["Color"])
    elif kind == "normals":
        g = nt.nodes.new("ShaderNodeNewGeometry")
        vt = nt.nodes.new("ShaderNodeVectorTransform")
        vt.vector_type = "NORMAL"; vt.convert_from = "WORLD"; vt.convert_to = "CAMERA"
        ma = nt.nodes.new("ShaderNodeVectorMath"); ma.operation = "MULTIPLY_ADD"
        ma.inputs[1].default_value = (0.5, 0.5, 0.5); ma.inputs[2].default_value = (0.5, 0.5, 0.5)
        nt.links.new(g.outputs["Normal"], vt.inputs[0]); nt.links.new(vt.outputs[0], ma.inputs[0])
        nt.links.new(ma.outputs[0], em.inputs["Color"])
    elif kind == "depth":
        cd = nt.nodes.new("ShaderNodeCameraData")
        mm = nt.nodes.new("ShaderNodeMath"); mm.operation = "DIVIDE"; mm.inputs[1].default_value = 6.5535   # 0.1 mm a step in 16 bit
        nt.links.new(cd.outputs["View Distance"], mm.inputs[0]); nt.links.new(mm.outputs[0], em.inputs["Color"])
    return m


def set_camera(sc, cam):
    from mathutils import Matrix
    W, H = cam["size"]
    R = np.array(cam["R"])
    cd = bpy.data.cameras.new("cam"); cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36.0
    cd.lens = cam["f_px"] * 36.0 / W; cd.clip_start = 0.02; cd.clip_end = 20
    co = bpy.data.objects.new("cam", cd); sc.collection.objects.link(co)
    X, Y, Z = m2b(R[0]), m2b(-R[1]), m2b(-R[2])
    M = np.eye(4); M[:3, 0], M[:3, 1], M[:3, 2] = X, Y, Z; M[:3, 3] = m2b(cam["eye"]) / 1000.0
    co.matrix_world = Matrix(M.tolist())
    sc.camera = co
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.resolution_percentage = 100


def render(sc, kind, path, samples=1, depth16=True):
    m = node_mat(kind)
    for ob in sc.objects:
        if ob.type == "MESH":
            ob.data.materials.clear(); ob.data.materials.append(m)
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    sc.cycles.filter_width = 0.01 if kind != "clay" else 1.5
    sc.cycles.max_bounces = 0 if kind != "clay" else 2
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "16" if depth16 else "8"
    sc.render.image_settings.color_mode = "RGB"
    sc.view_settings.view_transform = "Raw" if kind != "clay" else "Standard"
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("wrote", path, flush=True)


def main():
    cfg_path, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    cfg = json.load(open(cfg_path))
    pts = np.array([cfg["picture_corners_px"][k] for k in ("tl", "tr", "br", "bl")], float)
    fsc = float(os.environ.get("FOCAL_SCALE", "1"))
    cam = camfit.fit(pts, camfit.picture_corners_3d(*rx.PICTURE), cfg["image_size"], fsc)
    json.dump(cam, open(os.path.join(out, "cam.json"), "w"), indent=1)
    print("camera: eye", np.round(cam["eye"]), "focal px", round(cam["f_px"]), "fit rms px", round(cam["rms_px"], 2))
    sc = build()
    set_camera(sc, cam)
    if os.environ.get("SHAPE_ONLY"):
        render(sc, "normals", os.path.join(out, "normals_plain.png"))
        return
    render(sc, "classes", os.path.join(out, "classes.png"), depth16=False)
    render(sc, "normals", os.path.join(out, "normals.png"))
    render(sc, "depth", os.path.join(out, "depth.png"))
    # clay: one sun from above the driver's left shoulder plus soft sky
    sc.world.color = (0.25, 0.25, 0.25)
    sd = bpy.data.lights.new("sun", "SUN"); sd.energy = 3.0; sd.angle = 0.2
    so = bpy.data.objects.new("sun", sd); sc.collection.objects.link(so)
    from mathutils import Vector
    so.rotation_euler = Vector(m2b([0.8, -1.0, 0.35]).tolist()).to_track_quat("-Z", "Y").to_euler()
    render(sc, "clay", os.path.join(out, "clay.png"), samples=24, depth16=False)
    if os.environ.get("NO_VEHICLE"):
        return
    # the same with the rest of the vehicle (steering wheel, cage, cowl) to judge the camera by
    load_vehicle()
    render(sc, "clay", os.path.join(out, "clay_vehicle.png"), samples=24, depth16=False)


STOCK = {"Body_Dash", "Body_DashCubby", "Body_GaugePod", "Body_GaugeScreen", "Body_DashIgnition",
         "Body_DashSwitches", "Body_DashKnob", "Screen", "PiBox", "ControlBox", "EpsColumn", "EpsMotor"}


def load_vehicle():
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, "dash", "web", "model", "data", "teryx-parts.glb"))
    for ob in list(bpy.data.objects):
        if ob.type == "MESH" and ob.name.split(".")[0] in STOCK:
            bpy.data.objects.remove(ob)


if __name__ == "__main__":
    main()
