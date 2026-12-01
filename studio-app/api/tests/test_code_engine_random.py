"""The genericity proof for the code engine: stories built ONLY from the registries (random set, panel layout, cast, props,
furniture, actions, beat count) must compile and render, with no story-specific code anywhere.

A story is grown step by step: a random action with random parameters (targets drawn from what the panel really has) is
added, the REAL compiler is asked whether the story is still valid (no flags), and the step is kept only if it is. So a
story that comes out is valid by the compiler's own rules, and the test fails if the registries and the compiler ever
disagree (a new action that crashes the compiler or renderer, a prop an action cannot handle, a set that does not draw).

Needs pycairo (CI has it). No network, no spend."""
import random
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import cairo  # noqa: F401
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False

N_STORIES = 20


def random_person(rnd, i):
    """A character on the stickman style lock: 1-2 identity details (hair, headwear, glasses, a small accessory) with at most ONE
    accent colour on them; everything else is the lock's fixed look (filled in by the compiler)."""
    from oddstudio.code_engine import characters as C
    s = C.schema()
    feats = rnd.sample(["hair", "headgear", "glasses", "accessory"], rnd.randint(1, 2))
    accent = "#%06X" % rnd.randrange(0x1000000)
    spec = {"spec_version": 1, "name": f"Person{i}",
            "body": {"width": rnd.choice(["slim", "average", "broad", round(rnd.uniform(0.7, 1.5), 2)]),
                     "height": rnd.choice(["short", "average", "tall", round(rnd.uniform(0.9, 1.1), 2)])},
            "hair": {"type": "none"}, "headgear": {"type": "none"}, "accessories": [],
            "signature_prop": rnd.choice([None] + [p for p in s["signature_prop"]])}
    carrier = rnd.choice([f for f in feats if f in ("hair", "headgear")] or [None])     # the item that carries the accent colour
    if "hair" in feats:
        spec["hair"] = {"type": rnd.choice([h for h in s["hair.type"] if h != "none"]), "colour": accent if carrier == "hair" else "#222222"}
    if "headgear" in feats:
        spec["headgear"] = {"type": rnd.choice([h for h in s["headgear.type"] if h != "none"]),
                            "colour": accent if carrier == "headgear" else "#222222"}
    if "glasses" in feats:
        spec["accessories"].append("glasses")
    if "accessory" in feats:
        spec["accessories"].append("pencil")
    return spec


def random_panel(rnd, pid, sets, props_mod, cast_ids):
    from oddstudio.code_engine import sets as sets_mod
    kinds = {k: [p.id for p in props_mod.PROPS.values() if p.kind == k] for k in ("object", "furniture")}
    set_ = rnd.choice(sets)
    allowed = sets_mod.allowed_furniture(set_)               # furniture this set can hold (None = any)
    can = lambda f: allowed is None or f in allowed
    items, furn_ids = [], {}
    if can("desk") and rnd.random() < 0.55:                    # a desk, usually with a chair beside it
        items.append({"id": f"{pid}_desk", "prop": "desk", "at": rnd.choice(["left", "center", "right"])})
        furn_ids["desk"] = f"{pid}_desk"
        if can("chair") and rnd.random() < 0.8:
            items.append({"id": f"{pid}_chair", "prop": "chair", "at": f"{pid}_desk"})
    if can("counter") and "desk" not in furn_ids and rnd.random() < 0.35:   # a counter or workbench: a surface to stand at
        items.append({"id": f"{pid}_counter", "prop": "counter", "at": rnd.choice(["left", "center", "right"])})
        furn_ids["desk"] = f"{pid}_counter"
    if can("bed") and rnd.random() < 0.3:
        items.append({"id": f"{pid}_bed", "prop": "bed", "at": "center"})
    if can("chair") and rnd.random() < 0.2 and "desk" not in furn_ids:
        items.append({"id": f"{pid}_seat", "prop": "chair", "at": rnd.choice(["left", "center", "right"])})
    objs = rnd.sample(kinds["object"], rnd.randint(1, min(4, len(kinds["object"]))))
    for k, prop in enumerate(objs):
        it = {"id": f"{pid}_{prop}{k}", "prop": prop}
        if "desk" in furn_ids and rnd.random() < 0.7:
            it.update(on=furn_ids["desk"], at=rnd.choice(["left", "center", "right"]))
        else:
            it["at"] = rnd.choice(["left", "center", "right", round(rnd.uniform(150, 850))])
        items.append(it)
    scene = {"items": items[:12]}
    if rnd.random() < 0.35:                                    # a pile and somewhere to put things
        prop = rnd.choice(kinds["object"])
        scene["piles"] = [{"id": f"{pid}_pile", "prop": prop, "count": rnd.randint(2, 5), "at": "left"}]
        scene["slots"] = [{"id": f"{pid}_slots", "prop": prop, "cols": rnd.randint(1, 3), "rows": rnd.randint(1, 2), "at": "right"}]
    return {"id": pid, "label": rnd.choice([None, rnd.choice(["MORNING", "NIGHT", "BEFORE", "AFTER", "SAVER", "SPENDER"])]),
            "set": set_, "cast": cast_ids, "scene": scene}


def target_choices(panel, cast):
    """What a step's `target` may name in this panel (everything real: items, piles, slot groups, anchors)."""
    sc = panel["scene"]
    return ([it["id"] for it in sc["items"]] + [p["id"] for p in sc.get("piles", [])] + [g["id"] for g in sc.get("slots", [])]
            + ["left", "center", "right"])


def random_story(seed):
    """The story for this seed: grown with the fast compile (no framing), then compiled in full (framing and crop check). If
    the full compile still flags something (actors that cannot be framed together), grow another from the same seed."""
    from oddstudio.code_engine import compiler
    for salt in range(12):
        story = _grow(seed, salt)
        if not compiler.compile_story(story)["flags"]:
            return story
    raise AssertionError(f"seed {seed}: no story that frames cleanly in 12 tries")


def _grow(seed, salt):
    from oddstudio.code_engine import actions, compiler, props, sets
    rnd = random.Random(seed if salt == 0 else seed * 7919 + salt)
    for _ in range(60):                                        # roll a set-up; keep the first one the compiler accepts
        n_panels = rnd.choice([1, 2, 2])                        # 9:16: at most 2 stacked panels by default
        layout = "single" if n_panels == 1 else "stack"            # side by side is not available in 9:16
        characters, panels = {}, []
        for k in range(n_panels):
            cast = []
            for j in range(rnd.randint(1, 2)):
                cid = f"c{k}{j}"
                characters[cid] = random_person(rnd, len(characters))
                cast.append(cid)
            panels.append(random_panel(rnd, f"p{k}", [s for s in sets.SETS if sets.SETS[s]["type"] == "code"], props, cast))
        story = {"schema_version": 1, "idea": f"random {seed}", "title": f"random {seed}", "style": "code_vector",
                 "layout": layout, "characters": characters, "panels": panels, "beats": [],
                 "end_card": rnd.choice([None, {"lines": ["Random", "story."], "seconds": 2}])}
        story["beats"] = [{"beat": 1, "seconds": 5, "steps": {p["id"]: [{"who": c, "action": "idle"} for c in p["cast"]]
                                                               for p in panels}}]
        if not compiler.compile_story(story, frame=False)["flags"]:
            break
    else:
        raise AssertionError(f"seed {seed}: no valid set-up in 60 tries")
    story["beats"] = []
    names = list(actions.ACTIONS)
    for b in range(rnd.randint(3, 6)):
        beat = {"beat": b + 1, "seconds": round(rnd.uniform(4, 7), 1), "steps": {}}
        story["beats"].append(beat)
        for panel in panels:
            beat["steps"][panel["id"]] = []
            for who in panel["cast"]:
                for _ in range(rnd.randint(1, 3)):
                    for attempt in range(8):
                        step = {"who": who, "action": rnd.choice(names), "emotion": rnd.choice(list(actions.EMOTIONS))}
                        if rnd.random() < 0.6:
                            step["target"] = rnd.choice(target_choices(panel, characters))
                        beat["steps"][panel["id"]].append(step)
                        if not compiler.compile_story(story, frame=False)["flags"]:
                            break
                        beat["steps"][panel["id"]].pop()
                    else:
                        idle = {"who": who, "action": "idle", "emotion": "calm"}
                        beat["steps"][panel["id"]].append(idle)
                        if compiler.compile_story(story, frame=False)["flags"]:
                            beat["steps"][panel["id"]].pop()
    return story


def sample_times(seconds, dt=0.1):
    n = int(seconds / dt)
    return [min(seconds, i * dt) for i in range(n + 1)]


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class RandomCombinationTests(unittest.TestCase):
    def test_twenty_random_stories_from_the_registries_compile_and_render(self):
        from oddstudio.code_engine import characters, compiler
        from oddstudio.code_engine.scene import frame
        used_actions, used_sets, used_props, layouts = set(), set(), set(), set()
        for seed in range(N_STORIES):
            story = random_story(seed)
            res = compiler.compile_story(story)
            self.assertEqual(res["flags"], [], f"seed {seed}: {res['flags']}")
            self.assertTrue(res["plan"], f"seed {seed}: no steps survived")
            sc = res["scene"]
            for t in (sc["seconds"] * 0.25, sc["seconds"] * 0.6):
                data = bytes(frame(sc, t).get_data())
                self.assertGreater(len(set(data[:: 4 * 997])), 15, f"seed {seed}: blank still at {t:.1f}s")
            used_actions |= {p["action"] for p in res["plan"]}
            used_sets |= {p["set"] for p in sc["panels"]}
            used_props |= {o["prop"] for p in sc["panels"] for o in p["objects"]} | {f["prop"] for p in sc["panels"] for f in p["furniture"]}
            layouts.add(sc["layout"]["type"])
            self.rules(seed, story, res, sc, characters)
        # the stories together really exercised the registries (not copies of the same thing)
        self.assertGreaterEqual(len(used_actions), 12, sorted(used_actions))
        self.assertGreaterEqual(len(used_sets), 5, sorted(used_sets))
        self.assertGreaterEqual(len(used_props), 8, sorted(used_props))
        self.assertGreaterEqual(len(layouts), 2)

    def rules(self, seed, story, res, sc, characters):
        """The layout rules hold in every generated story, checked here independently of the compiler's own flags."""
        from oddstudio.code_engine import autoframe, props, sets
        panels = sc["panels"]
        self.assertTrue(len(panels) <= 2, f"seed {seed}: more than 2 stacked panels")
        item_ids = {it["id"] for pn in story["panels"] for it in pn["scene"]["items"]}
        lifts_ok = [(p["start"], p["end"]) for p in res["plan"] if p["action"] in ("jump", "celebrate")]
        # while an actor is changing posture (sitting, rising, going to bed, waking) the furniture rule is not applied
        moving = {(p["panel"], p["who"]): [] for p in res["plan"]}
        for p in res["plan"]:
            if p["action"] in ("sit", "stand_up", "sleep", "wake_up"):
                moving[(p["panel"], p["who"])].append((p["start"], p["end"]))
        for p in panels:
            self.assertFalse(p["label"] and re.fullmatch(r"[Pp]\d*", p["label"]["text"]), f"seed {seed}: debug label")
            allowed = sets.allowed_furniture(p["set"])
            for f in p["furniture"]:                                       # furniture belongs in the set
                self.assertTrue(allowed is None or f["prop"] in allowed, f"seed {seed}: {f['prop']} in {p['set']}")
            for a in p["actors"]:
                spec = a["spec"]                                           # the stickman lock's fixed look
                self.assertEqual((spec["skin_tone"], spec["body_style"], spec["blush"]), ("#FFFFFF", "line", False), f"seed {seed}")
                self.assertEqual(spec["bottom"]["type"], "none", f"seed {seed}")
            blockers = [(f["x"] - props.get_prop(f["prop"]).w / 2, f["x"] + props.get_prop(f["prop"]).w / 2, f["id"]) for f in p["furniture"]
                        if "lie" in props.get_prop(f["prop"]).anchors or
                        ("surface" in props.get_prop(f["prop"]).anchors and not props.get_prop(f["prop"]).anchors.get("standing"))]
            for t in sample_times(sc["seconds"]):
                rigs = {a["id"]: a["rig"](t) for a in p["actors"]}
                # 1. no overlapping actors, at any moment
                ids = list(rigs)
                for i in range(len(ids)):
                    for j in range(i + 1, len(ids)):
                        need = 120 + 110 * max(rigs[ids[i]]["lie"], rigs[ids[j]]["lie"])
                        self.assertGreaterEqual(abs(rigs[ids[i]]["x"] - rigs[ids[j]]["x"]), need,
                                                f"seed {seed} t={t:.1f}: {ids[i]} and {ids[j]} overlap")
                for a in p["actors"]:
                    P = rigs[a["id"]]
                    # 2. feet on the floor: lifted only when jumping / hopping, or lying on a bed
                    changing_ = any(t0 - 0.05 <= t <= t1 + 0.05 for t0, t1 in moving.get((p["id"], a["id"]), []))
                    if P["lie"] < 0.05 and abs(P["lift"]) > 1 and not changing_:
                        self.assertTrue(any(t0 - 0.05 <= t <= t1 + 0.05 for t0, t1 in lifts_ok), f"seed {seed} t={t:.1f}: feet off the floor")
                    # 3. never standing on a desk or bed
                    changing = any(t0 - 0.05 <= t <= t1 + 0.05 for t0, t1 in moving.get((p["id"], a["id"]), []))
                    if P["lie"] < 0.05 and P["crouch"] < 0.03 and abs(P["lift"]) < 1 and not changing:
                        for x0, x1, fid in blockers:
                            self.assertFalse(x0 + 4 < P["x"] < x1 - 4, f"seed {seed} t={t:.1f}: {a['id']} stands on {fid}")
            # 4. never cropped (the panel's own camera, every pose of every actor)
            from oddstudio.code_engine.scene import panel_rects
            r = panel_rects(sc["layout"], len(panels), 1080, 1920)[panels.index(p)]
            self.assertEqual(autoframe.crop_report(p, r[2], r[3], sc["seconds"]), [], f"seed {seed}: cropped actor")
            self.assertNotEqual(sc["layout"]["type"], "side", f"seed {seed}: side layout")
            # 5. face colours stay readable: contrast with black, never near-black or saturated blue
            for a in p["actors"]:
                tone = a["spec"]["skin_tone"]
                self.assertGreaterEqual(characters.contrast_with_black(tone), characters.MIN_FACE_CONTRAST, f"seed {seed}: {tone}")
                self.assertFalse(characters.is_saturated_blue(tone), f"seed {seed}: {tone}")
            # 6. floor props have their own spacing and nobody's feet are on one
            from oddstudio.code_engine.draw import FLOOR
            floor_items = []
            for o in p["objects"]:
                pr = props.get_prop(o["prop"])
                v0 = o["rig"](0.0)
                if o["id"] in item_ids and v0["by"] + pr.h / 2 >= FLOOR - 6:
                    floor_items.append((o["id"], v0["bx"] - pr.w / 2, v0["bx"] + pr.w / 2))
            for i in range(len(floor_items)):
                for j in range(i + 1, len(floor_items)):
                    a_, b_ = floor_items[i], floor_items[j]
                    self.assertTrue(a_[2] <= b_[1] or b_[2] <= a_[1], f"seed {seed}: {a_[0]} and {b_[0]} overlap on the floor")
            for t in sample_times(sc["seconds"]):
                for a in p["actors"]:
                    P = a["rig"](t)
                    if P["lie"] > 0.05 or P["crouch"] > 0.03 or abs(P["lift"]) > 1:
                        continue
                    for o in p["objects"]:
                        if o.get("pile"):
                            continue                         # a heap is worked from beside it
                        pr = props.get_prop(o["prop"])
                        v = o["rig"](t)
                        if v["by"] + pr.h / 2 >= FLOOR - 6 and not any(h[1] <= t <= h[2] for h in o["holds"]):
                            self.assertGreater(abs(P["x"] - v["bx"]), pr.w / 2, f"seed {seed} t={t:.1f}: {a['id']} stands on {o['id']}")

    def test_same_seed_same_story(self):
        self.assertEqual(random_story(3), random_story(3))


if __name__ == "__main__":
    unittest.main()
