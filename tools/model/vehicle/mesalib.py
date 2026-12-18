"""Draw a moulded panel from the squared scan, the way it was designed: smooth faces, walls between them, a rolled rim.

One panel = one straight-on view (a flat 'plane' unwrap: u, v across the view, r = height toward the eye).
  1. sample(): height map off the scan, the wanted colour only, left side averaged with the mirrored right side
  2. datum(): a low-order polynomial fitted (robustly) to one flat-ish face; the face is where the scan lies on it
  3. face(): that region's outline, tidied (convex hull or clean splines)
  4. outline(): the panel's own silhouette in this view
  5. compose(): datum on each face, an eased ramp across the strips between faces (walls)
  6. rim(): the band along the silhouette is measured in edge coordinates (distance in from the edge, position along it)
     and smoothed ALONG the edge only, so the roll is the same clean section all the way round
  7. mesh(): even mesh in the middle, a sweep along the rim, joined on shared points; skirt back to the measured edge depth
Nothing of the scan's lumps is kept, and the scan mesh itself is never used as geometry."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys, pickle; sys.path.insert(0, HERE)
import numpy as np, cv2, math
from scipy import ndimage as ndi
from scipy.spatial import Delaunay, cKDTree
from scipy.interpolate import RegularGridInterpolator
from matplotlib.path import Path
import shapely, shapely.geometry as sg
import trimesh
from run_skin import caster, sample, Param, is_red, is_dark, hsv, trace, clean_ring, resample
from skin import preview

E = lambda k: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
def straighten(poly, tol=0.006, min_len=0.12, step=0.01):
    """a drawn outline has straight runs: where the traced ring stays within tol of a chord at least min_len long,
    replace that stretch by the chord itself (corners and curves keep their traced points)"""
    p = np.asarray(poly, float); n = len(p)
    key = cv2.approxPolyDP(p.reshape(-1, 1, 2).astype(np.float32), tol, True)[:, 0, :].astype(float)
    ki = sorted(set(int(np.argmin(np.hypot(*(p - k).T))) for k in key))
    out = []
    for a, b in zip(ki, ki[1:] + [ki[0] + n]):
        A, B = p[a % n], p[b % n]; L = np.hypot(*(B - A))
        if L >= min_len:
            m = max(2, int(L / step)); out.append(A + (B - A) * np.linspace(0, 1, m, endpoint=False)[:, None])
        else: out.append(p[np.arange(a, b) % n])
    return np.vstack(out)
sm = lambda t: np.clip(t, 0, 1)**2 * (3 - 2 * np.clip(t, 0, 1))
VIEW = {  # name: (a = u axis, b = v axis, n = toward the eye)
    "top": ((1, 0, 0), (0, 0, 1), (0, 1, 0)),
    "right": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "front": ((0, 0, 1), (0, 1, 0), (1, 0, 0)),
    "rear": ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
    "under": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
}
_cloud = {}
def cloud(n=1500000, path=WORK+'/whole_sq.glb'):
    """points sprinkled over the squared scan with their colours (both sides: the mirror image is added)"""
    if path not in _cloud:
        c = caster(False, path); pts, fi = trimesh.sample.sample_surface(c.m, n, seed=2); col = c.colour(fi, pts)
        _cloud[path] = (np.vstack([pts, pts * [1, 1, -1]]), np.vstack([col, col]))
    return _cloud[path]

class Poly2:
    """polynomial r(u, v); 'absv' makes it a function of |v| (left = right), 'even' keeps only even powers of v"""
    def __init__(s, du, dv, even=False, absv=False, u0=0.0, v0=0.0, c=None, total=None):
        s.du, s.dv, s.even, s.absv, s.u0, s.v0, s.total = du, dv, even, absv, u0, v0, total
        s.terms = [(i, j) for i in range(du + 1) for j in range(dv + 1) if not (even and j % 2) and (total is None or i + j <= total)]
        s.c = None if c is None else np.asarray(c, float)
    def A(s, u, v):
        v = np.abs(v) if s.absv else v
        return np.stack([(u - s.u0)**i * (v - s.v0)**j for i, j in s.terms], -1)
    def fit(s, u, v, r, tol=0.006, iters=6):
        A = s.A(u, v); w = np.ones(len(r))
        for _ in range(iters):
            c, *_ = np.linalg.lstsq(A * w[:, None], r * w, rcond=None); e = np.abs(A @ c - r); w = (e < tol).astype(float)
            if w.sum() < len(s.terms) * 3: break
        s.c = c; return s
    def __call__(s, u, v): return s.A(np.asarray(u, float), np.asarray(v, float)) @ s.c
    def to_json(s): return dict(du=s.du, dv=s.dv, even=s.even, absv=s.absv, u0=s.u0, v0=s.v0, total=s.total, c=[float(x) for x in s.c])

class Panel:
    def __init__(s, name, view, us, vs, origin=(0, 0, 0), sym_v=None):
        s.name = name; a, b, n = (np.array(x, float) for x in (VIEW[view] if isinstance(view, str) else view)); s.view = view
        s.P = Param("plane", o=origin, a=a, b=b, n=n); s.us, s.vs = np.asarray(us), np.asarray(vs); s.px = s.us[1] - s.us[0]
        s.U, s.V = np.meshgrid(s.us, s.vs, indexing="ij"); s.G = np.c_[s.U.ravel(), s.V.ravel()]
        # a view whose v axis is the vehicle's z is left/right symmetric in v
        s.sym_v = (abs(b[2]) > 0.9 or abs(a[2]) > 0.9) if sym_v is None else sym_v
        s.sym_axis = 1 if abs(b[2]) > 0.9 else (0 if abs(a[2]) > 0.9 else None)
        s.faces = []; s.holes = []; s.extra_fn = []
    # ---------------------------------------------------------------- measuring
    def flip(s, A):
        if s.sym_axis is None: return A
        return A[:, ::-1] if s.sym_axis == 1 else A[::-1]
    def sample(s, want, far=3.0, peel=3, lr_tol=0.02):
        r, rgb, _, _, first = sample(caster(False), s.P, s.us, s.vs, far, want=want, peel=peel)
        rm, _, _, _, _ = sample(caster(True), s.P, s.us, s.vs, far, want=want, peel=peel)
        ok, okm = np.isfinite(r), np.isfinite(rm); both = ok & okm
        R = np.where(both & (np.abs(r - rm) < lr_tol), (r + rm) / 2, np.where(ok & ~okm, r, np.where(okm & ~ok, rm, np.nan)))
        seen = ok | okm
        if s.sym_axis is not None:
            with np.errstate(all='ignore'):
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore"); R = np.nanmean(np.stack([R, s.flip(R)]), 0)
            seen = seen | s.flip(seen)
        s.R, s.seen, s.first, s.rgb = R, seen, first, rgb
        d = np.abs(r - rm)[both] * 1000
        s.lr = (float(np.median(d)), float(np.percentile(d, 90))) if len(d) else None
        print(f"[{s.name}] sampled {R.shape}, wanted on {seen.mean()*100:.0f}% of the view, left/right differ median {s.lr[0]:.1f} mm, p90 {s.lr[1]:.1f}" if s.lr else f"[{s.name}] sampled {R.shape}")
        return s
    def colour_view(s, far=3.0):
        _, _, _, _, first = sample(caster(False), s.P, s.us, s.vs, far, want=None, peel=1); s.first_all = first; return first
    def datum(s, seed, du=2, dv=2, tol=0.007, even=False, absv=None, limit=None, connect=True, iters=3, total=None):
        """seed: bool mask of pixels surely on the face. returns (poly, member mask)"""
        absv = (s.sym_axis is not None and not even) if absv is None else absv
        vv = s.V if s.sym_axis != 0 else s.U; uu = s.U if s.sym_axis != 0 else s.V   # polynomial's 'v' is the symmetric axis
        g = seed & np.isfinite(s.R)
        v0 = 0.0 if even else (float(np.abs(vv[g]).mean()) if absv else float(vv[g].mean()))
        p = Poly2(du, dv, even, absv, u0=float(uu[g].mean()), v0=v0, total=total)
        p.fit(uu[g], vv[g], s.R[g], tol)
        for _ in range(iters):
            mem = np.isfinite(s.R) & (np.abs(s.R - p(uu, vv)) < tol)
            if limit is not None: mem &= limit
            if connect:
                lab, _ = ndi.label(mem | (seed & np.isfinite(s.R))); ids = np.unique(lab[g]); ids = ids[ids > 0]; mem = np.isin(lab, ids) & mem
            p.fit(uu[mem], vv[mem], s.R[mem], tol * 0.75)
        e = np.abs(s.R[mem] - p(uu[mem], vv[mem])) * 1000
        print(f"[{s.name}] datum: {mem.sum()*s.px**2*1e4:.0f} cm2, off the scan median {np.median(e):.1f} mm, p90 {np.percentile(e,90):.1f}")
        fn = lambda U, V, p=p: p(U if s.sym_axis != 0 else V, V if s.sym_axis != 0 else U)
        return fn, mem, p
    def tidy(s, mask, close=15, open_=9, fill=True, keep=1):
        m = mask.astype(np.uint8)
        if s.sym_axis is not None: m = m | s.flip(m)
        if open_: m = cv2.morphologyEx(m, cv2.MORPH_OPEN, E(open_))
        if close: m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, E(close))
        if fill: m = ndi.binary_fill_holes(m).astype(np.uint8)
        lab, nl = ndi.label(m)
        if nl > keep:
            sizes = ndi.sum(m, lab, range(1, nl + 1)); m = np.isin(lab, 1 + np.argsort(sizes)[-keep:])
        return m.astype(bool)
    def rings(s, mask, tol=0.004, s_mm=3.0, smooth=6, hole_min=800, holes=False):
        rr = trace(mask.astype(np.uint8), s.us, s.vs, smooth=smooth, eps=0.3, hole_min=hole_min, which="all")
        return [clean_ring(q['uv'], tol=tol, s_mm=s_mm)[0] for q in rr if q['outer'] or holes]
    def raster(s, poly): return Path(poly).contains_points(s.G).reshape(s.U.shape)
    def face(s, fn, mask, hull=False, **kw):
        """add a face: its datum function and its outline(s) from the (tidied) member mask"""
        clean = kw.pop('clean', None); m = s.tidy(mask, **kw)
        if clean:
            # a drawn face has a clean outline: round every corner and wobble to radius `clean`
            polys = []
            for q in s.rings(m):
                g = sg.Polygon(q).buffer(0).buffer(-clean, 32).buffer(2 * clean, 32).buffer(-clean, 32)
                for gg in (g.geoms if hasattr(g, 'geoms') else [g]):
                    if gg.area > 1e-3: polys.append(resample(np.array(gg.exterior.coords)[:-1], 0.004))
        elif hull:
            pts = np.c_[s.U[m], s.V[m]]; polys = [np.array(sg.MultiPoint(pts[::5]).convex_hull.exterior.coords)[:-1]]
        else: polys = s.rings(m)
        s.faces.append(dict(fn=fn, polys=polys)); return polys
    def outline(s, mask=None, close=31, open_=11, tol=0.004, s_mm=3.0, keep=1, straight=None):
        m = s.tidy(s.seen if mask is None else mask, close=close, open_=open_, keep=keep)
        s.polyU = max(s.rings(m, tol=tol, s_mm=s_mm), key=len)
        if straight: s.polyU = straighten(s.polyU, tol=straight)
        s.mU = s.raster(s.polyU); return s.polyU
    def hole(s, poly): s.holes.append(np.asarray(poly))
    # ---------------------------------------------------------------- drawing
    def compose(s, a=0.08, open_edge=None, crisp=0.0):
        """open_edge(ring points (n,2)) -> bool: stretches of the outline where the panel just stops (no rim).
        crisp: 0 = walls between faces are a soft S; 0.1-0.3 = a straight wall with a tight radius (that share of the
        wall's width) at its top and foot, for moulded steps that have a sharp edge the scan blurs"""
        px = s.px; masks = []
        taken = np.zeros(s.U.shape, bool)
        for f in s.faces:
            m = np.zeros(s.U.shape, bool)
            for p in f['polys']: m |= s.raster(p)
            m &= s.mU & ~taken; taken |= m; masks.append(m)
        s.fmask = masks
        # distances to the drawn outlines themselves (not to their pixels): pixel distances leave terraces in the walls
        def ring_dist(polys):
            pts = np.vstack([resample(np.asarray(q), 0.0006) for q in polys]); return cKDTree(pts).query(s.G)[0].reshape(s.U.shape)
        fd = [ring_dist(f['polys']) for f in s.faces]
        D = np.stack([np.where(m, 0.0, d) for m, d in zip(masks, fd)]); Pv = np.stack([f['fn'](s.U, s.V) for f in s.faces])
        if len(masks) > 1:
            o = np.argsort(D, 0)[:2]; d1 = np.take_along_axis(D, o[:1], 0)[0]; d2 = np.take_along_axis(D, o[1:2], 0)[0]
            p1 = np.take_along_axis(Pv, o[:1], 0)[0]; p2 = np.take_along_axis(Pv, o[1:2], 0)[0]
            t = d1 / np.maximum(d1 + d2, 1e-9); q = np.clip((t - a) / (1 - 2 * a), 0, 1); s.din = d1
            if crisp:
                e = crisp; m = 1 / (1 - e); g = np.where(q < e, m * q * q / (2 * e), np.where(q > 1 - e, 1 - m * (1 - q) ** 2 / (2 * e), m * (q - e / 2)))
            else: g = sm(q)
            s.Hd = p1 + (p2 - p1) * g
        else: s.Hd = Pv[0]; s.din = D[0]
        s.inside = np.max(np.stack([np.where(m, d, 0.0) for m, d in zip(masks, fd)]), 0)
        s.ring = resample(s.polyU, 0.006); s.open = np.zeros(len(s.ring), bool) if open_edge is None else open_edge(s.ring)
        # distance in from the edge, not counting the open stretches
        ext = s.mU.copy()
        if s.open.any():
            tr = cKDTree(s.ring); d, j = tr.query(s.G); near_open = s.open[j].reshape(s.U.shape) & ~s.mU
            ext |= near_open
        closed = resample(s.polyU, 0.0006); ck = cKDTree(s.ring).query(closed)[1]; closed = closed[~s.open[ck]] if s.open.any() else closed
        s.dOut = np.where(ext, cKDTree(closed).query(s.G)[0].reshape(s.U.shape), 0.0)
        s.H = s.Hd.copy(); return s
    def edge_depth(s, colour_ok, radius=0.03, pct=4, lo=None, hi=None, smooth=10):
        """how far back (along -n) the wanted colour goes at each point of the outline: the rim's bottom edge"""
        pts, col = cloud(); ok = colour_ok(col, pts)
        P = pts[ok]; a, b, n, o = s.P.a, s.P.b, s.P.n, s.P.o; uv = np.c_[(P - o) @ a, (P - o) @ b]; r = (P - o) @ n
        if lo is not None: k = (r > lo) & (r < hi); uv, r = uv[k], r[k]
        tree = cKDTree(uv); N = len(s.ring); out = np.full(N, np.nan)
        for i, p in enumerate(s.ring):
            idx = tree.query_ball_point(p, radius)
            if len(idx) > 12: out[i] = np.percentile(r[idx], pct)
        t = np.arange(N); g = np.isfinite(out); out = np.interp(t, t[g], out[g], period=N)
        k = np.hanning(2 * smooth + 1); k /= k.sum(); out = np.convolve(np.r_[out[-smooth:], out, out[:smooth]], k, 'valid')
        if s.sym_axis is not None:
            mir = s.ring * ([1, -1] if s.sym_axis == 1 else [-1, 1]); _, j = cKDTree(s.ring).query(mir); out = (out + out[j]) / 2
        s.rU = out; return out
    def rim(s, W=0.13, dstep=0.002, med=9, sig=4.0, blend=0.03, face_in=0.02, uniform=(), across=0.0, crisp=None, crisp_fit=(0.05, 0.09), fine=None, fine_med=5, fine_sig=2.0):
        # fine: function ring -> bool. Along those stretches the section changes quickly from one station to the next (a corner
        # where a high box meets a low guard), so it is smoothed along the edge only lightly (fine_med, fine_sig stations).
        # crisp: function ring -> bool. Along those stretches the panel does not roll over at its edge: it runs straight on
        # (the line through its own surface crisp_fit metres in from the edge) and stops in a sharp crease. The scan rounds
        # every crease off to its triangle size (2 to 5 cm); Sam's photos show which edges are really creases.
        """uniform: list of functions ring -> bool mask; along each such stretch the rim takes ONE section (the median), like an extrusion"""
        """the band within W of the edge: measured, smoothed along the edge only, blended into the faces"""
        N = len(s.ring); nd = int(W / dstep) + 1; rt = cKDTree(s.ring); _, jn = rt.query(s.G); jn = jn.reshape(s.U.shape)
        holes = np.zeros(s.U.shape, bool)
        for h in s.holes: holes |= s.raster(h)
        strip = s.mU & (s.dOut < W) & np.isfinite(s.R) & ~holes
        si = jn[strip]; di = np.clip(np.round(s.dOut[strip] / dstep).astype(int), 0, nd - 1)
        S_ = np.zeros((N, nd)); cnt = np.zeros((N, nd)); np.add.at(S_, (si, di), s.R[strip]); np.add.at(cnt, (si, di), 1)
        B = np.where(cnt > 0, S_ / np.maximum(cnt, 1), np.nan); idx = np.arange(N)
        for k in range(nd):
            g = np.isfinite(B[:, k])
            B[:, k] = np.interp(idx, idx[g], B[g, k], period=N) if g.sum() >= 10 else np.nan
        for k in range(nd):
            if not np.isfinite(B[:, k]).all(): B[:, k] = B[:, k - 1] if k else np.nanmean(B)
        B0 = B; B = ndi.median_filter(B0, size=(med, 1), mode='wrap'); B = ndi.gaussian_filter1d(B, sig, axis=0, mode='wrap')
        if fine is not None:
            Bf = ndi.gaussian_filter1d(ndi.median_filter(B0, size=(fine_med, 1), mode='wrap'), fine_sig, axis=0, mode='wrap')
            wf = ndi.gaussian_filter1d(fine(s.ring).astype(float), 4.0, mode='wrap')[:, None]; B = B * (1 - wf) + Bf * wf
        if s.sym_axis is not None:
            mir = s.ring * ([1, -1] if s.sym_axis == 1 else [-1, 1]); _, jm = rt.query(mir); B = (B + B[jm]) / 2
        B = ndi.median_filter(B, size=(1, 3), mode='nearest')
        if across:
            # the section across the band is a drawn curve, not the scan's ripples: smooth it in from the roll at the edge
            Bs = ndi.gaussian_filter1d(B, across / dstep, axis=1, mode='nearest'); wd = sm((np.arange(nd) * dstep - 0.010) / 0.016)[None, :]
            B = B * (1 - wd) + Bs * wd
        for fnu in uniform:
            mk = fnu(s.ring)
            if mk.sum() > 5:
                prof = np.median(B[mk], 0); wgt = ndi.gaussian_filter1d(mk.astype(float), 3.0, mode='wrap')[:, None]; B = B * (1 - wgt) + prof[None, :] * wgt
        if crisp is not None:
            mk = crisp(s.ring); ka, kb = int(crisp_fit[0] / dstep), int(crisp_fit[1] / dstep); dk = np.arange(nd) * dstep
            wgt = ndi.gaussian_filter1d(mk.astype(float), 2.0, mode='wrap')
            for i in np.where(wgt > 0.01)[0]:
                c1, c0 = np.polyfit(dk[ka:kb + 1], B[i, ka:kb + 1], 1); c1 = max(c1, 0.0)
                line = B[i, ka] + c1 * (dk[:ka] - dk[ka]); B[i, :ka] = B[i, :ka] * (1 - wgt[i]) + np.maximum(line, B[i, :ka]) * wgt[i]
        for k in range(int(0.010 / dstep), -1, -1): B[:, k] = np.minimum(B[:, k], B[:, k + 1])   # a rolled edge never climbs back at the very edge
        s.B = B
        dd = np.clip(s.dOut / dstep, 0, nd - 1); k0 = np.floor(dd).astype(int); k1 = np.minimum(k0 + 1, nd - 1); f = dd - k0
        Pq = s.G.reshape(s.U.shape + (2,)); a = s.ring[jn]; nx = s.ring[(jn + 1) % N]; pv = s.ring[(jn - 1) % N]
        def frac_on(p0, p1):
            v = p1 - p0; return ((Pq - p0) * v).sum(-1) / np.maximum((v**2).sum(-1), 1e-12)
        t1 = frac_on(a, nx); t0 = frac_on(pv, a)
        sf = np.where(t1 > 0, np.clip(t1, 0, 1), np.clip(t0, 0, 1) - 1.0)
        s0 = np.where(sf >= 0, jn, (jn - 1) % N); fs = np.where(sf >= 0, sf, sf + 1.0); s1 = (s0 + 1) % N
        Hr = (B[s0, k0] * (1 - f) + B[s0, k1] * f) * (1 - fs) + (B[s1, k0] * (1 - f) + B[s1, k1] * f) * fs
        w = sm((W - s.dOut) / blend) * sm(1 - s.inside / face_in)
        # no rim beside an open edge
        if s.open.any():
            dopen = cKDTree(s.ring[s.open]).query(s.G)[0].reshape(s.U.shape); w *= np.maximum(sm((dopen - 0.02) / 0.06), sm((dopen - s.dOut - 0.01) / 0.03))
        s.H = s.Hd * (1 - w) + Hr * w; return s
    def apron(s, want, y_lo, where=None, dmax=0.20, ystep=0.004, K=12, order=3, sig=8.0, flange=0.010, out=0.06):
        """the band that hangs below a top-view panel's edge (guard sides, nose face), drawn as ONE ribbon that carries on
        from the panel's own edge points: depth in from the plan outline, measured by level rays cast inward along the
        outline's normal, as a function of place along the edge and height. Each station is a low-order curve in height,
        the curve's numbers are smoothed along the edge. top view only (u = x, v = z, r = y)."""
        ring = s.ring; N = len(ring); tan = np.roll(ring, -1, 0) - np.roll(ring, 1, 0)
        tan = np.c_[ndi.gaussian_filter1d(tan[:, 0], 3.0, mode='wrap'), ndi.gaussian_filter1d(tan[:, 1], 3.0, mode='wrap')]
        nrm = np.c_[-tan[:, 1], tan[:, 0]]; nrm /= np.linalg.norm(nrm, axis=1)[:, None]
        if not Path(s.polyU).contains_point(ring[0] + 0.01 * nrm[0]): nrm = -nrm
        use = ~s.open if where is None else (~s.open & where(ring))
        ys = np.arange(float(np.nanmax(s.rU[use])) + 0.01, y_lo, -ystep); J = len(ys)
        I, Jg = np.meshgrid(np.arange(N), np.arange(J), indexing='ij')
        O = np.stack([ring[I, 0] - out * nrm[I, 0], ys[Jg], ring[I, 1] - out * nrm[I, 1]], -1).reshape(-1, 3)
        Dr = np.stack([nrm[I, 0], np.zeros(I.shape), nrm[I, 1]], -1).reshape(-1, 3)
        def cast(c):
            r = np.full(len(O), np.nan); live = np.arange(len(O)); start = np.zeros(len(O))
            for k in range(3):
                t, ti, x = c.cast(O[live] + start[live, None] * Dr[live], Dr[live]); hit = ti >= 0
                col = c.colour(ti, x); rr = start[live] + t; ok = hit & want(col, x) & (rr - out < dmax) & (rr - out > -0.055)
                r[live[ok]] = rr[ok] - out; go = hit & ~ok & (rr - out < dmax); live = live[go]; start[live] = rr[go] + 0.004
                if len(live) == 0: break
            return r.reshape(N, J)
        a = cast(caster(False)); b = cast(caster(True)); both = np.isfinite(a) & np.isfinite(b)
        Dm = np.where(both & (np.abs(a - b) < 0.03), (a + b) / 2, np.where(np.isfinite(a) & ~np.isfinite(b), a, np.where(np.isfinite(b) & ~np.isfinite(a), b, np.nan)))
        if s.sym_axis is not None:
            jm = cKDTree(ring).query(ring * [1, -1])[1]
            with np.errstate(all='ignore'):
                import warnings
                with warnings.catch_warnings(): warnings.simplefilter("ignore"); Dm = np.nanmean(np.stack([Dm, Dm[jm]]), 0)
        Dm[~use] = np.nan; s.apron_chart = Dm; s.apron_ys = ys; s.apron_n = nrm
        # lower edge: the lowest height still seen below the panel's own edge (gaps up to 3 cm bridged)
        yL = np.full(N, np.nan); gap = int(0.03 / ystep)
        for i in np.where(use)[0]:
            j0 = int(np.searchsorted(-ys, -s.rU[i])); seen = np.isfinite(Dm[i]); j = j0; miss = 0; last = None
            while j < J and miss <= gap:
                if seen[j]: last = j; miss = 0
                else: miss += 1
                j += 1
            if last is not None and ys[last] < s.rU[i] - 0.02: yL[i] = ys[last]
        s.apron_yL_raw = yL.copy(); return s
    def apron_draw(s, yL, order=3, sig=8.0, K=12, flange=0.010, med=15, flat=None):
        # flat: (N,) bool. At those stations the ribbon is a flat face: one straight line from the panel's edge to the
        # lower edge, fitted to the middle of what the scan shows (its rounded top and bottom left out)
        """yL: (N,) lower edge height per edge point (nan = no apron there), already tidied by the caller.
        The ribbon itself is built in mesh(), from the height where the top's rolled edge really ends."""
        s.apron_yL = np.asarray(yL, float); s.apron_kw = dict(order=order, sig=sig, K=K, flange=flange, med=med, flat=flat); return s
    def _apron_rows(s, top, order=3, sig=8.0, K=12, flange=0.010, med=15, flat=None):
        ring = s.ring; N = len(ring); Dm = s.apron_chart; ys = s.apron_ys; nrm = s.apron_n
        yL = np.minimum(s.apron_yL, top - 0.010); has = np.isfinite(yL); rU_keep = s.rU; s.rU = top
        C = np.full((N, order), np.nan)
        for i in np.where(has)[0]:
            t = s.rU[i] - ys; g = np.isfinite(Dm[i]) & (t > 0.004) & (ys >= yL[i] - 0.004)
            if g.sum() < order + 2: continue
            T = (t[g] / max(s.rU[i] - yL[i], 1e-3)); A = np.stack([T**k for k in range(1, order + 1)], 1); d = Dm[i, g]; w = np.ones(len(d))
            if flat is not None and flat[i]:
                mid = (T > 0.25) & (T < 0.85)
                if mid.sum() >= 3: C[i] = 0; C[i, 0] = np.median(d[mid] / T[mid]); continue
            for _ in range(5):
                c = np.linalg.lstsq(A * w[:, None], d * w, rcond=None)[0]; w = 1 / np.maximum(np.abs(A @ c - d) / 0.004, 1.0)
            C[i] = c
        idx = np.arange(N); runs = np.split(np.where(has)[0], np.where(np.diff(np.where(has)[0]) > 1)[0] + 1)
        for r_ in runs:
            for k in range(order):
                v = C[r_, k]; g = np.isfinite(v)
                if g.sum() < 3: C[r_, k] = 0; continue
                v = np.interp(np.arange(len(v)), np.where(g)[0], v[g]); v = ndi.median_filter(v, min(med, len(v) | 1), mode='nearest'); C[r_, k] = ndi.gaussian_filter1d(v, sig, mode='nearest')
        if s.sym_axis is not None:
            jm = cKDTree(ring).query(ring * [1, -1])[1]; ok2 = has & has[jm]; C[ok2] = (C[ok2] + C[jm][ok2]) / 2
        Tk = np.linspace(0, 1, K + 1)[1:]; ap = np.full((N, K + 1, 3), np.nan)
        for i in np.where(has)[0]:
            d = sum(C[i, k - 1] * Tk**k for k in range(1, order + 1)); d = np.maximum(d, -0.05); y = s.rU[i] - Tk * (s.rU[i] - yL[i])
            ap[i, :K, :2] = ring[i] + d[:, None] * nrm[i]; ap[i, :K, 2] = y
            ap[i, K, :2] = ring[i] + (d[-1] + flange) * nrm[i]; ap[i, K, 2] = y[-1]
        s.apron_rows = ap; s.apron_C = C
        # how the drawn ribbon sits on the scan
        e = []
        for i in np.where(has)[0]:
            t = (s.rU[i] - ys) / max(s.rU[i] - yL[i], 1e-3); g = np.isfinite(Dm[i]) & (t > 0) & (t <= 1)
            e.append(np.abs(sum(C[i, k - 1] * t[g]**k for k in range(1, order + 1)) - Dm[i, g]))
        e = np.concatenate(e) * 1000 if e else np.zeros(1)
        s.apron_stat = dict(median_mm=float(np.median(e)), w5=float((e < 5).mean() * 100), w10=float((e < 10).mean() * 100), w20=float((e < 20).mean() * 100))
        print(f"[{s.name}] apron drawn vs scan: median {np.median(e):.1f} mm, within 5 mm {(e<5).mean()*100:.0f}%, within 10 mm {(e<10).mean()*100:.0f}%, within 20 mm {(e<20).mean()*100:.0f}%")
        s.rU = rU_keep; return ap
    def relax(s, sig=0.012, keep_edge=0.03, steep=0.6, keep=None):   # keep: 0..1 map of places to leave exactly as drawn
        """take the small wrinkles out of the gently sloping parts (they come from the edge-distance field folding over
        itself in narrow strips); the roll at the very edge, walls between faces and hole edges are left as drawn"""
        holes = np.zeros(s.U.shape, bool)
        for h in s.holes: holes |= s.raster(h)
        M = (s.mU & ~holes).astype(float); k = sig / s.px
        Hs = ndi.gaussian_filter(np.where(M > 0, s.H, 0.0), k) / np.maximum(ndi.gaussian_filter(M, k), 1e-6)
        gu, gv = np.gradient(ndi.gaussian_filter(s.Hd, 3.0), s.px); slope = np.hypot(gu, gv)
        dh = ndi.distance_transform_edt(~holes) * s.px if holes.any() else np.full(s.U.shape, 9.0)
        w = sm((s.dOut - keep_edge) / 0.02) * (1 - sm((slope - steep) / steep)) * sm((dh - 0.012) / 0.015) * M
        if keep is not None: w = w * (1 - keep)
        s.H = s.H * (1 - w) + Hs * w; return s
    def add(s, fn): s.H = s.H + fn(s); return s
    def stats(s, label="drawn vs scan"):
        holes = np.zeros(s.U.shape, bool)
        for h in s.holes: holes |= s.raster(h)
        m = s.mU & np.isfinite(s.R) & ~holes; e = np.abs(s.H - s.R)[m] * 1000
        s.stat = dict(median=float(np.median(e)), in5=float((e < 5).mean() * 100), in10=float((e < 10).mean() * 100), in20=float((e < 20).mean() * 100), area=float(m.sum() * s.px**2))
        print(f"[{s.name}] {label}: median {s.stat['median']:.1f} mm, within 5 mm {s.stat['in5']:.0f}%, within 10 mm {s.stat['in10']:.0f}%, within 20 mm {s.stat['in20']:.0f}% over {s.stat['area']:.2f} m2")
        return s.stat
    # ---------------------------------------------------------------- meshing
    def to3d(s, uv, r): return s.P.o + np.outer(uv[:, 0], s.P.a) + np.outer(uv[:, 1], s.P.b) + np.outer(r, s.P.n)
    def mesh(s, step=0.008, W=0.085, M=24, lip_in=0.012, extra=(), blur=0.8, steep=0.012, skirt=True, line_step=None, line_clear=0.0):
        # extra: lines the triangles must follow (crests, creases). line_step: point spacing along them; line_clear: plain grid
        # points nearer than this to a line are left out, so no triangle straddles a crease and saws it into teeth
        H = ndi.gaussian_filter(np.where(np.isfinite(s.H), s.H, np.nanmean(s.H)), blur) if blur else s.H
        f = RegularGridInterpolator((s.us, s.vs), H, bounds_error=False, fill_value=None)
        ring = s.ring; N = len(ring)
        rU = getattr(s, 'rU', None)
        # the rim band's inner edge: a true inward offset of the outline (never crosses itself), not offset across open edges
        Upoly = sg.Polygon(s.polyU).buffer(0)
        ext = Upoly
        if s.open.any():
            idx = np.where(s.open)[0]; runs = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
            if len(runs) > 1 and runs[0][0] == 0 and runs[-1][-1] == N - 1: runs = [np.r_[runs[-1], runs[0]]] + runs[1:-1]
            for r_ in runs:
                if len(r_) > 1:      # a strip just outside the open stretch, so the offset does not come in across it
                    q = ring[r_]; tq = q[-1] - q[0]; nq = np.array([-tq[1], tq[0]]); nq /= np.linalg.norm(nq) + 1e-12
                    if ((q.mean(0) - ring.mean(0)) * nq).sum() < 0: nq = -nq
                    ext = ext.union(sg.Polygon(np.vstack([q, (q + nq * 2.5 * W)[::-1]])).buffer(0.002))
        Wt = W
        while True:
            inn = ext.buffer(-Wt, join_style=1).intersection(Upoly)
            if not inn.is_empty: break
            Wt *= 0.8
        if hasattr(inn, 'geoms'): inn = max(inn.geoms, key=lambda g: g.area)
        ic = np.array(inn.exterior.coords)
        for attempt in range(2):
            iline = sg.LineString(ic); Ltot = iline.length
            sp = np.array([iline.project(sg.Point(q)) for q in ring])
            dw = np.diff(np.r_[sp, sp[0]]); dw = (dw + Ltot / 2) % Ltot - Ltot / 2
            if np.median(dw) >= 0: break
            ic = ic[::-1]                      # run the inner curve the same way round as the outline
        k0 = int(np.argmin(sp)); order = np.r_[k0:N, 0:k0]
        dw = np.diff(sp[order]); dw = (dw + Ltot / 2) % Ltot - Ltot / 2
        su = sp[order[0]] + np.r_[0, np.cumsum(np.maximum(dw, 0))]; su = np.minimum(su, sp[order[0]] + Ltot - 1e-6)
        spm = np.empty(N); spm[order] = su % Ltot
        inner_pts = np.array([np.array(iline.interpolate(float(v)).coords[0]) for v in spm])
        vec = inner_pts - ring; Ws = np.linalg.norm(vec, axis=1); n = vec / np.maximum(Ws, 1e-9)[:, None]
        Ws[s.open] = 0
        if s.open.any():     # the band grows from nothing where a closed stretch starts, so its inner edge never jumps off the outline
            oi = np.where(s.open)[0]; k = np.arange(N); da = np.abs(k[:, None] - oi[None, :]); da = np.minimum(da, N - da).min(1) * 0.006
            Ws = np.minimum(Ws, 0.8 * da)
        if s.holes:
            hu = shapely.unary_union([sg.Polygon(h) for h in s.holes]); dh = np.array([hu.distance(sg.Point(q)) for q in ring]); Ws = np.minimum(Ws, np.maximum(dh - 0.008, 0.004))
        Ws = np.minimum(Ws, 1.6 * W)
        s._dbg = dict(Ws=Ws.copy(), n=n.copy(), inner=inner_pts.copy())
        rows = np.zeros((N, M + 1, 3))        # (u, v, r)
        ap = None
        for i in range(N):
            w = Ws[i]
            if w <= 1e-6:
                rows[i, :, :2] = ring[i]; rows[i, :, 2] = f(ring[i][None])[0]; continue
            d = np.arange(w, 0.0005, -0.001); y = f(ring[i] + d[:, None] * n[i])
            yb = min(rU[i], y[-1] - 0.001) if (rU is not None and skirt) else y[-1] - 0.001
            dd = np.r_[d, 0.0]; yy = np.r_[y, yb]
            L = np.r_[0, np.cumsum(np.hypot(np.diff(dd), np.diff(yy)))]; q = np.linspace(0, L[-1], M)
            di = np.interp(q, L, dd); rows[i, :M, :2] = ring[i] + di[:, None] * n[i]; rows[i, :M, 2] = np.interp(q, L, yy)
            rows[i, M, :2] = ring[i] + (0.0 if (ap is not None and np.isfinite(ap[i, 0, 0])) else lip_in) * n[i]; rows[i, M, 2] = yb
        if getattr(s, 'apron_yL', None) is not None:
            ap = s._apron_rows(rows[:, M, 2].copy(), **s.apron_kw); has_ap = np.isfinite(ap[:, 0, 0]); rows[has_ap, M, :2] = ring[has_ap]
        inner = rows[:, 0, :2]; s._rows = rows.copy(); s._Ws = Ws.copy()
        U = sg.Polygon(inner, [h for h in s.holes])
        if not U.is_valid: print(f"[{s.name}] WARNING inner outline not simple"); U = U.buffer(0)
        hr = [resample(h, 0.006) for h in s.holes]
        hr2 = [resample(np.array(sg.Polygon(h).buffer(0.005, join_style=1).exterior.coords)[:-1], 0.007) for h in s.holes]
        gu = np.arange(s.us[0], s.us[-1], step); gv = np.arange(s.vs[0], s.vs[-1], step)
        if s.sym_axis == 1: gv = np.arange(-np.ceil(s.vs[-1] / step) * step, s.vs[-1], step)
        if s.sym_axis == 0: gu = np.arange(-np.ceil(s.us[-1] / step) * step, s.us[-1], step)
        Gp = np.stack(np.meshgrid(gu, gv, indexing="ij"), -1).reshape(-1, 2)
        Ub = U.buffer(-0.5 * step); keep = shapely.contains_xy(Ub, Gp[:, 0], Gp[:, 1])
        def _line(e, st):
            e = np.asarray(e, float); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(e, axis=0), axis=1))]
            q = np.linspace(0, L[-1], max(2, int(round(L[-1] / st)) + 1)); return np.c_[np.interp(q, L, e[:, 0]), np.interp(q, L, e[:, 1])]
        ex = [resample(np.asarray(e), step) if line_step is None else _line(e, line_step) for e in extra]; ex = [e[shapely.contains_xy(Ub, e[:, 0], e[:, 1])] for e in ex]
        if line_clear and len(ex) and sum(len(e) for e in ex):
            keep &= cKDTree(np.vstack(ex)).query(Gp)[0] > line_clear
        Pp = np.vstack([inner] + hr + hr2 + ex + [Gp[keep]]); nfix = len(inner) + sum(len(h) for h in hr)
        tr = cKDTree(Pp); drop = set()
        for i, j in sorted(tr.query_pairs(0.45 * step)):
            if i in drop or j in drop: continue
            if j >= nfix: drop.add(j)
        Pp = Pp[np.array([i for i in range(len(Pp)) if i not in drop])]
        def tris(Pp):
            tri = Delaunay(Pp).simplices; cen = Pp[tri].mean(1); tri = tri[shapely.contains_xy(U, cen[:, 0], cen[:, 1])]
            a = Pp[tri[:, 1]] - Pp[tri[:, 0]]; b = Pp[tri[:, 2]] - Pp[tri[:, 0]]; ar = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
            return tri[np.abs(ar) > 1e-10]
        for it in range(3):
            tri = tris(Pp); y = f(Pp); e = np.unique(np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), 1), axis=0)
            bad = (np.abs(y[e[:, 0]] - y[e[:, 1]]) > steep) & (np.hypot(*(Pp[e[:, 0]] - Pp[e[:, 1]]).T) > 0.003) & ~((e[:, 0] < nfix) & (e[:, 1] < nfix))
            if not bad.any(): break
            Pp = np.vstack([Pp, (Pp[e[bad, 0]] + Pp[e[bad, 1]]) / 2])
        tri = tris(Pp); UVR = np.c_[Pp, f(Pp)]
        if ap is not None:
            ext_ = np.where(np.isfinite(ap), ap, np.repeat(rows[:, M:M + 1, :], ap.shape[1], 1)); rows = np.concatenate([rows, ext_], 1)
        M1 = rows.shape[1]; idx = np.arange(N * M1).reshape(N, M1); T2 = []
        for i in range(N):
            j = (i + 1) % N
            if Ws[i] <= 1e-6 and Ws[j] <= 1e-6: continue
            a, b, c, e_ = idx[i, :-1], idx[j, :-1], idx[i, 1:], idx[j, 1:]; T2 += [np.c_[a, b, c], np.c_[b, e_, c]]
        T2 = np.vstack(T2) if T2 else np.zeros((0, 3), int)
        remap = np.arange(N * M1) + len(UVR); remap[np.arange(N) * M1] = np.arange(N)
        UVR = np.vstack([UVR, rows.reshape(-1, 3)]); T = np.vstack([tri, remap[T2]])
        if ap is not None:      # where there is no apron its rows are copies of the edge point: drop the empty triangles
            q = UVR[T]; ar = np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1); T = T[(ar > 1e-10) | (np.arange(len(T)) < len(tri))]
        V = s.to3d(UVR[:, :2], UVR[:, 2])
        # make every triangle face the eye side (outward)
        fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
        # plan part: outward = +n; sweep part: consistent winding from the grid, checked against the plan part's sense
        flip = (fn @ s.P.n) < 0; npl = len(tri); T[:npl][flip[:npl]] = T[:npl][flip[:npl]][:, ::-1]
        if len(T) > npl:
            # the sweep's first quad row continues the plan surface: orient by that row
            k = (fn[npl:] @ s.P.n); sign = np.sign(np.median(k[np.abs(k) > 1e-12])) if (np.abs(k) > 1e-12).any() else 1
            if sign < 0: T[npl:] = T[npl:][:, ::-1]
        s.hole_rings = []; k = N
        for h in hr: s.hole_rings.append(V[k:k + len(h)]); k += len(h)
        s.V3, s.T3 = V, T
        print(f"[{s.name}] mesh {len(V)} points, {len(T)} triangles")
        return V, T
    def mirror(s):
        """the same panel on the other side of the vehicle"""
        V = s.V3 * [1, 1, -1]; return V, s.T3[:, ::-1]
    def picture(s, path, lines=None, zoom=1, step=0.1):
        cl = lambda p: np.vstack([p, p[:1]])
        L = [(cl(s.polyU), (0, 200, 255))] if hasattr(s, 'polyU') else []
        cols = [(0, 255, 0), (255, 255, 0), (255, 128, 0), (160, 255, 160), (255, 255, 160)]
        for k, f in enumerate(s.faces): L += [(cl(p), cols[k % len(cols)]) for p in f['polys']]
        L += [(cl(h), (255, 0, 255)) for h in s.holes]
        preview(path, s.us, s.vs, getattr(s, 'first_all', s.first), None, zoom=zoom, vdeg=False, ustep=step, vstep=step, lines=L + list(lines or []))
    def sections(s, path, cuts, axis=0, lim=None):
        """the drawn surface (blue) over the scan's own points, in cuts across the view"""
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
        pts, col = cloud(); o, a, b, n = s.P.o, s.P.a, s.P.b, s.P.n; uvr = np.c_[(pts - o) @ a, (pts - o) @ b, (pts - o) @ n]
        nc = len(cuts); fig, ax = plt.subplots(1, nc, figsize=(5 * nc, 5))
        for A_, c0 in zip(np.atleast_1d(ax), cuts):
            m = np.abs(uvr[:, axis] - c0) < 0.006; A_.scatter(uvr[m, 1 - axis], uvr[m, 2], s=2, c=col[m] / 255)
            if axis == 0: i = np.argmin(np.abs(s.us - c0)); A_.plot(s.vs, np.where(s.mU[i], s.H[i], np.nan), 'b-', lw=1)
            else: j = np.argmin(np.abs(s.vs - c0)); A_.plot(s.us, np.where(s.mU[:, j], s.H[:, j], np.nan), 'b-', lw=1)
            A_.set_aspect('equal'); A_.grid(); A_.set_title(f"{'u' if axis==0 else 'v'} = {c0}")
            if lim: A_.set_xlim(*lim[0]); A_.set_ylim(*lim[1])
        plt.savefig(path, dpi=50); plt.close()

# ---------------------------------------------------------------- parts store + sheets
import os
PARTS = WORK+'/parts'; os.makedirs(PARTS, exist_ok=True)
def save_part(name, V, T, colour, layer="body", note="", inst=None):
    """inst: rows (x, y, z, sign) = copies of a part drawn about its own centre (wheels); sign -1 mirrors it across z"""
    np.savez(f'{PARTS}/{name}.npz', V=np.asarray(V, np.float32), T=np.asarray(T, np.int32), colour=np.array(colour), layer=layer, note=note, inst=np.zeros((0, 4)) if inst is None else np.asarray(inst, float))
def load_parts(names=None):
    out = []
    for fn in sorted(os.listdir(PARTS)):
        if not fn.endswith('.npz'): continue
        nm = fn[:-4]
        if names is not None and nm not in names: continue
        d = np.load(f'{PARTS}/{fn}'); V = d['V'].astype(float); T = d['T'].astype(int); inst = d['inst'] if 'inst' in d else []
        if len(inst) == 0: out.append((nm, V, T, tuple(d['colour'])))
        for k, (x, y, z, sg_) in enumerate(inst): out.append((f"{nm}#{k}", V * [1, 1, sg_] + [x, y, z], T if sg_ > 0 else T[:, ::-1], tuple(d['colour'])))
    return out
RED = (175, 28, 32); BLACK = (28, 28, 30); DARK = (45, 45, 48); STEEL = (120, 122, 126); GLASS = (150, 170, 180)

# ---------------------------------------------------------------- small builders
def lathe(profile, origin, axis, n=32, cap_start=False, cap_end=False):
    """turn a profile [(along, radius), ...] about an axis through origin; returns V, T (outward faces for a profile that runs along +axis)"""
    ax = np.array(axis, float); ax /= np.linalg.norm(ax); t = np.cross(ax, [0, 1, 0] if abs(ax[1]) < 0.9 else [1, 0, 0]); t /= np.linalg.norm(t); b = np.cross(ax, t)
    pr = np.asarray(profile, float); m = len(pr); ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    V = (np.array(origin, float) + pr[:, None, 0:1] * ax + pr[:, None, 1:2] * (np.cos(ang)[None, :, None] * t + np.sin(ang)[None, :, None] * b)).reshape(-1, 3)
    idx = np.arange(m * n).reshape(m, n); T = []
    for i in range(m - 1):
        a, c = idx[i], idx[i + 1]; a2, c2 = np.roll(a, -1), np.roll(c, -1); T += [np.c_[a, a2, c], np.c_[a2, c2, c]]
    V = list(V); T = [np.vstack(T)] if T else []
    for flag, row, rev in ((cap_start, 0, True), (cap_end, m - 1, False)):
        if flag:
            cidx = len(V); V.append(np.array(origin, float) + pr[row, 0] * ax); r = idx[row]; r2 = np.roll(r, -1)
            tri = np.c_[r, np.full(n, cidx), r2] if rev else np.c_[r, r2, np.full(n, cidx)]; T.append(tri)
    return np.array(V), np.vstack(T)
def join(*parts):
    Vs = []; Ts = []; n = 0
    for V, T in parts: Vs.append(np.asarray(V, float)); Ts.append(np.asarray(T, int) + n); n += len(V)
    return np.vstack(Vs), np.vstack(Ts)
def fill_poly(poly3, fn_r=None):
    """flat-ish cap over a closed 3D ring (triangle fan from the centre)"""
    c = poly3.mean(0); n = len(poly3); V = np.vstack([poly3, c]); i = np.arange(n); return V, np.c_[i, (i + 1) % n, np.full(n, n)]
def curtain(ringA, ringB):
    """wall between two rings with the same point count"""
    n = len(ringA); V = np.vstack([ringA, ringB]); i = np.arange(n); j = (i + 1) % n
    return V, np.r_[np.c_[i, j, i + n], np.c_[j, j + n, i + n]]
def tube(path, r, n=12, closed=False, caps=True):
    """round tube along a 3D polyline (parallel-transported rings)"""
    P = np.asarray(path, float); m = len(P); tg = np.gradient(P, axis=0) if not closed else (np.roll(P, -1, 0) - np.roll(P, 1, 0)); tg /= np.linalg.norm(tg, axis=1)[:, None]
    u = np.cross(tg[0], [0, 1, 0] if abs(tg[0][1]) < 0.9 else [1, 0, 0]); u /= np.linalg.norm(u); V = []; ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    for i in range(m):
        u = u - (u @ tg[i]) * tg[i]; u /= np.linalg.norm(u); w = np.cross(tg[i], u)
        V.append(P[i] + np.broadcast_to(np.asarray(r, float), (m,))[i] * (np.cos(ang)[:, None] * u + np.sin(ang)[:, None] * w))
    V = np.vstack(V); idx = np.arange(m * n).reshape(m, n); T = []
    for i in range(m if closed else m - 1):
        a, c = idx[i], idx[(i + 1) % m]; a2, c2 = np.roll(a, -1), np.roll(c, -1); T += [np.c_[a, c, a2], np.c_[a2, c, c2]]
    T = np.vstack(T)
    if caps and not closed:
        V = np.vstack([V, P[0], P[-1]]); c0, c1 = len(V) - 2, len(V) - 1; a = idx[0]; b = idx[-1]
        T = np.vstack([T, np.c_[a, np.roll(a, -1), np.full(n, c0)], np.c_[np.roll(b, -1), b, np.full(n, c1)]])
    return V, T
def box(cen, size, rot=None):
    c = np.array(cen, float); h = np.array(size, float) / 2
    V = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], float) * h
    if rot is not None: V = V @ np.asarray(rot).T
    T = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    return V + c, T
def fillet(pts, rad, seg=8):
    """polyline with its inner corners rounded: rad = one radius or one per inner corner"""
    P = np.asarray(pts, float); n = len(P); rad = [rad] * (n - 2) if np.isscalar(rad) else list(rad); out = [P[0]]
    for i in range(1, n - 1):
        a, b = P[i - 1] - P[i], P[i + 1] - P[i]; la, lb = np.linalg.norm(a), np.linalg.norm(b); a /= la; b /= lb
        th = np.arccos(np.clip(a @ b, -1, 1)); r = rad[i - 1]
        if r <= 0 or th > np.pi - 1e-3: out.append(P[i]); continue
        t = min(r / np.tan(th / 2), 0.48 * la, 0.48 * lb); r = t * np.tan(th / 2); bis = a + b; bis /= np.linalg.norm(bis); c = P[i] + bis * r / np.sin(th / 2)
        p0, p1 = P[i] + a * t, P[i] + b * t; v0, v1 = p0 - c, p1 - c; ang = np.arccos(np.clip(v0 @ v1 / r / r, -1, 1))
        for k in range(seg + 1):
            s = k / seg; out.append(c + (np.sin((1 - s) * ang) * v0 + np.sin(s * ang) * v1) / np.sin(ang))
    out.append(P[-1]); return np.array(out)
def ring_with_cuts(g, cut, step=0.006):
    """Outline points for a panel that is cut off straight along some edges (to carry on as another strip, or to end at a
    seam). g: shapely polygon; cut(points (n,2)) -> True for corner points lying on a cut. Returns (ring, open flags, runs):
    the two ends of each cut are ring points, and runs lists each cut's ring indices in order."""
    c = np.array(g.exterior.coords)[:-1]; on = cut(c); n = len(c); e = on & np.roll(on, -1)      # edge k runs c[k] -> c[k+1]
    k0 = next(k for k in range(n) if e[k] != e[k - 1]); order = [(k0 + i) % n for i in range(n)]
    ring = []; flag = []; runs = []; i = 0
    while i < n:
        j = i
        while j < n and e[order[j]] == e[order[i]]: j += 1
        pl = c[[order[k] for k in range(i, j)] + [order[j % n]]]                                 # this run's corner points, both ends
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(pl, axis=0).T))]; m = max(2, int(round(d[-1] / step)) + 1)
        t = np.linspace(0, d[-1], m)[:-1]; q = np.c_[np.interp(t, d, pl[:, 0]), np.interp(t, d, pl[:, 1])]
        if e[order[i]]: runs.append(len(ring) + np.arange(m))                                   # a cut: its last point opens the next run
        ring += list(q); flag += [bool(e[order[i]])] * len(q); i = j
    ring = np.array(ring); flag = np.array(flag); N = len(ring); runs = [r % N for r in runs]
    for r in runs: flag[r] = True
    return ring, flag, runs
def ribbon(V, T, edge, rows, out=None):
    """Carry a mesh on from one of its edges. edge: vertex numbers along that edge, in order; rows (len(edge), K, 3): the new
    points going away from each edge vertex. The strip shares the edge's own vertices, so the shading runs across unbroken.
    out(centres (n,3)) -> outward directions, to face the new triangles the right way. Returns V, T and the new point numbers."""
    n0 = len(V); E, K = rows.shape[:2]; new = n0 + np.arange(E * K).reshape(E, K); idx = np.c_[np.asarray(edge), new]
    a, b, c, d = idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel()
    Tn = np.vstack([np.c_[a, b, c], np.c_[b, d, c]]); V2 = np.vstack([V, rows.reshape(-1, 3)])
    q = V2[Tn]; nr = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]); Tn = Tn[np.linalg.norm(nr, axis=1) > 1e-12]
    if out is not None:
        q = V2[Tn]; nr = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
        if np.median((nr * out(q.mean(1))).sum(1)) < 0: Tn = Tn[:, ::-1]
    return V2, np.vstack([T, Tn]), new
def mirz(V, T):
    """mirror a part across the centre line (z -> -z), faces kept right way round"""
    return V * np.array([1, 1, -1.0]), T[:, ::-1]
def rbox(cen, size, r=0.01, rot=None, seg=3):
    """box with rounded edges (convex hull of corner spheres)"""
    h = np.array(size, float) / 2 - r; sph = trimesh.creation.icosphere(subdivisions=seg - 1 if seg > 1 else 1, radius=r).vertices
    pts = np.vstack([sph + np.array([sx, sy, sz]) * h for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
    hull = trimesh.convex.convex_hull(pts); V = np.array(hull.vertices); T = np.array(hull.faces)
    if rot is not None: V = V @ np.asarray(rot).T
    return V + np.array(cen, float), T
def roty(a): c, s = np.cos(a), np.sin(a); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
def rotz(a): c, s = np.cos(a), np.sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
def rotx(a): c, s = np.cos(a), np.sin(a); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
