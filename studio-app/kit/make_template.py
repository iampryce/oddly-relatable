"""Character model-sheet TEMPLATE: the sheet an artist (or ChatGPT's image editor) fills in so the kit can draw a new character.
usage: python3 make_template.py <out.png>
It shows, for every head view, the master head as a faint size reference and the red guides where the kit puts eyes and mouth, plus slots for hands, shoes and the body
proportions. The kit draws every face itself (7 emotions): the artist draws heads WITHOUT faces, in the same size, with the neck stub at the bottom kept."""
import sys
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont
import face2

Z = 1.7                                                   # the sheet is the master's pixels times Z, so details have room
VIEWS = [("front", "FRONT"), ("three_left", "THREE-QUARTER LEFT"), ("side_left", "SIDE, LOOKING LEFT"), ("three_right", "THREE-QUARTER RIGHT"), ("down", "LOOKING DOWN")]
def font(n):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try: return ImageFont.truetype(p, n)
        except Exception: pass
    return ImageFont.load_default()
sheet = Image.new("RGB", (2048, 1900), "white"); d = ImageDraw.Draw(sheet); F, S = font(34), font(22)
d.text((24, 18), "CHARACTER MODEL SHEET  -  one character per sheet", fill=(20, 20, 24), font=F)
d.text((24, 60), "Draw over the grey guides in the SAME size and position. Flat 2D, same black outline. White background, no shadows.", fill=(90, 90, 96), font=S)
d.text((24, 86), "Heads have NO FACE (no eyes, brows, mouth, blush): the kit draws them at the red marks. Keep the neck stub at the bottom of each head.", fill=(90, 90, 96), font=S)
x = 24; W5 = (2048 - 24 * 6) // 5
for key, label in VIEWS:
    img = cv2.imread(f"heads_fl/{key}.png")[:-24]; im = Image.fromarray(img[:, :, ::-1]).convert("RGB")      # the master head without its neck-stub strip
    w, h = int(im.width * Z), int(im.height * Z); im = im.resize((w, h), Image.LANCZOS)
    under = Image.blend(im, Image.new("RGB", im.size, "white"), 0.72)                                           # faint underlay
    ox, oy = x + (W5 - w) // 2, 130; d.rectangle([x, 110, x + W5, 110 + h + 80], outline=(150, 150, 156), width=2)
    sheet.paste(under, (ox, oy)); cfg = face2.V[key]
    for cx, cy, rx, ry in cfg["eyes"]:
        d.ellipse([ox + (cx - rx) * Z, oy + (cy - ry) * Z, ox + (cx + rx) * Z, oy + (cy + ry) * Z], outline=(230, 40, 60), width=3)
    mx, my, mw, _ = cfg["mouth"]; d.line([ox + (mx - mw / 2) * Z, oy + my * Z, ox + (mx + mw / 2) * Z, oy + my * Z], fill=(230, 40, 60), width=4)
    d.text((x + 10, 118 + h + 30), label, fill=(20, 20, 24), font=S)
    x += W5 + 24
y0 = 110 + int(250 * Z) + 120
d.text((24, y0), "HANDS: draw each in its box (the kit scales them). Keep them simple.", fill=(20, 20, 24), font=S)
for i, name in enumerate(("LEFT, relaxed", "RIGHT, relaxed", "LEFT, gripping", "RIGHT, gripping")):
    bx = 24 + i * 250; d.rectangle([bx, y0 + 40, bx + 230, y0 + 280], outline=(150, 150, 156), width=2); d.text((bx + 8, y0 + 286), name, fill=(20, 20, 24), font=S)
d.text((1100, y0), "SHOES: side view, toe pointing right.", fill=(20, 20, 24), font=S)
for i, name in enumerate(("LEFT shoe", "RIGHT shoe")):
    bx = 1100 + i * 440; d.rectangle([bx, y0 + 40, bx + 400, y0 + 160], outline=(150, 150, 156), width=2); d.text((bx + 8, y0 + 166), name, fill=(20, 20, 24), font=S)
y1 = y0 + 340
d.text((24, y1), "BODY: one full front view in the pose below, only to measure proportions (torso, arm, leg lengths against the head). The kit draws the body itself.", fill=(20, 20, 24), font=S)
body = Image.open("char_master_flatcap_s72.png").convert("RGB"); bh = 640; body = body.resize((int(body.width * bh / body.height), bh))
sheet.paste(Image.blend(body, Image.new("RGB", body.size, "white"), 0.7), (24, y1 + 40)); d.rectangle([24, y1 + 40, 24 + body.width, y1 + 40 + bh], outline=(150, 150, 156), width=2)
d.rectangle([24 + body.width + 40, y1 + 40, 24 + body.width + 40 + 700, y1 + 40 + bh], outline=(150, 150, 156), width=2); d.text((24 + body.width + 52, y1 + 52), "DRAW THIS CHARACTER'S BODY HERE (front view)", fill=(20, 20, 24), font=S)
sheet.save(sys.argv[1]); print("wrote", sys.argv[1], sheet.size)
