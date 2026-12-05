"""Character pack from a filled-in model sheet (make_template.py layout): CUTS the approved art out, draws nothing.
usage: python3 load_sheet.py <sheet.png> <out_dir>
out_dir/heads/<view>.png   five faceless heads, mapped back onto the master head's pixel grid so face2's eye/mouth anchors land on the face
out_dir/hand_L.png, hand_R.png, shoe_L.png, shoe_R.png   transparent cut-outs at the master's sizes (relaxed hands)
out_dir/pack.json          skin colour sampled from the front head (for the torso and the eyelids)
The kit uses a pack through the story's  kit.actors.<actor>.pack  setting (build.appearance)."""
import json, sys
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image

KIT = Path(__file__).resolve().parent
Z, TW, TH = 1.7, 2048, 1900                                    # make_template.py: sheet = master pixels x Z, on a 2048 x 1900 page
VIEWS = ("front", "three_left", "side_left", "three_right", "down")
W5 = (2048 - 24 * 6) // 5
Y0 = 110 + int(250 * Z) + 120
HAND_W, SHOE_W = 28, 44                                        # hands a little under the master's 34 px so they do not hide what they hold


def background(rgb):
    """Mask of the white page around the drawing: near-white pixels reached from the border."""
    white = rgb.min(axis=2) > 228; h, w = white.shape; bg = np.zeros((h, w), bool); q = deque()
    for x in range(w): q.extend(((0, x), (h - 1, x)))
    for y in range(h): q.extend(((y, 0), (y, w - 1)))
    while q:
        y, x = q.popleft()
        if 0 <= y < h and 0 <= x < w and white[y, x] and not bg[y, x]:
            bg[y, x] = True; q.extend(((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)))
    return bg


def cutout(sheet, box, s):
    x0, y0, x1, y1 = [int(round(v * s)) for v in box]
    rgb = np.array(sheet.crop((x0, y0, x1, y1)))
    rgb[:4] = rgb[-4:] = 255; rgb[:, :4] = rgb[:, -4:] = 255          # drop the box outline
    a = np.where(background(rgb), 0, 255).astype(np.uint8)
    im = Image.fromarray(np.dstack([rgb, a]), "RGBA")
    return im.crop(im.getbbox())


def drop_stem(im, keep=0.10):
    """Hands and shoes are drawn with a thin black stub (wrist / ankle) on top; the kit draws the limb itself, so keep only a short bit of it."""
    a = np.array(im)[:, :, 3] > 0; widths = a.sum(axis=1); body = np.nonzero(widths >= 0.45 * widths.max())[0][0]
    top = max(0, int(body - keep * im.height))
    out = im.crop((0, top, im.width, im.height)); return out.crop(out.getbbox())


def main(sheet_path, out):
    sheet = Image.open(sheet_path).convert("RGB"); s = sheet.width / TW
    out = Path(out); (out / "heads").mkdir(parents=True, exist_ok=True)
    x = 24
    for view in VIEWS:
        ref = Image.open(KIT / "heads_fl" / f"{view}.png"); w0, h0 = ref.width, ref.height - 24        # the loaders drop the bottom 24 rows
        w, h = int(w0 * Z), int(h0 * Z); ox, oy = x + (W5 - w) // 2, 130
        head = sheet.crop(tuple(int(round(v * s)) for v in (ox, oy, ox + w, oy + h))).resize((w0, h0), Image.LANCZOS)
        page = Image.new("RGB", (w0, h0 + 24), "white"); page.paste(head, (0, 0)); page.save(out / "heads" / f"{view}.png")
        x += W5 + 24
    for i, side in enumerate("LR"):                                                          # relaxed hands: the first two boxes
        bx = 24 + i * 250; hand = drop_stem(cutout(sheet, (bx, Y0 + 40, bx + 230, Y0 + 280), s))
        hand.resize((HAND_W, max(1, round(hand.height * HAND_W / hand.width))), Image.LANCZOS).save(out / f"hand_{side}.png")
    for i, side in enumerate("LR"):
        bx = 1100 + i * 440; shoe = drop_stem(cutout(sheet, (bx, Y0 + 40, bx + 400, Y0 + 160), s), keep=0.0)
        shoe.resize((SHOE_W, max(1, round(shoe.height * SHOE_W / shoe.width))), Image.LANCZOS).save(out / f"shoe_{side}.png")
    front = np.array(Image.open(out / "heads" / "front.png").convert("RGB"))
    cy, cx = int(front.shape[0] * 0.55), front.shape[1] // 2
    skin = [int(v) for v in np.median(front[cy - 10:cy + 10, cx - 10:cx + 10].reshape(-1, 3), axis=0)]
    (out / "pack.json").write_text(json.dumps({"source": Path(sheet_path).name, "skin": skin}, indent=1))
    print("pack", out, "skin", skin)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
