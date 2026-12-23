"""Reference height map: the photo's surface as mm in front of the screen glass, on a (u, v) grid in the screen's own axes.
From the MoGe point cloud of the reference picture, scaled off the lit picture's width. usage: refmap.py POINT_CLOUD.ply OUT.npz"""
import sys, numpy as np, cv2
from scipy import ndimage
ply, outp = sys.argv[1], sys.argv[2]
W, H = 1600, 992
PICT_W = 217.0
f = open(ply, 'rb'); h = b''
while not h.endswith(b'end_header\n'): h += f.read(1)
n = int([l for l in h.decode().split('\n') if l.startswith('element vertex')][0].split()[-1])
a = np.frombuffer(f.read(n * 28), dtype=np.dtype([('p', '<f4', 3), ('n', '<f4', 3), ('c', 'u1', 4)]))
P = a['p'].astype(np.float64)
if np.median(P[:, 2]) < 0: P = P * [1, -1, -1]
fx = 1376.76
px = np.round(P[:, 0] / P[:, 2] * fx + W / 2).astype(int); py = np.round(P[:, 1] / P[:, 2] * fx + H / 2).astype(int)
ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
pho = np.full((H, W, 3), np.nan); pho[py[ok], px[ok]] = P[ok]
C = np.float32([(680, 335), (975, 330), (985, 560), (690, 575)])
m = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(m, np.int32(C * 0.8 + C.mean(0) * 0.2), 1)
g = pho[(m > 0) & np.isfinite(pho[..., 0])]
c0 = g.mean(0); nn = np.linalg.svd(g - c0, full_matrices=False)[2][2]
if nn[2] > 0: nn = -nn
def at(p):
    x, y = int(p[0]), int(p[1]); q = pho[y - 3:y + 4, x - 3:x + 4].reshape(-1, 3); return np.nanmedian(q, 0)
c3 = np.array([at(p) for p in C])
wid = (np.linalg.norm(c3[0] - c3[1]) + np.linalg.norm(c3[3] - c3[2])) / 2
sc = PICT_W / wid
cen = c3.mean(0)
eu = (c3[1] - c3[0]) + (c3[2] - c3[3]); eu -= nn * (eu @ nn); eu /= np.linalg.norm(eu)
ev = np.cross(eu, nn);                                         # up the glass
if ev @ ((c3[0] - c3[3]) + (c3[1] - c3[2])) < 0: ev = -ev
Q = (pho - cen) * sc
hei = (np.linalg.norm(c3[0] - c3[3]) + np.linalg.norm(c3[1] - c3[2])) / 2 * sc
VS = 136.0 / hei            # the reference's screen is taller for its width than ours: squeeze v so the frame lines up with our picture
u = Q @ eu; v = (Q @ ev) * VS; pr = Q @ nn
print('v squeeze %.3f' % VS)
print('scale %.1f, picture height comes out %.0f mm' % (sc, np.linalg.norm(c3[0] - c3[3]) * sc))
np.save(outp.replace('.npz', '_uvp.npy'), np.dstack([u, v, pr]).astype(np.float32))
# grid
G = 2.0
us = np.arange(-640, 600 + G, G); vs = np.arange(-340, 230 + G, G)
fin = np.isfinite(pr)
iu = np.round((u[fin] - us[0]) / G).astype(int); iv = np.round((v[fin] - vs[0]) / G).astype(int)
k = (iu >= 0) & (iu < len(us)) & (iv >= 0) & (iv < len(vs))
iu, iv, p = iu[k], iv[k], pr[fin][k]
# the surface the camera sees first: keep the proudest point per cell
Hm = np.full((len(vs), len(us)), -np.inf); np.maximum.at(Hm, (iv, iu), p)
cnt = np.zeros_like(Hm); np.add.at(cnt, (iv, iu), 1)
Hm[cnt == 0] = np.nan
np.savez_compressed(outp, us=us, vs=vs, H=Hm.astype(np.float32), cnt=cnt.astype(np.uint16))
t = np.clip((Hm + 150) / 270, 0, 1); im = cv2.applyColorMap((np.nan_to_num(t) * 255).astype(np.uint8), cv2.COLORMAP_TURBO); im[~np.isfinite(Hm)] = 30
im = np.ascontiguousarray(im[::-1])
for uu in range(-600, 401, 100):
    x = int((uu - us[0]) / G); cv2.line(im, (x, 0), (x, im.shape[0]), (255, 255, 255) if uu == 0 else (90, 90, 90), 1); cv2.putText(im, str(uu), (x + 2, 12), 0, 0.4, (255, 255, 255), 1)
for vv in range(-300, 201, 100):
    y = im.shape[0] - 1 - int((vv - vs[0]) / G); cv2.line(im, (0, y), (im.shape[1], y), (255, 255, 255) if vv == 0 else (90, 90, 90), 1); cv2.putText(im, str(vv), (2, y - 2), 0, 0.4, (255, 255, 255), 1)
cv2.imwrite(outp.replace('.npz', '.png'), cv2.resize(im, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST))
