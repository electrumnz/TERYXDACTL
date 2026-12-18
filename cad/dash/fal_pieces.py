"""Fossil dash: one picture per bolt-on piece (styled after the picked concept), then image -> 3D on fal.

    python cad/dash/fal_pieces.py art      # pictures -> cad/dash/out/fal/pieces/<piece>.jpg
    python cad/dash/fal_pieces.py mesh     # Trellis 2 -> cad/dash/out/fal/pieces/<piece>.glb

Needs FAL_KEY (or falkey). The style reference is the Fossil concept Sam picked (cad/img/dash/ai_fossil_cab.jpg).
The meshes are raw sculpts: fossil_fit.py scales them to the real screen and speakers and makes them printable.
"""
import base64, json, os, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out", "fal", "pieces")
STYLE = os.path.join(HERE, "..", "img", "dash", "ai_fossil_cab.jpg")
ART_MODEL = "openai/gpt-image-2/edit"
MESH_MODEL = "fal-ai/trellis-2"

LOOK = ("in exactly the same weathered sandstone-and-bone fossil style as the dash in the reference photo "
        "(pale sandy bone, darker sandstone crevices, faint rust-red staining). Original design, not from any film. "
        "One single object, centred, whole object in frame with margin, plain light grey studio background, soft "
        "even light, no shadows on the background, no text, product photo, photo-real, sharp.")
PIECES = {
    "skull_brow": "A wide fossil T. rex skull-top brow that frames a flat rectangular screen opening from above and the "
                  "sides: heavy brow ridges, two empty eye sockets above the opening's top corners, a row of upper teeth "
                  "hanging along the top edge of the rectangular opening. The opening itself is an empty rectangle "
                  "about 1.4 times as wide as it is tall. Seen straight from the front, slightly from above.",
    "rib_grille": "A round speaker grille made from fossil bone: a thick bony ring about 26 cm across with five curved "
                  "rib bones running side to side across the round opening, gaps between the ribs, small knuckle "
                  "joints where each rib meets the ring. Seen from the front at a slight angle.",
    "vertebra": "A single fossil T. rex back vertebra with one tall blade-shaped spine pointing up and two short side "
                "wings, sitting on a flat base, seen from the side at a three-quarter angle.",
    "jaw_lip": "A long strip of fossil lower jaw bone with a row of worn conical teeth along its top edge, straight "
               "overall, about six times as long as it is tall, seen from the front at a slight angle.",
}


def _key():
    k = os.environ.get("FAL_KEY") or os.environ.get("falkey")
    if not k:
        sys.exit("FAL_KEY / falkey is not set")
    return k


def _call(model, body, key):
    req = urllib.request.Request(f"https://queue.fal.run/{model}", data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Key {key}", "Content-Type": "application/json"})
    job = json.load(urllib.request.urlopen(req, timeout=120))
    hdr = {"Authorization": f"Key {key}"}
    while True:
        st = json.load(urllib.request.urlopen(urllib.request.Request(job["status_url"], headers=hdr), timeout=120))
        if st.get("status") == "COMPLETED":
            return json.load(urllib.request.urlopen(urllib.request.Request(job["response_url"], headers=hdr), timeout=300))
        if st.get("status") in ("FAILED", "ERROR"):
            raise RuntimeError(st)
        time.sleep(4)


def _data_uri(path, mime="image/jpeg"):
    return f"data:{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()


def art(names):
    key = _key()
    for nm in names:
        res = _call(ART_MODEL, {"prompt": f"Make a new picture of {PIECES[nm]} Make it {LOOK}",
                                "image_urls": [_data_uri(STYLE)], "num_images": 1}, key)
        path = os.path.join(OUT, f"{nm}.jpg")
        urllib.request.urlretrieve(res["images"][0]["url"], path)
        print("wrote", path, flush=True)


def mesh(names):
    key = _key()
    for nm in names:
        res = _call(MESH_MODEL, {"image_url": _data_uri(os.path.join(OUT, f"{nm}.jpg"))}, key)
        url = None
        for k in ("model_glb", "model_mesh", "mesh", "glb"):
            v = res.get(k)
            if isinstance(v, dict) and v.get("url"):
                url = v["url"]; break
        if not url:
            json.dump(res, open(os.path.join(OUT, f"{nm}.response.json"), "w"), indent=1)
            raise RuntimeError(f"no mesh url in response for {nm}: keys {list(res)}")
        path = os.path.join(OUT, f"{nm}.glb")
        urllib.request.urlretrieve(url, path)
        print("wrote", path, os.path.getsize(path) // 1024, "KB", flush=True)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    step, names = sys.argv[1], (sys.argv[2:] or list(PIECES))
    {"art": art, "mesh": mesh}[step](names)
