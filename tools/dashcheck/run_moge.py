"""Get a 3D estimate of the reference photo from fal's microsoft/moge-3 (one call, a few cents).

    falkey=... python tools/dashcheck/run_moge.py OUTDIR

Writes OUTDIR/resp.json and OUTDIR/point_cloud.ply for depth.py. The photo only needs this once.
"""
import base64, json, os, sys, urllib.request

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
cfg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "reference.json")))
img = base64.b64encode(open(cfg["image"], "rb").read()).decode()
req = urllib.request.Request("https://fal.run/microsoft/moge-3", data=json.dumps({"image_url": "data:image/jpeg;base64," + img}).encode(),
                             headers={"Authorization": "Key " + os.environ["falkey"], "Content-Type": "application/json"})
r = json.load(urllib.request.urlopen(req, timeout=600))
json.dump(r, open(os.path.join(out, "resp.json"), "w"), indent=1)
urllib.request.urlretrieve(r["point_cloud"]["url"], os.path.join(out, "point_cloud.ply"))
print("fov_x", r.get("fov_x"), "->", out)
