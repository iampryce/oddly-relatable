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
from . import acting, bedroom, captions, rules, sets

CAST = Path(__file__).resolve().parent.parent / "cast"
HEAD_D_SCENE = 226.0               # head diameter in scene pixels: the standing figure is ~52 % of the frame height
BUN_COLOUR = "#A0522D"


FONT = Path(__file__).resolve().parent.parent / "fonts" / "Poppins-Bold.ttf"


def caption(img, text, size=54):
    """A static caption (every word, no pop-in): kept for stills and tests. The video's captions are the chunked, popping ones (captions.py); both sit
    MID-LOWER, their bottom edge at 76 % of the frame height, clear of the bottom 18 % platform UI zone."""
    ws = str(text).split()
    return captions.overlay(img, {"words": ws, "emph": None, "age": 99}) if ws else img


END_CARD_SECONDS = 2.0


def end_card_image(lines, size):
    """The end card: a dark panel with the channel's own text (first line, big) and its handles. `lines` come from ONE channel and nothing else."""
    img = Image.new("RGB", size, (20, 24, 32))
    d = ImageDraw.Draw(img)
    y = int(size[1] * 0.36)
    for i, ln in enumerate(lines):
        font = ImageFont.truetype(str(FONT), 58 if i == 0 else 38)
        w = d.textlength(ln, font=font)
        while w > size[0] - 60 and font.size > 18:
            font = ImageFont.truetype(str(FONT), font.size - 2)
            w = d.textlength(ln, font=font)
        d.text(((size[0] - w) / 2, y), ln, font=font, fill=(255, 255, 255) if i == 0 else (200, 210, 225))
        y += int(font.size * 1.7)
    return img


def append_end_card(frames_dir, n, lines, fps=24, seconds=END_CARD_SECONDS):
    """Add the end card as the last frames (n + 1 ...): returns the new frame count."""
    frames_dir = Path(frames_dir)
    with Image.open(frames_dir / "0001.png") as first:
        size = first.size
    card = end_card_image(lines, size)
    k = max(1, round(seconds * fps))
    for i in range(k):
        card.save(frames_dir / f"{n + i + 1:04d}.png")
    return n + k


class Kit:
    def __init__(self, cid, set_layers):
        self.dir = Path(cid) if Path(str(cid)).is_absolute() else CAST / cid        # a cast id, or the folder of an approved pose sheet
        full = json.loads((self.dir / "manifest.json").read_text())
        self.man = full["poses"]
        self.identity = full.get("identity", "bun")                                 # the stick-v3 sheet's identity is its bun
        self.extras = rules.head_extras(full)                                      # what the kit draws on the head: a bun, glasses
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

    def seat_by_id(self, seat_id, pose):
        """The seat (dict) with this id, else the first seat whose poses fit."""
        seats = self.anchors.get("seats") or []
        for x in seats:
            if x["id"] == seat_id:
                return x
        return next((x for x in seats if pose in x["poses"]), {"id": "chair", "at": self.anchors["chair_seat"], "front": True})

    def origin_seat(self, name, flip, at=None):
        sx, sy = at or self.anchors["chair_seat"]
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

    def face(self, expr, blink, angle, sc=1.0, gaze=(0.0, 0.0), brow=0.0):
        gz = (round(gaze[0] * 4) / 4, round(gaze[1] * 4) / 4)                       # a quarter of a gaze unit is far below one pixel: bounds the cache
        br = round(brow)
        key = (expr, blink, angle, round(sc, 3), gz, br)
        if key not in self._face:
            self._face[key] = self._sprite(480, lambda c: figure_v3.draw_face_features(c, expr, 0.06 if blink else 1.0, gaze=gz, angle=angle,
                                                                                         glasses="glasses" in self.extras, brow_lift=br), sc)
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
        if "bun" in self.extras:                                                    # the kit draws a bun identity by head angle
            bs = self.bun(angle, sc)
            target = layer_behind if figure_v3.bun_spec(angle)[3] else layer_over
            target.paste(bs, (round(cx - bs.width / 2), round(cy - bs.height / 2)), bs)
        return cx, cy

    def draw_actor(self, canvas, st, cam):
        """Composite ONE actor (ground shadow, bun behind the head, the pose, the bun over it, the v3 face) onto a scene canvas."""
        cam = round(cam)
        sx, sy, sw = st["shadow"]
        sx -= cam
        lift = st.get("lift", 0.0)
        sc = st.get("scale", 1.0)
        sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        wd = sw * sc * (1 - min(0.35, lift / 400))
        ImageDraw.Draw(sh).ellipse((sx - wd, sy - 13, sx + wd, sy + 13), fill=(40, 20, 8, int(95 / (1 + max(0.0, lift) / 90))))
        canvas = Image.alpha_composite(canvas, sh.filter(ImageFilter.GaussianBlur(7)))
        name, flip, org = st["pose"], st["flip"], st["org"]
        org = (org[0] - cam + st.get("dx", 0.0), org[1] + st.get("dy", 0.0))
        fr, bl = st.get("from"), st.get("blend", 1.0)
        org_face, e = org, 1.0
        if fr and bl < 1.0 and st.get("hard"):                # a hard cut: the new pose at once, with a small hop (nothing see-through)
            hop = -8.0 * math.sin(math.pi * bl)
            org = (org[0], org[1] + hop)
            org_face = org
            fr = None
        if fr and bl < 1.0:                                   # sit-down / stand-up: a 2-frame crossfade, the face glides, a small hop
            e = bl * bl * (3 - 2 * bl)
            fo = (fr["org"][0] - cam + st.get("dx", 0.0), fr["org"][1] + st.get("dy", 0.0))
            hn, ho = self.head_xy(name, flip, sc), self.head_xy(fr["pose"], fr["flip"], fr.get("scale", 1.0))
            n_abs, o_abs = (org[0] + hn[0], org[1] + hn[1]), (fo[0] + ho[0], fo[1] + ho[1])
            hl = (o_abs[0] * (1 - e) + n_abs[0] * e, o_abs[1] * (1 - e) + n_abs[1] * e)
            hop = -8.0 * math.sin(math.pi * bl)
            org_face = (org[0] + hl[0] - n_abs[0], org[1] + hl[1] - n_abs[1] + hop)
            org = (org[0], org[1] + hop)
            fo = (fo[0], fo[1] + hop)
        behind = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        over = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        cx, cy = self.head_layers(behind, over, name, org_face, flip, st["expr"], st["blink"], st["head"], sc)
        canvas = Image.alpha_composite(canvas, behind)
        im = self.pose_img(name, flip, sc)
        layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        if fr and bl < 1.0:
            old = self.pose_img(fr["pose"], fr["flip"], fr.get("scale", 1.0))
            oa = old.getchannel("A").point(lambda v: int(v * (1 - e)))
            ol = old.copy()
            ol.putalpha(oa)
            layer.paste(ol, (round(fo[0]), round(fo[1])), ol)
            ia = im.getchannel("A").point(lambda v: int(v * e))
            il = im.copy()
            il.putalpha(ia)
            layer.alpha_composite(il, (round(org[0]), round(org[1])))
        else:
            layer.paste(im, (round(org[0]), round(org[1])), im)
        canvas = Image.alpha_composite(canvas, layer)
        canvas = Image.alpha_composite(canvas, over)
        fs = self.face(st["expr"], st["blink"], st["head"], sc, st.get("gaze", (0.0, 0.0)), st.get("brow", 0.0))
        fl = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        fl.paste(fs, (round(cx - fs.width / 2), round(cy - fs.height / 2)), fs)
        return Image.alpha_composite(canvas, fl)

    def draw(self, st):
        cam = round(st.get("cam", 0.0))
        box = (cam, 0, cam + self.vig.width, self.back.height)
        canvas = self.draw_actor(self.back.crop(box), st, cam)
        if st["mode"] == "seat" and st.get("front", True):   # the desk's front panel is in front of a seated figure's legs
            canvas = Image.alpha_composite(canvas, self.front.crop(box))
        out = Image.alpha_composite(canvas, self.vig).convert("RGB")
        return out

    def draw_scene(self, sts, text=None):
        """Several actors in one set: the seated actor (back row), the desk front panel, then the standing actors left to right, the vignette and
        the caption. Each item of `sts` is (kit, state); every state carries the same camera."""
        cam = round(sts[0][1].get("cam", 0.0))
        box = (cam, 0, cam + self.vig.width, self.back.height)
        canvas = self.back.crop(box)
        for kit, st in [x for x in sts if x[1]["mode"] == "seat"]:
            canvas = _draw_alpha(kit, canvas, st, cam)
        if any(st["mode"] == "seat" and st.get("front", True) for _, st in sts):
            canvas = Image.alpha_composite(canvas, self.front.crop(box))
        for kit, st in sorted([x for x in sts if x[1]["mode"] != "seat"], key=lambda x: x[1]["org"][0]):
            canvas = _draw_alpha(kit, canvas, st, cam)
        out = Image.alpha_composite(canvas, self.vig).convert("RGB")
        return out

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

    def state_boxes(self, st):
        """The whole-body boxes of a placed actor (a state of plan()): head, torso, legs (what other actors must not cross) and `full`, the pose's
        whole box with the arms (which may reach out, but not across another actor's body). Set pixels."""
        name, flip, sc, org = st["pose"], st["flip"], st.get("scale", 1.0), st["org"]
        org = (org[0] + st.get("dx", 0.0), org[1])
        hx, hy = self.head_xy(name, flip, sc)
        R = HEAD_D_SCENE * sc / 2
        cx, cy = org[0] + hx, org[1] + hy
        yf = org[1] + self.man[name]["floor_y"] * self.k * sc
        t = cy + R + (yf - cy - R) * 0.45
        b = self.man[name]["bbox"]
        xa, xb = (self.pt(name, (b[0], 0), flip, sc)[0], self.pt(name, (b[2], 0), flip, sc)[0])
        return {"head": (cx - R, cy - R, cx + R, cy + R), "torso": (cx - 38 * sc, cy + R, cx + 38 * sc, t), "legs": (cx - 45 * sc, t, cx + 45 * sc, yf),
                "full": (org[0] + min(xa, xb), org[1] + b[1] * self.k * sc, org[0] + max(xa, xb), yf)}

    def stand_x(self, name, flip, preferred, y_floor, sc=1.0, extra=None):
        b = self.man[name]["bbox"]

        def extent(x):
            org = self.origin_floor(name, flip, x, y_floor, sc)
            xa, xb = self.pt(name, (b[0], 0), flip, sc)[0], self.pt(name, (b[2], 0), flip, sc)[0]
            return org[0] + min(xa, xb), org[0] + max(xa, xb)
        obstacles = {**self.anchors["obstacles"], **(extra or {})}            # the set's tall furniture + the other actors' bodies and reach

        def arms(x):
            org = self.origin_floor(name, flip, x, y_floor, sc)
            xa, xb = self.pt(name, (b[0], 0), flip, sc)[0], self.pt(name, (b[2], 0), flip, sc)[0]
            return [(org[0] + min(xa, xb), org[1] + b[1] * self.k * sc, org[0] + max(xa, xb), y_floor)]
        return rules.free_spot(lambda x: self.boxes(name, flip, x, y_floor, sc), obstacles, preferred, arms_fn=arms, lo=40.0,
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
            seat = kit.seat_by_id(b.get("seat"), pose)
            org, spot = kit.origin_seat(pose, flip, seat["at"]), None
        else:
            pref = b.get("spot", A["stand_spot"][0])
            ysp, sc = A["stand_spot"][1], A["downstage_scale"]          # DOWNSTAGE: nearer the camera, a little bigger
            if b.get("exact_spot"):                                     # chosen by the layout solver (plan_multi): the whole story's frame was checked with it
                x, ov, moved = pref, 0.0, False
            elif do == "jump" and notes["stand_spots"]:                # a jump leaves from the spot he is standing on: no sideways teleport
                x, ov, moved = notes["stand_spots"][-1]["x"], 0.0, False
            else:
                x, ov, moved = kit.stand_x(pose, flip, pref, ysp, sc, story.get("extra_obstacles"))
            org = kit.origin_floor(pose, flip, x, ysp, sc)
            notes["stand_spots"].append({"beat": bi, "pose": pose, "x": x, "preferred": pref, "moved": moved, "overlap": ov})
        sc = 1.0 if do == "sit" else A["downstage_scale"]
        hx, _ = kit.head_xy(pose, flip, sc)
        prev = states[-1] if states else None
        mode_now = "seat" if do == "sit" else "floor"
        trans = None
        if prev is not None and (prev["pose"] != pose or prev["flip"] != flip or prev["mode"] != mode_now or
                                 abs(prev["org"][0] - org[0]) + abs(prev["org"][1] - org[1]) > 6):
            # EVERY pose change (on the floor, sit-down, stand-up) is a hard cut with a small hop: a cross-fade, even of 2 frames, shows a see-through double
            trans = ({"pose": prev["pose"], "flip": prev["flip"], "org": prev["org"], "scale": prev.get("scale", 1.0), "mode": prev["mode"]},
                     min(acting.HOP_FRAMES, max(1, n - 1)), True)
        for j in range(n):
            st = {"text": b.get("text"), "front": do == "sit" and seat.get("front", True), "pose": pose, "flip": flip, "mode": "seat" if do == "sit" else "floor", "org": org, "face": b["face"], "j": j, "n": n, "beat": bi,
                  "head": mids[j] if j < len(mids) else head, "jump": do == "jump", "scale": sc}
            st["dy"] = (1.4 if do == "sit" else 3.0) * math.sin(j / fps * 2 * math.pi * (0.8 if do == "sit" else 1.1))
            if do == "jump":
                st["lift"] = 46 * math.sin(math.pi * (j + 0.5) / n)
                st["dy"] -= st["lift"]
            if trans and j < trans[1]:
                st["from"], st["blend"], st["hard"] = trans[0], (j + 1) / (trans[1] + 1), trans[2]
            cxs = org[0] + hx
            st["cx"] = cxs
            st["shadow"] = (cxs + (70 if do == "sit" else 0), (A["floor_back"] if do == "sit" else A["stand_spot"][1]) + 6, 100)
            states.append(st)
        prev_head = head
    for st in states:
        assert st["shadow"][1] <= kit.back.height * (1 - rules.UI_SAFE_BOTTOM) + 20, "a figure's feet are inside the UI-safe bottom zone"
    states = states[:total]
    follow_camera(states, kit.back.width, kit.vig.width, fps=fps)
    notes["camera"] = {"min": round(min(s["cam"] for s in states), 1), "max": round(max(s["cam"] for s in states), 1)}
    return states, notes


def follow_camera(states, set_w, screen_w, lead=0.42, ease=0.14, fps=24):
    """The camera tracks the character across the set (generic for every set wider than the screen): it aims so he stands at `lead` of the screen
    width and follows with a critically damped spring, so it starts and stops smoothly (ease in, ease out: no sudden jump when a beat starts or ends).
    While the character stands still the camera ignores small moves (a dead zone of 6 % of the screen), so the frame stays calm; while he walks it
    follows continuously. Clamped to the set's edges."""
    hi = set_w - screen_w
    w, dt = 6.0, 1.0 / fps
    cam = vel = goal = None
    for st in states:
        t = min(hi, max(0.0, st["cx"] - lead * screen_w))
        if goal is None:
            goal, cam, vel = t, t, 0.0
        elif st.get("walk") or abs(t - goal) > 0.06 * screen_w:
            goal = t
        vel += (w * w * (goal - cam) - 2 * w * vel) * dt
        cam += vel * dt
        st["cam"] = min(hi, max(0.0, cam))


ACTOR_GAP_FRAC = 0.12                 # the smallest air between two bodies, as a fraction of the head size (scales with the character)
ACTOR_GAP = 150.0


def _hold_beats(story, name, first_dur, seated_poses=("sit", "type", "sit_edge")):
    """The beats of ONE actor of a multi-actor story: its own beats as written, and, while another actor acts, a hold of what it was doing (it
    keeps its seat, or stands by); it stands up only when another actor's beat takes its seat (`evicts`)."""
    out, last_pose, last_face, my_seat = [], "stand", "calm", None
    for i, b in enumerate(story["beats"]):
        if b.get("who", story["actors"][0]) == name:
            out.append(dict(b))
            if b.get("pose"):
                last_pose = b["pose"]
            my_seat = b.get("seat") if b.get("do") == "sit" else None
            last_face = b["face"]
            continue
        evicted = name in (b.get("evicts") or [])
        pose = "stand" if evicted or last_pose == "walk" else last_pose
        if pose not in seated_poses:
            my_seat = None
        dur = first_dur if (i == 0 and b.get("do") == "walk" and first_dur) else b["dur"]
        hold = {"do": "sit" if pose in seated_poses else "stand", "pose": pose, "dur": dur, "face": last_face, "look": "camera"}
        if my_seat and pose in seated_poses:
            hold["seat"] = my_seat
        out.append(hold)
        last_pose = pose
    return out



SPOT_GAP = 26.0                       # the air kept between two actors' boxes (more than the biggest idle / bit shift, so they never touch)
FRAME_MARGIN = 20.0


def _interval(kit, b, x, sc0, ysp):
    """(left, right) in set px of the whole pose (arms included) of beat `b` when its actor stands at x (a seated beat ignores x: the seat decides)."""
    pose = b["pose"]
    nat = kit.man[pose].get("native_facing", "front")
    facing = b.get("facing") or rules.default_facing(pose, nat, None, kit.anchors)
    flip = kit.flip_for(pose, facing)
    bb = kit.man[pose]["bbox"]
    if b["do"] == "sit":
        seat = kit.seat_by_id(b.get("seat"), pose)
        org, sc = kit.origin_seat(pose, flip, seat["at"]), 1.0
    else:
        sc = sc0
        org = kit.origin_floor(pose, flip, x, ysp, sc)
    xa, xb = kit.pt(pose, (bb[0], 0), flip, sc)[0], kit.pt(pose, (bb[2], 0), flip, sc)[0]
    lo, hi = org[0] + min(xa, xb), org[0] + max(xa, xb)
    return lo, hi


def solve_spots(story, kits, beats_by, walk_s):
    """Where each character that ever stands, stands (the layout solver). Hard rules over EVERY beat of the story: the whole pose of each actor (arms
    included) is inside the set and no two actors' boxes come within SPOT_GAP of each other (so they never overlap), and the union of all actors fits
    the screen (so the camera can keep everybody in the frame, never cropped). Among the layouts that satisfy them, the one nearest to where each actor
    would like to be (a sitter: by the seat; the others: the set's stand spot) that keeps heads and torsos off tall furniture. A walk beat is skipped
    (the walker enters from the edge). Returns {actor: x} or None when no layout satisfies the rules."""
    actors = story["actors"]
    A = kits[actors[0]].anchors
    sc0, ysp = A["downstage_scale"], A["stand_spot"][1]
    set_w, screen_w = kits[actors[0]].back.width, kits[actors[0]].vig.width
    T = len(story["beats"])
    stands = [n for n in actors if any(b["do"] not in ("sit", "walk") for b in beats_by[n])]
    if not stands:
        return {}
    sit_x = {}
    for n in actors:
        for b in beats_by[n]:
            if b["do"] == "sit":
                sit_x[n] = kits[n].seat_by_id(b.get("seat"), b["pose"])["at"][0]
                break
    pref = {n: sit_x.get(n, A["stand_spot"][0]) for n in stands}
    cands = [float(x) for x in range(60, int(set_w) - 59, 20)]
    cache = {}

    def iv(n, t, x):
        k = (n, t, x if beats_by[n][t]["do"] != "sit" else 0.0)
        if k not in cache:
            cache[k] = _interval(kits[n], beats_by[n][t], x, sc0, ysp)
        return cache[k]

    def furniture(n, x):
        pen = 0.0
        for b in beats_by[n]:
            if b["do"] in ("sit", "walk"):
                continue
            flip = kits[n].flip_for(b["pose"], b.get("facing") or rules.default_facing(b["pose"], kits[n].man[b["pose"]].get("native_facing", "front"), None, A))
            for bx in kits[n].boxes(b["pose"], flip, x, ysp, sc0):
                for o in A["obstacles"].values():
                    w, h = min(bx[2], o[2]) - max(bx[0], o[0]), min(bx[3], o[3]) - max(bx[1], o[1])
                    if w > 0 and h > 0:
                        pen += 1.0
        return pen

    def feasible(assign, need_union, gap):
        for t in range(T):
            if any(beats_by[n][t]["do"] == "walk" for n in actors):
                continue
            ivs = {n: iv(n, t, assign.get(n, 0.0)) for n in actors}
            for n, (l, r) in ivs.items():
                if l < 12 or r > set_w - 12:
                    return False
            for i, a in enumerate(actors):
                for b in actors[i + 1:]:
                    (la, ra), (lb, rb) = ivs[a], ivs[b]
                    if not (ra + gap <= lb or rb + gap <= la):
                        return False
            if need_union and max(r for _, r in ivs.values()) - min(l for l, _ in ivs.values()) > screen_w - 2 * FRAME_MARGIN - 24:     # 24 px of headroom for the idle sway and the bits
                return False
        return True

    import itertools
    for need_union, gap in ((True, SPOT_GAP), (False, SPOT_GAP), (False, 4.0)):
        best = None
        for combo in itertools.product(*[sorted(cands, key=lambda x, n=n: abs(x - pref[n])) for n in stands]):
            cost = sum(abs(x - pref[n]) for n, x in zip(stands, combo))
            if best is not None and cost >= best[0]:
                continue
            assign = dict(zip(stands, combo))
            if not feasible(assign, need_union, gap):
                continue
            cost += sum(150.0 * furniture(n, x) for n, x in assign.items())
            if best is None or cost < best[0]:
                best = (cost, assign)
        if best:
            return best[1]
    return None


def plan_multi(story, kits):
    """Per-actor state lists for a story with 2-3 actors: each actor is planned like a single-actor story (its beats + holds), standing spots are
    assigned one after another so no two actors overlap, and the camera follows whoever acts."""
    actors = story["actors"]
    first = story["beats"][0]
    notes, per = {"actors": {}}, {}
    # the walker first: its real walk time aligns everyone's first beat
    walk_s = None
    if first.get("do") == "walk":
        walker = first.get("who", actors[0])
        s0 = {**story, "beats": _hold_beats(story, walker, None), "extra_obstacles": {}}
        st0, n0 = plan(s0, kits[walker])
        walk_s = n0["walk"]["seconds"]
    spots, extra = {}, {}
    A = kits[actors[0]].anchors
    sc0, ysp = A["downstage_scale"], A["stand_spot"][1]
    gap = ACTOR_GAP_FRAC * HEAD_D_SCENE * sc0                     # the smallest air between two bodies: a fraction of the character's size
    reach = {}                                                    # how far an actor's arms reach from its head across ALL the poses it uses
    for name in actors:
        kit = kits[name]
        used = {b.get("pose") for b in story["beats"] if b.get("who", actors[0]) == name and b.get("pose")} | {"stand"}
        hw = 0.0
        for pose in used:
            if pose in kit.man and pose != "walk":
                bb = kit.man[pose]["bbox"]
                hx = kit.head_xy(pose, False, sc0)[0]
                hw = max(hw, abs(kit.pt(pose, (bb[0], 0), False, sc0)[0] - hx), abs(kit.pt(pose, (bb[2], 0), False, sc0)[0] - hx))
        reach[name] = hw
    for sid in {b.get("seat") for b in story["beats"] if b.get("seat")}:        # a used seat is a body too: standing actors keep clear of it
        seat = kits[actors[0]].seat_by_id(sid, "sit")
        extra[f"body_seat_{sid}"] = [seat["at"][0] - HEAD_D_SCENE * sc0 / 2 - gap, 300, seat["at"][0] + 260, 1100]
    placed = []
    beats_by = {n: _hold_beats(story, n, walk_s) for n in actors}
    solved = solve_spots(story, kits, beats_by, walk_s) if len(actors) > 1 else None
    notes["layout"] = "solver" if solved is not None else "fallback"
    sits = {n: any(b.get("who", actors[0]) == n and b.get("pose") in ("sit", "type", "sit_edge") for b in story["beats"]) for n in actors}
    for rank, name in enumerate([] if solved is not None else sorted(actors, key=lambda n: sits[n])):          # the one who never sits takes the spot nearest the seat: it stays in the frame with the sitter
        k = actors.index(name)
        kit = kits[name]
        pref = A["stand_spot"][0] + (0 if rank == 0 else (-1) ** rank * 300 * ((rank + 1) // 2))
        x, _, _ = kit.stand_x("stand", False, pref, ysp, sc0, extra)
        spots[name] = x
        body = HEAD_D_SCENE * sc0 / 2 + gap                       # the body's half-width (the head is its widest part) plus the air
        # the new actor's BODY must stay clear of the placed actor's arm reach, and its ARMS clear of the placed actor's body
        extra = {**extra, f"reach_{k}": [x - reach[name] - gap, 300, x + reach[name] + gap, 1100], f"body_{k}": [x - body, 300, x + body, 1100]}
        placed.append(name)
    if solved is not None:
        for name in actors:
            spots[name] = solved.get(name, A["stand_spot"][0])
    for name in actors:
        idx = actors.index(name)
        others = {k: v for k, v in extra.items() if not k.endswith(f"_{idx}")}
        beats = beats_by[name]
        for b in beats:
            if b["do"] != "walk":
                b.setdefault("spot", spots[name])
                if solved is not None:
                    b["exact_spot"] = True
        sa = {**story, "beats": beats, "extra_obstacles": others, "seconds": story["seconds"]}
        per[name], notes["actors"][name] = plan(sa, kits[name])
        notes["actors"][name]["spot"] = spots[name]
    n = min(len(v) for v in per.values())
    per = {k: v[:n] for k, v in per.items()}
    if first.get("do") == "walk":                                 # a walker's path crosses a character already on the set: that character is not drawn until the walker is
        walker = first.get("who", actors[0])                      # past (it fades in over 6 frames), so nobody ever overlaps another
        wk = [i for i, st in enumerate(per[walker]) if st.get("walk")]
        if wk:
            n_w = wk[-1] + 1
            L = min(kits[walker].state_boxes(per[walker][i])["full"][0] for i in wk)
            R = max(kits[walker].state_boxes(per[walker][i])["full"][2] for i in wk)
            for o in actors:
                if o == walker:
                    continue
                b0 = kits[o].state_boxes(per[o][0])["full"]
                if b0[2] > L - SPOT_GAP and b0[0] < R + SPOT_GAP:
                    for i in range(min(n, n_w + 6)):
                        per[o][i]["alpha"] = 0.0 if i < n_w else (i - n_w + 1) / 7.0
                    notes.setdefault("fade_in", []).append(o)
    return per, notes


def _acting_layer(per, story, fps, kits=None):
    """The acting layer on per-actor state lists (acting.py): idle life, the beats' eyes and secondary actions, then the silent listener reactions.
    Returns the reactions as data (for the notes and the tests)."""
    beats = story["beats"]
    actors = list(per)
    for k, name in enumerate(actors):
        acting.idle_life(per[name], beats, fps, seed=k * 1.9)

    def other_x(me):
        return lambda i: next((per[o][min(i, len(per[o]) - 1)].get("cx") for o in actors if o != me), None)
    for name in actors:
        acting.apply_beat_acting(per[name], beats, fps, who=name if len(actors) > 1 else None, others_x=other_x(name) if len(actors) > 1 else None)
    reactions = acting.apply_reactions(per, beats, fps)
    acting.fill_still(per, fps)                                    # no pose is held still for much more than 3 s
    if kits:
        story.setdefault("_pose_bits", [])
        story["_pose_bits"] = acting.apply_pose_bits(per, kits)    # a bit with a body pose (and a sheet that has it) shows that pose; else it stays a face/body-shift bit
    return reactions


def scene_plan(story, kits):
    """Everything about a multi-actor video before a single pixel is drawn: the states of every actor with the acting layer applied, and the camera.
    The camera keeps every actor fully in the frame (it frames them together when they fit, follows the speaker otherwise, and is clamped so no actor's
    box ever leaves the frame once the layout solver put them all on one screen). Returns (per, notes, cams)."""
    per, notes = plan_multi(story, kits)
    actors = story["actors"]
    n = len(per[actors[0]])
    beats = story["beats"]
    fps = story["fps"]
    notes["reactions"] = _acting_layer(per, story, fps, kits)
    notes["pose_bits"] = story.get("_pose_bits", [])
    screen_w, set_w = kits[actors[0]].vig.width, kits[actors[0]].back.width
    who_acts = [beats[min(per[actors[0]][i]["beat"], len(beats) - 1)].get("who", actors[0]) for i in range(n)]
    synth, ext = [], []
    for i in range(n):
        boxes = [kits[a].state_boxes(per[a][i])["full"] for a in actors if per[a][i].get("alpha", 1.0) > 0.5]
        L, R = min(b[0] for b in boxes), max(b[2] for b in boxes)
        me = per[who_acts[i]][i]
        cx = me.get("cx", me["org"][0])
        fits = len(boxes) > 1 and R - L <= screen_w - 2 * 8
        if fits:                                                       # everybody that fits the frame is framed together (the listener's reaction is seen); the frame sits
            lo, hi = R + 8 - screen_w, L - 8                           # halfway between "centred" and "as far right as everybody still fits", which shows more of a desk
            cx = min(max(0.5 * ((L + R) / 2 - 0.5 * screen_w + hi), lo), hi) + 0.5 * screen_w
        synth.append({"cx": cx, "walk": me.get("walk")})
        ext.append((L, R, fits))
    follow_camera(synth, set_w, screen_w, lead=0.5 if len(actors) > 1 else 0.42, fps=fps)
    for i, (L, R, fits) in enumerate(ext):                             # containment: nobody is ever cropped by the frame
        if fits:
            c = min(max(synth[i]["cam"], R + 8 - screen_w), L - 8)
            synth[i]["cam"] = min(max(c, 0.0), set_w - screen_w)
    return per, notes, [s["cam"] for s in synth]



ZOOM_FOCUS_Y = 700.0                   # the zoom pivots at this height (between the heads and the feet): heads and feet move the least


def zoom_image(img, s, fx, fy=ZOOM_FOCUS_Y):
    """Zoom a finished scene picture by s about (fx, fy) (the picture keeps its size)."""
    if s <= 1.0005:
        return img
    W, H = img.size
    box = (fx - fx / s, fy - fy / s, fx + (W - fx) / s, fy + (H - fy) / s)
    return img.resize((W, H), Image.BICUBIC, box=box)


def safe_zoom(L, R, top, bottom, W, H, fx, fy=ZOOM_FOCUS_Y, cap=acting.ZOOM_PUNCH):
    """The biggest zoom that keeps every actor box (screen px: x from L to R, y from top to bottom) inside the frame and the feet out of the bottom 18 %."""
    s = cap
    if L < fx:
        s = min(s, fx / max(1e-6, fx - L))
    if R > fx:
        s = min(s, (W - fx) / max(1e-6, R - fx))
    if top < fy:
        s = min(s, fy / max(1e-6, fy - top))
    if bottom > fy:
        s = min(s, (H * 0.84 - fy) / max(1e-6, bottom - fy))
    return max(1.0, s * 0.995)


def zoomed_top(top, H=1280):
    """Where the highest actor box ends up at the biggest zoom (the caption band is computed from this)."""
    return ZOOM_FOCUS_Y + (top - ZOOM_FOCUS_Y) * acting.ZOOM_PUNCH


def _draw_alpha(kit, canvas, st, cam):
    a = st.get("alpha", 1.0)
    if a >= 1.0:
        return kit.draw_actor(canvas, st, cam)
    return canvas if a <= 0.0 else Image.blend(canvas, kit.draw_actor(canvas, st, cam), a)


def beat_tops(per, kits, beats, actors):
    """{beat: the highest actor box top (zoomed) during that beat}: the caption of a beat is placed under this, so it is as large as the free room allows."""
    from collections import defaultdict
    best = defaultdict(lambda: 1e9)
    ref = per[actors[0]]
    for i, st in enumerate(ref):
        for a in actors:
            if per[a][i].get("alpha", 1.0) > 0.5:
                best[st["beat"]] = min(best[st["beat"]], kits[a].state_boxes(per[a][i])["full"][1])
    return {b: zoomed_top(v) for b, v in best.items()}


def caption_band(boxes_top: float, H: int, hook_active: bool) -> tuple:
    """The free band for the caption: from the platform's top bar (10.5 % of the height; below the hook bubble while it shows) down to just above the
    highest actor box (so it never covers a character), and never below the UI-safe line."""
    top = H * (captions.HOOK_BOTTOM if hook_active else captions.BAND_TOP) + 6
    bottom = min(boxes_top - 10, H * captions.CAPTION_BOTTOM)
    return top, bottom


def render_multi(story, out, kits, progress=None):
    """Draw a multi-actor story: every actor's states, the camera keeping everybody in the frame, the caption chunks (clear of the characters) and the hook bubble."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    per, notes, cams = scene_plan(story, kits)
    actors = story["actors"]
    n = len(per[actors[0]])
    beats = story["beats"]
    fps, blinks = story["fps"], story["blinks"]
    caps = acting.caption_track(per[actors[0]], beats, fps)
    hooks = acting.hook_track(n, fps, story.get("hook"))
    notes["sfx"] = acting.sfx_events(per[actors[0]], beats, fps)
    base = kits[actors[0]]
    H = base.back.height
    tops = beat_tops(per, kits, beats, actors)
    notes["caption_band"] = {int(k): round(v, 1) for k, v in tops.items()}
    zooms = acting.zoom_track(per, beats, fps)
    W = base.vig.width
    notes["zoom_max"] = 1.0
    for i in range(n):
        sts = []
        for k, name in enumerate(actors):
            st = per[name][i]
            st["cam"] = cams[i]
            st["expr"] = st["face"]
            st["blink"] = any(abs(i / fps - b - 0.25 * k) < 1.5 / fps for b in blinks)       # actors do not blink in lockstep
            sts.append((kits[name], st))
        img = base.draw_scene(sts)
        vis = [kits[a].state_boxes(per[a][i])["full"] for a in actors if per[a][i].get("alpha", 1.0) > 0.5]
        L, R = min(b[0] for b in vis) - cams[i], max(b[2] for b in vis) - cams[i]
        zs = min(zooms[i], safe_zoom(L, R, min(b[1] for b in vis), max(b[3] for b in vis), W, H, (L + R) / 2))
        notes["zoom_max"] = max(notes["zoom_max"], zs)
        img = zoom_image(img, zs, (L + R) / 2)                       # punch-in on emphasis words, slow push on stillness (capped so nobody is cropped)
        band = caption_band(tops[per[actors[0]][i]["beat"]], H, hooks[i] is not None)
        img = captions.overlay(img, caps[i], hooks[i], story.get("hook"), round(acting.HOOK_SECONDS * fps), band)
        img.save(out / f"{i + 1:04d}.png")
        if progress and i % 12 == 0:
            progress(i + 1, n)
    notes["frames"] = n
    (out / "info.json").write_text(json.dumps(notes, indent=1, default=str))
    return n, notes


def render_frames(story, out, kit=None, progress=None):
    """Draw every frame of a kit story into `out` (PNGs 0001...). `kit` is a Kit (default: the story's cast id and set)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if isinstance(kit, dict):                                  # several actors: {name: Kit}
        return render_multi(story, out, kit, progress)
    if kit is None:
        set_id = sets.pick(" ".join(str(b.get("text", "")) for b in story["beats"]) + " " + story.get("title", ""), story.get("set"))["set"]
        kit = Kit(story["character"], sets.draw(set_id))
    states, notes = plan(story, kit)
    fps = story["fps"]
    blinks = story["blinks"]
    changes = sorted(story.get("face_changes", []), key=lambda c: c["t"])
    notes["reactions"] = _acting_layer({"main": states}, story, fps, {"main": kit})
    notes["pose_bits"] = story.get("_pose_bits", [])
    caps = acting.caption_track(states, story["beats"], fps)
    hooks = acting.hook_track(len(states), fps, story.get("hook"))
    notes["sfx"] = acting.sfx_events(states, story["beats"], fps)
    top_of_actors = zoomed_top(min(kit.state_boxes(st)["full"][1] for st in states))
    zooms = acting.zoom_track({"main": states}, story["beats"], fps)
    for i, st in enumerate(states):
        t = i / fps
        expr = st["face"]
        for c in changes:
            if t >= c["t"] and st["face"] == c.get("from", "happy"):
                expr = c["face"]
        st["expr"] = expr
        st["blink"] = any(abs(t - b) < 1.5 / fps for b in blinks)
        bx = kit.state_boxes(st)["full"]
        W = kit.vig.width
        cx0 = st.get("cam", 0.0)
        L, R = bx[0] - cx0, bx[2] - cx0
        zs = min(zooms[i], safe_zoom(L, R, bx[1], bx[3], W, kit.back.height, (L + R) / 2))
        img = captions.overlay(zoom_image(kit.draw(st), zs, (L + R) / 2), caps[i], hooks[i], story.get("hook"), round(acting.HOOK_SECONDS * fps),
                               caption_band(top_of_actors, kit.back.height, hooks[i] is not None))
        img.save(out / f"{i + 1:04d}.png")
        if progress and i % 12 == 0:
            progress(i + 1, len(states))
    (out / "info.json").write_text(json.dumps({"frames": len(states), **notes}, indent=1, default=str))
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
