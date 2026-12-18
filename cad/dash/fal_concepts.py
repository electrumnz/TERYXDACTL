"""Photo-real concept art for the printed dash, made on fal.ai from our own renders.

Each render (cad/img/dash/<look>_<view>.jpg) goes in as the reference image, so the AI keeps the real
layout (speaker spots, screen, wheel, cage) and only dresses it. Needs FAL_KEY in the environment
(project cloud environment secret). fal bills its own account per image.

    python cad/dash/fal_concepts.py                         # all looks, cab + driver views
    python cad/dash/fal_concepts.py jaws --views cab --model fal-ai/nano-banana-pro/edit

Output: cad/dash/out/fal/<look>_<view>_<n>.jpg (not in git; copy the keepers to the project files).
"""
import base64, json, os, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(HERE, "..", "img", "dash")
OUT = os.path.join(HERE, "out", "fal")
MODEL = "openai/gpt-image-2/edit"       # best at reshaping the block-out (tried nano-banana-pro: too literal)

COMMON = ("Turn this rough 3D block-out into a photo-real photo of a finished custom build. Keep the camera, the "
          "steering wheel, the roll cage and the windscreen where they are, and keep the touch screen and both round "
          "8-inch speakers in the same spots, sizes and angles. Everything else about the dash is yours to redesign: "
          "throw away the boxy block and sculpt a bold, flowing, organic dash, fully themed as a fierce, original "
          "Tyrannosaurus rex (not from any film: no logos, no film props, no lettering). It is 3D-printed in matte "
          "ASA and hand-painted, made of bolt-together panels with fine seams. Make the whole scene real: a red "
          "2013 Kawasaki Teryx side-by-side with black seats, in an outdoor yard in daylight. Photo-real, high detail, "
          "sharp focus, shot on a full-frame camera.")
LOOKS = {
    "jaws": "Charcoal reptile hide texture with fine pebbled scales. Each outer corner is a gaping T. rex mouth "
            "around the speaker: a ring of curved ivory bone teeth, dark red gums, ridged lips. A row of upper "
            "teeth hangs off the top lip of the dash, lower teeth along the bottom. Deep brow ridge over the screen.",
    "fossil": "Weathered sandstone dash, like a dig site, with a fossil T. rex skeleton set into it: bone-coloured "
              "curved ribs run across each speaker as the grille, a row of vertebrae with spines along the top edge, "
              "a skull brow over the screen. Subtle rust-red accents.",
    "armour": "Matte black armoured scales like a reptile's back. Along the top edge of the two outer sections, a row of "
              "glossy red T. rex teeth: curved and swept forward, all different sizes (big and small mixed, the biggest at "
              "the outer ends), unevenly spaced, some slightly chipped, like a real jaw; none over the screen. Over each "
              "speaker a domed black grille plate full of small hex holes, slashed by three deep curved claw marks with "
              "red cloth showing through, framed by a thin red rim. Exactly two colours: black and red.",
}


def post(url, body, key):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Key {key}", "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=120))


def get(url, key):
    req = urllib.request.Request(url, headers={"Authorization": f"Key {key}"})
    return json.load(urllib.request.urlopen(req, timeout=120))


def run(model, prompt, ref, key, n=1):
    data = "data:image/jpeg;base64," + base64.b64encode(open(ref, "rb").read()).decode()
    job = post(f"https://queue.fal.run/{model}", {"prompt": prompt, "image_urls": [data], "num_images": n}, key)
    while True:
        st = get(job["status_url"], key)
        if st.get("status") == "COMPLETED":
            return get(job["response_url"], key)
        if st.get("status") in ("FAILED", "ERROR"):
            raise RuntimeError(st)
        time.sleep(3)


def main():
    key = os.environ.get("FAL_KEY") or os.environ.get("falkey")
    if not key:
        sys.exit("FAL_KEY is not set: add it to the project's cloud environment")
    args = sys.argv[1:]
    model, views = MODEL, ["cab", "driver"]
    if "--model" in args:
        i = args.index("--model"); model = args[i + 1]; del args[i:i + 2]
    if "--views" in args:
        i = args.index("--views"); views = args[i + 1].split(","); del args[i:i + 2]
    os.makedirs(OUT, exist_ok=True)
    for look in (args or list(LOOKS)):
        for v in views:
            ref = os.path.join(IMG, f"{look}_{v}.jpg")
            res = run(model, f"{COMMON} {LOOKS[look]}", ref, key)
            for k, im in enumerate(res.get("images", [])):
                path = os.path.join(OUT, f"{look}_{v}_{k}.jpg")
                urllib.request.urlretrieve(im["url"], path)
                print("wrote", path, flush=True)


if __name__ == "__main__":
    main()
