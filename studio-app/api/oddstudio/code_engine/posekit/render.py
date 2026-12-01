"""Render a pose-sheet story: poses switch with hard cuts, the v3 face is drawn on the blank head per emotion AND head angle (front, 3q_left,
3q_right, side_left, side_right), the kit draws the bun by angle, mirrors a pose for the other facing, snaps sitting poses to the chair
seat, moves standing poses to clear floor, bobs them and drops a soft shadow. Walk = key poses switched (never blended) at a fixed hold,
one stride per step (rules.walk_plan). Layout rules are in rules.py. Usage:
  python -m oddstudio.code_engine.posekit.render <story.json> <out dir>"""
from __future__ import annotations

import io
import json
import math
import sys
from pathlib import Path

import cairo
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .. import figure_v3
from . import bedroom, rules, sets

CAST = Path(__file__).resolve().parent.parent / "cast"
HEAD_D_SCENE = 226.0               # head diameter in scene pixels: the standing figure is ~52 % of the frame height
BUN_COLOUR = "#A0522D"


FONT = Path(__file__).resolve().parent.parent / "fonts" / "Poppins-Bold.ttf"


def caption(img, text, size=54):
    """The beat's on-screen text: big white words with a black outline in the upper part of the frame (clear of the bottom 18 % UI zone)."""
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(str(FONT), size)
    words, lines, cur = str(text).split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) > img.width - 80 and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    y = 70
    for ln in lines[:3]:
        w = d.textlength(ln, font=font)
        d.text(((img.width - w) / 2, y), ln, font=font, fill=(255, 255, 255), stroke_width=7, stroke_fill=(0, 0, 0))
        y += int(size * 1.25)
    return img


class Kit:
    def __init__(self, cid, set_layers):
        self.dir = Path(cid) if Path(str(cid)).is_absolute() else CAST / cid        # a cast id, or the folder of an approved pose sheet
        full = json.loads((self.dir / "manifest.json").read_text())
        self.man = full["poses"]
        self.identity = full.get("identity", "bun")                                 # the stick-v3 sheet's identity is its bun
        self.bun_colour = full.get("bun_colour", BUN_COLOUR)
        self.img = {n: Image.open(self.dir / p["file"]).convert("RGBA") for n, p in self.man.items()}
        self.k = HEAD_D_SCENE / self.man["stand"]["head"]["d"]
        self.back, self.front, self.anchors = set_layers
        self.vig = bedroom.vignette_layer()
        self._scaled, self._face, self._bun = {}, {}, {}

    # ---- pose images and their anchors (mirrored when the body faces the other way)
    def flip_for(self, pose, facing):
        nat = self.man[pose].get("native_facing", "front")
        return nat in ("left", "right") and facing in ("left", "right") and facing != nat

    def pose_img(self, name, flip=False, sc=1.0):
        key = (name, flip, round(sc, 3))
        if key not in self._scaled:
            im = self.img[name]
            if flip:
                im = im.transpose(Image.FLIP_LEFT_RIGHT)
            self._scaled[key] = im.resize((round(im.width * self.k * sc), round(im.height * self.k * sc)), Image.LANCZOS)
        return self._scaled[key]

    def pt(self, name, p, flip=False, sc=1.0):
        W = self.img[name].width
        return ((W - p[0]) if flip else p[0]) * self.k * sc, p[1] * self.k * sc

    def head_xy(self, name, flip=False, sc=1.0):
        h = self.man[name]["head"]
        return self.pt(name, (h["cx"], h["cy"]), flip, sc)

    def origin_floor(self, name, flip, x, y_floor, sc=1.0):
        hx, _ = self.head_xy(name, flip, sc)
        return x - hx, y_floor - self.man[name]["floor_y"] * self.k * sc

    def origin_seat(self, name, flip):
        sx, sy = self.anchors["chair_seat"]
        hx, hy = self.pt(name, self.man[name]["hip"], flip)
        return sx - hx, sy - hy

    # ---- sprites drawn by the kit
    def _sprite(self, size, draw, sc=1.0):
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
        c = cairo.Context(s)
        c.translate(size / 2, size / 2)
        f = self.k * sc * (self.man["stand"]["head"]["d"] / 2) / 74.0
        c.scale(f, f)
        draw(c)
        buf = io.BytesIO()
        s.write_to_png(buf)
        return Image.open(io.BytesIO(buf.getvalue())).convert("RGBA")

    def face(self, expr, blink, angle, sc=1.0):
        key = (expr, blink, angle, round(sc, 3))
        if key not in self._face:
            self._face[key] = self._sprite(480, lambda c: figure_v3.draw_face_features(c, expr, 0.06 if blink else 1.0, angle=angle), sc)
        return self._face[key]

    def bun(self, angle, sc=1.0):
        key = (angle, round(sc, 3))
        if key not in self._bun:
            self._bun[key] = self._sprite(600, lambda c: figure_v3.draw_bun(c, angle, self.bun_colour), sc)
        return self._bun[key]

    # ---- one frame
    def head_layers(self, layer_behind, layer_over, name, org, flip, expr, blink, angle, sc=1.0):
        hx, hy = self.head_xy(name, flip, sc)
        cx, cy = org[0] + hx, org[1] + hy
        if self.identity == "bun":                                                  # the kit draws a bun identity by head angle
            bs = self.bun(angle, sc)
            target = layer_behind if figure_v3.bun_spec(angle)[3] else layer_over
            target.paste(bs, (round(cx - bs.width / 2), round(cy - bs.height / 2)), bs)
        return cx, cy

    def draw(self, st):
        cam = round(st.get("cam", 0.0))
        box = (cam, 0, cam + self.vig.width, self.back.height)
        canvas = self.back.crop(box)
        sx, sy, sw = st["shadow"]
        sx -= cam
        lift = st.get("lift", 0.0)
        sc = st.get("scale", 1.0)
        sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        wd = sw * sc * (1 - min(0.35, lift / 400))
        ImageDraw.Draw(sh).ellipse((sx - wd, sy - 13, sx + wd, sy + 13), fill=(40, 20, 8, int(95 / (1 + max(0.0, lift) / 90))))
        canvas = Image.alpha_composite(canvas, sh.filter(ImageFilter.GaussianBlur(7)))
        name, flip, org = st["pose"], st["flip"], st["org"]
        org = (org[0] - cam, org[1] + st.get("dy", 0.0))
        behind = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        over = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        cx, cy = self.head_layers(behind, over, name, org, flip, st["expr"], st["blink"], st["head"], sc)
        canvas = Image.alpha_composite(canvas, behind)
        im = self.pose_img(name, flip, sc)
        layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        layer.paste(im, (round(org[0]), round(org[1])), im)
        canvas = Image.alpha_composite(canvas, layer)
        canvas = Image.alpha_composite(canvas, over)
        fs = self.face(st["expr"], st["blink"], st["head"], sc)
        fl = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        fl.paste(fs, (round(cx - fs.width / 2), round(cy - fs.height / 2)), fs)
        canvas = Image.alpha_composite(canvas, fl)
        if st["mode"] == "seat":                          # the desk's front panel is in front of a seated figure's legs
            canvas = Image.alpha_composite(canvas, self.front.crop(box))
        out = Image.alpha_composite(canvas, self.vig).convert("RGB")
        return caption(out, st.get("text")) if st.get("text") else out

    def head_crop(self, expr, angle, size=300):
        """A head-only picture (the standing pose's head with its bun and the face), for the angle x emotion sheet."""
        org = (0.0, 0.0)
        im = self.pose_img("stand", False)
        cv = Image.new("RGBA", (im.width + 400, im.height + 400), (245, 245, 242, 255))
        behind = Image.new("RGBA", cv.size, (0, 0, 0, 0))
        over = Image.new("RGBA", cv.size, (0, 0, 0, 0))
        org = (200.0, 200.0)
        cx, cy = self.head_layers(behind, over, "stand", org, False, expr, False, angle)
        cv = Image.alpha_composite(cv, behind)
        cv.alpha_composite(im, (200, 200))
        cv = Image.alpha_composite(cv, over)
        fs = self.face(expr, False, angle)
        cv.alpha_composite(fs, (round(cx - fs.width / 2), round(cy - fs.height / 2)))
        r = HEAD_D_SCENE * 0.78
        return cv.crop((round(cx - r), round(cy - r * 1.05), round(cx + r), round(cy + r * 0.95))).convert("RGB").resize((size, size), Image.LANCZOS)

    # ---- placement of a standing pose on clear floor
    def boxes(self, name, flip, x, y_floor, sc=1.0):
        """The head, torso and legs boxes of a standing pose at floor x (set px): what must not cover tall furniture."""
        org = self.origin_floor(name, flip, x, y_floor, sc)
        hx, hy = self.head_xy(name, flip, sc)
        R = HEAD_D_SCENE * sc / 2
        cx, cy = org[0] + hx, org[1] + hy
        return [(cx - R, cy - R, cx + R, cy + R), (cx - 38 * sc, cy + R, cx + 38 * sc, cy + R + (y_floor - cy - R) * 0.45),
                (cx - 45 * sc, cy + R + (y_floor - cy - R) * 0.45, cx + 45 * sc, y_floor)]

    def stand_x(self, name, flip, preferred, y_floor, sc=1.0):
        b = self.man[name]["bbox"]

        def extent(x):
            org = self.origin_floor(name, flip, x, y_floor, sc)
            xa, xb = self.pt(name, (b[0], 0), flip, sc)[0], self.pt(name, (b[2], 0), flip, sc)[0]
            return org[0] + min(xa, xb), org[0] + max(xa, xb)
        return rules.free_spot(lambda x: self.boxes(name, flip, x, y_floor, sc), self.anchors["obstacles"], preferred, lo=40.0,
                               hi=self.back.width - 40.0, extent_fn=extent, frame=(8.0, self.back.width - 8.0))


def plan(story, kit):
    """Per-frame states from the beats, with the rules' defaults for facing, head and standing spot."""
    fps = story["fps"]
    total = round(story["seconds"] * fps)
    A = kit.anchors
    states, notes = [], {"stand_spots": [], "head_turns": []}
    prev_head = None
    wk = story["walk"]
    beats = story["beats"]
    for bi, b in enumerate(beats):
        last = bi == len(beats) - 1
        do, pose = b["do"], b.get("pose")
        look = b.get("look", "camera" if last else None)
        if do == "walk":
            keys = wk["keys"]
            p_a = kit.man[keys[0]]
            fc = p_a["foot_centres"]
            stride = abs(fc[1] - fc[0]) * kit.k
            x_to = A["chair_front"][0]
            travel = 1.0 if wk["start_x"] < x_to else -1.0
            wp = rules.walk_plan(stride, b.get("dur"), abs(x_to - wk["start_x"]), fps)
            x_from = x_to - travel * wp["distance"]
            n = round(wp["seconds"] * fps)
            facing = b.get("facing") or rules.default_facing(keys[0], "right", travel, A)
            head = rules.default_head(keys[0], facing, look)
            for i in range(n):
                key = keys[(i // wp["hold"]) % len(keys)]
                flip = kit.flip_for(key, facing)
                x = x_from + travel * wp["speed"] * i / fps
                states.append({"text": b.get("text"), "pose": key, "flip": flip, "mode": "floor", "org": kit.origin_floor(key, flip, x, A["floor_front"]),
                               "dy": 4 * math.sin(2 * math.pi * i / (2 * wp["hold"])), "face": b["face"], "head": head, "walk": True, "cx": x,
                               "shadow": (x + (30 if travel > 0 else -30), A["floor_front"] + 6, 95), "j": i, "n": n, "beat": bi})
            notes["walk"] = {**{k: round(v, 3) if isinstance(v, float) else v for k, v in wp.items()}, "stride_px": round(stride, 1),
                             "start_x": round(x_from, 1), "end_x": x_to, "capped": wp["speed"] <= rules.WALK_SPEED_CAP + 1e-6}
            prev_head = head
            continue
        dur = b["dur"]
        n = (total - len(states)) if dur == "rest" else round(dur * fps)
        nat = kit.man[pose].get("native_facing", "front")
        facing = b.get("facing") or rules.default_facing(pose, nat, None, A)
        flip = kit.flip_for(pose, facing)
        head = rules.default_head(pose, facing, look)
        mids = rules.ramp(prev_head, head) if prev_head else []
        if mids:
            notes["head_turns"].append({"beat": bi, "from": prev_head, "via": mids, "to": head})
        if do == "sit":
            org, spot = kit.origin_seat(pose, flip), None
        else:
            pref = b.get("spot", A["stand_spot"][0])
            ysp, sc = A["stand_spot"][1], A["downstage_scale"]          # DOWNSTAGE: nearer the camera, a little bigger
            if do == "jump" and notes["stand_spots"]:                  # a jump leaves from the spot he is standing on: no sideways teleport
                x, ov, moved = notes["stand_spots"][-1]["x"], 0.0, False
            else:
                x, ov, moved = kit.stand_x(pose, flip, pref, ysp, sc)
            org = kit.origin_floor(pose, flip, x, ysp, sc)
            notes["stand_spots"].append({"beat": bi, "pose": pose, "x": x, "preferred": pref, "moved": moved, "overlap": ov})
        sc = 1.0 if do == "sit" else A["downstage_scale"]
        hx, _ = kit.head_xy(pose, flip, sc)
        for j in range(n):
            st = {"text": b.get("text"), "pose": pose, "flip": flip, "mode": "seat" if do == "sit" else "floor", "org": org, "face": b["face"], "j": j, "n": n, "beat": bi,
                  "head": mids[j] if j < len(mids) else head, "jump": do == "jump", "scale": sc}
            st["dy"] = (1.4 if do == "sit" else 3.0) * math.sin(j / fps * 2 * math.pi * (0.8 if do == "sit" else 1.1))
            if do == "jump":
                st["lift"] = 46 * math.sin(math.pi * (j + 0.5) / n)
                st["dy"] -= st["lift"]
            cxs = org[0] + hx
            st["cx"] = cxs
            st["shadow"] = (cxs + (70 if do == "sit" else 0), (A["floor_back"] if do == "sit" else A["stand_spot"][1]) + 6, 100)
            states.append(st)
        prev_head = head
    for st in states:
        assert st["shadow"][1] <= kit.back.height * (1 - rules.UI_SAFE_BOTTOM) + 20, "a figure's feet are inside the UI-safe bottom zone"
    states = states[:total]
    follow_camera(states, kit.back.width, kit.vig.width)
    notes["camera"] = {"min": round(min(s["cam"] for s in states), 1), "max": round(max(s["cam"] for s in states), 1)}
    return states, notes


def follow_camera(states, set_w, screen_w, lead=0.42, ease=0.14):
    """The camera tracks the character across the set: it aims so he stands at `lead` of the screen width, moves with a smooth ease, and is
    clamped to the set's edges (generic for every set wider than the screen)."""
    hi = set_w - screen_w
    cam = None
    for st in states:
        target = min(hi, max(0.0, st["cx"] - lead * screen_w))
        cam = target if cam is None else cam + (target - cam) * ease
        st["cam"] = min(hi, max(0.0, cam))


def render_frames(story, out, kit=None, progress=None):
    """Draw every frame of a kit story into `out` (PNGs 0001...). `kit` is a Kit (default: the story's cast id and set)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if kit is None:
        set_id = sets.pick(" ".join(str(b.get("text", "")) for b in story["beats"]) + " " + story.get("title", ""), story.get("set"))["set"]
        kit = Kit(story["character"], sets.draw(set_id))
    states, notes = plan(story, kit)
    fps = story["fps"]
    blinks = story["blinks"]
    changes = sorted(story.get("face_changes", []), key=lambda c: c["t"])
    for i, st in enumerate(states):
        t = i / fps
        expr = st["face"]
        for c in changes:
            if t >= c["t"] and st["face"] == c.get("from", "happy"):
                expr = c["face"]
        st["expr"] = expr
        st["blink"] = any(abs(t - b) < 1.5 / fps for b in blinks)
        kit.draw(st).save(out / f"{i + 1:04d}.png")
        if progress and i % 12 == 0:
            progress(i + 1, len(states))
    (out / "info.json").write_text(json.dumps({"frames": len(states), **notes}, indent=1))
    return len(states), notes


def encode(frames_dir, out_mp4, fps=24, ffmpeg="ffmpeg"):
    import subprocess
    r = subprocess.run([ffmpeg, "-v", "error", "-y", "-framerate", str(fps), "-i", str(Path(frames_dir) / "%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-crf", "18", str(out_mp4)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-800:])
    return out_mp4


def render(story_path, out):
    story = json.loads(Path(story_path).read_text())
    n, notes = render_frames(story, out)
    notes["set"] = sets.pick(" ".join(str(b.get("text", "")) for b in story["beats"]) + " " + story.get("title", ""), story.get("set"))["set"]
    return n, notes


if __name__ == "__main__":
    n, notes = render(sys.argv[1], sys.argv[2])
    print(n, json.dumps(notes))
