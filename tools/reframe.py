# Frames a shipped pack so the whole character shows, uncropped and unfaded, then renders its PNGs.
# Run it last, after build_layered.py / make_packs.py have filled packs/<id>/.
# Usage: reframe.py <pack dir> <box px>
# - layered.viewBox: the square around the union of every pose's art, with the renderer's transforms
#   (pose tilt plus the +-3 deg lean, pose dy, breath scaleY about the body pivot), plus 2 % padding.
# - fadeBottom is removed; box is set to <box px> square (the app draws the sprite at box.w * 0.75).
# - idle/thinking/talking.png are rendered at box px, preview.png at its current size (<= 30 KB).
# Also writes the viewBox into tools/<id>/rig.json when that file has one.
import base64, io, json, os, sys
import numpy as np
import resvg_py
from PIL import Image

P, BOX = sys.argv[1].rstrip("/"), int(sys.argv[2])
cid = os.path.basename(P)
c = json.load(open(f"{P}/character.json"))
l = c["layered"]; rig = l["rig"]
uri = lambda f: "data:image/svg+xml;base64," + base64.b64encode(open(f"{P}/{f}", "rb").read()).decode()
img = lambda f: f'<image href="{uri(f)}" x="0" y="0" width="1024" height="1024"/>'


def body(p, lean=0, breath=1.0, mouth=None):
    # The same transforms LayeredCharacter.vue applies.
    br = lambda s: p.get(f"brow_{s}", p.get("brow", {}))
    g = []
    for s, sign in (("l", -1), ("r", 1)):
        b = br(s); px, py = l["pivots"][f"brow-{s}"]
        g.append(f'<g transform="translate(0,{b.get("dy", 0)}) rotate({sign * b.get("inner_up", 0)} {px} {py})">{img(l["parts"]["brow-" + s])}</g>')
    bx, by = l["pivots"]["body"]
    eyes = img(l["eyes"][p["eyes"]]) if p.get("eyes") else ""
    inner = f'{img(l["parts"]["base"])}{"".join(g)}{eyes}{img(l["mouths"][mouth or p.get("mouth", "neutral")])}'
    return (f'<g transform="translate({bx},{by}) scale(1,{breath}) translate({-bx},{-by})">'
            f'<g transform="translate(0,{p.get("dy", 0)}) rotate({p.get("tilt", 0) + lean} {bx} {by})">{inner}</g></g>')


def render(svg_body, view, size):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(map(str, view))}" width="{size}" height="{size}">{svg_body}</svg>'
    return Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg)))).convert("RGBA")


# Measure on a canvas larger than the master (1 px = 1 unit) so nothing rotated out of 0..1024 is missed.
M = 256
union = np.zeros((1024 + 2 * M, 1024 + 2 * M), bool)
breath = 1 + rig["idle"]["breathScale"]
for p in rig["emotions"].values():
    for lean in (-3, 0, 3):
        a = np.array(render(body(p, lean, breath), (-M, -M, 1024 + 2 * M, 1024 + 2 * M), 1024 + 2 * M))[..., 3] > 8
        union |= a
ys, xs = np.nonzero(union)
x0, x1, y0, y1 = xs.min() - M, xs.max() + 1 - M, ys.min() - M, ys.max() + 1 - M
side = round(max(x1 - x0, y1 - y0) * 1.04)
cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
view = [round(cx - side / 2), round(cy - side / 2), side, side]
old_view, old_box = l["viewBox"], c["box"]["w"]

l["viewBox"] = view
l.pop("fadeBottom", None)
c["box"] = {"w": BOX, "h": BOX}
json.dump(c, open(f"{P}/character.json", "w"), indent=2, ensure_ascii=False)
open(f"{P}/character.json", "a").write("\n")
rp = f"{os.path.dirname(os.path.abspath(__file__))}/{cid}/rig.json"
if os.path.exists(rp):
    if "viewBox" in json.load(open(rp)):
        out = []  # line edits keep the file's one-pose-per-line layout
        for ln in open(rp).read().split("\n"):
            if ln.startswith(' "viewBox"'): ln = f' "viewBox": {json.dumps(view)},'
            elif ln.startswith(' "fadeBottom"'): ln = f' "fadeBottom": 0,\n "box": {BOX},'
            elif ln.startswith(' "box"'): continue
            out.append(ln)
        open(rp, "w").write("\n".join(out))

em = rig["emotions"]
render(body(em["neutral"]), view, BOX).save(f"{P}/idle.png", optimize=True)
render(body(em["thinking"]), view, BOX).save(f"{P}/thinking.png", optimize=True)
render(body(em["neutral"], mouth=rig["talk"]["mouths"][0]), view, BOX).save(f"{P}/talking.png", optimize=True)
pv = Image.open(f"{P}/preview.png").size[0]
render(body(em["neutral"]), view, pv).save(f"{P}/preview.png", optimize=True)
assert os.path.getsize(f"{P}/preview.png") <= 30_000
# Art bbox in master units, for the face-size report: drawn px per master unit before and after.
print(json.dumps({"id": cid, "bbox": [int(x0), int(y0), int(x1), int(y1)], "old_viewBox": old_view, "new_viewBox": view,
                  "old_box": old_box, "new_box": BOX,
                  "scale_before": round(old_box * 0.75 / old_view[2], 4), "scale_after": round(BOX * 0.75 / side, 4)}))
