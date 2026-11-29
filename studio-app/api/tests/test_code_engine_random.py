"""The genericity proof for the code engine: stories built ONLY from the registries (random set, panel layout, cast, props,
furniture, actions, beat count) must compile and render, with no story-specific code anywhere.

A story is grown step by step: a random action with random parameters (targets drawn from what the panel really has) is
added, the REAL compiler is asked whether the story is still valid (no flags), and the step is kept only if it is. So a
story that comes out is valid by the compiler's own rules, and the test fails if the registries and the compiler ever
disagree (a new action that crashes the compiler or renderer, a prop an action cannot handle, a set that does not draw).

Needs pycairo (CI has it). No network, no spend."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import cairo  # noqa: F401
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False

N_STORIES = 10


def random_person(rnd, i):
    from oddstudio.code_engine import characters as C
    s = C.schema()
    words = list(C.COLOURS)
    def colour():
        return rnd.choice(words) if rnd.random() < 0.6 else "#%06X" % rnd.randrange(0x1000000)
    spec = {"spec_version": 1, "name": f"Person{i}",
            "body": {"width": rnd.choice(["slim", "average", "broad", round(rnd.uniform(0.7, 1.5), 2)]),
                     "height": rnd.choice(["short", "average", "tall", round(rnd.uniform(0.9, 1.1), 2)])},
            "skin_tone": colour(),
            "hair": {"type": rnd.choice(s["hair.type"]), "colour": colour()},
            "headgear": {"type": rnd.choice(s["headgear.type"]), "colour": colour()},
            "top": {"colour": colour(), "neckline": rnd.choice(s["top.neckline"])},
            "bottom": {"type": rnd.choice(s["bottom.type"]), "colour": colour()},
            "shoes": {"colour": colour(), "size": round(rnd.uniform(0.8, 1.3), 2)},
            "hands": {"colour": colour()},
            "accessories": rnd.sample(s["accessories"], rnd.randint(0, 2)),
            "signature_prop": rnd.choice([None] + [p for p in s["signature_prop"]])}
    return spec


def random_panel(rnd, pid, sets, props_mod, cast_ids):
    kinds = {k: [p.id for p in props_mod.PROPS.values() if p.kind == k] for k in ("object", "furniture")}
    items, furn_ids = [], {}
    if rnd.random() < 0.55:                                    # a desk, usually with a chair beside it
        items.append({"id": f"{pid}_desk", "prop": "desk", "at": rnd.choice(["left", "center", "right"])})
        furn_ids["desk"] = f"{pid}_desk"
        if rnd.random() < 0.8:
            items.append({"id": f"{pid}_chair", "prop": "chair", "at": f"{pid}_desk"})
    if rnd.random() < 0.3:
        items.append({"id": f"{pid}_bed", "prop": "bed", "at": "center"})
    if rnd.random() < 0.2 and "desk" not in furn_ids:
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
    return {"id": pid, "label": rnd.choice([None, pid.upper()]), "set": rnd.choice(sets), "cast": cast_ids, "scene": scene}


def target_choices(panel, cast):
    """What a step's `target` may name in this panel (everything real: items, piles, slot groups, anchors)."""
    sc = panel["scene"]
    return ([it["id"] for it in sc["items"]] + [p["id"] for p in sc.get("piles", [])] + [g["id"] for g in sc.get("slots", [])]
            + ["left", "center", "right"])


def random_story(seed):
    from oddstudio.code_engine import actions, compiler, props, sets
    rnd = random.Random(seed)
    for _ in range(60):                                        # roll a set-up; keep the first one the compiler accepts
        n_panels = rnd.choice([1, 2, 2, 3])
        layout = "single" if n_panels == 1 else rnd.choice(["stack", "stack", "side"])
        characters, panels = {}, []
        for k in range(n_panels):
            cast = []
            for j in range(rnd.randint(1, 2)):
                cid = f"c{k}{j}"
                characters[cid] = random_person(rnd, len(characters))
                cast.append(cid)
            panels.append(random_panel(rnd, f"p{k}", list(sets.SETS), props, cast))
        story = {"schema_version": 1, "idea": f"random {seed}", "title": f"random {seed}", "style": "code_vector",
                 "layout": layout, "characters": characters, "panels": panels, "beats": [],
                 "end_card": rnd.choice([None, {"lines": ["Random", "story."], "seconds": 2}])}
        story["beats"] = [{"beat": 1, "seconds": 5, "steps": {p["id"]: [{"who": c, "action": "idle"} for c in p["cast"]]
                                                               for p in panels}}]
        if not compiler.compile_story(story)["flags"]:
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
                        if not compiler.compile_story(story)["flags"]:
                            break
                        beat["steps"][panel["id"]].pop()
                    else:
                        idle = {"who": who, "action": "idle", "emotion": "calm"}
                        beat["steps"][panel["id"]].append(idle)
                        if compiler.compile_story(story)["flags"]:
                            beat["steps"][panel["id"]].pop()
    return story


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class RandomCombinationTests(unittest.TestCase):
    def test_ten_random_stories_from_the_registries_compile_and_render(self):
        from oddstudio.code_engine import compiler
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
        # the ten stories together really exercised the registries (not ten copies of the same thing)
        self.assertGreaterEqual(len(used_actions), 12, sorted(used_actions))
        self.assertGreaterEqual(len(used_sets), 5, sorted(used_sets))
        self.assertGreaterEqual(len(used_props), 8, sorted(used_props))
        self.assertGreaterEqual(len(layouts), 2)

    def test_same_seed_same_story(self):
        self.assertEqual(random_story(3), random_story(3))


if __name__ == "__main__":
    unittest.main()
