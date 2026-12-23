"""Clean the reference height map into a face the sculpt can use, and compare it with the model's own.
usage: refface.py REF.npz BODY.ply OUT.npz PICTURE.png"""
import os, sys, numpy as np, cv2
from scipy import ndimage
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rex_sculpt as rx, rex_render as rr
ref, body, outp, pic = sys.argv[1:5]
d = np.load(ref); us, vs, H = d['us'], d['vs'], d['H'].astype(float); G = float(us[1] - us[0])
U, V = np.meshgrid(us, vs)
inpic = (np.abs(U) < 90) & (np.abs(V) < 55) & np.isfinite(H)
H = H - np.median(H[inpic])                                   # the glass is 0
ok = np.isfinite(H) & (H < 45.0) & (H > -60.0) & (U > -150.0) & (U < 470.0) & (V < 110.0) & (V > -215.0) & ~((V >= 58.0) & (H < -30.0))      # up to the top edge of the face: the drop onto the shelf behind is left out
ok = ndimage.binary_opening(ok, iterations=2)
lab, n = ndimage.label(ok); sizes = ndimage.sum(ok, lab, range(1, n + 1)); ok = lab == (1 + int(np.argmax(sizes)))
ok = ndimage.binary_fill_holes(ok)
okE = ndimage.binary_erosion(ok, iterations=int(8 / G))
Hf = np.where(okE & np.isfinite(H), H, np.nan)
# fill what is missing from the nearest good cell, then smooth (takes the leather grain and MoGe's ripple out)
idx = ndimage.distance_transform_edt(~np.isfinite(Hf), return_distances=False, return_indices=True)
Hn = Hf[tuple(idx)]
# the reference's spikes stand on the top edge either side of the frame: a grey opening 34 mm wide takes them (and
# any other narrow peak) off there, so they don't come through as lumps in the leather
n = int(34 / G)
Hn = np.where((V > 45.0) & ((U > 135.0) | (U < -135.0)), ndimage.grey_opening(Hn, size=(n, n)), Hn)
Hs = ndimage.gaussian_filter(Hn, 10.0 / G)
# the top edge of the face is a real edge (the shelf drops away behind it), not a border to fade across: per column,
# T is where the face ends, and the trust runs full right up to it (the sculpt rounds the edge off at T)
has = okE.any(axis=0); T = np.where(has, vs[np.where(okE, np.arange(len(vs))[:, None], -1).max(axis=0)], np.nan)
T = ndimage.gaussian_filter1d(np.where(has, T, np.nanmedian(T)), 10.0 / G)
okX = okE | (has[None, :] & (V > T[None, :] - 6.0))
dist = ndimage.distance_transform_edt(okX) * G
Wt = np.clip(dist / 36.0, 0, 1); Wt = Wt * Wt * (3 - 2 * Wt)
# ---- the model's own height map on the same grid
Vt, F = rr.read_ply(body)
u, v, w = rx.scr_local(Vt[:, 0], Vt[:, 1], Vt[:, 2])
iu = np.round((u - us[0]) / G).astype(int); iv = np.round((v - vs[0]) / G).astype(int)
k = (iu >= 0) & (iu < len(us)) & (iv >= 0) & (iv < len(vs)) & (w < 120)
Hm = np.full(H.shape, -np.inf); np.maximum.at(Hm, (iv[k], iu[k]), -w[k]); Hm[~np.isfinite(Hm)] = np.nan
idx = ndimage.distance_transform_edt(~np.isfinite(Hm), return_distances=False, return_indices=True); Hm = Hm[tuple(idx)]
np.savez_compressed(outp, us=us.astype(np.float32), vs=vs.astype(np.float32), H=Hs.astype(np.float32), W=Wt.astype(np.float32), T=T.astype(np.float32))
def shade(S, mask):
    gy, gx = np.gradient(ndimage.gaussian_filter(S, 1.5), G); sh = np.clip(0.55 + 0.9 * (-gx * 0.5 + gy * 0.7), 0, 1)
    t = np.clip((S + 45) / 90, 0, 1); im = cv2.applyColorMap((t * 255).astype(np.uint8), cv2.COLORMAP_TURBO); im = (im * sh[..., None]).astype(np.uint8); im[~mask] = im[~mask] // 4
    return im
def grid(im, t):
    im = np.ascontiguousarray(im[::-1])
    for uu in range(-600, 601, 100):
        x = int((uu - us[0]) / G); cv2.line(im, (x, 0), (x, im.shape[0]), (70, 70, 70), 1); cv2.putText(im, str(uu), (x + 2, 28), 0, 0.4, (255, 255, 255), 1)
    for vv in range(-300, 201, 100):
        y = im.shape[0] - 1 - int((vv - vs[0]) / G); cv2.line(im, (0, y), (im.shape[1], y), (70, 70, 70), 1); cv2.putText(im, str(vv), (2, y - 2), 0, 0.4, (255, 255, 255), 1)
    cv2.rectangle(im, (0, 0), (im.shape[1], 16), (0, 0, 0), -1); cv2.putText(im, t, (4, 12), 0, 0.42, (255, 255, 255), 1); return im
m = Wt > 0.02
diff = Hm - Hs; t = np.clip(diff / 25.0, -1, 1)
dm = np.zeros(H.shape + (3,), np.uint8); dm[..., 2] = np.clip(t, 0, 1) * 255; dm[..., 0] = np.clip(-t, 0, 1) * 255; dm[..., 1] = (1 - np.abs(t)) * 120; dm[~m] = 20
A = grid(shade(Hs, m), 'Reference face: mm in front of the glass (blue -45 .. red +45)'); B = grid(shade(Hm, m), 'Model, same scale')
C = grid(dm, 'Model minus reference: red = model too proud, blue = too far back (full colour 25 mm)')
cv2.imwrite(pic, np.vstack([A, B, C]))
a = np.abs(diff[Wt > 0.5]); print('where the reference is trusted: median |diff| %.1f mm, 90%% %.1f mm, within 5 mm %.0f%%' % (np.median(a), np.percentile(a, 90), 100 * np.mean(a < 5)))
