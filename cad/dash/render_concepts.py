"""Concept renders of the printed T. rex dash, sat in the rebuilt Teryx (Blender as a Python module).

    pip install bpy                      # Blender 5.x as a module
    python cad/dash/trex_dash.py         # layout first (writes cad/dash/out/)
    python cad/dash/render_concepts.py [look ...] [--samples 96]

Looks: jaws, fossil, armour, layout (layout = the packaging view: air pockets, Pi + AI HAT room, legs, split).
The shell, screen, speakers and Pi room are the SAME geometry trex_dash.py checks; the T. rex dressing
(teeth, ribs, spikes, claw slashes, skin) is concept art on top of it, not print-ready yet.
"""
import math, os, sys
import numpy as np
import bpy
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import trex_dash as td   # noqa: E402

OUT = os.path.join(HERE, "out")
IMG = os.path.join(ROOT, "cad", "img", "dash")
SCREEN_ART = os.environ.get("TERYX_SCREEN_ART", "/mnt/project-files/dash-dino/img/trex-art/mockups/mockup-1-predator.png")

STOCK_DASH = {"Body_Dash", "Body_DashCubby", "Body_GaugePod", "Body_GaugeScreen", "Body_DashIgnition",
              "Body_DashSwitches", "Body_DashKnob", "Screen", "PiBox"}


def bl(p):
    """vehicle mm (x fwd, y up, z right) -> Blender m (x fwd, y left, z up)"""
    p = np.asarray(p, float) / 1000.0
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)


def mesh_obj(name, V, F, mat=None, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata(bl(V).tolist(), [], np.asarray(F)[:, ::-1].tolist() if False else np.asarray(F).tolist())
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    if mat:
        ob.data.materials.append(mat)
    return ob


def stl_obj(name, path, mat=None, smooth=False):
    t = trimesh.load(path)
    if smooth:
        t = t.subdivide_to_size(8.0) if False else t
    return mesh_obj(name, t.vertices, t.faces, mat, smooth)


def tm_obj(name, t, mat=None, smooth=False):
    return mesh_obj(name, t.vertices, t.faces, mat, smooth)


# ---------------------------------------------------------------------------------------- materials
def principled(name, col, rough=0.6, metal=0.0, bump=None, bump_scale=30.0, bump_strength=0.4, emit=None, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit[0], 1)
        b.inputs["Emission Strength"].default_value = emit[1]
    if bump:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        if bump == "scales":
            tex = nt.nodes.new("ShaderNodeTexVoronoi"); tex.feature = "DISTANCE_TO_EDGE"
            tex.inputs["Scale"].default_value = bump_scale
            out = tex.outputs["Distance"]
        elif bump == "stone":
            tex = nt.nodes.new("ShaderNodeTexNoise"); tex.inputs["Scale"].default_value = bump_scale
            tex.inputs["Detail"].default_value = 12
            out = tex.outputs["Fac"]
        else:   # hide: big scales + fine noise
            tex = nt.nodes.new("ShaderNodeTexVoronoi"); tex.feature = "SMOOTH_F1"
            tex.inputs["Scale"].default_value = bump_scale
            out = tex.outputs["Distance"]
        nt.links.new(tc.outputs["Object"], tex.inputs["Vector"])
        bn = nt.nodes.new("ShaderNodeBump"); bn.inputs["Strength"].default_value = bump_strength
        nt.links.new(out, bn.inputs["Height"])
        nt.links.new(bn.outputs["Normal"], b.inputs["Normal"])
        # a little colour variation from the same texture
        mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"
        ins = {i.identifier: i for i in mix.inputs}
        ins["A_Color"].default_value = (*col, 1)
        ins["B_Color"].default_value = (*[c * 0.45 for c in col], 1)
        inv = nt.nodes.new("ShaderNodeMath"); inv.operation = "POWER"; inv.inputs[1].default_value = 0.6
        nt.links.new(out, inv.inputs[0])
        nt.links.new(inv.outputs[0], ins["Factor_Float"])
        outs = {o.identifier: o for o in mix.outputs}
        nt.links.new(outs["Result_Color"], b.inputs["Base Color"])
    return m


def image_mat(name, path, strength=1.6):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.01, 0.01, 0.01, 1)
    b.inputs["Roughness"].default_value = 0.08
    if os.path.exists(path):
        im = nt.nodes.new("ShaderNodeTexImage"); im.image = bpy.data.images.load(path)
        nt.links.new(im.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = strength
    return m


# ---------------------------------------------------------------------------------------- scene
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 1600, 1000
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = -1.0
    sc.render.image_settings.file_format = "JPEG"; sc.render.image_settings.quality = 85
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    sky = w.node_tree.nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "NISHITA"
    except Exception:
        pass
    sky.sun_elevation = math.radians(35); sky.sun_rotation = math.radians(200)
    w.node_tree.links.new(sky.outputs["Color"], w.node_tree.nodes["Background"].inputs["Color"])
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
    sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 3.0; sun.angle = math.radians(3)
    so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so)
    so.rotation_euler = (math.radians(50), 0, math.radians(110))
    fill = bpy.data.lights.new("fill", "AREA"); fill.energy = 120; fill.size = 1.2
    fo = bpy.data.objects.new("fill", fill); sc.collection.objects.link(fo)
    fo.location = (-0.9, 0.0, 1.55); fo.rotation_euler = (0, math.radians(-70), 0)


def load_vehicle():
    bpy.ops.import_scene.gltf(filepath=td.GLB)
    for ob in list(bpy.data.objects):
        if ob.type != "MESH":
            continue
        if ob.name in STOCK_DASH or ob.name.split(".")[0] in STOCK_DASH:
            bpy.data.objects.remove(ob)
        elif ob.name.startswith(("EpsColumn", "EpsMotor")):
            ob.data.materials.clear(); ob.data.materials.append(principled("column", (0.02, 0.02, 0.02), 0.5))


def camera(loc_mm, target_mm, lens=24):
    cam = bpy.data.cameras.new("cam"); cam.lens = lens; cam.clip_start = 0.02
    co = bpy.data.objects.new("cam", cam); bpy.context.scene.collection.objects.link(co)
    co.location = bl(loc_mm).tolist()
    d = bl(target_mm) - bl(loc_mm)
    from mathutils import Vector
    co.rotation_euler = Vector(d.tolist()).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = co
    return co


# ---------------------------------------------------------------------------------------- dressing
def cone_mesh(base, tip, r, n=14, curve=0.0, side=None):
    """A tooth: cone from base centre to tip, bent a little toward 'side' (curve, mm)."""
    base = np.asarray(base, float); tip = np.asarray(tip, float)
    ax = tip - base; L = np.linalg.norm(ax); ax /= L
    u = np.cross(ax, [0.3, 0.9, 0.1]); u /= np.linalg.norm(u); v = np.cross(ax, u)
    rings = 7; V = []; F = []
    bend = np.zeros(3) if side is None else np.asarray(side, float) / max(np.linalg.norm(side), 1e-9)
    for i in range(rings):
        t = i / (rings - 1)
        c = base + ax * L * t + bend * curve * t * t
        rr = r * (1 - t) ** 0.9 + 0.4
        for k in range(n):
            a = 2 * math.pi * k / n
            V.append(c + rr * (math.cos(a) * u + 0.75 * math.sin(a) * v))
    for i in range(rings - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            F += [(a, b, b + n), (a, b + n, a + n)]
    V.append(base); F += [(len(V) - 1, (k + 1) % n, k) for k in range(n)]
    return np.array(V), np.array(F)


def join(parts):
    V, F, o = [], [], 0
    for v, f in parts:
        V.append(v); F.append(np.asarray(f) + o); o += len(v)
    return np.vstack(V), np.vstack(F)


def spk_frame(side):
    R, c = td.speaker_pose(side)
    return R, np.asarray(c, float)


def on_speaker(side, local):
    """speaker-local mm (X right, Y up, -Z out of the cone) -> vehicle mm"""
    R, c = spk_frame(side)
    return np.asarray(local, float) @ R.T + c


def teeth_ring(side, r_base, n, length, gap_deg=0, top=True, bottom=True):
    parts = []
    for k in range(n):
        a = 2 * math.pi * k / n
        if not top and math.sin(a) > 0.3:
            continue
        if not bottom and math.sin(a) < -0.3:
            continue
        if abs(math.cos(a)) > 0.92:
            continue     # corners of the mouth: no teeth
        L = length * (0.75 + 0.25 * abs(math.sin(a)))
        base = on_speaker(side, [r_base * math.cos(a), r_base * math.sin(a), -30])
        tip = on_speaker(side, [(r_base - L) * math.cos(a), (r_base - L) * math.sin(a), -42])
        out = on_speaker(side, [0, 0, -60]) - on_speaker(side, [0, 0, 0])
        parts.append(cone_mesh(base, tip, 10 + 4 * abs(math.sin(a)), curve=8, side=out))
    return join(parts)


def lip_ring(side, r_in, r_out, z0=-6, z1=-34, n=72, rough=0.0, seed=0):
    """Thick ring round the speaker (the lips/gums), a bit lumpy."""
    rng = np.random.default_rng(seed)
    V = []; F = []
    prof = [(r_out, z0), (r_out - 6, z1), (r_in + 4, z1 - 4), (r_in, z0 - 6)]
    wob = 1 + rough * rng.standard_normal(n)
    for k in range(n):
        a = 2 * math.pi * k / n
        for (r, z) in prof:
            V.append(on_speaker(side, [r * wob[k] * math.cos(a), r * wob[k] * math.sin(a), z]))
    m = len(prof)
    for k in range(n):
        for j in range(m):
            a, b = k * m + j, k * m + (j + 1) % m
            c, d = ((k + 1) % n) * m + j, ((k + 1) % n) * m + (j + 1) % m
            F += [(a, c, d), (a, d, b)]
    return np.array(V), np.array(F)


def grille_disc(side, r, proud=30, t=5, slots=(), n=96):
    """Flat grille plate over the speaker with slots cut (each slot: x0,y0,x1,y1,width in speaker mm)."""
    import manifold3d as mf
    disc = mf.Manifold.cylinder(t, r, r, n).translate([0, 0, -proud - t])
    for (x0, y0, x1, y1, w) in slots:
        L = math.hypot(x1 - x0, y1 - y0); ang = math.degrees(math.atan2(y1 - y0, x1 - x0))
        s = mf.Manifold.cube([L, w, 60], center=True).rotate([0, 0, ang]).translate([(x0 + x1) / 2, (y0 + y1) / 2, -proud])
        disc = disc - s
    t_ = td.to_tm(disc)
    R, c = spk_frame(side)
    return t_.vertices @ R.T + c, t_.faces


def rib_bars(side, r, n=5, proud=32, thick=14):
    parts = []
    for k in range(n):
        y = -r + (k + 0.5) * 2 * r / n
        half = math.sqrt(max(r * r - y * y, 1)) + 12
        pts = [[x, y + 10 * math.cos(math.pi * x / (2 * half)) * 0.0, -proud - 14 * math.cos(math.pi * x / (2 * half))] for x in np.linspace(-half, half, 24)]
        P = np.array([on_speaker(side, p) for p in pts])
        # tube along P
        ring = 12; V = []; F = []
        for i, p in enumerate(P):
            d = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]; d /= np.linalg.norm(d)
            u = np.cross(d, [0, 1, 0]); u /= np.linalg.norm(u); w = np.cross(d, u)
            rr = thick / 2 * (1.0 + 0.35 * (abs(i - len(P) / 2) / (len(P) / 2)) ** 3)
            for j in range(ring):
                a = 2 * math.pi * j / ring
                V.append(p + rr * (math.cos(a) * u + 0.8 * math.sin(a) * w))
        for i in range(len(P) - 1):
            for j in range(ring):
                a, b = i * ring + j, i * ring + (j + 1) % ring
                F += [(a, b, b + ring), (a, b + ring, a + ring)]
        parts.append((np.array(V), np.array(F)))
    return join(parts)


def top_edge_points(z_from, z_to, step, inset=0):
    """Points along the dash's front top edge (outer bays) in vehicle mm."""
    out = []
    for z in np.arange(z_from, z_to + 1e-6, step):
        brow = abs(z) < 190
        x, y = (td.FASCIA_X - 30, 1188) if brow else (td.FASCIA_X + 8, 1136)
        out.append(np.array([x + inset, y, z]))
    return out


def spikes_along_top(h=34, step=46):
    parts = []
    for p in top_edge_points(-540, 540, step):
        if abs(p[2]) < 200:
            continue            # nothing over the screen brow: keeps the driver's view clear
        base = p + [30, -2, 0]; tip = base + [12, h, 0]
        parts.append(cone_mesh(base, tip, 15, n=10, curve=10, side=[-1, 0, 0]))
    return join(parts)


def vertebrae_along_top(step=38):
    parts = []
    for p in top_edge_points(-545, 545, step):
        if abs(p[2]) < 200:
            continue
        b = trimesh.creation.capsule(height=18, radius=12, count=[10, 10])
        b.apply_scale([1.0, 0.8, 1.0])
        b.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
        b.apply_translation(p + [40, 6, 0])
        s = trimesh.creation.cone(radius=7, height=26, sections=10)
        s.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0]))
        s.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
        s.apply_translation(p + [44, 14, 0])
        parts += [(b.vertices, b.faces), (s.vertices, s.faces)]
    return join(parts)


def jaw_teeth_rows():
    """Upper teeth hanging from the outer bays' top lip, lower teeth along the bottom lip."""
    parts = []
    for side in (-1, 1):
        for z in np.arange(205, 560, 34):
            if 330 < z < 400:
                pass
            zz = side * z
            L = 30 + 14 * math.sin(math.pi * (z - 205) / 355)
            base = np.array([td.FASCIA_X - 4, 1112, zz]); tip = base + [-14, -L, 0]
            parts.append(cone_mesh(base, tip, 9, n=12, curve=6, side=[-1, 0, 0]))
            base = np.array([td.FASCIA_X + 34, 772, zz + side * 17]); tip = base + [-16, L * 0.8, 0]
            parts.append(cone_mesh(base, tip, 8, n=12, curve=6, side=[-1, 0, 0]))
    return join(parts)


def claw_slots():
    return [(-95, 70, 35, -95, 16), (-55, 95, 75, -70, 18), (-10, 110, 100, -35, 16)]


# ---------------------------------------------------------------------------------------- looks
LOOKS = {
    "jaws": dict(body=((0.05, 0.05, 0.055), "hide", 90, 0.5), accent=(0.45, 0.03, 0.04), bone=(0.78, 0.70, 0.55)),
    "fossil": dict(body=((0.42, 0.33, 0.24), "stone", 18, 0.6), accent=(0.55, 0.12, 0.05), bone=(0.80, 0.73, 0.58)),
    "armour": dict(body=((0.07, 0.07, 0.07), "scales", 60, 0.55), accent=(0.55, 0.03, 0.04), bone=(0.72, 0.66, 0.52)),
    "layout": dict(body=((0.55, 0.56, 0.58), None, 0, 0), accent=(0.6, 0.1, 0.1), bone=(0.8, 0.8, 0.8)),
    "split": dict(body=((0.55, 0.56, 0.58), None, 0, 0), accent=(0.6, 0.1, 0.1), bone=(0.8, 0.8, 0.8)),
}


def build_look(look):
    L = LOOKS[look]
    col, bump, bscale, bstr = L["body"]
    body = principled("body", col, rough=0.55, bump=bump, bump_scale=bscale, bump_strength=bstr)
    bone = principled("bone", L["bone"], rough=0.45, bump="stone", bump_scale=60, bump_strength=0.15)
    red = principled("red", L["accent"], rough=0.4)
    glow = principled("glow", (0.3, 0.02, 0.01), rough=0.5, emit=((1.0, 0.12, 0.03), 6.0))
    black = principled("black", (0.012, 0.012, 0.012), rough=0.5)
    sh = stl_obj("DashShell", os.path.join(OUT, "dash_solid.stl" if look != "layout" else "dash_shell.stl"), body)
    if look != "layout":
        # concept look: soften the CAD block into a moulded shape (render only; the print parts come later)
        rm = sh.modifiers.new("remesh", "REMESH"); rm.mode = "VOXEL"; rm.voxel_size = 0.004
        sm = sh.modifiers.new("smooth", "SMOOTH"); sm.factor = 0.8; sm.iterations = 12
        for p in sh.data.polygons:
            p.use_smooth = True
    for nm in ("driver", "passenger"):
        stl_obj(f"Speaker_{nm}", os.path.join(OUT, f"speaker_{nm}.stl"), black)
    # screen glass with the dash art on it
    w, h, d = td.SCR
    R, c = td.screen_pose()
    quad = np.array([[-1, -h / 2 + 8, -w / 2 + 8], [-1, h / 2 - 8, -w / 2 + 8], [-1, h / 2 - 8, w / 2 - 8], [-1, -h / 2 + 8, w / 2 - 8]]) @ R.T + c
    sc = mesh_obj("ScreenGlass", quad, [(0, 3, 2, 1)], image_mat("screen", SCREEN_ART))
    sc.data.uv_layers.new(name="uv")
    uv = sc.data.uv_layers["uv"].data
    # u runs across the car (z), v up (y)
    uvs = {0: (0, 0), 1: (0, 1), 2: (1, 1), 3: (1, 0)}
    for poly in sc.data.polygons:
        for li, vi in zip(poly.loop_indices, poly.vertices):
            uv[li].uv = uvs[vi]
    bez = trimesh.creation.box([d, h, w]); bez.apply_translation([d / 2, 0, 0])
    bez.vertices = bez.vertices @ R.T + c
    tm_obj("ScreenCase", bez, black)

    if look == "jaws":
        for side in (-1, 1):
            tm_obj(f"Lips{side}", trimesh.Trimesh(*lip_ring(side, 122, 150, rough=0.03, seed=side + 3)), red, smooth=True)
            tm_obj(f"RingTeeth{side}", trimesh.Trimesh(*teeth_ring(side, 128, 18, 30)), bone, smooth=True)
        tm_obj("JawTeeth", trimesh.Trimesh(*jaw_teeth_rows()), bone, smooth=True)
    elif look == "fossil":
        for side in (-1, 1):
            tm_obj(f"Ribs{side}", trimesh.Trimesh(*rib_bars(side, 112)), bone, smooth=True)
            tm_obj(f"Rim{side}", trimesh.Trimesh(*lip_ring(side, 118, 140, rough=0.05, seed=side + 9)), bone, smooth=True)
        tm_obj("Spine", trimesh.Trimesh(*vertebrae_along_top()), bone, smooth=True)
    elif look == "armour":
        # the real print parts from armour.py (run it first): red tooth strips, black domed grille plates, red rims
        import glob
        for f in sorted(glob.glob(os.path.join(OUT, "armour_spikes_*.stl"))):
            stl_obj(os.path.basename(f)[:-4], f, red, smooth=True)
        for nm in ("driver", "passenger"):
            stl_obj(f"Grille_{nm}", os.path.join(OUT, f"armour_view_plate_{nm}.stl"), body)
            stl_obj(f"Cloth_{nm}", os.path.join(OUT, f"armour_view_cloth_{nm}.stl"), red, smooth=True)
            stl_obj(f"Rim_{nm}", os.path.join(OUT, f"armour_grille_rim_{nm}.stl"), red)
    elif look == "layout":
        ghost = principled("ghost", (0.2, 0.5, 0.9), rough=0.3)
        ghost.blend_method = "BLEND" if hasattr(ghost, "blend_method") else None
        air = principled("air", (0.1, 0.6, 1.0), rough=0.3, emit=((0.1, 0.5, 1.0), 0.6))
        pi = principled("pi", (0.1, 0.8, 0.3), rough=0.3, emit=((0.1, 0.8, 0.3), 0.6))
        leg = principled("leg", (0.9, 0.6, 0.2), rough=0.6)
        for nm in ("driver", "passenger"):
            stl_obj(f"Air_{nm}", os.path.join(OUT, f"pocket_air_{nm}.stl"), air)
        stl_obj("PiRoom", os.path.join(OUT, "pi_hat_room.stl"), pi)
        for i in range(8):
            p = os.path.join(OUT, f"leg_{i}.stl")
            if os.path.exists(p):
                stl_obj(f"Leg{i}", p, leg, smooth=True)
        bpy.data.objects["DashShell"].hide_render = True
    elif look == "split":
        import glob, colorsys
        bpy.data.objects["DashShell"].hide_render = True
        files = sorted(glob.glob(os.path.join(OUT, "piece_*.stl")))
        for i, f in enumerate(files):
            nm = os.path.basename(f)[6:-4]
            if nm.startswith("tub"):
                continue          # tubs sit inside the corner pieces; see render_parts.py
            bay = int(nm.split("_")[1]); top = nm.startswith("top")
            rgb = colorsys.hsv_to_rgb((bay / 6.0 + (0.5 if top else 0.0)) % 1.0, 0.55, 0.8)
            t = trimesh.load(f)
            t.apply_translation([-40 if not top else 0, 60 if top else 0, (bay - 2.5) * 45])
            tm_obj(f"Piece_{nm}", t, principled(f"p{i}", rgb, rough=0.5))


VIEWS = {
    "cab": ((-520, 1390, 0), (420, 1000, 0), 20),
    "driver": ((-330, 1250, -360), (400, 1000, 30), 22),
    "passenger34": ((-260, 1250, 470), (420, 980, -180), 20),
    "front34": ((-420, 1520, 520), (430, 980, -60), 22),
    "corner": ((-60, 1230, 120), (400, 1010, 380), 24),       # passenger corner close up: grille + teeth
}


def render(look, views, samples):
    reset(); load_vehicle(); build_look(look)
    bpy.context.scene.cycles.samples = samples
    os.makedirs(IMG, exist_ok=True)
    for v in views:
        loc, tgt, lens = VIEWS[v]
        for ob in [o for o in bpy.data.objects if o.name == "cam"]:
            bpy.data.objects.remove(ob)
        camera(loc, tgt, lens)
        bpy.context.scene.render.filepath = os.path.join(IMG, f"{look}_{v}.jpg")
        bpy.ops.render.render(write_still=True)
        print("wrote", bpy.context.scene.render.filepath, flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    samples = 96
    if "--samples" in args:
        i = args.index("--samples"); samples = int(args[i + 1]); del args[i:i + 2]
    views = ["cab", "driver"]
    if "--views" in args:
        i = args.index("--views"); views = args[i + 1].split(","); del args[i:i + 2]
    for look in (args or ["jaws", "fossil", "armour", "layout"]):
        render(look, views, samples)
