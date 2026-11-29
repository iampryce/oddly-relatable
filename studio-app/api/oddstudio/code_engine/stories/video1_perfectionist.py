"""Video 1, "Perfectionist vs Consistency", hand-keyframed (from anim.py v6, unchanged keyframes). Kept as the
regression test that the generic renderer (scene.py) draws exactly what v6 drew; new stories are story JSON compiled
by compiler.py, which is how Video 1 is made from now on (stories/json/video1_perfectionist.json).

PERFECTIONIST (PERF_SPEC): places ONE block, measures it with a tape, checks it with a spirit
level (the bubble won't settle), nudges it, sighs, measures again and again, then reaches for a second block (23-25 s)
and slumps. CONSISTENCY (CONS_SPEC): builds the full nine-block wall, shrugs at the crooked one, ends
proud. Final set: construction_sunset (render_set.py B).
"""
from ..characters import resolve
from ..props import grips
from ..timeline import Rig, clamp

# ---------- scene ----------
HEAP = [
    (270, 676, 0.30), (352, 680, -0.32), (232, 728, -0.12), (318, 727, 0.16),
    (126, 759, -0.58), (448, 760, 0.52), (362, 777, 0.06), (277, 776, -0.05), (192, 777, 0.03),
]
WALL = [
    (702, 777, 0.0), (784, 777, 0.01), (866, 777, -0.01),
    (702, 731, 0.0), (784, 731, 0.0), (866, 731, 0.01),
    (708, 682, 0.17), (784, 685, 0.0), (866, 685, -0.01),
]
BLINK_P = [2.6, 5.4, 8.2, 11.9, 17.0, 21.0, 25.4]
BLINK_C = [2.2, 6.1, 9.8, 13.5, 17.6, 23.1]

FACE0 = dict(eye=1.0, brow=0.0, brow_y=0.0, mc=0.4, mo=0.0, px=-0.7, py=0.6, happy=0.0)
BODY0 = dict(crouch=0.0, lean=0.0, sh=0.0, htilt=0.0, hdy=0.0, shake=0.0,
             hw=0.0, hlx=0.0, hly=0.0, hrx=0.0, hry=0.0)


def build_perf():
    P = Rig(x=420.0, tool=0.0, bub=0.0, **BODY0, **FACE0)
    hx, hy, hr = HEAP[0]
    wx, wy, wr = WALL[0]
    B = Rig(bx=hx, by=hy, br=hr, bf=1.0)
    sw = wx - 125
    TL, TR = (wx - 42, wy - 27), (wx + 42, wy - 27)      # tape measure hands
    LL, LR = (wx - 60, wy - 38), (wx + 60, wy - 38)      # spirit level hands
    # beat 1: carries a block, places it, measures it with a tape, frowns
    gl, gr = grips(hx, hy, hr)
    P.set(0.4, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
    P.move(0.4, 1.0, crouch=0.5, lean=-0.38, hw=1, px=-1, py=1, mc=0.3)
    B.move(1.0, 1.5, bx=470, by=612, br=0.0)
    P.move(1.0, 1.5, crouch=0.04, lean=0, px=1, py=0.4)
    P.move(1.5, 2.3, x=sw)
    B.move(1.5, 2.3, bx=sw + 50)
    P.move(2.3, 2.8, crouch=0.6, lean=0.3, py=1, px=0.8)
    B.move(2.3, 2.8, bx=wx, by=wy, br=wr)
    gl, gr = grips(wx, wy, wr)
    P.set(2.8, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
    P.move(2.8, 3.2, crouch=0, lean=0, hw=0, px=0.9, py=1)
    P.move(3.2, 3.7, x=615)
    P.set(3.7, tool=1, hlx=TL[0], hly=TL[1], hrx=TR[0], hry=TR[1])
    P.move(3.7, 4.2, crouch=0.6, lean=0.25, hw=1, py=1, px=0.6)
    P.move(4.4, 5.4, eye=0.7, brow=-0.7, mc=-0.5)
    P.move(4.6, 5.0, hrx=TR[0] + 7)
    P.move(5.0, 5.4, hrx=TR[0])
    # beat 2: spirit level, bubble won't settle, nudges block, checks again
    P.set(6.0, tool=2)
    P.move(6.0, 6.5, hlx=LL[0], hly=LL[1], hrx=LR[0], hry=LR[1])
    P.move(6.5, 7.2, bub=1.0)
    P.move(6.8, 7.6, brow=0.85, eye=0.55, mc=-0.15, htilt=-0.12)
    P.set(7.8, tool=0)
    P.move(7.8, 8.2, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
    B.move(8.3, 8.6, bx=wx + 5, br=0.04)
    B.move(8.6, 8.9, bx=wx - 2, br=-0.03)
    B.move(8.9, 9.2, bx=wx, br=0.0)
    P.set(9.4, tool=2, bub=-0.8)
    P.move(9.4, 9.9, hlx=LL[0], hly=LL[1], hrx=LR[0], hry=LR[1])
    P.move(9.9, 10.6, bub=0.6)
    P.move(10.6, 11.2, bub=-0.35)
    P.move(10.2, 11.0, htilt=0.1, eye=0.6, brow=0.7)
    # beat 3: stands up and sighs, then gets the tape out again
    P.set(12.0, tool=0)
    P.move(12.0, 12.6, crouch=0, lean=0, hw=0, py=1, px=0.9, htilt=0)
    P.move(12.9, 13.6, sh=-9, hdy=-6, eye=0.95, brow=0.4, mc=-0.1)
    P.move(13.6, 14.9, sh=16, hdy=12, eye=0.28, mo=0.55, mc=-0.5, brow=0.9)
    P.move(14.9, 15.7, mo=0.0, eye=0.5)
    P.set(16.0, tool=1, hlx=TL[0], hly=TL[1], hrx=TR[0], hry=TR[1])
    P.move(16.0, 16.7, crouch=0.6, lean=0.25, hw=1, sh=0, hdy=0, py=1, px=0.6)
    # beat 4: measures again and again, frowning harder
    P.move(18.0, 18.8, eye=0.8, brow=-1.0, mc=-0.9)
    P.move(18.6, 19.2, hrx=TR[0] + 8)
    P.move(19.2, 19.8, hrx=TR[0] - 4)
    P.move(19.8, 20.4, hrx=TR[0] + 6)
    P.move(20.4, 21.0, shake=1, eye=0.62, hrx=TR[0])
    P.move(22.0, 22.4, shake=0)
    # beat 5: finally reaches for a second block, stares at it, slumps
    P.set(22.5, tool=0)
    P.move(22.5, 23.0, crouch=0, lean=0, hw=0)
    h1x, h1y, h1r = HEAP[1]
    B1 = Rig(bx=h1x, by=h1y, br=h1r, bf=1.0)
    P.move(23.0, 23.8, x=h1x + 125, px=-1, py=0.6)
    g1l, g1r = grips(h1x, h1y, h1r)
    P.set(23.8, hlx=g1l[0], hly=g1l[1], hrx=g1r[0], hry=g1r[1])
    P.move(23.8, 24.4, crouch=0.3, lean=-0.35, hw=1, py=1, px=-0.8)
    B1.move(24.4, 25.2, bx=h1x + 230, by=515, br=0.0)
    P.move(24.4, 25.2, crouch=0, lean=0.04, px=1, py=0.3, brow=-0.6, eye=0.75)
    B1.move(25.7, 26.9, bx=h1x + 195, by=650, br=0.08)
    P.move(25.7, 27.3, sh=22, lean=0.12, crouch=0.24, hdy=20, htilt=0.12, eye=0.45, brow=0.85,
           mc=-0.8, px=0.6, py=1)
    P.move(27.6, 28.2, mo=0.3, eye=0.3)
    P.move(28.2, 29.2, mo=0.0, eye=0.42)
    return P, [(B, 1.0, 2.8), (B, 8.2, 9.3), (B1, 24.4, 1e9)]


def build_cons():
    face = dict(FACE0, mc=0.6, brow=0.25, px=-0.5, py=0.4)
    C = Rig(x=560.0, **BODY0, **face)
    blocks = []
    starts = [0.3 + 2.75 * i for i in range(7)]
    T1 = starts[6] + 2.4
    starts += [T1 + 1.8, T1 + 1.8 + 2.75]
    crw = {777: 0.6, 731: 0.38, 685: 0.18, 682: 0.18}
    for i, s in enumerate(starts):
        hx, hy, hr = HEAP[i]
        wx, wy, wr = WALL[i]
        sh_ = max(255, hx + 125)
        sw = wx - 125
        crh = clamp((hy - 640) / 150, 0, 1) * 0.55 + 0.1
        B = Rig(bx=hx, by=hy, br=hr, bf=1.0)
        C.move(s, s + 0.7, x=sh_, px=-1, py=0.6, hw=0, crouch=0, lean=0)
        gl, gr = grips(hx, hy, hr)
        C.set(s + 0.7, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
        C.move(s + 0.7, s + 1.0, crouch=crh, lean=-0.35, hw=1, py=1, px=-0.8)
        B.move(s + 1.0, s + 1.3, bx=sh_ + 50, by=612, br=0.0)
        C.move(s + 1.0, s + 1.3, crouch=0.04, lean=0, px=1, py=0.4)
        C.move(s + 1.3, s + 1.95, x=sw)
        B.move(s + 1.3, s + 1.95, bx=sw + 50)
        C.move(s + 1.95, s + 2.3, crouch=crw[wy], lean=0.3, py=1, px=0.8)
        B.move(s + 1.95, s + 2.3, bx=wx, by=wy, br=wr)
        gl, gr = grips(wx, wy, wr)
        C.set(s + 2.3, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
        C.move(s + 2.3, s + 2.7, crouch=0, lean=0, hw=0, px=0.3, py=0.3)
        C.move(s + 2.35, s + 2.5, hdy=7)
        C.move(s + 2.5, s + 2.7, hdy=0)
        blocks.append((B, s + 1.0, s + 2.3))
        if i == 6:  # crooked block -> shrug
            x6 = sw
            C.move(T1, T1 + 0.35, px=1, py=0.6, brow=0.75, mc=0.0)
            C.set(T1 + 0.35, hlx=x6 - 118, hly=548, hrx=x6 + 118, hry=548)
            C.move(T1 + 0.35, T1 + 0.8, hw=1, sh=-14, htilt=0.16, brow=0.9, mc=0.75, eye=0.0, happy=1)
            C.move(T1 + 1.25, T1 + 1.7, hw=0, sh=0, htilt=0, eye=1.0, mc=0.6, brow=0.25)
    # proud ending
    xe = WALL[8][0] - 125 - 85
    t0 = starts[8] + 2.85
    C.move(t0, t0 + 0.9, x=xe, px=1, py=0.3)
    C.set(t0 + 0.9, hlx=xe - 46, hly=670, hrx=xe + 46, hry=670)
    C.move(t0 + 0.9, t0 + 1.4, hw=1, sh=-6, lean=-0.03, mc=1.0, mo=0.45, eye=0.0, brow=0.5, htilt=-0.06)
    C.move(t0 + 1.8, t0 + 2.2, hdy=-5)
    C.move(t0 + 2.2, t0 + 2.6, hdy=0)
    return C, blocks



def _objects(lifted, actor_id):
    """The nine heap blocks as scene objects: the ones the character lifts keep their keyframed rig and get their hold
    windows; the rest stay where they are. (anim.py matched lifted blocks to heap blocks by their start position.)"""
    objs = []
    for i, (hx, hy, hr) in enumerate(HEAP):
        rig, holds = None, []
        for B, ts, te in lifted:
            if B.T['bx'].k[0][1] == hx and B.T['by'].k[0][1] == hy:
                rig = rig or B
                holds.append((actor_id, ts, te))
        objs.append({"id": f"block{i}", "prop": "block", "rig": rig or Rig(bx=hx, by=hy, br=hr, bf=1.0),
                     "z": -i, "holds": holds})
    return objs


# The two builders as character specs (v1): exactly anim.py v6's 'perf' and 'cons' looks.
PERF_SPEC = {"spec_version": 1, "name": "The perfectionist builder", "body": {"width": 25 / 28, "height": 1.0},
             "skin_tone": "#FFFFFF", "hair": {"type": "short", "colour": "#2E2A29"},
             "headgear": {"type": "hard_hat", "colour": "#F4F4F2"}, "top": {"colour": "#6FA8DC", "neckline": "v"},
             "shoes": {"colour": "#4A3B30", "size": 1.0}, "hands": {"colour": "#9AA3AD"},
             "accessories": ["glasses", "tool_belt"], "signature_prop": "spirit_level"}
CONS_SPEC = {"spec_version": 1, "name": "The consistent builder", "body": {"width": 33 / 28, "height": 1.0},
             "skin_tone": "#FFFFFF", "hair": {"type": "short", "colour": "#2E2A29"},
             "headgear": {"type": "hard_hat", "colour": "#F5C518"}, "top": {"colour": "#F08A3C", "neckline": "v"},
             "shoes": {"colour": "#6B4226", "size": 21 / 19}, "hands": {"colour": "#D9A066"},
             "accessories": ["tool_belt"], "signature_prop": "block",
             "face": {"mc": 0.6, "brow": 0.25, "px": -0.5, "py": 0.4}}


def build(set_name: str = "construction_sunset") -> dict:
    """The story as a generic scene (scene.py): fresh rigs every call (keyframes are added while building)."""
    perf, perf_blocks = build_perf()
    cons, cons_blocks = build_cons()

    def panel(pid, label, spec, rig, lifted, blinks):
        return {"id": pid, "set": set_name, "label": {"text": label, "position": "top"},
                "actors": [{"id": pid + "-1", "spec": resolve(spec), "rig": rig, "blinks": blinks}],
                "objects": _objects(lifted, pid + "-1")}
    return {
        "id": "video1_perfectionist", "fps": 24, "seconds": 32.0, "size": [1080, 1920],
        "layout": {"type": "stack", "divider": 10}, "default_set": "construction_sunset",
        "panels": [panel("top", "PERFECTIONIST", PERF_SPEC, perf, perf_blocks, BLINK_P),
                   panel("bottom", "CONSISTENCY", CONS_SPEC, cons, cons_blocks, BLINK_C)],
        "end_card": {"start": 30.0, "fade": 0.4, "dim": 0.62, "y": 1920 / 2 - 130,
                     "lines": [{"text": "Consistency beats", "size": 78, "colour": "#FFFFFF"},
                               {"text": "perfection.", "size": 78, "colour": "#FFFFFF"},
                               {"text": "Just start.", "size": 104, "colour": "#FFD24A"}]},
    }
