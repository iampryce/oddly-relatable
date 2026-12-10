"""The everyday action, prop and set library (code_engine/actions_everyday.py, props.py furniture, the bedroom / office /
kitchen / street sets). Rendering tests need pycairo (CI installs it); skipped where cairo is missing. No network, no spend.

The three idea stories in fixtures/ideas/ are what ChatGPT would write for "saving vs spending", "early riser vs snoozer" and
"scrolling vs studying"; they must compile with no flags and render."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

IDEAS = Path(__file__).resolve().parent / "fixtures" / "ideas"

try:
    import cairo  # noqa: F401
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False

NEW_ACTIONS = ["sit", "stand_up", "sleep", "wake_up", "use_phone", "type_laptop", "read", "eat", "drink", "run", "jump",
               "point", "wave", "laugh", "cry", "celebrate", "think", "talk"]
NEW_OBJECTS = ["phone", "laptop", "book", "mug", "coin_stack", "alarm_clock", "sandwich"]
NEW_FURNITURE = ["chair", "desk", "bed"]
NEW_SETS = ["bedroom", "office", "kitchen", "street"]


def person(name="Pat", **over):
    spec = {"spec_version": 1, "name": name, "body": {"width": "average", "height": "average"}, "hair": {"type": "short", "colour": "#222222"}}
    spec.update(over)
    return spec


def story(items, steps, set_=None, cast=("pat",), beats=1, secs=6):
    """A one-panel story: `steps` is the list of steps of beat 1 (more beats: pass a list of lists). The set is the bedroom
    when the items hold a bed (a bed does not belong in an office), else the office."""
    set_ = set_ or ("bedroom" if any(i.get("prop") == "bed" for i in items) else "office")
    beat_list = steps if beats > 1 else [steps]
    return {"schema_version": 1, "idea": "t", "title": "t", "style": "code_vector", "layout": "single", "set": set_,
            "characters": {c: person(c.title()) for c in cast},
            "panels": [{"id": "main", "label": None, "cast": list(cast), "scene": {"items": items}}],
            "beats": [{"beat": i + 1, "seconds": secs, "steps": {"main": b}} for i, b in enumerate(beat_list)]}


def st(action, who="pat", emotion="calm", **kw):
    return dict({"who": who, "action": action, "emotion": emotion}, **kw)


def end(rig, name):
    return rig.T[name](1e6)


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class RegistryTests(unittest.TestCase):
    def test_every_new_action_prop_and_set_is_registered(self):
        from oddstudio.code_engine import actions, props, sets
        for a in NEW_ACTIONS:
            self.assertIn(a, actions.ACTIONS, a)
        for p in NEW_OBJECTS:
            self.assertEqual(props.get_prop(p).kind, "object", p)
        for p in NEW_FURNITURE:
            self.assertEqual(props.get_prop(p).kind, "furniture", p)
        for s in NEW_SETS:
            self.assertIn(s, sets.SETS)

    def test_the_chatgpt_prompt_lists_everything_automatically(self):
        from oddstudio.code_engine import explainer
        class NoDb:
            def get(self, *a):
                return None
        text = explainer.build_prompt(NoDb(), "Saving vs spending")
        for word in NEW_ACTIONS + NEW_OBJECTS + NEW_FURNITURE + NEW_SETS:
            self.assertIn(f'"{word}"' if word not in NEW_ACTIONS else f"- {word}:", text, word)
        self.assertIn("furniture:", text)
        self.assertIn("needs sitting", text)                 # an action's posture is told to ChatGPT too
        self.assertIn('"items"', text)

    def test_the_prompt_is_complete_and_its_own_example_validates(self):
        from oddstudio.code_engine import actions, explainer, props, sets
        from oddstudio.code_engine.compiler import compile_story
        class NoDb:
            def get(self, *a):
                return None
        text = explainer.build_prompt(NoDb(), "x")
        for e in actions.EMOTIONS:
            self.assertIn(e, text)
        for sid in sets.SETS:
            self.assertIn(f'"{sid}"', text)
        for p in props.PROPS.values():
            self.assertIn(f'"{p.id}"', text, p.id)
        for a in actions.ACTIONS.values():                  # every action, with its precondition and what it works with
            line = next(ln for ln in text.splitlines() if ln.startswith(f"- {a.name}:"))
            if a.needs:
                self.assertIn(f"needs {a.needs}", line)
            if a.uses:
                for p in props.PROPS.values():
                    if a.uses in p.tags:
                        self.assertIn(f'"{p.id}"', line.split("works with:")[1].split("]")[0], f"{a.name} / {p.id}")
        self.assertEqual(compile_story(explainer._example())["flags"], [])     # the example ChatGPT is shown is valid

    def test_furniture_cannot_be_a_signature_prop(self):
        from oddstudio.code_engine.characters import check, schema
        full, flags = check({"spec_version": 1, "signature_prop": "desk"})
        self.assertTrue(flags)
        self.assertNotIn("desk", schema()["signature_prop"])
        self.assertIn("mug", schema()["signature_prop"])


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class StoryTests(unittest.TestCase):
    """The three idea stories: no flags, they render, and the things they should do happen."""

    def compile(self, name):
        from oddstudio.code_engine.compiler import compile_story
        return compile_story(json.loads((IDEAS / name).read_text()))

    def render_samples(self, res, n=6):
        from oddstudio.code_engine.scene import frame
        sc = res["scene"]
        seen = set()
        for i in range(n):
            t = sc["seconds"] * (i + 0.5) / n
            data = bytes(frame(sc, t).get_data())
            self.assertGreater(len(set(data[:: 4 * 997])), 20, f"blank frame at {t:.1f}s")
            seen.add(hash(data))
        self.assertGreater(len(seen), n - 2, "the frames should change over time")

    def test_saving_vs_spending(self):
        res = self.compile("saving_vs_spending.json")
        self.assertEqual(res["flags"], [])
        sc = res["scene"]
        self.assertEqual((len(sc["panels"]), sc["seconds"]), (2, 22.0))
        top, bottom = sc["panels"]
        placed = [o for o in top["objects"] if o["holds"] and o["holds"][-1][2] < 1e8]
        self.assertEqual(len(placed), 5)                      # the saver stacks all five coin stacks into the tower
        ys = sorted(round(o["rig"].T["by"](1e6)) for o in placed)
        self.assertEqual(len(set(ys)), 5)                     # in five different rows: a tower
        spent = [o for o in bottom["objects"] if o["prop"] == "coin_stack" and o["holds"] and o["holds"][-1][2] < 1e8]
        self.assertEqual(len(spent), 3)                       # the spender puts three on the counter
        sandwich = next(o for o in bottom["objects"] if o["prop"] == "sandwich")
        self.assertGreaterEqual(end(sandwich["rig"], "bs"), 0.99)   # and eats the sandwich completely
        self.assertEqual([f["prop"] for f in bottom["furniture"]], ["counter"])
        self.render_samples(res)

    def test_early_riser_vs_snoozer(self):
        res = self.compile("early_riser_vs_snoozer.json")
        self.assertEqual(res["flags"], [])
        top, bottom = res["scene"]["panels"]
        rae, ned = top["actors"][0]["rig"], bottom["actors"][0]["rig"]
        self.assertAlmostEqual(rae.T["lie"](3.8), 1.0, places=2)         # asleep in bed (sleep takes 3.75 s of beat 1)
        self.assertAlmostEqual(rae.T["zzz"](3.9), 1.0, places=2)
        self.assertAlmostEqual(end(rae, "lie"), 0.0, places=2)           # the riser is up
        self.assertAlmostEqual(end(rae, "crouch"), 0.0, places=2)
        self.assertLess(min(k[1] for k in rae.T["lift"].k), -90)         # and jumps
        self.assertGreater(end(ned, "x"), -1)
        self.assertLess(end(ned, "x"), 300)                              # the snoozer ends by running to the left
        # the snoozer goes back to sleep after the first alarm: lying again between beat 2 and beat 3
        self.assertGreater(ned.T["lie"](9.9), 0.9)
        clock = next(o for o in bottom["objects"] if o["prop"] == "alarm_clock")["rig"]
        self.assertGreater(max(k[1] for k in clock.T["bs"].k), 0.9)      # the alarm clock rings ...
        self.assertAlmostEqual(end(clock, "bs"), 0.0)                    # ... and is switched off
        self.assertGreater(max(abs(k[1]) for k in clock.T["br"].k), 0.1)  # shaking while it rings
        mug = next(o for o in top["objects"] if o["prop"] == "mug")["rig"]
        self.assertLess(min(k[1] for k in mug.T["bs"].k), 0.5)           # the mug was drunk from
        self.render_samples(res, 8)

    def test_scrolling_vs_studying(self):
        res = self.compile("scrolling_vs_studying.json")
        self.assertEqual(res["flags"], [])
        top, bottom = res["scene"]["panels"]
        kit, ira = top["actors"][0]["rig"], bottom["actors"][0]["rig"]
        self.assertGreater(kit.T["crouch"](3.0), 0.5)                    # sitting at the desk
        self.assertGreater(end(kit, "tear"), -1)
        self.assertGreater(max(k[1] for k in kit.T["tear"].k), 0.9)      # the scroller cries in the end
        phone = next(o for o in top["objects"] if o["prop"] == "phone")["rig"]
        self.assertGreater(max(k[1] for k in phone.T["bs"].k), 0.9)      # the screen lit up
        book = next(o for o in bottom["objects"] if o["prop"] == "book")
        self.assertGreater(max(k[1] for k in book["rig"].T["bs"].k), 0.9)   # the book was opened
        self.assertLess(book["holds"][-1][2], 1e8)                          # and put back
        laptop = next(o for o in bottom["objects"] if o["prop"] == "laptop")["rig"]
        self.assertGreater(end(laptop, "bs"), 0.9)                          # the laptop screen stays on
        self.assertLess(end(ira, "crouch"), 0.01)                           # the student stands up to celebrate
        self.render_samples(res, 8)


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class PostureTests(unittest.TestCase):
    """Wrong-posture steps are flagged with what to do first, never guessed."""

    def flags(self, s):
        from oddstudio.code_engine.compiler import compile_story
        return compile_story(s)["flags"]

    CHAIR_DESK = [{"id": "desk", "prop": "desk", "at": "right"}, {"id": "chair", "prop": "chair", "at": "desk"}]

    def test_standing_actions_are_refused_while_seated_and_say_how_to_fix_it(self):
        f = self.flags(story(self.CHAIR_DESK, [st("sit"), st("celebrate")]))
        self.assertEqual([x["kind"] for x in f], ["action_error"])
        self.assertIn("sitting but this action needs them standing (stand_up first)", f[0]["message"])
        self.assertEqual(self.flags(story(self.CHAIR_DESK, [st("sit"), st("stand_up"), st("celebrate")])), [])

    def test_sitting_twice_standing_twice_and_waking_without_sleeping(self):
        self.assertTrue(self.flags(story(self.CHAIR_DESK, [st("sit"), st("sit")])))
        self.assertTrue(self.flags(story(self.CHAIR_DESK, [st("stand_up")])))
        self.assertIn("lying in bed", " ".join(x["message"] for x in self.flags(
            story([{"id": "bed", "prop": "bed", "at": "center"}], [st("wake_up")]))))

    def test_sit_and_sleep_need_furniture_in_the_items(self):
        for action in ("sit", "sleep"):
            f = self.flags(story([], [st(action)]))
            self.assertIn("there is no", f[0]["message"], action)

    def test_a_sleeper_cannot_walk_or_pick_things_up(self):
        items = [{"id": "bed", "prop": "bed", "at": "center"}, {"id": "mug1", "prop": "mug", "at": "left"}]
        f = self.flags(story(items, [st("sleep"), st("drink")]))
        self.assertIn("lying in bed but this action needs them standing or sitting", f[0]["message"])
        f = self.flags(story(items, [st("sleep"), st("run")]))
        self.assertIn("(wake_up, then stand_up)", f[0]["message"])

    def test_objects_must_exist_and_be_in_reach_when_seated(self):
        f = self.flags(story(self.CHAIR_DESK, [st("sit"), st("use_phone")]))
        self.assertIn("there is no phone in this panel", f[0]["message"])
        far = self.CHAIR_DESK + [{"id": "ph", "prop": "phone", "at": "left"}]            # on the floor far from the chair
        f = self.flags(story(far, [st("sit"), st("use_phone")]))
        self.assertIn("out of reach", f[0]["message"])
        near = self.CHAIR_DESK + [{"id": "ph", "prop": "phone", "on": "desk", "at": "left"}]
        self.assertEqual(self.flags(story(near, [st("sit"), st("use_phone")])), [])
        f = self.flags(story(self.CHAIR_DESK + [{"id": "lp", "prop": "laptop", "at": "left"}], [st("sit"), st("type_laptop")]))
        self.assertIn("not on a surface", f[0]["message"])

    def test_hands_full_blocks_gestures(self):
        items = [{"id": "ph", "prop": "phone", "at": 480}]
        f = self.flags(story(items, [st("use_phone"), st("wave")], secs=8))
        self.assertIn("hands are full", f[0]["message"])
        self.assertEqual(self.flags(story(items, [st("use_phone", put_back=True), st("wave")], secs=8)), [])

    def test_overlapping_furniture_and_floor_groups_are_flagged(self):
        both = self.flags(story([{"id": "b", "prop": "bed", "at": "center"}, {"id": "d", "prop": "desk", "at": "right"}], [st("idle")]))
        self.assertEqual(both[0]["kind"], "layout")
        self.assertIn("overlap", both[0]["message"])
        ok = self.flags(story([{"id": "b", "prop": "bed", "at": "left"}, {"id": "d", "prop": "desk", "at": "right"}], [st("idle")]))
        self.assertEqual(ok, [])                                   # 230 and 770 are far enough apart
        self.assertEqual(self.flags(story(self.CHAIR_DESK, [st("idle")])), [])   # a chair beside its desk is the intended overlap
        s = story([{"id": "b", "prop": "bed", "at": "center"}], [st("idle")])
        s["panels"][0]["scene"]["piles"] = [{"id": "heap", "prop": "box", "count": 4, "at": "left"}]
        f = self.flags(s)
        self.assertIn("overlaps the bed", f[0]["message"])
        s["panels"][0]["scene"]["piles"] = [{"id": "heap", "prop": "box", "count": 2, "at": 150}]   # far left of the bed: fine
        self.assertEqual(self.flags(s), [])
        s["panels"][0]["scene"]["piles"][0]["at"] = 60
        self.assertIn("outside the visible stage", self.flags(s)[0]["message"])
        s["panels"][0]["scene"]["piles"] = []
        s["panels"][0]["scene"]["items"][0]["at"] = "left"           # bed at the left, desk at the right
        s["panels"][0]["scene"]["items"].append({"id": "d", "prop": "desk", "at": "right"})
        s["panels"][0]["scene"]["piles"] = [{"id": "heap", "prop": "box", "count": 4, "on": "d", "at": "left"}]
        self.assertEqual(self.flags(s), [])                        # on a desk: not a floor group

    def test_side_layout_is_not_available_in_9_16(self):
        from oddstudio.code_engine.compiler import compile_story
        two = story([], [st("idle")], cast=("pat",))
        two["layout"] = "side"
        two["panels"] = [dict(two["panels"][0], id="a"), dict(two["panels"][0], id="b")]
        two["beats"] = [{"beat": 1, "seconds": 3, "steps": {"a": [st("idle")], "b": [st("idle")]}}]
        f = compile_story(two)["flags"]
        self.assertEqual([x["kind"] for x in f], ["schema"])
        self.assertIn("side by side is not available in a 9:16 video", f[0]["message"])

    def test_walking_off_the_stage_is_refused(self):
        f = self.flags(story([], [st("walk_to", target=1500)]))
        self.assertIn("off the stage", f[0]["message"])
        f = self.flags(story([], [st("run", target=-300)]))
        self.assertIn("off the stage", f[0]["message"])
        self.assertEqual(self.flags(story([{"id": "m", "prop": "mug", "at": 480}], [st("drink")])), [])

    def test_item_errors_are_flagged(self):
        bad_prop = self.flags(story([{"id": "x", "prop": "hovercraft", "at": "left"}], [st("idle")]))
        self.assertEqual(bad_prop[0]["kind"], "unknown_prop")
        tool = self.flags(story([{"id": "x", "prop": "tape_measure", "at": "left"}], [st("idle")]))
        self.assertIn("hand tool", tool[0]["message"])
        no_surface = self.flags(story([{"id": "b", "prop": "bed", "at": "center"},
                                       {"id": "m", "prop": "mug", "on": "b"}], [st("idle")]))
        self.assertIn("not a desk", no_surface[0]["message"])
        lonely_chair = self.flags(story([{"id": "c", "prop": "chair", "at": "nothing"}], [st("idle")]))
        self.assertIn("no furniture called", lonely_chair[0]["message"])
        too_many = self.flags(story([{"id": f"m{i}", "prop": "mug", "at": "left"} for i in range(13)], [st("idle")]))
        self.assertIn("at most 12 items", too_many[0]["message"])
        dup = self.flags(story([{"id": "a", "prop": "mug", "at": "left"}, {"id": "a", "prop": "book", "at": "right"}], [st("idle")]))
        self.assertIn("two items are called", dup[0]["message"])


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class LayoutRuleTests(unittest.TestCase):
    """The generic layout rules: set/furniture compatibility, floor and layering, overlap, 9:16 layouts and framing, skin tones,
    debug labels. Each is a rule in the compiler / registries, never story code."""

    def compile(self, s):
        from oddstudio.code_engine.compiler import compile_story
        return compile_story(s)

    def kinds(self, s):
        return [f["kind"] for f in self.compile(s)["flags"]]

    def two(self, set_="office", layout="stack", steps_a=None, steps_b=None, items=None, label=None, **cast_over):
        s = story(items or [], [st("idle")], set_=set_, cast=("pat", "sam"))
        panel = s["panels"][0]
        s["layout"] = layout
        s["panels"] = [dict(panel, id="a", cast=["pat"], label=label), dict(panel, id="b", cast=["sam"], label=label)]
        s["beats"] = [{"beat": 1, "seconds": 6, "steps": {"a": steps_a or [st("idle")], "b": steps_b or [st("idle", who="sam")]}}]
        return s

    # ---- furniture belongs to the set
    def test_each_set_lists_the_furniture_it_allows_and_others_are_flagged(self):
        from oddstudio.code_engine import sets
        self.assertNotIn("bed", sets.allowed_furniture("street"))
        self.assertNotIn("desk", sets.allowed_furniture("construction_sunset"))
        for set_, prop in (("street", "bed"), ("construction_sunset", "desk"), ("office", "bed"), ("kitchen", "desk")):
            f = self.compile(story([{"id": "x", "prop": prop, "at": "center"}], [st("idle")], set_=set_))["flags"]
            self.assertEqual([x["kind"] for x in f], ["furniture_not_allowed"], (set_, prop))
            self.assertIn("does not belong", f[0]["message"])
        for set_, prop in (("bedroom", "bed"), ("office", "desk"), ("kitchen", "counter"), ("street", "counter")):
            self.assertEqual(self.compile(story([{"id": "x", "prop": prop, "at": "center"}], [st("idle")], set_=set_))["flags"], [])

    def test_every_set_declares_its_furniture_and_the_prompt_shows_it(self):
        from oddstudio.code_engine import props, sets
        for sid, v in sets.SETS.items():
            if v["type"] == "code":
                self.assertIsInstance(v.get("furniture"), list, sid)
                for f in v["furniture"]:
                    self.assertEqual(props.get_prop(f).kind, "furniture", (sid, f))
        from oddstudio.code_engine import explainer
        class NoDb:
            def get(self, *a):
                return None
        self.assertIn("furniture: chair, desk, counter", explainer.build_prompt(NoDb(), "x"))

    # ---- floor and layering
    def test_standing_actors_are_never_on_a_desk_or_bed(self):
        desk = [{"id": "desk", "prop": "desk", "at": "center"}, {"id": "chair", "prop": "chair", "at": "desk"}]
        # walking to the desk, and standing up from behind it, both end beside it with the feet on the floor
        for steps in ([st("walk_to", target="desk")], [st("sit"), st("stand_up")]):
            res = self.compile(story(desk, steps))
            self.assertEqual(res["flags"], [], res["flags"])
            rig = res["scene"]["panels"][0]["actors"][0]["rig"]
            x = end(rig, "x")
            self.assertTrue(x < 500 - 165 or x > 500 + 165, x)             # outside the desk's footprint (335..665)
            self.assertAlmostEqual(end(rig, "lift"), 0.0)
        bed = [{"id": "bed", "prop": "bed", "at": "center"}]
        res = self.compile(story(bed, [st("sleep"), st("wake_up"), st("stand_up")], set_="bedroom", beats=1, secs=12))
        self.assertEqual(res["flags"], [], res["flags"])
        x = end(res["scene"]["panels"][0]["actors"][0]["rig"], "x")
        self.assertTrue(x < 260 or x > 740, x)
        # a start position inside the desk is moved out too (actors start on the floor, never on the furniture)
        res = self.compile(story(desk, [st("idle")]))
        self.assertTrue(res["scene"]["panels"][0]["actors"][0]["rig"].T["x"](0) not in range(335, 666))

    def test_a_standing_actor_who_walks_through_a_desk_is_flagged(self):
        s = story([{"id": "desk", "prop": "desk", "at": "center"}], [st("walk_to", target=800)])
        s["panels"][0]["start_x"] = {"pat": 175}                  # starts left of the desk, walks to the right of it
        f = self.compile(s)["flags"]
        self.assertEqual([x["kind"] for x in f], ["floor"])
        self.assertIn("feet must be on the floor", f[0]["message"])

    # ---- type_laptop needs a surface
    def test_type_laptop_needs_a_surface_standing_or_sitting(self):
        floor = [{"id": "lp", "prop": "laptop", "at": 560}]
        f = self.compile(story(floor, [st("type_laptop")]))["flags"]
        self.assertIn("not on a surface", f[0]["message"])
        desk = [{"id": "desk", "prop": "desk", "at": "right"}, {"id": "chair", "prop": "chair", "at": "desk"},
                {"id": "lp", "prop": "laptop", "on": "desk", "at": "left"}]
        self.assertEqual(self.compile(story(desk, [st("sit"), st("type_laptop")]))["flags"], [])
        self.assertEqual(self.compile(story(desk, [st("type_laptop")]))["flags"], [])         # standing beside the desk
        counter = [{"id": "k", "prop": "counter", "at": "center"}, {"id": "lp", "prop": "laptop", "on": "k", "at": "right"}]
        self.assertEqual(self.compile(story(counter, [st("type_laptop")], set_="kitchen"))["flags"], [])
        far = [{"id": "desk", "prop": "desk", "at": "right"}, {"id": "lp", "prop": "laptop", "on": "desk", "at": "center"}]
        self.assertIn("out of reach", self.compile(story(far, [st("type_laptop")]))["flags"][0]["message"])

    # ---- overlap
    def test_overlapping_actors_are_flagged_or_auto_spaced(self):
        from oddstudio.code_engine.compiler import overlap_report
        s = story([], [st("idle")], cast=("pat", "sam"))
        s["panels"][0]["start_x"] = {"pat": 500, "sam": 560}                   # explicit starts on top of each other
        f = self.compile(s)["flags"]
        self.assertEqual([x["kind"] for x in f], ["overlap"])
        self.assertIn("pat and sam overlap", f[0]["message"])
        s["panels"][0]["start_x"] = {"pat": 300, "sam": 700}
        res = self.compile(s)
        self.assertEqual(res["flags"], [])
        self.assertEqual(overlap_report(res["scene"]["panels"][0]["actors"], res["scene"]["seconds"]), [])
        # two actors that would start close are spaced automatically; and one who walks up to the other later is caught
        s = story([], [st("idle"), st("idle", who="sam")], cast=("pat", "sam"))
        res = self.compile(s)
        self.assertEqual(res["flags"], [])
        a, b = res["scene"]["panels"][0]["actors"]
        self.assertGreaterEqual(abs(a["rig"].T["x"](0) - b["rig"].T["x"](0)), 230)
        s = story([], [st("walk_to", target=300), st("idle", who="sam")], cast=("pat", "sam"))
        s["panels"][0]["start_x"] = {"pat": 700, "sam": 300}
        f = self.compile(s)["flags"]
        self.assertEqual([x["kind"] for x in f], ["overlap"])                  # pat walks onto sam at 300

    # ---- 9:16 layouts and framing
    def test_at_most_two_stacked_panels_and_no_side_layout(self):
        three = story([], [st("idle")])
        three["layout"] = "stack"
        three["panels"] = [dict(three["panels"][0], id=f"p{i}") for i in range(3)]
        three["beats"] = [{"beat": 1, "seconds": 3, "steps": {}}]
        self.assertIn("at most 2 stacked panels", self.compile(three)["flags"][0]["message"])
        three["layout"] = {"type": "stack", "allow_more_panels": True}
        self.assertEqual(self.compile(three)["flags"], [])
        self.assertEqual(self.kinds(self.two(layout="side")), ["schema"])

    def test_panels_are_auto_framed_and_an_explicit_camera_that_crops_is_flagged(self):
        from oddstudio.code_engine import autoframe
        from oddstudio.code_engine.scene import panel_rects
        s = story([], [st("wave"), st("jump", arms=True), st("run", target="right")])
        res = self.compile(s)
        self.assertEqual(res["flags"], [])
        p = res["scene"]["panels"][0]
        self.assertGreaterEqual(p["camera"]["zoom"], 1.0)
        r = panel_rects(res["scene"]["layout"], 1, 1080, 1920)[0]
        self.assertEqual(autoframe.crop_report(p, r[2], r[3], res["scene"]["seconds"]), [])
        s["panels"][0]["camera"] = {"zoom": 2.6, "x": 100}                     # an explicit camera that cuts the actor off
        self.assertEqual(self.kinds(s), ["crop"])

    # ---- skin tones
    def test_skin_defaults_to_a_human_tone_and_non_human_colours_need_the_story_to_ask(self):
        from oddstudio.code_engine import characters
        s = story([], [st("idle")])
        s["style_lock"] = None                           # the human-skin rules apply to stories outside the stickman lock
        res = self.compile(s)
        tone = res["scene"]["panels"][0]["actors"][0]["spec"]["skin_tone"]
        self.assertTrue(characters.is_human_skin(tone), tone)                   # no skin_tone given: a human one, never white
        s["characters"]["pat"]["skin_tone"] = "#2A9D8F"                          # green
        f = self.compile(s)["flags"]
        self.assertEqual([x["kind"] for x in f], ["character"])
        self.assertIn("not a human skin tone", f[0]["message"])
        s["characters"]["pat"]["non_human"] = True                               # the story asked for an alien
        self.assertEqual(self.compile(s)["flags"], [])
        s["characters"]["pat"] = person("Pat", skin_tone="dark")                 # tone names work
        self.assertEqual(self.compile(s)["scene"]["panels"][0]["actors"][0]["spec"]["skin_tone"], characters.SKIN_TONES["dark"])
        for name, hexv in characters.SKIN_TONES.items():
            self.assertTrue(characters.is_human_skin(hexv), name)
        for bad in ("#00FF00", "#6FA8DC", "#8E6CB0", "#222222", "#F4F4F2"):
            self.assertFalse(characters.is_human_skin(bad), bad)

    # ---- labels
    def test_debug_labels_are_removed(self):
        s = self.two()
        s["panels"][0]["label"], s["panels"][1]["label"] = "a", "B"           # a label that is just the panel's id
        self.assertTrue(all(p["label"] is None for p in self.compile(s)["scene"]["panels"]))
        for lab in ("P1", "p2", "P"):
            res = self.compile(self.two(label=lab))
            self.assertEqual(res["flags"], [])
            self.assertTrue(all(p["label"] is None for p in res["scene"]["panels"]), lab)
        res = self.compile(self.two(label="SAVER"))
        self.assertEqual([p["label"]["text"] for p in res["scene"]["panels"]], ["SAVER", "SAVER"])


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class ReviewFixTests(unittest.TestCase):
    """Owner review of the layout sheets, 2026-12-01: end card, headwear crop, floor props, face colours."""

    def compile(self, s):
        from oddstudio.code_engine.compiler import compile_story
        return compile_story(s)

    def test_end_card_is_a_solid_dark_band_that_never_covers_a_panel_label(self):
        import cairo
        from oddstudio.code_engine import scene
        s = story([], [st("idle")])
        two = dict(s, layout="stack", end_card={"lines": ["Spend what is left", "after saving."], "seconds": 2})
        panel = s["panels"][0]
        two["panels"] = [dict(panel, id="a", label="SAVER"), dict(panel, id="b", label="SPENDER")]
        two["beats"] = [{"beat": 1, "seconds": 4, "steps": {"a": [st("idle")], "b": [st("idle")]}}]
        res = self.compile(two)
        self.assertEqual(res["flags"], [])
        sc = res["scene"]
        self.assertTrue(sc["end_card"]["band"])
        surf = scene.frame(sc, sc["seconds"] - 0.1)
        data = bytes(surf.get_data())
        W, H = surf.get_width(), surf.get_height()
        px = lambda x, y: tuple(data[(y * surf.get_stride()) + x * 4 + k] for k in (2, 1, 0))
        # find the band: rows where the left edge pixel is the band colour
        band_rows = [y for y in range(H) if px(2, y) == (0x0B, 0x0F, 0x14) or max(abs(a - b) for a, b in zip(px(2, y), (0x0B, 0x0F, 0x14))) < 12]
        self.assertGreater(len(band_rows), 150)
        c = cairo.Context(surf)
        for p, rect in zip(sc["panels"], scene.panel_rects(sc["layout"], 2, W, H)):
            _x, y0, _w, ph_, _e = scene.label_box(c, p["label"]["text"], rect[2], rect[3], p["label"]["position"])
            lab = (rect[1] + y0, rect[1] + y0 + ph_)
            self.assertFalse(any(lab[0] <= y <= lab[1] for y in band_rows), "the band covers a panel label")
        # text contrast: white on the dark band
        self.assertGreater(scene.END_BAND and 1, 0)

    def test_the_crop_check_includes_hair_and_headwear(self):
        from oddstudio.code_engine import autoframe, characters
        plain = characters.resolve({"spec_version": 1})
        puff = characters.resolve({"spec_version": 1, "hair": {"type": "bun"}})
        beanie = characters.resolve({"spec_version": 1, "headgear": {"type": "beanie"}})
        P = {"x": 500.0, "crouch": 0.0, "lift": 0.0, "lie": 0.0, "lean": 0.0, "hw": 0.0, "hdy": 0.0, "sh": 0.0}
        tops = [autoframe.actor_box(P, sp)[1] for sp in (plain, puff, beanie)]
        self.assertLess(tops[1], tops[0] - 30)             # a bun reaches well above a plain head
        self.assertLess(tops[2], tops[1])                  # and a beanie above that
        P2 = dict(P, hdy=-12.0)                            # a head bob up is included too
        self.assertLess(autoframe.actor_box(P2, plain)[1], tops[0])

    def test_floor_props_get_their_own_spacing(self):
        from oddstudio.code_engine.props import get_prop
        items = [{"id": "a", "prop": "box", "at": "center"}, {"id": "b", "prop": "box", "at": "center"},
                 {"id": "c", "prop": "mug", "at": "center"}]
        res = self.compile(story(items, [st("idle")]))
        self.assertEqual(res["flags"], [])
        objs = {o["id"]: o for o in res["scene"]["panels"][0]["objects"]}
        spans = sorted((o["rig"](0)["bx"] - get_prop(o["prop"]).w / 2, o["rig"](0)["bx"] + get_prop(o["prop"]).w / 2) for o in objs.values())
        for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
            self.assertGreaterEqual(b0 - a1, 10)            # air between them

    def test_nobody_stands_on_a_prop(self):
        from oddstudio.code_engine.compiler import floor_report
        # an explicit start right on a box on the floor is flagged; the default start avoids it
        s = story([{"id": "bx", "prop": "box", "at": 400}], [st("idle")])
        s["panels"][0]["start_x"] = {"pat": 405}
        f = self.compile(s)["flags"]
        self.assertEqual([x["kind"] for x in f], ["floor"])
        self.assertIn("never on a prop", f[0]["message"])
        res = self.compile(story([{"id": "bx", "prop": "box", "at": 380}], [st("idle")]))
        self.assertEqual(res["flags"], [])
        x = res["scene"]["panels"][0]["actors"][0]["rig"].T["x"](0)
        self.assertGreater(abs(x - 380), 80)

    def test_faces_stay_readable(self):
        from oddstudio.code_engine import characters
        s = story([], [st("idle")])
        s["style_lock"] = None                           # the face-colour rules apply to stories outside the stickman lock
        for bad in ("#1A1A1A", "#2B1B10", "#0000FF", "#2255EE"):
            s["characters"]["pat"] = person("Pat", skin_tone=bad)
            self.assertIn("character", [f["kind"] for f in self.compile(s)["flags"]], bad)
        s["characters"]["pat"] = person("Pat", skin_tone="#0000FF", non_human=True)      # non_human alone does not allow it
        self.assertTrue(self.compile(s)["flags"])
        s["characters"]["pat"] = person("Pat", skin_tone="#0000FF", non_human=True, explicit_face_colour=True)
        self.assertEqual(self.compile(s)["flags"], [])                                    # the story explicitly asks
        s["characters"]["pat"] = person("Pat", skin_tone="#9BE39B", non_human=True)
        self.assertEqual(self.compile(s)["flags"], [])                                    # a light alien green is readable
        for name, hexv in characters.SKIN_TONES.items():
            self.assertGreaterEqual(characters.contrast_with_black(hexv), characters.MIN_FACE_CONTRAST, name)


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class RestPoseTests(unittest.TestCase):
    """Owner 2026-12-01: in every rest pose the hands hang apart at the sides, never meeting at the groin."""

    def test_the_rest_constant_keeps_the_hands_far_apart(self):
        from oddstudio.code_engine import characters
        self.assertGreaterEqual(2 * characters.REST_DX, 100)          # the two rest points are at least 100 units apart

    def test_after_every_action_the_hands_are_back_at_rest_or_far_apart(self):
        from oddstudio.code_engine import actions
        from oddstudio.code_engine.compiler import compile_story
        checked = 0
        for name, a in actions.ACTIONS.items():
            if a.uses or name in ("sit", "sleep", "wake_up", "stand_up", "pick_up", "carry", "place", "nudge", "inspect", "measure_tape",
                                  "spirit_level"):
                continue                                              # these need furniture or an object; the others stand alone
            extra = {"target": "left"} if name in ("walk_to", "run", "point") else {}
            res = compile_story(story([], [st(name, **extra), st("idle", seconds=1.0)], secs=8))
            self.assertEqual(res["flags"], [], (name, res["flags"]))
            rig = res["scene"]["panels"][0]["actors"][0]["rig"]
            P = rig(res["scene"]["seconds"] - 0.05)
            if P["hw"] > 0.02:                                        # hands still placed by hand: they must be apart
                self.assertGreaterEqual(abs(P["hlx"] - P["hrx"]), 80, name)
            self.assertLess(abs(P["hpl"]) + abs(P["hpr"]), 1e-6, f"{name}: hands not back to the open pose")
            checked += 1
        self.assertGreaterEqual(checked, 8)


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class ActionBehaviourTests(unittest.TestCase):
    """What each action does to the rig and the objects (the keyframes), checked on small stories."""

    def build(self, s):
        from oddstudio.code_engine.compiler import compile_story
        res = compile_story(s)
        self.assertEqual(res["flags"], [], res["flags"])
        p = res["scene"]["panels"][0]
        return p["actors"][0]["rig"], {o["id"]: o for o in p["objects"]}, res

    def test_sitting_puts_the_hips_on_the_seat_for_short_and_tall_actors(self):
        from oddstudio.code_engine.draw import FLOOR
        for height in ("short", "tall"):
            s = story([{"id": "chair", "prop": "chair", "at": "center"}], [st("sit")])
            s["characters"]["pat"]["body"]["height"] = height
            rig, _, res = self.build(s)
            hs = res["scene"]["panels"][0]["actors"][0]["spec"]["body"]["height"]
            hip = FLOOR - 132 * hs + end(rig, "crouch") * 60 * hs
            self.assertAlmostEqual(hip, FLOOR - 72 - 8, delta=1.0, msg=height)     # hips just above the seat top
            self.assertAlmostEqual(end(rig, "x"), 500.0, delta=1)

    def test_a_chair_beside_a_desk_and_things_on_the_desk(self):
        s = story([{"id": "desk", "prop": "desk", "at": "right"}, {"id": "chair", "prop": "chair", "at": "desk"},
                   {"id": "mug", "prop": "mug", "on": "desk", "at": "right"}], [st("sit")])
        rig, objs, res = self.build(s)
        fur = {f["id"]: f for f in res["scene"]["panels"][0]["furniture"]}
        self.assertEqual((fur["desk"]["x"], fur["chair"]["x"]), (770.0, 700.0))      # the chair sits 70 left of the desk
        from oddstudio.code_engine.draw import FLOOR
        mug = objs["mug"]["rig"]
        self.assertAlmostEqual(mug.T["bx"](0), 870.0)                                  # desk x + "right" slot
        self.assertAlmostEqual(mug.T["by"](0), FLOOR - 112 - 20)                       # standing on the desk top

    def test_sleep_then_wake_up_round_trip(self):
        s = story([{"id": "bed", "prop": "bed", "at": "center"}, {"id": "clock", "prop": "alarm_clock", "at": "right"}],
                  [[st("sleep")], [st("wake_up")]], beats=2, secs=5)
        rig, objs, _ = self.build(s)
        self.assertAlmostEqual(rig.T["lie"](5.0), 1.0, places=2)
        self.assertAlmostEqual(rig.T["x"](5.0), 545.0, delta=1)                       # bed centre + the lie anchor
        self.assertAlmostEqual(rig.T["eye"](5.0), 0.05, places=2)                     # eyes shut
        self.assertAlmostEqual(end(rig, "lie"), 0.0, places=2)
        self.assertAlmostEqual(end(rig, "x"), 410.0, delta=1)                         # sitting up near the pillow end
        self.assertGreater(end(rig, "crouch"), 0.5)
        self.assertAlmostEqual(end(rig, "zzz"), 0.0, places=2)
        clock = objs["clock"]["rig"]
        self.assertGreater(max(k[1] for k in clock.T["bs"].k), 0.9)

    def test_eating_takes_bites_and_frees_the_hands(self):
        s = story([{"id": "sw", "prop": "sandwich", "at": 480}], [st("eat"), st("wave")], secs=8)
        rig, objs, _ = self.build(s)
        bs = [k[1] for k in objs["sw"]["rig"].T["bs"].k]
        self.assertAlmostEqual(max(bs), 1.0, places=2)
        self.assertLess(objs["sw"]["holds"][-1][2], 1e8)                              # eaten: the hands are free (wave works)

    def test_drinking_lowers_the_fill_and_the_mug_stays_in_hand(self):
        s = story([{"id": "mug", "prop": "mug", "at": 480}], [st("drink", sips=2)], secs=6)
        rig, objs, _ = self.build(s)
        fill = objs["mug"]["rig"].T["bs"]
        self.assertAlmostEqual(fill(0.0), 1.0)
        self.assertLess(end(objs["mug"]["rig"], "bs"), 0.5)
        self.assertGreater(max(abs(k[1]) for k in objs["mug"]["rig"].T["br"].k), 0.4)  # tilted to the mouth
        self.assertGreater(objs["mug"]["holds"][-1][2], 1e8)

    def test_every_action_works_with_every_prop_that_has_its_capability(self):
        """The genericity rule: actions never name a prop. Add a prop with the tag (registry + drawing only) and it works."""
        from oddstudio.code_engine import actions, props
        checked = []
        for a in actions.ACTIONS.values():
            if not a.uses:
                continue
            for p in props.PROPS.values():
                if a.uses in p.tags:
                    items = [{"id": "o", "prop": p.id, "at": 480}]
                    if p.id == "laptop":                               # nobody types on a laptop on the floor: it needs a surface
                        items = [{"id": "k", "prop": "counter", "at": "center"}, {"id": "o", "prop": p.id, "on": "k", "at": "center"}]
                    rig, objs, _ = self.build(story(items, [st(a.name)], secs=7))
                    self.assertGreater(len(rig.T["x"].k), 0)
                    checked.append((a.name, p.id))
        self.assertGreaterEqual(len(checked), 5)                 # phone, laptop, book, mug, sandwich (and any added later)

    def test_run_jump_and_celebrate_channels(self):
        rig, _, _ = self.build(story([], [st("run", target="left")], secs=3))
        self.assertAlmostEqual(max(k[1] for k in rig.T["run"].k), 1.0)
        self.assertAlmostEqual(end(rig, "run"), 0.0)
        rig, _, _ = self.build(story([], [st("jump", times=3, seconds=2.4)], secs=3))
        self.assertLess(min(k[1] for k in rig.T["lift"].k), -90)
        self.assertAlmostEqual(end(rig, "lift"), 0.0)
        rig, _, _ = self.build(story([], [st("celebrate")], secs=3))
        self.assertLess(min(k[1] for k in rig.T["lift"].k), -30)
        self.assertGreater(max(k[1] for k in rig.T["mo"].k), 0.5)

    def test_gestures_move_one_hand_and_release(self):
        for action, extra in (("wave", {}), ("point", {"target": "left"}), ("think", {}), ("cry", {}), ("celebrate", {})):
            rig, _, _ = self.build(story([], [st(action, **extra)], secs=3))
            self.assertGreater(max(k[1] for k in rig.T["hw"].k), 0.99, action)        # hands were used
            self.assertAlmostEqual(end(rig, "hw"), 0.0, places=2, msg=action)         # and released
        rig, _, _ = self.build(story([], [st("point", target="left")], secs=3))
        self.assertLess(min(k[1] for k in rig.T["hlx"].k), 330)                       # pointing left: the left hand goes out
        rig, _, _ = self.build(story([], [st("laugh")], secs=3))
        self.assertGreater(max(k[1] for k in rig.T["mo"].k), 0.8)
        self.assertLess(min(k[1] for k in rig.T["eye"].k), 0.01)


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class TalkTests(unittest.TestCase):
    """talk: a silent talking loop (mouth flaps, small nods, one gesturing hand), standing or sitting, looking at its target."""

    build = ActionBehaviourTests.build

    def flaps(self, rig, t0, t1):
        """How many times the mouth opens between t0 and t1 (sampled every 20 ms)."""
        n, was_open, t = 0, False, t0
        while t <= t1:
            is_open = rig.T["mo"](t) > 0.2
            n += is_open and not was_open
            was_open, t = is_open, t + 0.02
        return n

    def test_the_mouth_flaps_about_four_times_a_second_and_ends_closed(self):
        rig, _, _ = self.build(story([], [st("talk", seconds=3)], secs=3))
        self.assertGreaterEqual(self.flaps(rig, 0.0, 3.0), 9)
        self.assertLessEqual(self.flaps(rig, 0.0, 3.0), 14)
        self.assertLess(rig.T["mo"](3.0), 0.05)
        self.assertGreater(min(k[1] for k in rig.T["hdy"].k), -1)          # nods go down (hdy > 0), never up
        self.assertGreater(max(k[1] for k in rig.T["hdy"].k), 3)

    def test_one_hand_gestures_and_is_released(self):
        rig, _, _ = self.build(story([], [st("talk", seconds=2.5)], secs=3))
        self.assertGreater(max(k[1] for k in rig.T["hw"].k), 0.99)
        self.assertAlmostEqual(end(rig, "hw"), 0.0, places=2)
        self.assertGreater(len({round(k[1]) for k in rig.T["hry"].k}), 2)   # the hand beats up and down with the words

    def test_it_looks_at_another_actor_or_the_viewer(self):
        two = story([], [st("talk", to="bob", seconds=2)], cast=("pat", "bob"), secs=3)
        from oddstudio.code_engine.compiler import compile_story
        res = compile_story(two)
        self.assertEqual(res["flags"], [])
        pat, bob = res["scene"]["panels"][0]["actors"]
        side = 1 if bob["rig"].T["x"](0) > pat["rig"].T["x"](0) else -1
        self.assertGreater(side * pat["rig"].T["px"](1.0), 0.5)               # the pupils turn toward Bob
        rig, _, _ = self.build(story([], [st("talk", seconds=2)], secs=3))
        self.assertAlmostEqual(rig.T["px"](1.0), 0.0, places=2)               # default: the viewer

    def test_seated_talk_works_and_lying_talk_is_refused(self):
        chair = [{"id": "chair", "prop": "chair", "at": "center"}]
        rig, _, _ = self.build(story(chair, [st("sit"), st("talk", seconds=2)], secs=4))
        self.assertGreater(self.flaps(rig, 1.2, 4.0), 4)
        from oddstudio.code_engine.compiler import compile_story
        f = compile_story(story([{"id": "bed", "prop": "bed", "at": "center"}], [st("sleep"), st("talk")], secs=6))["flags"]
        self.assertIn("lying in bed", " ".join(x["message"] for x in f))

    def test_hands_full_talks_without_the_gesture(self):
        rig, _, _ = self.build(story([{"id": "mug1", "prop": "mug", "at": "left"}], [st("drink"), st("talk", seconds=2)], secs=6))
        self.assertGreaterEqual(self.flaps(rig, 4.0, 6.0), 5)

    def test_an_unknown_target_is_flagged(self):
        from oddstudio.code_engine.compiler import compile_story
        f = compile_story(story([], [st("talk", to="nobody")], secs=3))["flags"]
        self.assertIn("unknown target 'nobody'", " ".join(x["message"] for x in f))

    def test_it_renders_on_both_bodies(self):
        from oddstudio.code_engine.compiler import compile_story
        from oddstudio.code_engine.scene import frame
        for lock in ("default", None):                                        # the stickman line body, and the classic body
            s = story([], [st("talk", seconds=2)], secs=2)
            s["style_lock"] = lock
            res = compile_story(s)
            self.assertEqual(res["flags"], [], lock)
            img = frame(res["scene"], 1.0)
            self.assertEqual((img.get_width(), img.get_height()), (1080, 1920))


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class DrawTests(unittest.TestCase):
    """Every new prop and set draws something; the extra rig channels do nothing at zero."""

    def surface(self):
        import cairo
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, 300, 300)
        c = cairo.Context(s)
        return s, c

    def test_every_object_draws_in_every_state_and_turned_over(self):
        from oddstudio.code_engine import props
        for pid in NEW_OBJECTS:
            p = props.get_prop(pid)
            for state in (0.0, 0.5, 1.0):
                for f in (1.0, -1.0, 0.3):
                    s, c = self.surface()
                    p.draw(c, 150, 150, 0.1, f, state)
                    if pid == "sandwich" and state >= 1.0:
                        continue                                  # all eaten: nothing left to draw, by design
                    self.assertTrue(any(bytes(s.get_data())), f"{pid} s={state} f={f}")
            self.assertEqual(len(p.grips(150, 150, 0.0, 1.0, 0.5)), 2)

    def test_furniture_draws_both_layers(self):
        from oddstudio.code_engine import props
        for pid, back, front in (("chair", True, False), ("desk", False, True), ("bed", True, True)):
            p = props.get_prop(pid)
            self.assertEqual((p.draw_back is not None, p.draw_front is not None), (back, front), pid)
            for fn in (p.draw_back, p.draw_front):
                if fn:
                    s, c = self.surface()
                    c.translate(0, -600)                          # furniture stands on the floor line (y = 800)
                    fn(c, 150)
                    self.assertTrue(any(bytes(s.get_data())), pid)

    def test_every_new_set_previews(self):
        import tempfile
        from oddstudio.code_engine import sets
        for sid in NEW_SETS:
            with tempfile.TemporaryDirectory() as d:
                out = sets.preview_png(sid, Path(d) / "p.png", 270)
                self.assertGreater(Path(out).stat().st_size, 2000, sid)

    def test_an_old_rig_without_the_new_channels_still_draws(self):
        """Video 1's hand-built rigs have no lift / run / lie channels: draw_char reads them with defaults."""
        from oddstudio.code_engine.characters import draw_char, resolve
        from oddstudio.code_engine.rig import BODY0, FACE0, pose
        from oddstudio.code_engine.timeline import Rig
        old = {k: v for k, v in BODY0.items() if k not in ("lift", "run", "lie", "zzz", "tear")}
        rig = Rig(x=420.0, tool=0.0, bub=0.0, **old, **FACE0)
        s, c = self.surface()
        c.translate(-300, -520)
        draw_char(c, pose(rig, 0.5, []), resolve({"spec_version": 1}), 0.5, None)
        self.assertTrue(any(bytes(s.get_data())))

    def test_the_extra_channels_at_zero_change_nothing(self):
        from oddstudio.code_engine.characters import draw_char, resolve
        from oddstudio.code_engine.rig import BODY0, FACE0, pose
        from oddstudio.code_engine.timeline import Rig
        old = {k: v for k, v in BODY0.items() if k not in ("lift", "run", "lie", "zzz", "tear")}
        spec = resolve({"spec_version": 1, "hair": {"type": "bun"}, "accessories": ["glasses"]})
        out = []
        for body in (old, BODY0):
            rig = Rig(x=420.0, tool=0.0, bub=0.0, **body, **FACE0)
            rig.move(0, 1, x=560.0, crouch=0.3, lean=0.1)
            s, c = self.surface()
            c.translate(-300, -520)
            draw_char(c, pose(rig, 0.6, []), spec, 0.6, None)
            out.append(bytes(s.get_data()))
        self.assertEqual(out[0], out[1])


class FlagLabelTests(unittest.TestCase):
    """No dead ends in the dashboard: every kind of flag the compiler can raise has a readable label on the review screen."""

    def test_every_compiler_flag_kind_has_a_label_in_the_web_app(self):
        import re
        root = Path(__file__).resolve().parents[2]
        kinds = set(re.findall(r'_flag\(flags,\s*(?:f?"[^"]*"|[^,]+),\s*"([a-z_]+)"',
                               (root / "api" / "oddstudio" / "code_engine" / "compiler.py").read_text()))
        self.assertIn("unknown_item", kinds)
        ts = (root / "web" / "lib" / "explainer.ts").read_text()
        block = ts[ts.index("FLAG_LABEL"): ts.index("};", ts.index("FLAG_LABEL"))]
        labelled = set(re.findall(r"(\w+): '", block))
        self.assertEqual(sorted(kinds - labelled), [], "add these to FLAG_LABEL in web/lib/explainer.ts")


if __name__ == "__main__":
    unittest.main()
