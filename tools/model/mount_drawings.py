#!/usr/bin/env python3
"""Workshop sheets for the motor mount: a layout from above, a layout from the front, one dimensioned sheet
per plate and a cut list.

    TERYX_MOUNT_JSON=/tmp/mount.json python3.13 teryx/web/virtual/blender/build_parts.py
    python3 tools/model/mount_drawings.py /tmp/mount.json out_dir

Every plate is drawn the same way round: seen from the FRONT of the vehicle looking back, so the driver's side is
on the right of the sheet. Sizes come from the model, which comes from the scan of the motor: good to a few
millimetres, not a machining drawing. Writes NN-name.png for each sheet and mount-sheets.pdf with all of them.
"""
import json
import math
import os
import sys
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402

INK, PLATE, BEAMC, RAILC, RED = "#141414", "#f2c66d", "#7fb2e6", "#4a4a4a", "#c62828"
NAMES = {"E1": "hole 1", "B7": "hole 7"}
BOLT = {"P": "about 9 mm across on the scan: check the thread with a bolt (likely M10)",
        "E": "plain holes through the ears, about 11 mm (M10 bolt and nut)",
        "M": "about 8.5 mm across on the scan: check the thread with a bolt (M8 or M10)",
        "F": "hole 1 about 9 mm (check thread), hole 7 about 10.5 mm plain hole (M10 bolt and nut)"}
WHERE = {"P": "Bolts to the four flat bosses round the output on the MOTOR side of the gearbox.\nHangs down in front of beam A and bolts to its front face.",
         "E": "Bolts to the three ears at the motor end of the gearbox's front face.\nIts foot reaches out to the inside of the driver's side rail.",
         "E_wing": "Bolts to the three ears at the motor end of the gearbox's front face.\nIts outer part reaches over the driver's side rail and bolts to the "
                   "upright of a gusseted angle bracket standing on the rail top.\nOne piece, cut from the 200 bar. It sits against the front of the ears, "
                   "which are set back about 77 mm behind the gearbox's front face.",
         "M": "Bolts to the back of the motor's end bell (8 of its 10 holes, tail 1 to tail 10 here; M1 to M10 on the marked-up photos).\nHangs down behind beam B and bolts flat to its back face.",
         "F": "Picks up holes 1 and 7 on the gearbox's front face.\nBolts flat to the back face of the front beam C."}


def spacer_text(v):
    """'0 mm' in the build log means the plate sits straight on the boss"""
    return "none, the plate sits flat on the boss" if v.split()[0] in ("0", "-0") else v + " long spacer"


def mm(v):
    return v * 1000.0


def wrap(t, w=56):
    return "\n".join(textwrap.fill(par, w) for par in t.split("\n"))


def hole_name(n):
    """names as Sam knows them; the tail holes are not called M10 and so on, which reads as a bolt size"""
    if n in NAMES:
        return NAMES[n]
    return "tail " + n[1:] if n.startswith("M") else n


def sheet(title, sub=None):
    fig = plt.figure(figsize=(16.5, 11.7), dpi=110)
    fig.text(0.03, 0.955, title, fontsize=22, weight="bold", color=INK)
    if sub:
        fig.text(0.03, 0.925, sub, fontsize=12.5, color=INK)
    return fig


def dim_h(ax, x0, x1, y, text=None, off=0, fs=11, col=INK):
    ax.annotate("", (x0, y), (x1, y), arrowprops=dict(arrowstyle="<->", color=col, lw=1.2))
    ax.text((x0 + x1) / 2, y + off + 2, text or f"{abs(x1 - x0):.0f}", ha="center", va="bottom", fontsize=fs, color=col,
            bbox=dict(fc="white", ec="none", pad=1.0))


def dim_v(ax, y0, y1, x, text=None, fs=11, col=INK, side=-1, rot=90):
    ax.annotate("", (x, y0), (x, y1), arrowprops=dict(arrowstyle="<->", color=col, lw=1.2))
    ax.text(x + side * (3 if rot else 6), (y0 + y1) / 2, text or f"{abs(y1 - y0):.0f}", ha="right" if side < 0 else "left", va="center", fontsize=fs,
            color=col, rotation=rot, bbox=dict(fc="white", ec="none", pad=1.0), zorder=10)


def outline_of(p):
    """the plate's edge as closed loops, in mm, (z across, y up)"""
    out = [(mm(z), mm(y)) for y, z in p["outline"]]
    hole = [(mm(z), mm(y)) for y, z in p["inner"]] if p["full"] else None
    return out, hole


def plate_sheet(d, key):
    p = d["plates"][key]
    y0, y1, z0, z1 = (mm(v) for v in p["box"])
    W, H = z1 - z0, y1 - y0
    out, hole = outline_of(p)
    lug = 0.0
    wing = p.get("wing")
    if wing:                                               # plate E's outer part, out over the rail to a bought bracket
        lug = abs(mm(wing["z_out"])) - z1
    elif p.get("lug"):                                     # plate E's foot out to the rail
        lug = mm(d["rail"]["in_z"]) - z1
    fig = sheet(f"Plate {key}   {W + lug:.0f} wide x {H:.0f} tall, {mm(p['thick']):.0f} mm plate",
                "Seen from the FRONT of the vehicle looking back: driver's side is on the right. Sizes in mm, off the scan (good to a few mm). "
                "Make a card template and try it on the motor before you drill.")
    ax = fig.add_axes([0.05, 0.07, 0.56, 0.82])
    U = lambda z: z - z0                                   # noqa: E731  from the plate's left edge
    V = lambda y: y - y0                                   # noqa: E731  from the plate's bottom edge
    ax.add_patch(Polygon([(U(z), V(y)) for z, y in out], closed=True, fc=PLATE, ec=INK, lw=2, zorder=2))
    if hole:
        ax.add_patch(Polygon([(U(z), V(y)) for z, y in hole], closed=True, fc="white", ec=INK, lw=2, zorder=3))
    grows = []
    if wing:
        oy_ = d["frame"]["O_Y"]
        wb, wt = V(mm(wing["y0"] - oy_)), V(mm(wing["y1"] - oy_))
        ax.add_patch(Rectangle((W, wb), lug, wt - wb, fc=PLATE, ec=INK, lw=2, zorder=2))
        ax.plot([W, W], [wb + 1, wt - 1], color=PLATE, lw=3, zorder=3)
        rin, rout = U(mm(d["rail"]["in_z"])), U(mm(d["rail"]["out_z"]))
        rtop = V(mm(d["btop"] - oy_))
        ax.add_patch(Rectangle((rin, rtop - 60), rout - rin, 60, fc=RAILC, ec=INK, lw=1, alpha=0.30, zorder=1, ls="--"))
        ax.text((rin + rout) / 2, rtop - 30, "driver's\nrail", ha="center", va="center", fontsize=9.5, color="#333")
        gw, gl = mm(wing["width"]), mm(wing["leg"])
        gc = U(abs(mm(wing["holes"][0][1])))
        gb = rtop + mm(wing["tray"])
        ax.add_patch(Rectangle((gc - gw / 2, gb), gw, gl, fc="none", ec="#8a5a00", lw=1.6, ls="--", zorder=7))
        ax.text(gc + gw / 2 + 4, gb + gl - 4, "bracket upright,\n" + ("in FRONT of" if wing.get("foot_dir", "front") == "front" else "BEHIND") + "\nthe plate", ha="left", va="top", fontsize=9.5, color="#8a5a00")
        for i, (hy_, _hz) in enumerate(sorted(wing["holes"])):
            v_ = V(mm(hy_ - oy_))
            ax.add_patch(Circle((gc, v_), mm(wing["hole_r"]) + 0.6, fc="white", ec="#8a5a00", lw=1.8, zorder=8))
            ax.text(gc - 10, v_ + 8, f"g{i + 1}", fontsize=10.5, color="#8a5a00", ha="right", va="bottom", zorder=9)
            grows.append((f"g{i + 1}", gc, v_))
        dim_h(ax, W, W + lug, -14, f"{lug:.0f} over the rail", fs=9.5)
        if wb > 0.5:
            ax.text(W + lug + 4, wb - 2, f"bottom edge {wb:.0f} up here\n(sits over the tray)", ha="left", va="top", fontsize=9, color="#333")
    elif lug:
        lh = mm(p["lug"]["h"]) - 1
        ax.add_patch(Rectangle((W, 0), lug, lh, fc=PLATE, ec=INK, lw=2, zorder=2))
        ax.plot([W, W], [1, lh - 1], color=PLATE, lw=3, zorder=3)
        ax.text(W + lug / 2, lh / 2, "foot", ha="center", va="center", fontsize=11, zorder=5)
        dim_h(ax, W, W + lug, lh + 10, f"{lug:.0f} (cut to reach the rail)")
        dim_v(ax, 0, lh, W + lug + 14, f"{lh:.0f}", side=1)
        cz = mm(d["rail"]["in_z"] - p["lug"]["cleat"][0] - (p["lug"]["cleat"][1] - p["lug"]["cleat"][0]) / 2)
        for cy in (lh * 0.28, lh * 0.76):
            ax.add_patch(Circle((U(cz), cy + 1), 4.5, fc="white", ec=INK, lw=1.5, zorder=6))
        ax.text(U(cz), -12, "2 x M8 to the\nupright angle", ha="center", va="top", fontsize=9.5)
    # the beam behind or in front of the plate
    if p["beam"] == "member":
        fr = d["front"]
        bt, bb = mm(fr["top"] - d["frame"]["O_Y"]), mm(fr["bottom"] - d["frame"]["O_Y"])
        ax.add_patch(Rectangle((-25, V(bb)), W + 50, bt - bb, fc=RAILC, ec=INK, lw=1, alpha=0.30, zorder=1, ls="--"))
        ax.text(W + 27, V((bt + bb) / 2), "front cross\nmember", ha="left", va="center", fontsize=11, color="#333")
    elif p["beam"]:
        bt, bb = mm(d["btop"] - d["frame"]["O_Y"]), mm(d["btop"] - d["beam"] - d["frame"]["O_Y"])
        ax.add_patch(Rectangle((-25, V(bb)), W + 50, bt - bb, fc=BEAMC, ec=INK, lw=1, alpha=0.35, zorder=1, ls="--"))
        ax.text(W + 27, V((bt + bb) / 2), f"beam {p['beam']}", ha="left", va="center", fontsize=11, color="#1d4f86")
    cy_, cz_ = mm(p["centre"][0]), mm(p["centre"][1])
    ax.plot([U(cz_) - 12, U(cz_) + 12], [V(cy_), V(cy_)], color=RED, lw=1.5, zorder=7)
    ax.plot([U(cz_), U(cz_)], [V(cy_) - 12, V(cy_) + 12], color=RED, lw=1.5, zorder=7)
    rows = []
    for n, h in p["holes"].items():
        hy, hz = mm(h["at"][0]), mm(h["at"][1])
        r = mm(h["hole_r"]) + 0.6
        ax.add_patch(Circle((U(hz), V(hy)), r, fc="white", ec=INK, lw=1.8, zorder=6))
        ax.plot([U(hz) - r - 3, U(hz) + r + 3], [V(hy), V(hy)], color=INK, lw=0.7, zorder=7)
        ax.plot([U(hz), U(hz)], [V(hy) - r - 3, V(hy) + r + 3], color=INK, lw=0.7, zorder=7)
        nm = hole_name(n)
        left = hz - cz_ < -15                              # label on the side away from the shaft, clear of the opening
        ax.text(U(hz) + (-(r + 4) if left else r + 4), V(hy) + r + 2, nm, fontsize=12, weight="bold", zorder=8, ha="right" if left else "left")
        rows.append((nm, U(hz), V(hy), hz - cz_, hy - cy_))
    brows = []
    if p["lap_spots"]:
        ly = mm(p["lap_y"])
        for i, zq in enumerate(sorted(mm(q) for q in p["lap_spots"])):
            ax.add_patch(Circle((U(zq), V(ly)), 5.5, fc="white", ec="#1d4f86", lw=1.8, zorder=6))
            ax.text(U(zq), V(ly) - 9, f"b{i + 1}", fontsize=10.5, color="#1d4f86", ha="center", va="top", zorder=8)
            brows.append((f"b{i + 1}", U(zq), V(ly)))
    # overall sizes
    dim_h(ax, 0, W + (lug if wing else 0), -32 if not wing else -44, f"{W + (lug if wing else 0):.0f}")
    which = "OUTPUT" if abs(cy_) < 1 and abs(cz_) < 1 else "MOTOR"
    out = U(cz_) < 20                                      # shaft centre is off the plate (plate E)
    dim_v(ax, 0, H, U(cz_) - 75 if out else -30, f"{H:.0f}")
    # the shaft opening
    r_in = mm(p["r_in"])
    if p.get("slot"):
        ax.text(4, V(cy_) + 20, f"U cut {2 * r_in:.0f} wide,\nround end R{r_in:.0f}", fontsize=10.5, color=RED, zorder=8)
        ax.text(U(cz_) + 14, V(cy_) - 6, f"{which}\nshaft", fontsize=9.5, color=RED, zorder=8, va="top")
        dim_v(ax, 0, V(cy_ - r_in), W * 0.80, f"{V(cy_ - r_in):.0f}", col=RED)
        dim_v(ax, V(cy_ + r_in), H, W * 0.80, f"{H - V(cy_ + r_in):.0f}", col=RED)
        ax.annotate("open this side\n(passenger side)", (0, V(cy_) - 30), (-70, V(cy_) - 30), fontsize=11, color=RED, ha="center", va="center",
                    arrowprops=dict(arrowstyle="->", color=RED))
    else:
        ax.text(U(cz_), V(cy_) - 16, f"{which} shaft centre\ninside curve about R{r_in:.0f}", fontsize=10.5, color=RED, zorder=8, ha="center", va="top")
    ax.set_aspect("equal")
    pad = 80
    ax.set_xlim(min(-pad - 20, U(cz_) - 110), W + lug + pad)
    ax.set_ylim(-pad, H + pad * 0.5)
    ax.set_xticks(range(0, int(W + lug) + 1, 20))
    ax.set_yticks(range(0, int(H) + 1, 20))
    ax.grid(True, color="#d0d0d0", lw=0.6, zorder=0)
    ax.tick_params(labelsize=9)
    ax.set_xlabel("mm from the left edge", fontsize=10)
    ax.set_ylabel("mm up from the bottom edge", fontsize=10)
    for s in ax.spines.values():
        s.set_visible(False)
    # the table
    tx, ty = 0.645, 0.86
    where = wrap(WHERE["E_wing"] if wing else WHERE[key] if not (key == "F" and d.get("front")) else
                 "Picks up holes 1 and 7 on the gearbox's front face.\nBolts flat to the back face of the chassis cross member at the front of the bay. There is no beam C: the bay is too short for one.", 52)
    fig.text(tx, ty, where, fontsize=12, va="top", color=INK)
    ty -= 0.03 + 0.019 * (where.count("\n") + 1)
    fig.text(tx, ty, "Holes for the motor's own bolts", fontsize=13, weight="bold")
    ty -= 0.03
    fig.text(tx, ty, f"{'hole':<8}{'from left':>10}{'up from':>10}{'from shaft centre':>22}", fontsize=11, family="monospace")
    ty -= 0.02
    fig.text(tx, ty, f"{'':<8}{'edge':>10}{'bottom':>10}{'across':>12}{'up':>10}", fontsize=11, family="monospace")
    for nm, u, v, dz, dy in rows:
        ty -= 0.026
        side = "R" if dz > 0 else "L"
        fig.text(tx, ty, f"{nm:<8}{u:>10.0f}{v:>10.0f}{abs(dz):>10.0f} {side}{dy:>10.0f}", fontsize=12, family="monospace")
    ty -= 0.03
    fig.text(tx, ty, f"Red cross = {which} shaft centre: {U(cz_):.0f} from the left edge, {V(cy_):.0f} up.\nR / L = right or left of the shaft centre as drawn.", fontsize=11, va="top")
    ty -= 0.06
    fig.text(tx, ty, wrap("Bolt size: " + BOLT[key]), fontsize=11, va="top")
    if brows:
        ty -= 0.075
        fig.text(tx, ty, "Holes to the front cross member (M10, drill 11)" if p["beam"] == "member" else f"Holes to beam {p['beam']} (M10, drill 11)", fontsize=13, weight="bold", color="#1d4f86")
        ty -= 0.03
        fig.text(tx, ty, f"{'hole':<8}{'from left':>10}{'up from':>10}", fontsize=11, family="monospace")
        for nm, u, v in brows:
            ty -= 0.026
            fig.text(tx, ty, f"{nm:<8}{u:>10.0f}{v:>10.0f}", fontsize=12, family="monospace")
        ty -= 0.035
        note = {"back": (f"Beam {p['beam']} sits BEHIND this plate, {mm(d['packer']):.0f} mm packer on each bolt between plate and beam.\nBolts go right through beam, packer and plate, nut on the plate."
                         if (d.get("packer") or 0) > 0.002 else
                         f"Beam {p['beam']} sits BEHIND this plate, hard against it, no packers.\nBolts go right through the beam and the plate, nut on the plate."),
                "front": f"Beam {p['beam']} sits IN FRONT of this plate, hard against it.\nBolts go right through the beam and the plate, nut behind the plate.",
                "tapped": f"Beam {p['beam']} sits IN FRONT of this plate, hard against it.\nBolts go right through the beam and the plate, nut behind the plate.",
                "member": "The front cross member sits IN FRONT of this plate, hard against it." + (f"\nBolts go right through the plate and the member (about {mm(d['front']['bolt_len']):.0f} long), head behind the plate, nut on the member's front face." if d.get("front") else "")}[p["lap"]]
        fig.text(tx, ty, wrap(note), fontsize=11, va="top")
        ty -= 0.075
    if grows:
        ty -= 0.075
        fig.text(tx, ty, "Holes to the gusseted angle bracket (M12, drill 13)", fontsize=13, weight="bold", color="#8a5a00")
        ty -= 0.03
        fig.text(tx, ty, f"{'hole':<8}{'from left':>10}{'up from':>10}", fontsize=11, family="monospace")
        for nm, u, v in grows:
            ty -= 0.026
            fig.text(tx, ty, f"{nm:<8}{u:>10.0f}{v:>10.0f}", fontsize=12, family="monospace")
        ty -= 0.035
        gl, gw, gt = mm(wing["leg"]), mm(wing["width"]), mm(wing["thick"])
        fwd = wing.get("foot_dir", "front") == "front"
        fx = sorted(mm(abs(x_ - wing.get("upright_x", p["x_out"]))) for x_ in wing["foot_x"])
        fig.text(tx, ty, wrap(
            f"Bracket drawn as the bought galvanised one with a welded gusset: {gl:.0f} x {gl:.0f} legs, {gw:.0f} wide, {gt:.0f} thick, two M12 holes in each leg. "
            "CHECK yours is that size. Better still, clamp the bracket to the plate and drill through its own holes.\n"
            f"The foot lies along the top of the driver's rail, on the battery tray (drawn {mm(wing['tray']):.0f} thick, a guess), pointing to the {'FRONT' if fwd else 'BACK, over the end of beam A'}. "
            f"The upright stands flat against the {'FRONT' if fwd else 'BACK'} of this plate. Two M12 through upright and plate, nut {'behind' if fwd else 'in front of'} the plate.\n"
            f"Foot: two M12 down through the tray into the rail top, {fx[0]:.0f} and {fx[1]:.0f} {'in front of' if fwd else 'behind'} the plate. "
            + (f"Its end stops about {mm(wing['to_cross']):.0f} short of the front cross member. " if fwd else "")
            + "Use rivnuts, or bolts right through the rail: rail wall not measured.\n"
            + f"Beam {'C' if fwd else 'A'}'s two L bracket bolts go sideways through the same bit of rail"
            + (f", {' and '.join(f'{v:.0f}' for v in wing.get('cleat_gaps', []))} mm from the foot bolts, centre to centre. " if wing.get("cleat_gaps") else ". ")
            + "Drill the foot holes first, then set the L bracket holes to miss them.", 60), fontsize=10.5, va="top")
        ty -= 0.26
    if key == "F":
        sp = [ln for ln in d["log"] if ln.startswith("plate F hole")]
        ty -= 0.03
        fig.text(tx, ty, "Between the gearbox and the plate:\n" + "\n".join(
            f"  {NAMES[ln.split()[3].rstrip(':')]}: {spacer_text(ln.split('spacer ')[1].replace(' long', ''))}" for ln in sp), fontsize=12, va="top")
        ty -= 0.09
        fig.text(tx, ty, wrap("The U cut clears the raised ring round the output shaft (about 51 radius on the scan). Check with a straight edge across the ring and hole 1 before you cut. "
             "Keep it open to the side only.\n"
             + ("Only 14 mm behind the plate at b1 and b2: bolt head only, so fit those bolts before the plate goes on the gearbox."
                + (f" The ring passes about {mm(d['front']['ring_over']):.0f} mm over the cross member's top." if d["front"].get("ring_over") is not None else "")
                if d.get("front") else "Behind the plate there is about 14 mm to the gearbox at b1 and b2: room for an M10 nut, no more.")), fontsize=11, va="top")
    if key == "P":
        ty -= 0.03
        fig.text(tx, ty, wrap("Open on the right as drawn: the motor bolts onto the gearbox there. Cut the inside edge to clear the motor by a few mm, using the card template.\n"
                              + ("P3 and P4 sit in front of beam A. Their bolt heads end up in the 10 mm gap between the plate and the beam, so fit and tighten those two before the beam goes on."
                                 if not d["beams"]["A"].get("pockets") else
                                 "P3 and P4 sit in front of beam A, so their heads go INTO the beam: drill a "
                                 + f"{mm(d['beams']['A']['pockets'][0]['d']):.0f} mm hole in the beam's front wall for each, "
                                 + " and ".join(f"{mm(q['from_left_end']):.0f}" for q in sorted(d["beams"]["A"]["pockets"], key=lambda q: q["from_left_end"]))
                                 + f" from the driver's end, {mm(d['beams']['A']['pockets'][0]['down']):.0f} down from the top (mark them through the plate). "
                                 "Front wall only. Fit and tighten P3 and P4 before the beam goes on. About "
                                 + f"{mm(min(q['metal'] for q in d['beams']['A']['pockets'])):.0f} mm of wall is left to the nearest beam bolt hole. "
                                 "Or use countersunk screws in P3 and P4 and skip the holes, if the thread turns out to be M8.")), fontsize=11, va="top")
    if key == "E" and not wing:
        ty -= 0.05
        fig.text(tx, ty, "The plate and its foot are one piece, cut from\nthe 200 bar. The ears are set back about 77 mm\nbehind the gearbox's front face. The plate sits\nagainst the front of the ears. An upright piece of\n40 x 40 x 4 angle, 100 long, joins the foot to the\ninside face of the rail (bolted sideways).", fontsize=11, va="top")
    if key == "M":
        ty -= 0.03
        fig.text(tx, ty, "Two of the end bell's ten holes (the outer corner\nears) are left empty so the plate fits the bar and\nstays clear of the rear shaft.", fontsize=11, va="top")
    return fig


def front_sheet(d):
    """all four plates where they sit, seen from the front looking back"""
    fig = sheet("Layout from the front, looking back", "Driver's side on the right. Heights are from the TOP of the chassis rails. Sizes in mm.")
    ax = fig.add_axes([0.04, 0.06, 0.92, 0.84])
    oy = d["frame"]["O_Y"]
    rt = mm(d["btop"] - oy)                                # rail top, in the plates' frame
    Y = lambda y: y - rt                                   # noqa: E731  height above the rail tops
    rz, rw = mm(d["rail"]["z"]), mm(d["rail"]["w"])
    for sg in (-1, 1):
        ax.add_patch(Rectangle((sg * rz - rw / 2, -60), rw, 60, fc=RAILC, ec=INK, zorder=3))
    ax.add_patch(Rectangle((-mm(d["beam_len"]) / 2, -mm(d["beam"])), mm(d["beam_len"]), mm(d["beam"]), fc=BEAMC, ec=INK, alpha=0.55, zorder=2))
    ax.text(-rz + rw, -62, "beams " + ", ".join(sorted(d["beams"])) + " (50 x 50 SHS)" + (" and the front cross member" if d.get("front") else "") + ": tops level with the rail tops", fontsize=11, ha="left", va="center", zorder=6)
    cols = {"P": "#f2a93b", "F": "#e4572e", "E": "#3b8f5a", "M": "#7a5cc7"}
    for k, p in d["plates"].items():
        out, hole = outline_of(p)
        ax.add_patch(Polygon([(z, Y(y)) for z, y in out], closed=True, fc=cols[k], ec=INK, lw=1.6, alpha=0.45, zorder=4))
        if hole:
            ax.add_patch(Polygon([(z, Y(y)) for z, y in hole], closed=True, fc="white", ec=INK, lw=1.2, alpha=0.8, zorder=5))
        for n, h in p["holes"].items():
            ax.add_patch(Circle((mm(h["at"][1]), Y(mm(h["at"][0]))), 4.5, fc="white", ec=INK, lw=1.2, zorder=7))
        y0, y1, z0, z1 = (mm(v) for v in p["box"])
        lab = {"P": (z0 - 8, Y(y1) - 20, "right"), "F": (z0 + 30, Y(y1) + 14, "left"), "E": (z1 + 10, Y(y1) - 10, "left"), "M": (z1 + 10, Y(y1) + 12, "left")}[k]
        ax.text(lab[0], lab[1], f"plate {k}", fontsize=14, weight="bold", color=cols[k], ha=lab[2], zorder=9)
        if p.get("wing"):
            w_ = p["wing"]
            zo, zc_ = abs(mm(w_["z_out"])), abs(mm(w_["holes"][0][1]))
            ax.add_patch(Rectangle((z1, Y(mm(w_["y0"] - oy))), zo - z1, mm(w_["y1"] - w_["y0"]), fc=cols[k], ec=INK, lw=1.6, alpha=0.45, zorder=4))
            gw_, gl_, tr_ = mm(w_["width"]), mm(w_["leg"]), mm(w_["tray"])
            ax.add_patch(Rectangle((zc_ - gw_ / 2, tr_), gw_, gl_, fc="none", ec="#8a5a00", lw=1.8, ls="--", zorder=8))
            for hy_, _hz in w_["holes"]:
                ax.add_patch(Circle((zc_, Y(mm(hy_ - oy))), 6, fc="white", ec="#8a5a00", lw=1.4, zorder=9))
            ax.text(zc_ + gw_ / 2, Y(mm(w_["y1"] - oy)) + 8, "gusseted angle bracket\non the rail top", fontsize=10.5, color="#8a5a00", ha="right", va="bottom", zorder=9)
        elif p.get("lug"):
            ax.add_patch(Rectangle((z1, 1), mm(d["rail"]["in_z"]) - z1, mm(p["lug"]["h"]) - 1, fc=cols[k], ec=INK, lw=1.6, alpha=0.45, zorder=4))
    # shafts
    my, mz = mm(d["motor_axis"][1] - oy), -mm(d["motor_axis"][2])
    for (z, y, t) in ((0, 0, "OUTPUT shaft"), (mz, my, "MOTOR shaft")):
        ax.plot([z - 16, z + 16], [Y(y), Y(y)], color=RED, lw=1.8, zorder=8)
        ax.plot([z, z], [Y(y) - 16, Y(y) + 16], color=RED, lw=1.8, zorder=8)
    ax.text(-20, Y(0) + 5, "OUT", fontsize=10.5, color=RED, ha="right", va="bottom", zorder=9)
    ax.text(mz - 20, Y(my) + 5, "MOTOR", fontsize=10.5, color=RED, ha="right", va="bottom", zorder=9)
    ax.plot([0, mz], [Y(0), Y(my)], color=RED, lw=1, ls="--", zorder=8)
    # sizes
    ax.plot([-rz + 70, 0], [Y(0), Y(0)], color=RED, lw=0.7, ls=":", zorder=8)
    dim_v(ax, 0, Y(0), -rz + 80, f"{Y(0):.0f}\noutput centre\nabove the rail tops", rot=0)
    ax.plot([mz, rz + 95], [Y(my), Y(my)], color=RED, lw=0.7, ls=":", zorder=8)
    dim_v(ax, 0, Y(my), rz + 85, f"{Y(my):.0f}\nmotor centre\nabove the\nrail tops", side=1, rot=0)
    top = max(Y(mm(p["box"][1])) for p in d["plates"].values())
    dim_h(ax, 0, mz, top + 30, f"{mz:.0f}  motor shaft towards the driver's side")
    dim_h(ax, -rz + rw / 2, 0, -105, f"{rz - rw / 2:.0f}  rail to the centre line (half of the gap you measured)")
    dim_h(ax, 0, rz - rw / 2, -105, f"{rz - rw / 2:.0f}")
    ax.axvline(0, color="#888", lw=0.8, ls="-.", zorder=1)
    ax.text(-4, top + 95, "vehicle centre line\n(in line with the diff)", fontsize=10, color="#555", va="top", ha="right")
    ax.text(-rz, -72, "PASSENGER SIDE\nrail top free", fontsize=11, ha="center", va="top", weight="bold")
    ax.text(rz, -72, "DRIVER'S SIDE\nbattery tray on the rail", fontsize=11, ha="center", va="top", weight="bold")
    ax.text(-rz + 40, -135, f"Red crosses: output shaft (OUT) and motor shaft, {math.hypot(mz, my):.0f} apart, motor turned up {d['fit']['roll']:g} deg round the output.\nPlate bottoms are level with the bottom of the beams, except plate E, which stops at the rail tops.\nHoles 1 and 7 on plate F sit level with each other, 146 apart. That sets the turn of the motor.\n"
            "Plates P and F are at the gearbox (front of the motor), plate M at the motor's tail, plate E at the gearbox's motor end.", fontsize=11, va="top")
    ax.set_aspect("equal")
    ax.set_xlim(-rz - 90, rz + 200)
    ax.set_ylim(-200, top + 110)
    ax.axis("off")
    return fig


def _kink_note(bow):
    """one line on which cross members are drawn kinked; bow = (back, front) in metres"""
    if not any(bow):
        return []
    out_ = mm(max(abs(b_) for b_ in bow))
    if all(bow):
        return [f"rails. The members are drawn kinked {out_:.0f} out in the middle."]
    which = "back" if bow[0] else "front"
    return [f"rails. The {which} member is drawn kinked {out_:.0f} out in the middle."]


def _span_notes(span, tf_, tb_, bo_, gp_, short_, side_):
    """The lines under FRONT TO BACK on the layout sheet: either the two tight spots (a bay the mount only just
    fits), or how much is spare and which end the model has it at."""
    tight = [(n_, t_) for n_, t_ in (("front", tf_), ("back", tb_)) if t_ and t_[0] < 0.003]
    if len(tight) == 2:
        return [f"Tightest spots, each within about {max(1, round(abs(mm(min(tf_[0], tb_[0])))))} mm in the model:",
                f"front: {short_(tf_[1])}, {side_(tf_[2])}.", f"back: {short_(tb_[1])}, {side_(tb_[2])}.",
                "Try both before you drill the rails."]
    out = [f"So about {gp_ - bo_:.0f} is spare."]
    if not tight and span.get("steel") and span.get("gap"):
        # room to work at each end, measured at the rails where a bent member is closest
        back, front = mm(span["steel"][0] - span["gap"][0]), mm(span["gap"][1] - span["steel"][1])
        out += [f"Room at the rails: {back:.0f} behind plate M and", f"{front:.0f} in front of beam C.",
                f"Closest bolts: {short_(tb_[1])}, {mm(tb_[0]):.0f} from the back", f"member; {short_(tf_[1])}, {mm(tf_[0]):.0f} from the front one.",
                "The cross members are off the scan (good to 20),", "so check both gaps when you hang the motor."]
    if tight:
        n_, t_ = tight[0]
        other = "front of beam C" if n_ == "back" else "back of plate M"
        out += [f"In the model the motor sits hard at the {n_}", f"member ({short_(t_[1])}, {side_(t_[2])})",
                f"and the spare is all at the {other}.", "The shafts set where it really sits: check that",
                "end first when you hang the motor."]
    return out


def plan_sheet(d):
    """from above: beams, plates and brackets. Up the sheet = towards the back of the vehicle"""
    fig = sheet("Layout from above", "Back of the vehicle is at the top, driver's side on the right. Lengths along the vehicle are measured from the gearbox's FRONT face. Sizes in mm.")
    ax = fig.add_axes([0.04, 0.05, 0.60, 0.85])
    xf = d["fit"]["x_face"]
    S = lambda x: mm(xf - x)                               # noqa: E731  distance behind the gearbox's front face
    Zl = lambda z: -mm(z)                                  # noqa: E731  vehicle z -> across the sheet (driver right)
    rz, rw, bw = mm(d["rail"]["z"]), mm(d["rail"]["w"]), mm(d["beam"])
    lo, hi = -160, 560
    if (d.get("span") or {}).get("gap") and d.get("bay"):
        # a long bay: the sheet has to reach past the cross members at both ends
        ends_ = [S(c_[k_]) - mm(c_.get("bow") or 0) for c_ in d["bay"].values() for k_ in ("x0", "x1")]
        lo, hi = min(lo, min(ends_) - 70), max(hi, max(ends_) + 50)
    for sg in (-1, 1):
        ax.add_patch(Rectangle((sg * rz - rw / 2, lo), rw, hi - lo, fc=RAILC, ec=INK, zorder=2))
    # the motor, lightly
    mu = dict(gear=(0, 106.5), can=(146, 407.5, 98.5), bell=(407.5, 439.5, 104.5))
    mz = -mm(d["motor_axis"][2])
    ax.add_patch(Rectangle((-95, 0), mz + 95 + 100, mu["gear"][1], fc="#bdbdbd", ec="#777", alpha=0.5, zorder=1))
    ax.add_patch(Rectangle((mz - mu["can"][2], mu["can"][0]), 2 * mu["can"][2], mu["can"][1] - mu["can"][0], fc="#d6d6d6", ec="#777", alpha=0.6, zorder=1))
    ax.add_patch(Rectangle((mz - mu["bell"][2], mu["bell"][0]), 2 * mu["bell"][2], mu["bell"][1] - mu["bell"][0], fc="#c4c4c4", ec="#777", alpha=0.6, zorder=1))
    ax.text(mz, 280, "motor", fontsize=12, ha="center", color="#555", zorder=2)
    ax.text(60, 55, "gearbox", fontsize=12, ha="center", color="#555", zorder=2)
    ax.plot([0, 0], [lo, hi], color="#888", lw=0.8, ls="-.", zorder=1)
    # beams
    for k, b in d["beams"].items():
        s = S(b["xb"])
        ax.add_patch(Rectangle((-mm(d["beam_len"]) / 2, s - bw / 2), mm(d["beam_len"]), bw, fc=BEAMC, ec=INK, alpha=0.75, zorder=3))
        ax.text(rz - 62, s, f"beam {k}", fontsize=12, weight="bold", ha="center", va="center", zorder=6)
    # plates, edge on
    for k, p in d["plates"].items():
        s0, s1 = sorted((S(p["x_in"]), S(p["x_out"])))
        za, zb = sorted((Zl(p["z_lo"]), Zl(p["z_hi"])))
        ax.add_patch(Rectangle((za, s0), zb - za, s1 - s0, fc=PLATE, ec=INK, lw=1.5, zorder=5))
        ax.text((za + zb) / 2, s1 + 6 if k != "F" else s0 - 22, f"plate {k}", fontsize=11.5, weight="bold", ha="center", zorder=20,
                bbox=dict(fc="white", ec="none", alpha=0.75, pad=1.2))
        if p.get("wing"):
            w_ = p["wing"]
            ax.add_patch(Rectangle((zb, s0), abs(mm(w_["z_out"])) - zb, s1 - s0, fc=PLATE, ec=INK, lw=1.5, zorder=5))
            f0, f1 = sorted((S(w_["foot"][0]), S(w_["foot"][1])))
            g0, g1 = sorted((Zl(w_["z"][0]), Zl(w_["z"][1])))
            ax.add_patch(Rectangle((g0, f0), g1 - g0, f1 - f0, fc="#e9c46a", ec="#8a5a00", lw=1.5, alpha=0.9, zorder=6))
            for x_ in w_["foot_x"]:
                ax.add_patch(Circle(((g0 + g1) / 2, S(x_)), 6, fc="black", ec="black", zorder=7))
            ax.text((g0 + g1) / 2, (S(w_["foot_x"][0]) + S(w_["foot_x"][1])) / 2, "gusseted", fontsize=8, color="#5a3a00", ha="center", va="center", rotation=90, zorder=8)
        elif p.get("lug"):
            ax.add_patch(Rectangle((zb, s0), mm(d["rail"]["in_z"]) - zb, s1 - s0, fc=PLATE, ec=INK, lw=1.5, zorder=5))
    # passenger side brackets
    tee, strap = d.get("tee"), d.get("strap")
    for k, b in d["beams"].items():
        s = S(b["xb"])
        if b["ntee"]:
            tw, tl, th = mm(tee["width"]), mm(tee["head"]), mm(tee["height"])
            ax.add_patch(Rectangle((-rz - tw / 2, s - tl / 2), tw, tl, fc="#e9a94f", ec=INK, lw=1.5, zorder=6))
            ax.add_patch(Rectangle((-rz + tw / 2, s - tw / 2), th - tw, tw, fc="#e9a94f", ec=INK, lw=1.5, zorder=6))
            for e in (-1, 1):
                for h in tee["holes"]:
                    ax.add_patch(Circle((-rz, s + e * (tl / 2 - mm(h))), 6.5, fc=INK, ec=INK, zorder=7))
            for h in tee["holes"]:
                ax.add_patch(Circle((-rz - tw / 2 + th - mm(h), s), 6.5, fc=INK, ec=INK, zorder=7))
            if b.get("nick"):
                nx, nl = mm(b["nick"][0]), mm(b["nick"][1])
                z_end = -rz - tw / 2 + th
                ax.add_patch(Rectangle((z_end - nl, s - tw / 2), nl, nx, fc="white", ec=RED, lw=1.5, zorder=7))
                ax.annotate(f"cut this\ncorner off:\n{nx:.1f} x {nl:.0f}", (z_end - nl / 2, s - tw / 2 + nx / 2), (-rz + tw / 2 + 14, 48), fontsize=10, color=RED,
                            arrowprops=dict(arrowstyle="->", color=RED), zorder=9)
            ax.text(-rz - tw / 2 - 8, s + tl / 2 - 10, "T bracket\n(75 wide)", fontsize=10.5, ha="right", va="top")
            dim_h(ax, -rz + rw / 2, -rz - tw / 2 + th, s + 48, f"{th - tw / 2 - rw / 2:.0f} in from the rail")
        if b["nstrap"]:
            kw, kl = mm(strap["size"][0]), mm(strap["size"][1])
            z_end = -rz - mm(strap["holes"][0])
            trim = mm(b.get("strap_trim", 0))
            full_kl, kl = kl, kl - trim
            ax.add_patch(Rectangle((z_end, s - kw / 2), kl, kw, fc="#e9a94f", ec=INK, lw=1.5, zorder=6))
            if trim > 0.5:
                ax.add_patch(Rectangle((z_end + kl, s - kw / 2), trim, kw, fc="none", ec=RED, lw=1.2, ls="--", zorder=6))
                ax.text(z_end + kl + trim / 2, s, f"cut\n{trim:.0f} off", fontsize=9, color=RED, ha="center", va="center", zorder=9)
            used = [ln for ln in d["log"] if ln.startswith(f"beam {k}, right end")][0]
            bz = [float(v) for v in used.split("beam bolts at z ")[1].split(" (")[0].split(", ")]
            for i, h in enumerate(strap["holes"]):
                if mm(h) > kl:
                    continue                                # that hole went with the cut-off end
                on = i == 0 or any(abs(rz + mm(strap["holes"][0]) - mm(h) - abs(v)) < 1.5 for v in bz)   # hole 0 is the one into the rail
                ax.add_patch(Circle((z_end + mm(h), s), 6.5, fc=INK if on else "white", ec=INK, zorder=7))
            ax.text(-rz - 30, s - 4, "straight strap\n(50 wide)", fontsize=10.5, ha="right", va="center")
            if k == "B":
                dim_h(ax, -rz + rw / 2, z_end + kl, s + 34, f"{z_end + kl + rz - rw / 2:.0f} in from the rail")
        for i in range(b["ncleat"]):                       # driver's side L brackets
            f = (-1, 1)[i] if b["ncleat"] > 1 else 1
            ax.add_patch(Rectangle((rz - rw / 2 - 40, s + f * bw / 2 - (0 if f > 0 else 40)), 40, 40, fc="#4f7fd1", ec=INK, alpha=0.8, zorder=6))
    ax.text(40, lo - 38, "blue squares = L brackets, 40x40x4,\nbolted sideways through the rail"
            + (("\nyellow piece on the driver's rail = gusseted\nangle bracket for plate E, foot to the "
                + next(("front" if p_["wing"].get("foot_dir", "front") == "front" else "back") for p_ in d["plates"].values() if p_.get("wing")))
               if any(p_.get("wing") for p_ in d["plates"].values()) else ""),
            fontsize=10, va="center")
    ax.text(-rz - 140, lo - 38, "black dot = M12 bolt\nopen circle = hole left empty", fontsize=10, va="center")
    # sizes along the vehicle
    xs = {k: S(b["xb"]) for k, b in d["beams"].items()}
    xd = rz + 95
    ax.plot([xd - 12, xd + 12], [0, 0], color=INK, lw=1.2)
    ax.text(xd + 16, 0, "0 = gearbox\nfront face", fontsize=10, va="center")
    for k in [k_ for k_ in ("C", "A", "B") if k_ in xs]:
        ax.plot([rz + rw / 2, xd + 12], [xs[k], xs[k]], color=INK, lw=0.7, ls=":")
        ax.text(xd + 16, xs[k], f"{xs[k]:+.0f}  centre of {k}", fontsize=11, va="center")
    if "C" in xs:
        dim_v(ax, xs["C"], xs["A"], xd - 30, f"{xs['A'] - xs['C']:.0f}  C to A")
    dim_v(ax, xs["A"], xs["B"], xd - 30, f"{xs['B'] - xs['A']:.0f}  A to B")
    span = d.get("span") or {}
    if d.get("bay") and (d.get("front") or span.get("gap")):
        # the chassis cross members at the front and back of the bay
        cf, cr = d["bay"]["cross_front"], d["bay"]["cross_rear"]
        for c_, nm in ((cf, "front cross member"), (cr, "back cross member")):
            s0, s1 = sorted((S(c_["x0"]), S(c_["x1"])))
            if c_.get("bow") and c_.get("bow_half"):                 # a member that kinks out and back
                h_, db = mm(c_["bow_half"]), -mm(c_["bow"])
                zz = [-rz - rw / 2, -h_, 0, h_, rz + rw / 2]
                dd = [0, 0, db, 0, 0]
                ax.add_patch(Polygon([(z_, s0 + d_) for z_, d_ in zip(zz, dd)] + [(z_, s1 + d_) for z_, d_ in reversed(list(zip(zz, dd)))], closed=True, fc=RAILC, ec=INK, zorder=2))
            else:
                ax.add_patch(Rectangle((-rz - rw / 2, s0), 2 * rz + rw, s1 - s0, fc=RAILC, ec=INK, zorder=2))
            if d.get("front"):
                ax.text(-rz + rw / 2 + 60, (s0 + s1) / 2, nm, fontsize=10.5, color="white", ha="left", va="center", zorder=6)
            else:
                ax.text(-rz - rw / 2 - 8, (s0 + s1) / 2 + (14 if "back" in nm else -14), nm.replace(" cross", "\ncross"), fontsize=10, color="#333", ha="right", va="center", zorder=6)
        fb, rf = S(cf["x0"]), S(cr["x1"])                  # back face of the front member, front face of the back one
        if not d.get("front") and "B" in xs and "C" in xs:
            # room to get a tool in at each end, at the rails
            gb_, gc_ = rf - (xs["B"] + bw / 2), (xs["C"] - bw / 2) - fb
            if gb_ > 15:
                dim_v(ax, xs["B"] + bw / 2, rf, xd - 30, f"{gb_:.0f} clear behind beam B", rot=0, side=1)
            if gc_ > 15:
                dim_v(ax, fb, xs["C"] - bw / 2, xd - 30, f"{gc_:.0f} clear in front of beam C", rot=0, side=1)
        dim_v(ax, fb, rf, -rz - rw / 2 - 150, f"{rf - fb:.0f} between the cross members" + (" at the rails" if cf.get("bow") or cr.get("bow") else "") + " (your measurement)")
        if d.get("front"):
            dim_v(ax, fb, xs["A"], xd - 30, f"{xs['A'] - fb:.0f}  front member to A")
            dim_v(ax, S(d["plates"]["M"]["x_out"]), rf, 30, f"{rf - S(d['plates']['M']['x_out']):.0f}")
    # sizes across
    for k, p in d["plates"].items():
        za, zb = sorted((Zl(p["z_lo"]), Zl(p["z_hi"])))
        s1 = max(S(p["x_in"]), S(p["x_out"]))
        yv = {"P": s1 - 46, "M": s1 + 34, "E": s1 + 40, "F": min(S(p["x_in"]), S(p["x_out"])) - 62}[k]
        ax.plot([za, za], [s1, yv], color=INK, lw=0.6, ls=":", zorder=11)
        ax.plot([zb, zb], [s1, yv], color=INK, lw=0.6, ls=":", zorder=11)
        for zq in (za, zb):
            ax.text(zq, yv, f"{abs(zq):.0f} {'L' if zq < 0 else 'R'}", fontsize=9.5, ha="center", va="bottom" if k != "F" else "top",
                    bbox=dict(fc="white", ec="none", pad=0.6), zorder=12)
    dim_h(ax, -rz + rw / 2, rz - rw / 2, lo + 28, f"{2 * rz - rw:.0f} between the rails (your measurement). Beams 4 shorter: {2 * rz - rw - 4:.0f}.")
    ax.text(-rz, hi + 8, "PASSENGER SIDE", fontsize=11, weight="bold", ha="center")
    ax.text(rz, hi + 8, "DRIVER'S SIDE", fontsize=11, weight="bold", ha="center")
    if d.get("front"):
        ax.text(-8, lo + 52, "centre line =\noutput shaft", fontsize=10, color="#555", va="bottom", ha="right")
    elif span.get("gap"):
        ax.text(0, hi + 8, "centre line = output shaft", fontsize=10, color="#555", va="bottom", ha="center")
    else:
        ax.text(-8, hi - 30, "centre line =\noutput shaft", fontsize=10, color="#555", va="top", ha="right")
    ax.set_aspect("equal")
    ax.set_xlim(-rz - 150, rz + 260)
    ax.set_ylim(lo - 70, hi + 30)
    ax.axis("off")
    tx, ty = 0.665, 0.86
    lines = ["HOW TO SET IT OUT",
             "1. Hang the motor first. Output shaft on the vehicle's",
             "   centre line, in line with the diff. Output centre",
             f"   {mm(d['frame']['O_Y'] - d['btop']):.0f} above the rail tops.",
             f"2. Turn it up round the output shaft ({d['fit']['roll']:g} deg) until",
             "   holes 1 and 7 on the gearbox front are level.",
             "3. Bolt the plates to the motor, then offer each beam",
             "   up to its plate and mark the beam and rail holes.",
             "",
             "The numbers on the plates ('141 L' and so on) are how far",
             "each plate edge is to the left or right of the centre line.",
             "",
             "WHICH FACE OF WHICH BEAM",
             (f"A: plate P on its FRONT face, {mm(d['packer']):.0f} mm packers between." if (d.get("packer") or 0) > 0.002
              else "A: plate P hard on its FRONT face, no packers."),
             "B: plate M on its BACK face.",
             *(["F: no beam. It bolts to the back of the front",
                "   cross member."] if d.get("front") else ["C: plate F on its BACK face."]),
             ("E: no beam. A gusseted angle bracket holds it to the" if d["plates"]["E"].get("wing") else "E: no beam. Its foot goes to the driver's side rail."),
             *(["   top of the driver's side rail."] if d["plates"]["E"].get("wing") else []),
             "",
             "BEAM ENDS",
             "Driver's side L brackets: " + ", ".join(f"{k_} {b_['ncleat']}" for k_, b_ in sorted(d["beams"].items())) + ".",
             "A plate or a cross member is in the way of the rest.",
             "Passenger side: T bracket on A, strap on B," if "C" not in d["beams"] else "Passenger side: T bracket on A, straps on B and C,",
             "M12 in their own holes. Bolts through the beams go",
             "in from underneath, nuts on top.",
             *(["Cut the inner end off each strap where shown, so it",
                "stops short of the shafts on the centre line."] if any(b_.get("strap_trim") for b_ in d["beams"].values()) else []),
             "",
             "Where the motor sits along the vehicle depends on your",
             "shaft lengths. In the model the gearbox front face is",
             "471 behind... see the note below."]
    back = [ln for ln in d["log"] if "cross member at the back" in ln]
    lines[-3:] = ["Where the motor sits along the vehicle depends on your",
                  "shaft lengths. In the model, beam B's back face ends up",
                  "about 32 mm ahead of the back cross member." if back else ""]
    if d.get("front"):
        lines[-3:] = ["Plate F against the front cross member sets where the",
                      "motor sits along the vehicle. Check your shafts reach",
                      "before drilling the cross member."]
    if span.get("gap") and not d.get("front"):
        st_, bo_, gp_ = (mm(span[k_][1] - span[k_][0]) for k_ in ("steel", "bolts", "gap"))
        side_ = lambda z_: f"{abs(mm(z_)):.0f} to the {'driver' if z_ < 0 else 'passenger'}'s side"   # noqa: E731
        short_ = lambda w_: w_.replace(" bolt head", " bolt").replace("beam ", "")   # noqa: E731
        tf_, tb_ = (span.get("tight") or {}).get("front"), (span.get("tight") or {}).get("back")
        lines[-3:] = ["FRONT TO BACK",
                      f"Front of beam C to the back of plate M: {st_:.0f}. With the",
                      f"bolts at each end: {bo_:.0f}. You measured {gp_:.0f}" + (" at the" if any(span.get("bow", (0, 0))) else "."),
                      *_kink_note(span.get("bow", (0, 0))),
                      *_span_notes(span, tf_, tb_, bo_, gp_, short_, side_)]
    dy = min(0.026, 0.80 / len(lines))
    for ln in lines:
        fig.text(tx, ty, ln, fontsize=11.5, weight="bold" if ln.isupper() else "normal", family="DejaVu Sans")
        ty -= dy
    return fig


def shaft_rows(d):
    """The cut list's lines on the custom shafts: lengths and knuckle angles in the model, all on guessed diff heights."""
    sh = d.get("shafts") or {}
    if not sh.get("custom") or "len_rear" not in sh:
        return []
    return [("", ""),
            ("CUSTOM SHAFTS (for the shaft maker, measure on the vehicle first)", ""),
            ("Rear: gearbox knuckle to the rear diff input", f"about {mm(sh['len_rear']):.0f} between knuckle centres, {sh['ang_rear']:g} deg at the knuckles"),
            ("Front: gearbox knuckle to the front diff input", f"about {mm(sh['len_front']):.0f} between knuckle centres, {sh['ang_front']:g} deg at the knuckles"),
            ("Tube as drawn", f"{mm(sh['tube']):.0f} across; the rear one passes {mm(sh['shaft_gap']):.0f} from the motor can"),
            ("Where those numbers come from", "guessed diff input heights (rear off your photo, front a guess): not for ordering")]


def cut_sheet(d):
    fig = sheet("Cut list and bolts", "Lengths in mm. Beams are the gap you measured between the rails, less 4.")
    oy = d["frame"]["O_Y"]
    sp = {ln.split()[3].rstrip(":"): ln.split("spacer ")[1].replace(" long", "") for ln in d["log"] if ln.startswith("plate F hole")}
    P = d["plates"]
    size = lambda k: f"{mm(P[k]['box'][3] - P[k]['box'][2]):.0f} x {mm(P[k]['box'][1] - P[k]['box'][0]):.0f}"  # noqa: E731
    lug = mm(d["rail"]["in_z"]) - mm(P["E"]["box"][3])
    wing = P["E"].get("wing")
    rows = [("STEEL", ""),
            ("50 x 50 x 3 SHS, beams " + ", ".join(sorted(d["beams"])), f"{len(d['beams'])} off, {mm(d['beam_len']):.0f} long (gap between rails less 4)"),
            ("6 mm plate, 200 wide bar: plate P", size("P")),
            (("6 mm plate: plate E, out over the driver's rail, one piece",
              f"{abs(mm(wing['z_out'])) - mm(P['E']['box'][2]):.0f} x {mm(P['E']['box'][1] - P['E']['box'][0]):.0f} overall") if wing else
             ("6 mm plate: plate E with its foot, one piece", f"{mm(P['E']['box'][3] - P['E']['box'][2]) + lug:.0f} x {mm(P['E']['box'][1] - P['E']['box'][0]):.0f} overall (foot {lug:.0f} x {mm(P['E']['lug']['h']) - 1:.0f})")),
            ("6 mm plate: plate M", size("M")),
            ("6 mm plate: plate F", size("F") + f", U cut {2 * mm(d['plates']['F']['r_in']):.0f} wide"),
            ("40 x 40 x 4 angle, L brackets, driver's side", f"{sum(b['ncleat'] for b in d['beams'].values())} off, 46 long"),
            ((f"Gusseted angle bracket ({mm(wing['width']):.0f} wide), plate E to the driver's rail top", f"1 off, {mm(wing['leg']):.0f} x {mm(wing['leg']):.0f} legs, as bought (size to be checked)")
             if wing else ("40 x 40 x 4 angle, upright for plate E's foot", "1 off, 100 long")),
            ("Bowmac T bracket (75 wide), beam A passenger end", "1 off" + "".join(
                f", one stem corner cut back {mm(b['nick'][0]):.1f} x {mm(b['nick'][1]):.0f}" for b in d["beams"].values() if b.get("nick"))),
            ("Bowmac straight strap (50 wide), passenger end of beam " + " and ".join(k_ for k_, b_ in sorted(d["beams"].items()) if b_["nstrap"]),
             f"{sum(b_['nstrap'] for b_ in d['beams'].values())} off, as bought" if not any(b_.get("strap_trim") for b_ in d["beams"].values())
             else f"{sum(b_['nstrap'] for b_ in d['beams'].values())} off, {mm(max(b_.get('strap_trim', 0) for b_ in d['beams'].values())):.0f} cut off the inner end (keeps it clear of the shafts)"),
            ("", ""),
            ("PACKERS AND SPACERS", ""),
            (("Plate P to beam A", f"3 off, {mm(d['packer']):.0f} thick, on the beam bolts") if (d.get("packer") or 0) > 0.002 else
             ("Plate P to beam A", ("none: hard against the beam, two "
              + f"{mm(d['beams']['A']['pockets'][0]['d']):.0f} mm holes in the beam's front wall for the heads of P3 and P4") if d["beams"]["A"].get("pockets") else "none")),
            ("Plate F, hole 1", spacer_text(sp.get("E1", "0 mm"))),
            ("Plate F, hole 7", spacer_text(sp.get("B7", "0 mm"))),
            ("Crush tubes inside the beams (my suggestion)", "one on every bolt that goes through a beam, so the 3 mm wall does not squash"),
            ("", ""),
            ("BOLTS", ""),
            ("M10 8.8: plates to beams, L brackets" + ("" if wing else ", plate E's foot"), f"{d['bolts']['m10']} in the model"
             + (f", 3 of them about {mm(d['front']['bolt_len']):.0f} long (plate F through the front cross member)" if d.get("front") else "")),
            ("M12 8.8: in the Bowmac brackets" + (" (4 in plate E's gusseted one)" if wing else ""), f"{d['bolts']['m12']} in the model"),
            ("Motor's own holes: P 4, E 3, M 8, F 2", "thread sizes NOT measured: try a bolt in each"),
            ("", ""),
            ("HEIGHTS", ""),
            ("Beam tops", "level with the rail tops"),
            ("Output shaft centre", f"{mm(oy - d['btop']):.0f} above the rail tops"),
            ("Motor shaft centre", f"{mm(d['motor_axis'][1] - d['btop']):.0f} above the rail tops, {abs(mm(d['motor_axis'][2])):.0f} towards the driver's side"),
            ("Turn of the motor round the output shaft", f"{d['fit']['roll']:g} deg (holes 1 and 7 level)"),
            *shaft_rows(d),
            ("", ""),
            ("STILL GUESSED", ""),
            ("Rail wall thickness", "check it before tapping the rail top"),
            *([("Gusseted bracket size, battery tray thickness", "drawn as 181 x 181 x 50 x 5 and a 3 mm tray: check both")] if wing else []),
            (("Height of each diff input, and whether both point level" if (d.get("shafts") or {}).get("custom")
              else "Height of the diff input and the front shaft end"),
             "beam B only clears the rear shaft if the diff input is as high as your photo"),
            ("Thread sizes in the motor and gearbox", "try a bolt"),
            ("Whether the bracket at hole 7 is strong enough", "look at it on the motor")]
    ty = 0.87
    heads = sum(1 for a, b in rows if a and not b)
    dy = min(0.0255, (0.83 - 0.008 * heads) / len(rows))    # a long list closes up so the last block stays on the sheet
    fs = 12.5 if dy > 0.024 else 11.5
    for a, b in rows:
        if a and not b:
            ty -= 0.008
            fig.text(0.05, ty, a, fontsize=fs + 1.5, weight="bold")
        else:
            fig.text(0.06, ty, a, fontsize=fs)
            fig.text(0.47, ty, b, fontsize=fs)
        ty -= dy
    return fig


def main(src, out):
    d = json.load(open(src))
    os.makedirs(out, exist_ok=True)
    sheets = [("01-layout-from-above", plan_sheet(d)), ("02-layout-from-the-front", front_sheet(d))]
    sheets += [(f"0{3 + i}-plate-{k}", plate_sheet(d, k)) for i, k in enumerate(("P", "E", "M", "F"))]
    sheets.append(("07-cut-list", cut_sheet(d)))
    with PdfPages(os.path.join(out, "mount-sheets.pdf")) as pdf:
        for name, fig in sheets:
            fig.savefig(os.path.join(out, name + ".png"), dpi=110, facecolor="white")
            pdf.savefig(fig, facecolor="white")
            plt.close(fig)
            print("wrote", name)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
