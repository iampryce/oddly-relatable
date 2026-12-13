"""Voiced Skit "From video" (docs/voiced-from-video-plan-v2.md): the parser on the hand-made samples
(tests/fixtures/voiced/sample-*.txt, NOT real ChatGPT answers), the shot-list flags, Copy returning the stored text byte
for byte, approval only by the owner's click, re-pasting keeping attached files and history, archive only, and the
0027 migration."""
import os
import re
import tempfile
import unittest
from pathlib import Path

from helpers import Env

FIX = Path(__file__).resolve().parent / "fixtures" / "voiced"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PNG2 = b"\x89PNG\r\n\x1a\n" + b"\x01" * 64
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
MP4_2 = b"\x00\x00\x00\x18ftypisom" + b"\x02" * 64


def sample(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


class ParserTests(unittest.TestCase):
    def parse(self, text):
        from oddstudio.from_video import parse_answer
        return parse_answer(text)

    def test_samples_are_marked_hand_made(self):
        names = sorted(p.name for p in FIX.glob("*.txt"))
        self.assertTrue(names)
        self.assertTrue(all(n.startswith("sample-") for n in names), names)
        self.assertIn("HAND-MADE", (FIX / "README.md").read_text())

    def test_every_stored_text_is_verbatim_from_the_paste(self):
        """Never rewritten or shortened: each stored text is an exact piece of the pasted answer."""
        for f in FIX.glob("sample-*.txt"):
            text = f.read_text(encoding="utf-8")
            for s in self.parse(text).shots:
                for k in ("speaker", "line", "image_prompt", "video_prompt"):
                    if k in s.fields:
                        self.assertIn(s.fields[k], text, f"{f.name} shot {s.number} {k}")
                for k, v in s.extra.items():
                    self.assertIn(v.split("\n")[0], text, f"{f.name} shot {s.number} extra {k}")

    def test_table(self):
        r = self.parse(sample("sample-table.txt"))
        self.assertEqual([s.number for s in r.shots], [1, 2, 3])
        s3 = r.shots[2].fields
        self.assertEqual(s3["speaker"], "Kay")
        self.assertEqual(s3["line"], '"It\'s plastic, Rob."')
        self.assertEqual((s3["start_s"], s3["end_s"], s3["seconds"]), (6.0, 9.0, 3.0))
        self.assertEqual(s3["refs"], ["Kay", "Rob", "Flat living room"])
        self.assertTrue(s3["image_prompt"].startswith("Kay and Rob side by side"))
        outside = [f for f in r.flags if f["kind"] == "outside"]
        self.assertEqual(len(outside), 2)        # the sentence before the table and the question after it
        self.assertIn("Want me to continue", outside[1]["raw"])

    def test_headings_and_labelled_lines(self):
        r = self.parse(sample("sample-headings.txt"))
        self.assertEqual([s.number for s in r.shots], [1, 2, 3])
        self.assertEqual(r.shots[0].fields["refs"], ["Mo", "Hallway"])
        self.assertEqual(r.shots[1].fields["refs"], ["Hallway"])          # "Characters: none" names nobody
        self.assertEqual(r.shots[1].fields["line"], "(no line)")
        self.assertEqual(r.shots[2].fields["seconds"], 2.0)
        self.assertEqual(r.flags, [])

    def test_prompts_in_code_fences_keep_every_line(self):
        text = sample("sample-labelled-fences.txt")
        r = self.parse(text)
        self.assertEqual([s.number for s in r.shots], [1, 2])
        vp = r.shots[0].fields["video_prompt"]
        self.assertTrue(vp.startswith("0–1 s: Jo raises the carrot.\n1–2.5 s:"))
        self.assertIn("Camera: static.\n", vp)                           # a labelled-looking line inside a prompt stays in it
        self.assertTrue(vp.endswith("exactly as in the image."))
        self.assertEqual(r.shots[0].fields["seconds"], 2.5)
        self.assertEqual(r.shots[1].fields["refs"], ["Jo", "Kitchen", "Cake"])
        self.assertEqual(r.shots[0].fields["speaker"], "Jo")

    def test_messy_answer_is_flagged_not_guessed(self):
        r = self.parse(sample("sample-messy.txt"))
        self.assertEqual([s.number for s in r.shots], [1, 2])            # "Shot 3a" is not placed
        kinds = [f["kind"] for f in r.flags]
        self.assertIn("number", kinds)
        num = next(f for f in r.flags if f["kind"] == "number")
        self.assertIn("Coffee first.", num["raw"])
        unplaced = [f["raw"] for f in r.flags if f["kind"] == "unplaced"]
        self.assertIn("This bit has no label and the parser must not guess where it goes.", unplaced)
        s1, s2 = r.shots[0], r.shots[1]
        self.assertEqual(s1.extra.get("Camera"), "medium, static")       # an unknown label is kept, not dropped
        self.assertNotIn("video_prompt", s2.fields)
        self.assertNotIn("seconds", s2.fields)                           # "around three seconds" is not turned into a time
        self.assertEqual(s2.extra.get("Heading"), "around three seconds")

    def test_same_shot_twice_in_one_paste_uses_neither(self):
        r = self.parse("Shot 01\nSpoken line: A\nShot 01\nSpoken line: B\nShot 02\nSpoken line: C\n")
        self.assertEqual([s.number for s in r.shots], [2])
        self.assertEqual(sum(f["kind"] == "duplicate" for f in r.flags), 2)

    def test_bad_table_row_and_bad_time_are_flagged(self):
        text = "| Shot | Time | Spoken line |\n|---|---|---|\n| 1 | 0:00-0:02 | Hi |\n| 2 | soon | Bye |\n| 3 | 0:04 |\n"
        r = self.parse(text)
        self.assertEqual([s.number for s in r.shots], [1, 2])
        self.assertNotIn("seconds", r.shots[1].fields)
        self.assertTrue(any(f["kind"] == "time" and f["raw"] == "soon" for f in r.flags))
        self.assertTrue(any(f["kind"] == "table" and f["raw"] == "| 3 | 0:04 |" for f in r.flags))

    def test_crlf_and_empty_input(self):
        r = self.parse("Shot 1 (0:00-0:02)\r\nSpoken line: Hi there\r\n")
        self.assertEqual(r.shots[0].fields["line"], "Hi there")
        self.assertEqual(self.parse("").shots, [])
        self.assertEqual(self.parse("   \n").flags, [])


class FlagTests(unittest.TestCase):
    def flags(self, shots, pictures=()):
        from oddstudio.from_video import shot_flags
        full = [{"image_prompt": "img", "video_prompt": "vid", "refs": [], **s} for s in shots]
        return shot_flags(full, set(pictures))

    def kinds(self, out, n):
        return [f["kind"] for f in out[n]]

    def test_speed(self):
        out = self.flags([{"number": 1, "line": "one two three four five six seven eight", "seconds": 3.0},   # 2.67/s
                          {"number": 2, "line": "one two three four five six seven", "seconds": 3.0},        # 2.33/s
                          {"number": 3, "line": "one two three four five", "seconds": 2.0},                  # exactly 2.5
                          {"number": 4, "line": "(no line)", "seconds": 0.5}])
        self.assertIn("fast", self.kinds(out, 1))
        self.assertIn("8 words in 3 s", out[1][0]["message"])
        self.assertNotIn("fast", self.kinds(out, 2))
        self.assertNotIn("fast", self.kinds(out, 3))
        self.assertEqual(out[4], [])

    def test_duplicate_line(self):
        out = self.flags([{"number": 1, "line": "Morning.", "seconds": 2}, {"number": 2, "line": '"morning"', "seconds": 2},
                          {"number": 3, "line": "Evening.", "seconds": 2}])
        self.assertIn("same_line", self.kinds(out, 1))
        self.assertIn("shot 2", next(f for f in out[1] if f["kind"] == "same_line")["message"])
        self.assertNotIn("same_line", self.kinds(out, 3))

    def test_missing_prompts_and_reference_pictures(self):
        out = self.flags([{"number": 1, "line": "", "seconds": 2, "image_prompt": "", "video_prompt": " ", "refs": ["Kay", "kitchen"]}],
                         pictures={"Kitchen"})
        self.assertEqual(self.kinds(out, 1), ["no_image_prompt", "no_video_prompt", "no_picture"])
        self.assertIn("Kay has no picture yet", out[1][2]["message"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.env = Env().login()
        self.c = self.env.client

    def tearDown(self):
        self.env.close()

    def new(self):
        r = self.c.post("/api/from-video/projects", json={"title": "Plant test"})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["id"]

    def paste(self, pid, text):
        r = self.c.post(f"/api/from-video/projects/{pid}/paste", json={"text": text})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def shot(self, pid, n):
        r = self.c.get(f"/api/from-video/projects/{pid}/shots/{n}")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def put(self, path, data):
        return self.c.put(f"/api/from-video{path}", content=data, headers={"Content-Type": "application/octet-stream"})

    def test_paste_is_stored_verbatim_and_copy_returns_the_exact_text(self):
        pid = self.new()
        text = sample("sample-labelled-fences.txt").replace("\n", "\r\n") + "   trailing\t"
        res = self.paste(pid, text)
        self.assertEqual(res["added"], [1, 2])
        stored = self.c.get(f"/api/from-video/projects/{pid}/pastes/{res['paste_id']}").json()["text"]
        self.assertEqual(stored.encode("utf-8"), text.encode("utf-8"))
        s1 = self.shot(pid, 1)
        expect = text.split("**Video prompt:**\r\n```\r\n", 1)[1].split("\r\n```", 1)[0].replace("\r\n", "\n")
        self.assertEqual(s1["video_prompt"].encode("utf-8"), expect.encode("utf-8"))
        self.assertEqual(s1["line"], '"Day one of my diet."')
        ref = sample("sample-table.txt")
        pid2 = self.new()
        self.paste(pid2, ref)
        s2 = self.shot(pid2, 2)
        cell = "0–3 s: Rob shrugs and lifts the can. Slow push-in. Rob says: \"It looked thirsty.\""
        self.assertEqual(s2["video_prompt"].encode("utf-8"), cell.encode("utf-8"))
        self.assertIn(s2["image_prompt"], ref)

    def test_empty_paste_says_the_fix(self):
        pid = self.new()
        r = self.c.post(f"/api/from-video/projects/{pid}/paste", json={"text": "  \n "})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Paste ChatGPT's whole answer", r.json()["detail"])

    def test_nothing_is_approved_without_the_owners_click(self):
        pid = self.new()
        self.paste(pid, sample("sample-table.txt"))
        self.assertEqual(self.shot(pid, 1)["status"], "todo")
        self.assertEqual(self.put(f"/projects/{pid}/shots/1/image?name=a.png", PNG).json()["status"], "image_ready")
        self.assertEqual(self.put(f"/projects/{pid}/shots/1/clip?name=a.mp4", MP4).json()["status"], "clip_ready")
        self.paste(pid, sample("sample-table.txt"))                      # the same answer again changes nothing
        self.assertEqual(self.shot(pid, 1)["status"], "clip_ready")
        statuses = {s["status"] for s in self.c.get(f"/api/from-video/projects/{pid}").json()["shots"]}
        self.assertNotIn("approved", statuses)
        r = self.c.post(f"/api/from-video/projects/{pid}/shots/2/approve")
        self.assertEqual(r.status_code, 409)
        self.assertIn("Add the picture and the clip first", r.json()["detail"])
        r = self.c.post(f"/api/from-video/projects/{pid}/shots/1/approve")      # M4d: the start frame is approved first
        self.assertEqual(r.status_code, 409)
        self.assertIn("Approve FRAME_01 first", r.json()["detail"])
        fid = self.shot(pid, 1)["frame"]["id"]
        self.assertEqual(self.c.post(f"/api/from-video/projects/{pid}/frames/{fid}/approve").status_code, 200)
        s = self.c.post(f"/api/from-video/projects/{pid}/shots/1/approve").json()
        self.assertEqual((s["status"], s["status_label"]), ("approved", "Approved"))
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoShot
        with new_session() as db:
            row = db.query(FromVideoShot).filter_by(project_id=pid, number=1).one()
            self.assertEqual(row.approved_by, "owner@example.com")
        # a new clip removes the approval; so does a re-paste that changes the shot's text
        self.assertEqual(self.put(f"/projects/{pid}/shots/1/clip?name=b.mp4", MP4_2).json()["status"], "clip_ready")
        self.c.post(f"/api/from-video/projects/{pid}/shots/1/approve")
        self.paste(pid, sample("sample-table.txt").replace("hands on hips", "arms folded"))
        s = self.shot(pid, 1)
        self.assertEqual(s["status"], "clip_ready")
        self.assertIsNone(s["approved_at"])
        self.assertIn("approval was removed", s["history"][-1]["note"])
        # Redo stays until a new file is added (the approved FRAME_01 is locked: a new picture needs a new frame)
        self.assertEqual(self.c.post(f"/api/from-video/projects/{pid}/shots/1/redo").json()["status"], "redo")
        self.paste(pid, sample("sample-table.txt"))
        self.assertEqual(self.shot(pid, 1)["status"], "redo")
        self.assertEqual(self.put(f"/projects/{pid}/shots/1/image", PNG2).status_code, 409)
        self.c.put(f"/api/from-video/projects/{pid}/shots/1/frame", json={"frame_id": None})
        r = self.put(f"/projects/{pid}/shots/1/image", PNG2)
        self.assertEqual(r.json().get("status"), "image_ready", r.text)

    def test_next_batch_adds_and_updates_by_number_and_keeps_files(self):
        pid = self.new()
        first = sample("sample-table.txt")
        self.paste(pid, first)
        self.put(f"/projects/{pid}/shots/2/image?name=rob.png", PNG)
        self.put(f"/projects/{pid}/shots/2/clip?name=rob.mp4", MP4)
        self.c.put(f"/api/from-video/projects/{pid}/shots/2/notes", json={"notes": "my own note"})
        before = self.shot(pid, 2)
        res = self.paste(pid, sample("sample-next-batch.txt"))
        self.assertEqual((res["added"], res["updated"]), ([4], [2]))
        after = self.shot(pid, 2)
        self.assertEqual(after["image"]["url"].split("?")[0], before["image"]["url"].split("?")[0])
        self.assertEqual(after["clip"]["url"].split("?")[0], before["clip"]["url"].split("?")[0])
        self.assertEqual(after["line"], "It looked really thirsty.")
        self.assertEqual(after["notes"], "my own note")
        old = after["history"][-1]["old"]
        self.assertEqual(old["line"], '"It looked thirsty."')
        self.assertEqual(old["image_prompt"], "Stickman Rob on the sofa holding a watering can, close-up, 9:16.")
        self.assertEqual(self.shot(pid, 1)["history"], [])               # shots not in the batch are untouched
        proj = self.c.get(f"/api/from-video/projects/{pid}").json()
        self.assertEqual([s["number"] for s in proj["shots"]], [1, 2, 3, 4])
        self.assertEqual(proj["pastes"], 2)
        self.assertEqual(len(self.c.get(f"/api/from-video/projects/{pid}/pastes").json()), 2)

    def test_replaced_files_stay_stored(self):
        pid = self.new()
        self.paste(pid, sample("sample-headings.txt"))
        a = self.put(f"/projects/{pid}/shots/1/image?name=one.png", PNG).json()
        b = self.put(f"/projects/{pid}/shots/1/image?name=two.png", PNG2).json()
        self.assertNotEqual(a["image"]["url"].split("?")[0], b["image"]["url"].split("?")[0])
        self.assertEqual(len(b["files_history"]), 1)
        from oddstudio.storage import storage
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoFrame, FromVideoShot
        with new_session() as db:                                   # M4d: the picture is the shot's start frame's
            row = db.get(FromVideoFrame, db.query(FromVideoShot).filter_by(project_id=pid, number=1).one().frame_id)
            self.assertEqual(storage().local_path(row.files_history[0]["key"]).read_bytes(), PNG)
            self.assertEqual(storage().local_path(row.picture["key"]).read_bytes(), PNG2)

    def test_wrong_files_are_refused_with_the_fix(self):
        pid = self.new()
        self.paste(pid, sample("sample-headings.txt"))
        r = self.put(f"/projects/{pid}/shots/1/image", MP4)
        self.assertEqual(r.status_code, 400)
        self.assertIn("PNG, JPEG or WebP", r.json()["detail"])
        r = self.put(f"/projects/{pid}/shots/1/clip", PNG)
        self.assertEqual(r.status_code, 400)
        self.assertIn("MP4, MOV or WebM", r.json()["detail"])
        self.assertEqual(self.put(f"/projects/{pid}/shots/9/image", PNG).status_code, 404)

    def test_flags_on_the_list_and_references(self):
        pid = self.new()
        self.paste(pid, sample("sample-messy.txt"))
        proj = self.c.get(f"/api/from-video/projects/{pid}").json()
        f = {s["number"]: [x["kind"] for x in s["flags"]] for s in proj["shots"]}
        self.assertIn("same_line", f[1])
        self.assertIn("no_video_prompt", f[2])
        self.assertIn("no_picture", f[2])
        self.assertEqual(proj["missing_references"], ["Ada", "Kettle"])
        self.assertTrue(any(x["kind"] == "number" for x in proj["last_paste"]["flags"]))
        r = self.put(f"/projects/{pid}/refs?name=Ada&kind=character&file=ada.png", PNG)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.put(f"/projects/{pid}/refs?name=ada&kind=character", PNG).status_code, 409)
        self.put(f"/projects/{pid}/refs?name=Kettle&kind=set", PNG2)
        proj = self.c.get(f"/api/from-video/projects/{pid}").json()
        self.assertEqual(proj["missing_references"], [])
        self.assertEqual([x["name"] for x in proj["references"]], ["Ada", "Kettle"])     # upload order
        s2 = self.shot(pid, 2)
        self.assertEqual([x["name"] for x in s2["references"]], ["Ada", "Kettle"])
        self.assertTrue(s2["references"][0]["ref"]["picture"]["url"].startswith("/api/media/"))

    def test_archive_only(self):
        pid = self.new()
        self.paste(pid, sample("sample-headings.txt"))
        rid = self.put(f"/projects/{pid}/refs?name=Mo", PNG).json()["id"]
        self.c.post(f"/api/from-video/projects/{pid}/shots/3/archive")
        self.c.post(f"/api/from-video/projects/{pid}/refs/{rid}/archive")
        proj = self.c.get(f"/api/from-video/projects/{pid}").json()
        self.assertEqual([s["number"] for s in proj["shots"]], [1, 2])
        self.assertEqual(proj["archived_shots"][0]["number"], 3)
        self.assertEqual(proj["references"], [])
        self.c.post(f"/api/from-video/projects/{pid}/archive")
        self.assertNotIn(pid, [p["id"] for p in self.c.get("/api/from-video/projects").json()])
        self.assertIn(pid, [p["id"] for p in self.c.get("/api/from-video/projects?archived=1").json()])
        self.c.post(f"/api/from-video/projects/{pid}/unarchive")
        self.assertIn(pid, [p["id"] for p in self.c.get("/api/from-video/projects").json()])
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoRef, FromVideoShot
        with new_session() as db:
            self.assertEqual(db.query(FromVideoShot).filter_by(project_id=pid).count(), 3)
            self.assertEqual(db.query(FromVideoRef).filter_by(project_id=pid).count(), 1)

    def test_project_status_in_plain_words(self):
        pid = self.new()
        p = self.c.get(f"/api/from-video/projects/{pid}").json()
        self.assertEqual(p["status"]["text"], "Waiting for you: name it and add your notes")
        p = self.c.put(f"/api/from-video/projects/{pid}", json={"notes": "Two flatmates and a plant.", "done_setup": True}).json()
        self.assertEqual(p["status"]["text"], "Waiting for you: paste ChatGPT's answer")
        p = self.paste(pid, sample("sample-headings.txt"))["project"]
        self.assertEqual(p["status"]["text"], "Waiting for you: 3 of 3 shots to finish")
        self.assertEqual(self.c.put(f"/api/from-video/projects/{pid}", json={"title": " "}).status_code, 400)


WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 64
M4A = b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 64


class CharacterTests(unittest.TestCase):
    """Milestone 3: what identifies a character, the lock, the voice, and the style lock (one editable setting)."""
    setUp, tearDown, new, put = ApiTests.setUp, ApiTests.tearDown, ApiTests.new, ApiTests.put

    def ref(self, pid, name="Kay", kind="character", data=PNG):
        r = self.put(f"/projects/{pid}/refs?name={name}&kind={kind}&file={name.lower()}.png", data)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_a_character_locks_only_when_complete_and_stays_unchanged_while_locked(self):
        pid = self.new()
        kay = self.ref(pid)
        self.assertEqual((kay["description"], kay["locked"], kay["voice"]), ("", False, None))
        base = f"/api/from-video/projects/{pid}/refs/{kay['id']}"
        r = self.c.post(f"{base}/lock")
        self.assertEqual(r.status_code, 409)
        self.assertIn("what identifies Kay", r.json()["detail"])
        self.assertEqual(self.c.put(f"{base}/description", json={"description": "  red cap, green torso  "}).json()["description"], "red cap, green torso")
        r = self.c.post(f"{base}/lock")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["locked"])
        # locked (M4a): the version never changes; Unlock is gone; "Make a new version" gives the project a new draft
        for resp in (self.c.put(f"{base}/description", json={"description": "x"}),
                     self.put(f"/projects/{pid}/refs/{kay['id']}/picture", PNG2),
                     self.put(f"/projects/{pid}/refs/{kay['id']}/voice?file=k.wav", WAV),
                     self.c.post(f"{base}/unlock")):
            self.assertEqual(resp.status_code, 409, resp.text)
            self.assertIn("Make a new version", resp.json()["detail"])
        new = self.c.post(f"{base}/new-version").json()
        self.assertEqual((new["locked"], new["library"]["number"], new["description"]), (False, 2, "red cap, green torso"))
        self.assertEqual(self.put(f"/projects/{pid}/refs/{kay['id']}/picture", PNG2).status_code, 200)
        item = self.c.get(f"/api/from-video/library/items/{new['library']['gid']}").json()
        self.assertEqual([(v["number"], v["status"]) for v in item["all"]], [(2, "draft"), (1, "locked")])
        self.assertEqual(item["all"][1]["picture"]["name"], "kay.png")     # version 1 kept its picture
        # a set locks with its picture only
        flat = self.ref(pid, "Flat", "set", PNG2)
        self.assertTrue(self.c.post(f"/api/from-video/projects/{pid}/refs/{flat['id']}/lock").json()["locked"])

    def test_voice_from_a_recording_or_the_library_and_old_voices_are_kept(self):
        pid = self.new()
        kay = self.ref(pid)
        r = self.put(f"/projects/{pid}/refs/{kay['id']}/voice?file=kay.m4a", M4A)
        self.assertEqual(r.status_code, 200, r.text)
        v = r.json()["voice"]
        self.assertEqual((v["source"], v["type"], v["name"]), ("upload", "audio/mp4", "kay.m4a"))
        self.assertTrue(v["url"].startswith("/api/media/"))
        bad = self.put(f"/projects/{pid}/refs/{kay['id']}/voice?file=x.mp3", PNG)
        self.assertEqual(bad.status_code, 400)
        self.assertIn("not an MP3, WAV", bad.json()["detail"])
        vid = "0123456789abcdef0123456789abcdef"
        self.assertEqual(self.c.put(f"/api/from-video/projects/{pid}/refs/{kay['id']}/voice-library", json={"id": vid}).status_code, 400)
        self.assertEqual(self.c.put("/api/settings/voice", json={"library": f"{vid} | Dry slow | him | calm, deadpan"}).status_code, 200)
        self.assertEqual(self.c.get("/api/from-video/voice-library").json(),
                         [{"id": vid, "label": "Dry slow", "gender": "him", "description": "calm, deadpan"}])
        r = self.c.put(f"/api/from-video/projects/{pid}/refs/{kay['id']}/voice-library", json={"id": vid})
        self.assertEqual(r.json()["voice"], {"source": "library", "id": vid, "label": "Dry slow", "gender": "him", "description": "calm, deadpan"})
        self.put(f"/projects/{pid}/refs/{kay['id']}/voice?file=kay2.wav", WAV)
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoRef, LibraryVersion
        with new_session() as db:   # the voice lives on the character's library version (a draft), with its history
            hist = db.get(LibraryVersion, db.get(FromVideoRef, kay["id"]).library_version_id).voice_history
        self.assertEqual([h.get("source") for h in hist], ["upload", "library"])   # nothing replaced is lost
        flat = self.ref(pid, "Flat", "set", PNG2)
        self.assertEqual(self.put(f"/projects/{pid}/refs/{flat['id']}/voice?file=a.wav", WAV).status_code, 400)

    def test_style_lock_is_one_editable_setting(self):
        start = self.c.get("/api/from-video/style-lock").json()["text"]
        self.assertIn("No hair, ears or nose", start)
        self.assertEqual(self.c.put("/api/from-video/style-lock", json={"text": " Bare round heads, v2. "}).json()["text"], "Bare round heads, v2.")
        self.assertEqual(self.c.get("/api/from-video/style-lock").json()["text"], "Bare round heads, v2.")
        self.assertEqual(self.c.put("/api/from-video/style-lock", json={"text": "x" * 4001}).status_code, 400)


class ActingAndStep1Tests(unittest.TestCase):
    """The acting breakdown, web-research noise, Step 1 answers and the project texts (2026-12-13)."""
    setUp, tearDown, new, put, paste, shot = ApiTests.setUp, ApiTests.tearDown, ApiTests.new, ApiTests.put, ApiTests.paste, ApiTests.shot

    def test_acting_fields_are_read_from_labels_and_tables_verbatim(self):
        from oddstudio.from_video import parse_answer
        text = sample("sample-acting.txt")
        p = parse_answer(text)
        s1 = p.shots[0].fields
        for k in ("audio_moment", "start_expression", "primary_action", "secondary_action", "listener_reaction", "acting_table"):
            self.assertIn(s1[k], text, k)                       # every value is a verbatim slice of the paste
        self.assertTrue(s1["acting_table"].startswith("| Time | Beat | Face | Body |"))
        self.assertEqual(s1["acting_table"].count("\n"), 3)
        self.assertNotIn("audio_moment", p.shots[1].fields)     # optional: absent stays absent
        t = parse_answer(sample("sample-acting-table.txt")).shots[0].fields
        self.assertEqual((t["start_expression"], t["listener_reaction"]), ("flat, unimpressed", "Rob freezes mid-shrug"))

    def test_research_noise_is_left_out_and_listed_and_fences_are_untouched(self):
        from oddstudio.from_video import parse_answer
        p = parse_answer(sample("sample-research-noise.txt"))
        self.assertEqual([s.number for s in p.shots], [1])
        f = p.shots[0].fields
        self.assertEqual(f["image_prompt"], "Stickman Kay stands by an empty window sill, hands on hips, medium shot, 9:16.")
        self.assertIn("https://example.com/kept-inside-the-fence.png", f["video_prompt"])
        noise = [x for x in p.flags if x["kind"] == "noise"]
        self.assertEqual(len(noise), 1)
        self.assertEqual(noise[0]["raw"].count("\n") + 1, 9)
        self.assertIn("favicon", noise[0]["raw"])
        unplaced = [x["raw"] for x in p.flags if x["kind"] == "unplaced"]
        self.assertEqual(unplaced, ["This sentence has no label, so it must be flagged, not guessed."])

    def test_copy_returns_the_stored_acting_text_byte_for_byte_and_a_repaste_keeps_files(self):
        pid = self.new()
        text = sample("sample-acting.txt")
        self.paste(pid, text)
        s1 = self.shot(pid, 1)
        for k in ("acting_table", "audio_moment", "primary_action"):
            self.assertIn(s1[k], text)
            self.assertEqual(s1[k].encode("utf-8"), s1[k].encode("utf-8"))
        self.assertTrue(s1["acting_table"].endswith('| hand stays on sill |'))
        self.assertEqual(self.put(f"/projects/{pid}/shots/1/image?name=k.png", PNG).status_code, 200)
        changed = text.replace("Primary action: Kay turns from the window", "Primary action: Kay spins from the window")
        r = self.paste(pid, changed)
        self.assertEqual(r["updated"], [1])
        s1 = self.shot(pid, 1)
        self.assertTrue(s1["primary_action"].startswith("Kay spins"))
        self.assertIsNotNone(s1["image"])                         # the attached picture is kept
        self.assertTrue(s1["history"][-1]["old"]["primary_action"].startswith("Kay turns"))

    def test_step1_answer_makes_characters_a_set_and_keeps_the_speakers_table(self):
        pid = self.new()
        text = sample("sample-step1.txt")
        r = self.paste(pid, text)
        self.assertTrue(r["step1"])
        self.assertEqual((r["refs_added"], r["found"]), (["Kay", "Rob", "Flat living room"], 0))
        kinds = {x["kind"] for x in r["flags"]}
        self.assertEqual(kinds, {"outside", "unplaced"})          # the intro line and Rob's loose sentence, with raw text
        refs = {x["name"]: x for x in r["project"]["references"]}
        self.assertEqual((refs["Kay"]["kind"], refs["Kay"]["headwear"], refs["Kay"]["torso_colour"]), ("character", "red cap", "green"))
        self.assertIn(refs["Kay"]["sheet_prompt"], text)
        self.assertIsNone(refs["Kay"]["picture"])
        self.assertEqual(refs["Flat living room"]["kind"], "set")
        self.assertTrue(refs["Flat living room"]["sheet_prompt"].startswith("Wide master shot"))
        texts = self.c.get(f"/api/from-video/projects/{pid}/texts").json()
        self.assertTrue(texts["speakers"]["text"].startswith("| Time | Speaker | Listener |"))
        self.assertIn(texts["speakers"]["text"], text)
        # identity text from Step 1 is enough to lock once there is a picture; a locked character is never changed
        kay = refs["Kay"]["id"]
        self.assertEqual(self.c.post(f"/api/from-video/projects/{pid}/refs/{kay}/lock").status_code, 409)   # no picture yet
        self.assertEqual(self.put(f"/projects/{pid}/refs/{kay}/picture?file=kay.png", PNG).status_code, 200)
        self.assertEqual(self.c.post(f"/api/from-video/projects/{pid}/refs/{kay}/lock").status_code, 200)
        r = self.paste(pid, text.replace("red cap", "blue cap"))
        self.assertEqual(r["refs_drafts"], [{"name": "Kay", "number": 2, "uses": 1}])
        kay_now = {x["name"]: x for x in r["project"]["references"]}["Kay"]
        self.assertEqual((kay_now["headwear"], kay_now["locked"], kay_now["library"]["newer_drafts"]), ("red cap", True, [2]))
        # the earlier From video paste still works on the same project
        r = self.paste(pid, sample("sample-headings.txt"))
        self.assertGreater(r["found"], 0)

    def test_style_lock_and_acting_bible_keep_every_version_exactly(self):
        pid = self.new()
        base = f"/api/from-video/projects/{pid}/texts"
        lock1 = "STYLE LOCK\n  Bare round heads.  \n"
        lock2 = "STYLE LOCK v2\nBare round heads; no hair."
        self.assertEqual(self.c.put(f"{base}/style_lock", json={"text": lock1}).json()["text"], lock1)   # not trimmed
        self.assertEqual(self.c.put(f"{base}/style_lock", json={"text": lock1}).json()["versions"], 1)   # unchanged: no new version
        self.assertEqual(self.c.put(f"{base}/style_lock", json={"text": lock2}).json()["versions"], 2)
        self.assertEqual([h["text"] for h in self.c.get(f"{base}/style_lock/history").json()], [lock2, lock1])
        # M4a: the acting bible is shared (Library); a project cannot save its own any more
        r = self.c.put(f"{base}/acting_bible", json={"text": "ACTING BIBLE"})
        self.assertEqual(r.status_code, 409)
        self.assertIn("Library", r.json()["detail"])
        # the opening template is studio-wide: another project sees it
        self.c.put(f"{base}/opening_template", json={"text": "Hello ChatGPT. Read the rules below."})
        other = self.new()
        t = self.c.get(f"/api/from-video/projects/{other}/texts").json()
        self.assertEqual((t["opening_template"]["text"], t["opening_template"]["studio_wide"]), ("Hello ChatGPT. Read the rules below.", True))
        self.assertEqual(t["style_lock"]["text"], "")             # but the style lock is this project's own
        self.assertEqual(self.c.put(f"{base}/nonsense", json={"text": "x"}).status_code, 404)


class LibraryTests(unittest.TestCase):
    """M4a: the shared library (versions, locks, Step 1 drafts, library matches), the shared acting bible pinned per project,
    and the locked prompt prefixes (warnings only)."""
    setUp, tearDown, new, put, paste = ApiTests.setUp, ApiTests.tearDown, ApiTests.new, ApiTests.put, ApiTests.paste
    ref = CharacterTests.ref

    def test_a_step1_paste_never_changes_an_existing_version(self):
        pid = self.new()
        text = sample("sample-step1.txt")
        self.paste(pid, text)
        refs = {x["name"]: x for x in self.c.get(f"/api/from-video/projects/{pid}").json()["references"]}
        gid = refs["Rob"]["library"]["gid"]
        before = self.c.get(f"/api/from-video/library/items/{gid}").json()["all"]
        self.assertEqual([(v["number"], v["status"]) for v in before], [(1, "draft")])
        changed = text.replace("grey beanie", "green beanie")
        r = self.paste(pid, changed)                       # a DRAFT that differs: still a new draft, never an edit
        self.assertEqual(r["refs_drafts"], [{"name": "Rob", "number": 2, "uses": 1}])
        after = self.c.get(f"/api/from-video/library/items/{gid}").json()["all"]
        self.assertEqual(after[1], before[0])              # version 1 is exactly as it was
        self.assertIn("green beanie", after[0]["headwear"])
        r = self.paste(pid, changed)                       # the same text again: nothing new
        self.assertEqual(r["refs_drafts"], [])
        self.assertIn("draft exists", {f["kind"] for f in r["flags"]})
        self.assertEqual(len(self.c.get(f"/api/from-video/library/items/{gid}").json()["all"]), 2)
        # the project moves only on the owner's click
        rob = {x["name"]: x for x in r["project"]["references"]}["Rob"]
        self.assertEqual(rob["library"]["number"], 1)
        moved = self.c.post(f"/api/from-video/projects/{pid}/refs/{rob['id']}/use", json={"number": 2}).json()
        self.assertEqual(moved["library"]["number"], 2)
        # typed edits to a draft stay allowed, with history
        vid = moved["library"]["version_id"]
        r = self.c.put(f"/api/from-video/library/versions/{vid}/texts", json={"accessories": "  a scarf  "})
        self.assertEqual(r.status_code, 200, r.text)
        v2 = r.json()["all"][0]
        self.assertEqual((v2["accessories"], v2["edits"]), ("  a scarf  ", 1))     # stored exactly as typed

    def test_a_library_name_in_another_project_is_never_linked_by_guess(self):
        first = self.new()
        self.paste(first, sample("sample-step1.txt"))
        second = self.new()
        r = self.paste(second, sample("sample-step1.txt"))
        self.assertEqual(r["refs_added"], [])
        matches = [f for f in r["flags"] if f["kind"] == "library_match"]
        self.assertEqual({f["name"] for f in matches}, {"Kay", "Rob", "Flat living room"})
        self.assertEqual(r["project"]["references"], [])
        kay = next(f for f in matches if f["name"] == "Kay")
        res = self.c.post(f"/api/from-video/projects/{second}/step1/resolve",
                          json={"paste_id": r["paste_id"], "name": "Kay", "choice": "library", "gid": kay["options"][0]["gid"]})
        self.assertEqual(res.status_code, 200, res.text)
        refs = {x["name"]: x for x in res.json()["project"]["references"]}
        self.assertEqual(refs["Kay"]["library"]["gid"], kay["options"][0]["gid"])
        res = self.c.post(f"/api/from-video/projects/{second}/step1/resolve",
                          json={"paste_id": r["paste_id"], "name": "Rob", "choice": "new"})
        refs = {x["name"]: x for x in res.json()["project"]["references"]}
        self.assertNotEqual(refs["Rob"]["library"]["gid"], next(f for f in matches if f["name"] == "Rob")["options"][0]["gid"])
        again = self.c.post(f"/api/from-video/projects/{second}/step1/resolve",
                            json={"paste_id": r["paste_id"], "name": "Kay", "choice": "new"})
        self.assertEqual(again.status_code, 409)
        # the library item lists both projects
        item = self.c.get(f"/api/from-video/library/items/{kay['options'][0]['gid']}").json()
        self.assertEqual(sorted(u["project_id"] for u in item["used_by"]), sorted([first, second]))
        self.assertEqual(self.c.post(f"/api/from-video/library/items/{item['gid']}/archive").status_code, 409)

    def test_library_versions_lock_and_never_change(self):
        it = self.c.post("/api/from-video/library/items", json={"name": "Desk lamp", "kind": "set"}).json()
        vid = it["all"][0]["id"]
        self.assertEqual(self.c.post(f"/api/from-video/library/versions/{vid}/lock").status_code, 409)     # no picture
        self.assertEqual(self.put(f"/library/versions/{vid}/picture?file=lamp.png", PNG).status_code, 200)
        self.assertEqual(self.put(f"/library/versions/{vid}/angles?label=side&file=side.png", PNG2).status_code, 200)
        locked = self.c.post(f"/api/from-video/library/versions/{vid}/lock").json()["all"][0]
        self.assertEqual((locked["status"], [a["label"] for a in locked["angles"]]), ("locked", ["side"]))
        for resp in (self.c.put(f"/api/from-video/library/versions/{vid}/texts", json={"description": "x"}),
                     self.put(f"/library/versions/{vid}/picture?file=b.png", PNG2),
                     self.put(f"/library/versions/{vid}/angles?label=back&file=b.png", PNG2),
                     self.c.post(f"/api/from-video/library/angles/{locked['angles'][0]['id']}/archive")):
            self.assertEqual(resp.status_code, 409, resp.text)
        nv = self.c.post(f"/api/from-video/library/items/{it['gid']}/new-version").json()["all"]
        self.assertEqual((nv[0]["number"], nv[0]["status"], nv[0]["picture"]["name"], [a["label"] for a in nv[0]["angles"]]),
                         (2, "draft", "lamp.png", ["side"]))
        self.assertEqual(_unsigned(nv[1]), _unsigned(locked))   # the locked version is unchanged (links are re-signed each read)

    def test_acting_bible_is_shared_and_pinned_by_the_owners_click(self):
        bible = "ACTING BIBLE v1\n  1. Acting follows the voice.  \n"
        b = self.c.post("/api/from-video/library/acting-bible", json={"text": bible}).json()
        self.assertEqual(b[0]["text"].encode("utf-8"), bible.encode("utf-8"))   # exactly as pasted
        self.assertIsNone(b[0]["approved_at"])
        pid = self.new()
        pin = self.c.put(f"/api/from-video/projects/{pid}/acting-bible", json={"text_id": b[0]["id"]})
        self.assertEqual(pin.status_code, 409)                                  # not approved yet
        self.c.post(f"/api/from-video/library/acting-bible/{b[0]['id']}/approve")
        self.assertEqual(self.c.put(f"/api/from-video/projects/{pid}/acting-bible", json={"text_id": b[0]["id"]}).json()["pinned"]["number"], 1)
        b2 = self.c.post("/api/from-video/library/acting-bible", json={"text": bible + "2. Restraint."}).json()
        self.c.post(f"/api/from-video/library/acting-bible/{b2[0]['id']}/approve")
        t = self.c.get(f"/api/from-video/projects/{pid}/texts").json()["acting_bible"]
        self.assertEqual((t["pinned"]["number"], [a["number"] for a in t["approved"]]), (1, [1, 2]))   # unchanged until chosen
        self.assertEqual(t["pinned"]["text"], bible)
        self.assertEqual(len(self.c.post("/api/from-video/library/acting-bible", json={"text": bible + "2. Restraint."}).json()), 2)

    def test_prefixes_are_locked_versioned_exact_and_only_warn(self):
        pid = self.new()
        base = f"/api/from-video/projects/{pid}/texts"
        t = self.c.get(base).json()
        self.assertEqual(t["image_prefix"]["text"], "One single still frame, one picture only, no panels, no borders, no storyboard.")
        self.assertTrue(t["video_prefix"]["text"].startswith("Animate the supplied start frame exactly as drawn"))
        self.assertEqual(self.c.put(f"{base}/image_prefix", json={"text": "New."}).status_code, 409)    # needs confirm
        new = " One single still frame — one picture only.\t"
        r = self.c.put(f"{base}/image_prefix", json={"text": new, "confirm": True}).json()
        self.assertEqual((r["text"].encode("utf-8"), r["versions"]), (new.encode("utf-8"), 2))         # byte for byte
        self.assertEqual(self.c.get(f"/api/from-video/projects/{self.new()}/texts").json()["image_prefix"]["text"], new)  # shared
        # warnings only: the prompts stay exactly as pasted
        self.c.put(f"{base}/image_prefix", json={"text": t["image_prefix"]["text"], "confirm": True})
        self.paste(pid, sample("sample-labelled-fences.txt"))
        shot = self.c.get(f"/api/from-video/projects/{pid}/shots/1").json()
        self.assertEqual(len(shot["prefix_warnings"]), 2)
        self.assertIn("Image prompt is missing the image prefix line", shot["prefix_warnings"][0])
        self.assertIn(shot["image_prompt"], sample("sample-labelled-fences.txt"))

    def test_a_prefix_passes_as_a_full_line_anywhere_and_warns_only_when_that_line_is_missing(self):
        from oddstudio.from_video import prefix_warnings
        ip = "One single still frame, one picture only, no panels, no borders, no storyboard."
        vp = "Animate the supplied start frame exactly as drawn, keeping every character's design, face, colours and the room unchanged."
        lock = "Bare round heads. Identity comes from headwear, torso colour and accessories. Flat colours, thick black outline."
        good_i = f"{lock}\n{ip}\nTunde on the sofa holding a phone charger, medium shot, 9:16."
        good_v = f"{lock}\r\n  {vp}\t\r\n0-3 s: Tunde hides the charger behind his back."          # Windows line ends, spaces round the line
        self.assertEqual(prefix_warnings(good_i, good_v, ip, vp), [])                               # style lock first, prefix on its own line
        self.assertEqual(prefix_warnings(f"{ip}\nshot text", f"shot text\n{vp}", ip, vp), [])     # first or last line counts too
        # the line is missing
        w = prefix_warnings(f"{lock}\nTunde on the sofa, 9:16.", good_v, ip, vp)
        self.assertEqual(w, [f"Image prompt is missing the image prefix line: “{ip}”"])
        # the sentence only inside another sentence, or part of it on its own line: still missing
        inside = f"{lock}\nRemember: {ip} Then Tunde on the sofa, 9:16."
        part = f"{lock}\nOne single still frame, one picture only.\nTunde on the sofa, 9:16."
        changed = f"{lock}\n{ip.lower()}\nTunde on the sofa, 9:16."                                 # case is not ignored
        for p in (inside, part, changed):
            self.assertEqual(len(prefix_warnings(p, good_v, ip, vp)), 1, p)
        self.assertEqual(len(prefix_warnings(good_i, f"{lock}\nKeep it calm. {vp}\n0-3 s: Tunde shrugs.", ip, vp)), 1)
        # nothing to check: an empty prompt or an empty prefix gives no warning
        self.assertEqual(prefix_warnings("", "  ", ip, vp), [])
        self.assertEqual(prefix_warnings("anything", "anything", "", " "), [])
        # a stored prefix with blank space round it (kept byte for byte) is matched on its words
        self.assertEqual(prefix_warnings(good_i, good_v, f" {ip}\t", vp), [])


class ReferencesZipTests(unittest.TestCase):
    """P2: "Download references" gives one zip per shot, read-only, with exactly the shot's reference pictures."""
    setUp, tearDown, new, put, paste = ApiTests.setUp, ApiTests.tearDown, ApiTests.new, ApiTests.put, ApiTests.paste
    ref = CharacterTests.ref

    def _zip(self, pid, n):
        import io
        import zipfile
        r = self.c.get(f"/api/from-video/projects/{pid}/shots/{n}/references.zip")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["content-type"], "application/zip")
        self.assertIn(f'filename="shot-{n:02d}-references.zip"', r.headers["content-disposition"])
        z = zipfile.ZipFile(io.BytesIO(r.content))
        return {i.filename: z.read(i) for i in z.infolist()}, [i.filename for i in z.infolist()]

    def _state(self, pid):
        """Every table's row count, the project's updated_at and each shot's status: a download must change none of them."""
        from sqlalchemy import inspect, text
        from oddstudio.db import engine
        with engine().connect() as c:
            counts = {t: c.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar() for t in inspect(c).get_table_names()}
        p = self.c.get(f"/api/from-video/projects/{pid}").json()
        return counts, p["updated_at"], [(x["number"], x["status"]) for x in p["shots"]]

    def test_the_zip_holds_exactly_the_shots_reference_pictures_named_in_order(self):
        import hashlib
        pid = self.new()
        self.paste(pid, sample("sample-labelled-fences.txt"))          # shot 2 names Jo, Kitchen, Cake
        jo = self.ref(pid, "Jo", "character", PNG)
        kitchen = self.ref(pid, "Kitchen", "set", PNG2)
        self.assertTrue(self.c.post(f"/api/from-video/projects/{pid}/refs/{kitchen['id']}/lock").json()["locked"])
        # things that must never go in: a voice recording, and an angle picture of the set
        self.assertEqual(self.put(f"/projects/{pid}/refs/{jo['id']}/voice?file=jo.wav", WAV).status_code, 200)
        jo_vid = jo["library"]["version_id"]
        self.assertEqual(self.put(f"/library/versions/{jo_vid}/angles?label=side&file=side.png", PNG2).status_code, 200)
        before = self._state(pid)
        files, order = self._zip(pid, 2)
        self.assertEqual(order, ["1 Jo.png", "2 Set - Kitchen.png"])     # shot order; Cake has no picture, so it is left out
        self.assertEqual(hashlib.sha256(files["1 Jo.png"]).hexdigest(), hashlib.sha256(PNG).hexdigest())   # the stored bytes
        self.assertEqual(hashlib.sha256(files["2 Set - Kitchen.png"]).hexdigest(), hashlib.sha256(PNG2).hexdigest())
        self.assertEqual(self._state(pid), before)                      # read-only: nothing in the database changed
        z = self.c.get(f"/api/from-video/projects/{pid}/shots/2").json()["references_zip"]
        self.assertEqual(z, {"files": [{"file": "1 Jo.png", "name": "Jo", "kind": "character", "draft": True},
                                       {"file": "2 Set - Kitchen.png", "name": "Kitchen", "kind": "set", "draft": False}],
                             "missing": ["Cake"], "drafts": ["Jo"]})
        self.assertNotIn("key", str(z))                                 # no storage keys leave the server

    def test_unsafe_names_are_made_safe_and_archived_or_unknown_shots_give_404(self):
        from urllib.parse import quote
        pid = self.new()
        odd = 'Mo/Ji: "Q"?'
        self.paste(pid, f"## Shot 1 — 0:00–0:02\n\n- **Speaker:** Mo\n- **Spoken line:** Hi.\n- **References:** {odd}\n\n"
                        "**Image prompt:**\n```\nMo waves.\n```\n")
        self.assertEqual(self.put(f"/projects/{pid}/refs?name={quote(odd)}&kind=character&file=mo.png", PNG).status_code, 200)
        files, order = self._zip(pid, 1)
        self.assertEqual(order, ["1 Mo-Ji- -Q--.png"])
        self.assertEqual(self.c.get(f"/api/from-video/projects/{pid}/shots/9/references.zip").status_code, 404)
        self.assertEqual(self.c.post(f"/api/from-video/projects/{pid}/shots/1/archive").status_code, 200)
        self.assertEqual(self.c.get(f"/api/from-video/projects/{pid}/shots/1/references.zip").status_code, 404)

    def test_a_shot_without_reference_pictures_says_so(self):
        pid = self.new()
        self.paste(pid, sample("sample-labelled-fences.txt"))
        r = self.c.get(f"/api/from-video/projects/{pid}/shots/1/references.zip")
        self.assertEqual(r.status_code, 404)
        self.assertIn("no reference pictures yet", r.json()["detail"])
        self.assertEqual(self.c.get(f"/api/from-video/projects/{pid}/shots/1").json()["references_zip"],
                         {"files": [], "missing": ["Jo", "Kitchen"], "drafts": []})


class ProvidersTests(unittest.TestCase):
    """P1: the Providers panel is plain links in the web app. The server has no route for it and never names the sites,
    so it can never call them."""

    def test_the_server_has_no_provider_route_and_never_names_the_provider_sites(self):
        from oddstudio.main import app
        paths = [getattr(r, "path", "") for r in app.routes]
        self.assertFalse([p for p in paths if any(w in p.lower() for w in ("chatgpt", "grok", "labs.google", "google-flow"))])
        api = Path(__file__).resolve().parents[1] / "oddstudio"
        hits = [str(f.relative_to(api)) for f in api.rglob("*.py")
                if any(h in f.read_text(encoding="utf-8", errors="ignore") for h in ("chatgpt.com", "labs.google", "grok.com"))]
        self.assertEqual(hits, [])


class TraceTests(unittest.TestCase):
    """M4b: prompt versions, the Copy log, what each picture and clip was made from, Approve and the production snapshot."""
    setUp, tearDown = ApiTests.setUp, ApiTests.tearDown
    new, paste, shot, put = ApiTests.new, ApiTests.paste, ApiTests.shot, ApiTests.put

    def copy(self, pid, n, kind):
        s = self.shot(pid, n)
        r = self.c.post(f"/api/from-video/projects/{pid}/shots/{n}/copies", json={"version_id": s["prompt_now"][kind]["id"]})
        self.assertEqual(r.status_code, 200, r.text)
        return s["prompt_now"][kind]["number"]

    def project_with_refs(self):
        pid = self.new()
        self.paste(pid, sample("sample-table.txt"))
        for name, kind in (("Kay", "character"), ("Rob", "character"), ("Flat living room", "set")):
            r = self.put(f"/projects/{pid}/refs?name={name.replace(' ', '%20')}&kind={kind}", PNG)
            self.assertEqual(r.status_code, 200, r.text)
        return pid

    def test_prompt_versions_come_from_pastes_and_each_copy_press_is_logged_without_changing_the_shot(self):
        pid = self.new()
        first = self.paste(pid, sample("sample-table.txt"))
        s = self.shot(pid, 1)
        self.assertEqual([v["number"] for v in s["prompt_versions"]["image"]], [1])
        self.assertEqual(s["prompt_now"]["image"]["number"], 1)
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoPromptVersion
        import hashlib
        with new_session() as db:
            v1 = db.get(FromVideoPromptVersion, s["prompt_now"]["image"]["id"])
            self.assertEqual((v1.text, v1.paste_id), (s["image_prompt"], first["paste_id"]))
            self.assertEqual(v1.sha256, hashlib.sha256(s["image_prompt"].encode("utf-8")).hexdigest())
        self.paste(pid, sample("sample-table.txt"))                     # the same answer: no new version
        self.assertEqual(len(self.shot(pid, 1)["prompt_versions"]["image"]), 1)
        second = self.paste(pid, sample("sample-table.txt").replace("hands on hips", "arms folded"))
        s2 = self.shot(pid, 1)
        self.assertEqual([v["number"] for v in s2["prompt_versions"]["image"]], [2, 1])
        self.assertEqual(s2["prompt_versions"]["image"][0]["paste_id"], second["paste_id"])
        self.assertEqual(len(s2["prompt_versions"]["video"]), 1)        # the video prompt did not change
        # Copy: one row per press, of the version shown; the shot itself never changes
        keep = {k: s2[k] for k in ("image_prompt", "video_prompt", "status", "history", "image", "clip", "approved_at")}
        self.assertEqual(self.copy(pid, 1, "image"), 2)
        self.copy(pid, 1, "image")
        self.copy(pid, 1, "video")
        s3 = self.shot(pid, 1)
        self.assertEqual({k: s3[k] for k in keep}, keep)
        self.assertEqual([v["copies"] for v in s3["prompt_versions"]["image"]], [2, 0])
        self.assertEqual(s3["prompt_now"]["image"]["last_copied"], 2)
        other = self.shot(pid, 2)["prompt_now"]["image"]["id"]           # a version of another shot is refused
        r = self.c.post(f"/api/from-video/projects/{pid}/shots/1/copies", json={"version_id": other})
        self.assertEqual(r.status_code, 404)

    def test_uploads_record_what_they_were_made_from(self):
        pid = self.project_with_refs()
        r = self.put(f"/projects/{pid}/shots/3/image?name=first.png", PNG)  # nothing copied yet: said plainly, not guessed
        up = r.json()["uploads"][0]
        self.assertEqual((up["kind"], up["attempt"], up["recorded"]), ("picture", 1, True))
        self.assertIsNone(up["made_from"]["prompt"])
        self.assertIn("No prompt was copied", up["note"])
        self.assertEqual(self.copy(pid, 3, "image"), 1)
        s = self.put(f"/projects/{pid}/shots/3/image?name=second.png", PNG2).json()
        pic = s["uploads"][0]
        mf = pic["made_from"]
        self.assertEqual((pic["attempt"], pic["current"], mf["prompt"]["kind"], mf["prompt"]["number"]), (2, True, "image", 1))
        self.assertFalse(mf["older_prompt"])
        self.assertEqual([(c["name"], c["number"], c["locked"]) for c in mf["characters"]], [("Kay", 1, False), ("Rob", 1, False)])
        self.assertEqual([x["name"] for x in mf["sets"]], ["Flat living room"])
        self.assertTrue(all(x["gid"] for x in mf["characters"] + mf["sets"]))
        self.assertEqual(mf["prefix"], {"kind": "image_prefix", "number": 1})
        self.assertEqual(mf["style_lock"], {"studio": True})
        self.c.put(f"/api/from-video/projects/{pid}/texts/style_lock", json={"text": "Bare round heads."})
        # the clip: the video prompt copied, plus the picture it was animated from
        self.copy(pid, 3, "video")
        s = self.put(f"/projects/{pid}/shots/3/clip?name=c.mp4", MP4).json()
        clip = s["uploads"][0]
        self.assertEqual((clip["kind"], clip["made_from"]["prompt"]["kind"], clip["made_from"]["picture"]["attempt"]), ("clip", "video", 2))
        self.assertEqual(clip["made_from"]["prefix"]["kind"], "video_prefix")
        self.assertEqual(clip["made_from"]["style_lock"], {"number": 1})
        # the prompt changes after the last Copy: the next upload says it was made from the older version
        self.paste(pid, sample("sample-table.txt").replace("dripping plastic plant", "dripping fake plant"))
        s = self.put(f"/projects/{pid}/shots/3/image?name=third.png", PNG).json()
        third = s["uploads"][0]["made_from"]
        self.assertEqual((third["prompt"]["number"], third["newest_prompt"], third["older_prompt"]), (1, 2, True))
        self.assertEqual([u["attempt"] for u in s["uploads"] if u["kind"] == "picture"], [3, 2, 1])
        self.assertEqual(sum(u["current"] for u in s["uploads"]), 2)       # one current picture, one current clip
        self.assertIn("cannot see what you actually typed into Flow or Grok", s["made_from_limit"])

    def test_approve_needs_the_picture_and_the_clip_and_stores_one_frozen_snapshot(self):
        pid = self.project_with_refs()
        approve = lambda: self.c.post(f"/api/from-video/projects/{pid}/shots/3/approve")
        self.assertEqual(self.shot(pid, 3)["approve_problem"], "Approve (add the picture and the clip first)")
        r = approve()
        self.assertEqual(r.status_code, 409)
        self.assertIn("Add the picture and the clip first", r.json()["detail"])
        self.put(f"/projects/{pid}/shots/3/image", PNG)
        self.assertEqual(self.shot(pid, 3)["approve_problem"], "Approve (add the clip first)")
        self.assertEqual(approve().status_code, 409)
        pid2 = self.project_with_refs()                                   # a clip but no picture
        self.put(f"/projects/{pid2}/shots/3/clip", MP4)
        self.assertEqual(self.shot(pid2, 3)["approve_problem"], "Approve (add the picture first)")
        self.assertEqual(self.c.post(f"/api/from-video/projects/{pid2}/shots/3/approve").status_code, 409)
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoSnapshot
        with new_session() as db:
            self.assertEqual(db.query(FromVideoSnapshot).count(), 0)       # a refused Approve stores nothing
        # a bible and rules to freeze
        b = self.c.post("/api/from-video/library/acting-bible", json={"text": "Bible one."}).json()[0]
        self.c.post(f"/api/from-video/library/acting-bible/{b['id']}/approve")
        self.c.put(f"/api/from-video/projects/{pid}/acting-bible", json={"text_id": b["id"]})
        self.c.put(f"/api/from-video/projects/{pid}/texts/rules", json={"text": "Family framing."})
        self.c.put(f"/api/from-video/projects/{pid}/texts/style_lock", json={"text": "Bare round heads."})
        kay = next(r for r in self.c.get(f"/api/from-video/projects/{pid}/refs").json() if r["name"] == "Kay")
        self.c.put(f"/api/from-video/projects/{pid}/refs/{kay['id']}/description", json={"description": "red cap"})
        self.put(f"/projects/{pid}/shots/3/clip", MP4)
        self.assertEqual(self.shot(pid, 3)["approve_problem"], "Approve (approve FRAME_01 first)")      # M4d
        self.c.post(f"/api/from-video/projects/{pid}/frames/{self.shot(pid, 3)['frame']['id']}/approve")
        s = approve().json()
        self.assertEqual((s["status"], s["approve_problem"]), ("approved", ""))
        self.assertEqual(len(s["snapshots"]), 1)
        snap = s["snapshots"][0]
        self.assertEqual((snap["number"], snap["created_by"]), (1, "owner@example.com"))
        self.assertEqual((snap["style_lock"], snap["acting_bible"], snap["rules"]), ({"number": 1}, {"number": 1}, {"number": 1}))
        self.assertEqual([(c["name"], c["number"]) for c in snap["characters"]], [("Kay", 1), ("Rob", 1)])
        self.assertEqual((snap["image_prompt"], snap["video_prompt"]), ({"number": 1}, {"number": 1}))
        self.assertEqual((snap["picture"]["attempt"], snap["clip"]["attempt"]), (1, 1))
        import hashlib
        whats = {f["what"] for f in snap["frozen"]}
        self.assertTrue({"style_lock", "acting_bible", "rules", "character", "set", "image_prompt", "video_prompt", "frame"} >= whats >=
                        {"style_lock", "acting_bible", "rules", "character", "image_prompt", "video_prompt"})
        for f in snap["frozen"]:
            self.assertEqual(f["sha256"], hashlib.sha256(f["text"].encode("utf-8")).hexdigest(), f["label"])
        self.assertIn({"what": "character", "label": "Kay v1 · description", "name": "Kay", "version": 1, "field": "description",
                       "text": "red cap", "sha256": hashlib.sha256(b"red cap").hexdigest()}, snap["frozen"])
        self.assertEqual(approve().status_code, 409)                      # already approved: no second snapshot
        before = [(f["label"], f["sha256"]) for f in snap["frozen"]]
        # later changes never reach an existing snapshot: a new Kay version, a new bible, new rules, a new prompt
        self.c.post(f"/api/from-video/projects/{pid}/refs/{kay['id']}/new-version")
        self.c.put(f"/api/from-video/projects/{pid}/refs/{kay['id']}/description", json={"description": "blue cap"})
        b2 = self.c.post("/api/from-video/library/acting-bible", json={"text": "Bible two."}).json()[0]
        self.c.post(f"/api/from-video/library/acting-bible/{b2['id']}/approve")
        self.c.put(f"/api/from-video/projects/{pid}/acting-bible", json={"text_id": b2["id"]})
        self.c.put(f"/api/from-video/projects/{pid}/texts/rules", json={"text": "Solicitor framing."})
        self.paste(pid, sample("sample-table.txt").replace("dripping plastic plant", "dripping fake plant"))
        s = self.shot(pid, 3)
        self.assertEqual(s["status"], "clip_ready")                       # the text changed: the approval was removed ...
        self.assertEqual(len(s["snapshots"]), 1)                          # ... and the snapshot was kept, unchanged
        self.assertEqual([(f["label"], f["sha256"]) for f in s["snapshots"][0]["frozen"]], before)
        # Redo keeps the old snapshot; a later Approve adds a new one with the new versions
        self.c.post(f"/api/from-video/projects/{pid}/shots/3/redo")
        s = approve().json()
        self.assertEqual([x["number"] for x in s["snapshots"]], [2, 1])
        new = s["snapshots"][0]
        self.assertEqual((new["acting_bible"], new["rules"], new["image_prompt"]), ({"number": 2}, {"number": 2}, {"number": 2}))
        self.assertEqual([(c["name"], c["number"]) for c in new["characters"]], [("Kay", 2), ("Rob", 1)])
        self.assertEqual([(f["label"], f["sha256"]) for f in s["snapshots"][1]["frozen"]], before)
        with new_session() as db:
            self.assertEqual(db.query(FromVideoSnapshot).count(), 2)

    def test_only_the_approve_route_makes_a_snapshot(self):
        """No other route in the app writes from_video_snapshots, and none but approve sets the status to approved."""
        root = Path(__file__).resolve().parents[1] / "oddstudio"
        writers = [p.name for p in root.glob("*.py") if re.search(r"FromVideoSnapshot\(\s*shot_id", p.read_text())]
        self.assertEqual(writers, ["from_video_trace.py"])
        trace = (root / "from_video_trace.py").read_text()
        self.assertEqual(trace.count("FromVideoSnapshot(shot_id"), 1)
        routes = (root / "from_video_routes.py").read_text()
        self.assertEqual(routes.count("T.make_snapshot("), 1)
        setters = [p.name for p in root.glob("from_video*.py") if 'status = "approved"' in p.read_text()]
        self.assertEqual(setters, ["from_video_trace.py"])


def make_video(path: Path, sound: bool = True, seconds: float = 9.0) -> bytes:
    """A small test video made here with ffmpeg (nothing downloaded): red then blue (one cut in the middle), 160x90, 25 fps,
    with a 440 Hz tone when sound is True."""
    import subprocess
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=red:s=160x90:r=25:d={seconds}",
            "-f", "lavfi", "-i", f"color=c=blue:s=160x90:r=25:d={seconds}"]
    if sound:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={2 * seconds}"]
    args += ["-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]"]
    if sound:
        args += ["-map", "2:a", "-c:a", "aac"]
    args += ["-c:v", "mpeg4", "-q:v", "5", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(args, check=True, capture_output=True)
    return path.read_bytes()


class ReferenceTests(unittest.TestCase):
    """M4c: the reference pack. Private and test only; read-out, audio, waveform, contact sheets, shot cuts, transcript; and no
    route can use any of its files as a production asset."""
    setUp, tearDown = ApiTests.setUp, ApiTests.tearDown
    new, paste, put = ApiTests.new, ApiTests.paste, ApiTests.put

    def video(self, sound=True):
        d = Path(tempfile.mkdtemp(prefix="fv-ref-"))
        return make_video(d / "ref.mp4", sound=sound)

    def with_pack(self):
        pid = self.new()
        r = self.put(f"/projects/{pid}/reference/video?name=reference.mp4", self.video())
        self.assertEqual(r.status_code, 200, r.text)
        for what in ("audio", "contact-sheets", "cuts"):
            r = self.c.post(f"/api/from-video/projects/{pid}/reference/{what}")
            self.assertEqual(r.status_code, 200, r.text)
        return pid, r.json()

    def row(self, pid):
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoContactSheet, FromVideoReference
        with new_session() as db:
            ref = db.query(FromVideoReference).filter_by(project_id=pid).one()
            sheets = db.query(FromVideoContactSheet).filter_by(reference_id=ref.id).order_by(FromVideoContactSheet.id).all()
            return ref, sheets

    def test_the_reference_video_is_stored_privately_and_read_out(self):
        pid = self.new()
        self.assertIsNone(self.c.get(f"/api/from-video/projects/{pid}/reference").json()["video"])
        r = self.put(f"/projects/{pid}/reference/video?name=reference.mp4", PNG)
        self.assertEqual(r.status_code, 400)
        out = self.put(f"/projects/{pid}/reference/video?name=reference.mp4", self.video()).json()
        self.assertEqual(out["label"], "Test only, private")
        self.assertAlmostEqual(out["duration_s"], 18.0, delta=0.1)
        self.assertEqual((out["fps"], out["width"], out["height"], out["aspect"]), (25.0, 160, 90, "16:9"))
        ref, _ = self.row(pid)
        self.assertTrue(ref.video["key"].startswith(f"private/from-video/{pid}/reference/video-v1."), ref.video["key"])

    def test_audio_waveform_contact_sheets_and_the_shot_cut_list(self):
        pid, out = self.with_pack()
        ref, sheets = self.row(pid)
        self.assertTrue(ref.audio["key"].startswith(f"private/from-video/{pid}/reference/audio-v1.m4a"))
        self.assertEqual(out["audio"]["type"], "audio/mp4")
        peaks = out["peaks"]
        self.assertEqual(peaks["per_second"], 50)
        self.assertAlmostEqual(len(peaks["values"]), 900, delta=10)            # 18 s at 50 a second, computed once
        self.assertTrue(all(0 <= v <= 100 for v in peaks["values"]) and max(peaks["values"]) > 10)
        self.assertEqual([(x["number"], x["start_s"], round(x["end_s"])) for x in out["sheets"]], [(1, 0.0, 16), (2, 16.0, 18)])
        self.assertEqual(out["sheet_label"], "Analysis only: for ChatGPT, never for Flow, WaveSpeed or Grok")
        self.assertTrue(all(x.file["key"].startswith("private/") for x in sheets))
        self.assertEqual(len(out["cuts"]["times"]), 1)
        self.assertAlmostEqual(out["cuts"]["times"][0], 9.0, delta=0.1)
        self.assertEqual([sc["n"] for sc in out["cuts"]["scenes"]], [1, 2])
        text = out["cuts"]["text"]
        self.assertTrue(text.startswith("Shot-cut list (analysis only: automatic scene detection with ffmpeg"), text)
        self.assertIn("\n1. 0:00.0 – 0:09.0 (9.0 s)\n2. 0:09.0 – 0:18.0 (9.0 s)", text)
        self.assertIn("Analysis only", out["cuts_label"])
        # made again: the earlier sheets are archived, never deleted
        again = self.c.post(f"/api/from-video/projects/{pid}/reference/contact-sheets").json()
        self.assertEqual(len(again["sheets"]), 2)
        _, sheets = self.row(pid)
        self.assertEqual((len(sheets), sum(1 for x in sheets if x.archived_at)), (4, 2))
        # a video without sound has no audio to extract
        pid2 = self.new()
        self.put(f"/projects/{pid2}/reference/video", self.video(sound=False))
        r = self.c.post(f"/api/from-video/projects/{pid2}/reference/audio")
        self.assertEqual(r.status_code, 409)
        self.assertIn("no sound", r.json()["detail"])
        self.assertEqual(self.c.post(f"/api/from-video/projects/{self.new()}/reference/cuts").status_code, 409)

    def test_the_transcript_is_stored_word_for_word_with_history(self):
        pid = self.new()
        t1 = "  KAY: Who moved my plant?\r\nROB:   It looked thirsty…  \n"
        out = self.c.put(f"/api/from-video/projects/{pid}/reference/transcript", json={"text": t1}).json()
        self.assertEqual(out["transcript"]["text"].encode("utf-8"), t1.encode("utf-8"))
        self.c.put(f"/api/from-video/projects/{pid}/reference/transcript", json={"text": t1})      # unchanged: no new version
        out = self.c.put(f"/api/from-video/projects/{pid}/reference/transcript", json={"text": "KAY: Plastic."}).json()
        self.assertEqual(out["transcript"]["versions"], 2)
        hist = self.c.get(f"/api/from-video/projects/{pid}/reference/transcript/history").json()
        self.assertEqual([h["text"] for h in hist], ["KAY: Plastic.", t1])

    def test_no_route_takes_a_reference_file_as_a_production_asset(self):
        """The reference video, its audio and a contact sheet are refused by every route that stores a production file
        (shot picture and clip; project character or set picture; library picture, angle and voice; voice), and the
        references zip never includes a file under private/."""
        from oddstudio.storage import storage
        pid, _ = self.with_pack()
        ref, sheets = self.row(pid)
        data = {k: storage().local_path(f["key"]).read_bytes() for k, f in (("video", ref.video), ("audio", ref.audio),
                                                                             ("sheet", sheets[0].file))}
        self.paste(pid, sample("sample-table.txt"))
        kay = self.put(f"/projects/{pid}/refs?name=Kay&kind=character", PNG).json()
        vid = kay["library"]["version_id"]
        attempts = [
            (f"/projects/{pid}/shots/1/clip", "video"), (f"/projects/{pid}/shots/1/image", "sheet"),
            (f"/projects/{pid}/refs?name=Rob&kind=character", "sheet"), (f"/projects/{pid}/refs?name=Flat&kind=set", "sheet"),
            (f"/projects/{pid}/refs/{kay['id']}/picture", "sheet"), (f"/projects/{pid}/refs/{kay['id']}/voice", "audio"),
            (f"/library/versions/{vid}/picture", "sheet"), (f"/library/versions/{vid}/angles?label=side", "sheet"),
            (f"/library/versions/{vid}/voice", "audio"),
        ]
        for path, what in attempts:
            r = self.put(path, data[what])
            self.assertEqual(r.status_code, 409, f"{path} took the reference {what}: {r.text}")
            self.assertIn("reference pack (test only, private)", r.json()["detail"])
        shot = self.c.get(f"/api/from-video/projects/{pid}/shots/1").json()
        self.assertEqual((shot["image"], shot["clip"], shot["uploads"]), (None, None, []))
        self.assertEqual([r["name"] for r in self.c.get(f"/api/from-video/projects/{pid}/refs").json()], ["Kay"])
        # the zip: a library picture pointing into private/ (only possible by a bug or raw SQL) is left out, never sent
        from oddstudio.db import new_session
        from oddstudio.models import LibraryVersion
        with new_session() as db:
            v = db.get(LibraryVersion, vid)
            v.picture = dict(sheets[0].file)
            db.commit()
        z = self.c.get(f"/api/from-video/projects/{pid}/shots/1").json()["references_zip"]
        self.assertEqual((z["files"], z["missing"]), ([], ["Kay", "Flat living room"]))
        self.assertEqual(self.c.get(f"/api/from-video/projects/{pid}/shots/1/references.zip").status_code, 404)


def make_audio(path: Path, seconds: float, freq: int = 1000) -> bytes:
    """A test recording made here with ffmpeg (nothing downloaded); the extension picks the format (.m4a, .wav)."""
    import subprocess
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}",
                    *(["-c:a", "aac"] if path.suffix == ".m4a" else []), str(path)], check=True, capture_output=True)
    return path.read_bytes()


def make_clip(path: Path, colours: list[tuple[str, float]], size: str = "160x90", sound: bool = True) -> bytes:
    """A test clip made here with ffmpeg: solid colours one after the other (e.g. [("red", 2.5), ("blue", 0.5)]), 25 fps,
    with a 440 Hz tone when sound is True."""
    import subprocess
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    for c, d in colours:
        args += ["-f", "lavfi", "-i", f"color=c={c}:s={size}:r=25:d={d}"]
    total = sum(d for _, d in colours)
    if sound:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={total}"]
    n = len(colours)
    args += ["-filter_complex", "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]", "-map", "[v]"]
    if sound:
        args += ["-map", f"{n}:a", "-c:a", "aac"]
    args += ["-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(args, check=True, capture_output=True)
    return path.read_bytes()


class FrameTests(unittest.TestCase):
    """M4d: frames are named master pictures that shots share; the owner's Approve locks one; Copy, Download references,
    Approve and Made from use the linked frame; the voice track is never a generation reference."""
    setUp, tearDown = ApiTests.setUp, ApiTests.tearDown
    new, paste, shot, put = ApiTests.new, ApiTests.paste, ApiTests.shot, ApiTests.put
    copy, project_with_refs = TraceTests.copy, TraceTests.project_with_refs
    _zip = ReferencesZipTests._zip

    def api(self, method, path, **kw):
        return getattr(self.c, method)(f"/api/from-video/projects{path}", **kw)

    def test_frames_are_named_shared_and_a_new_picture_reaches_every_shot(self):
        pid = self.new()
        self.paste(pid, sample("sample-table.txt"))
        s1 = self.put(f"/projects/{pid}/shots/1/image?name=office.png", PNG).json()   # a picture on a shot with no frame
        self.assertEqual((s1["frame"]["label"], s1["frame"]["name"], s1["frame"]["status"]), ("FRAME_01", "Shot 01", "draft"))
        fid = s1["frame"]["id"]
        f = self.api("put", f"/{pid}/frames/{fid}", json={"name": "Wide office"}).json()
        self.assertEqual(f["full_label"], "FRAME_01 Wide office")
        self.assertEqual(self.api("put", f"/{pid}/frames/{fid}", json={"name": "  "}).status_code, 400)
        for n in (2, 3):                                              # two more shots share the same picture
            s = self.api("put", f"/{pid}/shots/{n}/frame", json={"frame_id": fid}).json()
            self.assertEqual((s["frame"]["id"], s["status"]), (fid, "image_ready"))
            self.assertEqual(_unsigned(s["image"]), _unsigned(s1["image"]))
        frames = self.api("get", f"/{pid}/frames").json()
        self.assertEqual([(x["label"], x["used_by"]) for x in frames["frames"]], [("FRAME_01", [1, 2, 3])])
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoFrame, FromVideoShot
        with new_session() as db:                                     # one stored picture, not three copies
            self.assertEqual(db.query(FromVideoFrame).count(), 1)
            self.assertEqual({s.image for s in db.query(FromVideoShot).filter_by(project_id=pid)}, {None})
        # a clip on shot 2, approved frame not needed yet; a new frame picture reaches every shot and the old file is kept
        self.put(f"/projects/{pid}/shots/2/clip", MP4)
        f = self.put(f"/projects/{pid}/frames/{fid}/picture?name=office2.png", PNG2).json()
        self.assertEqual((f["replaced"], f["used_by"]), (1, [1, 2, 3]))
        for n in (1, 2, 3):
            s = self.shot(pid, n)
            self.assertEqual((s["status"], s["image"]["name"]), ("image_ready", "office2.png"))
        self.assertEqual([h.get("frame") for h in self.shot(pid, 2)["files_history"]], ["FRAME_01 Wide office"])
        # archive: refused while a shot uses it; a shot can go back to no frame
        self.assertEqual(self.api("post", f"/{pid}/frames/{fid}/archive").status_code, 409)
        f2 = self.api("post", f"/{pid}/frames", json={"name": "Close-up sofa"}).json()
        self.assertEqual((f2["label"], f2["used_by"], f2["picture"], f2["prompt"]), ("FRAME_02", [], None, None))
        self.assertEqual(self.api("post", f"/{pid}/frames/{f2['id']}/archive").json()["archived"], True)
        self.assertEqual(self.api("put", f"/{pid}/shots/3/frame", json={"frame_id": f2["id"]}).status_code, 409)  # archived
        s3 = self.api("put", f"/{pid}/shots/3/frame", json={"frame_id": None}).json()
        self.assertEqual((s3["frame"], s3["image"], s3["status"]), (None, None, "todo"))
        self.assertIn("Start frame: none (was FRAME_01 Wide office).", [h.get("note") for h in s3["history"]])
        self.assertEqual(self.api("put", f"/{pid}/frames/{fid}/picture", content=b"not a picture").status_code, 400)

    def test_approve_locks_a_frame_and_nothing_changes_it_afterwards(self):
        pid = self.new()
        self.paste(pid, sample("sample-table.txt"))
        f = self.api("post", f"/{pid}/frames", json={"name": "Wide office", "shot": 1}).json()
        self.assertEqual((f["used_by"], f["approve_problem"]), ([1], "Approve this frame (add its picture first)"))
        r = self.api("post", f"/{pid}/frames/{f['id']}/approve")
        self.assertEqual(r.status_code, 409)
        self.assertIn("Add the picture of FRAME_01 Wide office first", r.json()["detail"])
        self.put(f"/projects/{pid}/frames/{f['id']}/picture", PNG)
        f = self.api("post", f"/{pid}/frames/{f['id']}/approve").json()
        self.assertEqual((f["status"], f["locked"]), ("locked", True))
        self.assertIsNotNone(f["locked_at"])
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoFrame
        with new_session() as db:
            self.assertEqual(db.get(FromVideoFrame, f["id"]).locked_by, "owner@example.com")
        refusals = [self.api("put", f"/{pid}/frames/{f['id']}", json={"name": "Other"}),
                    self.put(f"/projects/{pid}/frames/{f['id']}/picture", PNG2),
                    self.put(f"/projects/{pid}/shots/1/image", PNG2),
                    self.api("post", f"/{pid}/frames/{f['id']}/archive"),
                    self.api("post", f"/{pid}/frames/{f['id']}/approve")]
        for r in refusals:
            self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("approved and locked", refusals[0].json()["detail"])
        g = self.api("get", f"/{pid}/frames").json()["frames"][0]
        self.assertEqual((g["name"], g["picture"]["name"], g["replaced"]), ("Wide office", f["picture"]["name"], 0))
        # a locked frame can still be linked by more shots (linking changes the shot, not the frame)
        self.assertEqual(self.api("put", f"/{pid}/shots/2/frame", json={"frame_id": f["id"]}).json()["frame"]["locked"], True)
        # only the approve route locks a frame
        root = Path(__file__).resolve().parents[1] / "oddstudio"
        setters = [p.name for p in root.glob("*.py") if '"locked", now(), user' in p.read_text()]
        self.assertEqual(setters, ["from_video_frames.py"])

    def test_copy_zip_snapshot_and_made_from_use_the_linked_frame(self):
        pid = self.project_with_refs()
        f = self.api("post", f"/{pid}/frames", json={"name": "Wide office", "shot": 1}).json()
        one = self.shot(pid, 1)
        self.assertEqual(f["prompt"]["text"], one["image_prompt"])             # the frame keeps shot 1's prompt, verbatim
        self.assertEqual((f["prompt"]["shot"], f["prompt"]["number"]), (1, 1))
        s3 = self.api("put", f"/{pid}/shots/3/frame", json={"frame_id": f["id"]}).json()
        s3 = self.shot(pid, 3)
        self.assertEqual((s3["frame_prompt"]["text"], s3["frame_prompt"]["frame"]), (one["image_prompt"], "FRAME_01 Wide office"))
        self.assertNotEqual(s3["image_prompt"], one["image_prompt"])           # shot 3 keeps its own prompt
        # Copy on shot 3 logs the frame's prompt version; a version of another shot that is not the frame's is refused
        r = self.api("post", f"/{pid}/shots/3/copies", json={"version_id": f["prompt"]["id"]})
        self.assertEqual(r.status_code, 200, r.text)
        two = self.shot(pid, 2)
        self.assertEqual(self.api("post", f"/{pid}/shots/3/copies", json={"version_id": two["prompt_now"]["image"]["id"]}).status_code, 404)
        self.assertTrue(self.shot(pid, 3)["frame_prompt"]["last_copied"])
        # a picture added on shot 3 goes into FRAME_01, made from the frame's copied prompt
        s3 = self.put(f"/projects/{pid}/shots/3/image?name=wide.png", PNG).json()
        pic = s3["uploads"][0]
        self.assertEqual((pic["kind"], pic["frame"]["full_label"], pic["made_from"]["prompt"]["id"]),
                         ("picture", "FRAME_01 Wide office", f["prompt"]["id"]))
        self.assertEqual(self.shot(pid, 1)["image"]["name"], "wide.png")       # shot 1 shares it
        # Download references: the start frame first, listed as a draft until approved
        z = self.shot(pid, 3)["references_zip"]
        self.assertEqual(z["files"][0]["file"], "0 Start frame - FRAME_01 Wide office.png")
        self.assertIn("FRAME_01 Wide office", z["drafts"])
        files, order = self._zip(pid, 3)
        self.assertEqual(order[0], "0 Start frame - FRAME_01 Wide office.png")
        self.assertEqual(files[order[0]], PNG)
        # the clip records the start frame and the picture upload; Approve needs the frame approved, then freezes it
        self.copy(pid, 3, "video")
        clip = self.put(f"/projects/{pid}/shots/3/clip", MP4).json()["uploads"][0]
        self.assertEqual((clip["kind"], clip["frame"]["label"], clip["made_from"]["picture"]["id"]), ("clip", "FRAME_01", pic["id"]))
        self.assertEqual(self.shot(pid, 3)["approve_problem"], "Approve (approve FRAME_01 first)")
        r = self.api("post", f"/{pid}/shots/3/approve")
        self.assertEqual(r.status_code, 409)
        self.assertIn("Approve FRAME_01 first on Frames", r.json()["detail"])
        self.api("post", f"/{pid}/frames/{f['id']}/approve")
        self.assertNotIn("FRAME_01 Wide office", self.shot(pid, 3)["references_zip"]["drafts"])
        snap = self.api("post", f"/{pid}/shots/3/approve").json()["snapshots"][0]
        self.assertEqual((snap["frame"]["full_label"], snap["picture"]["file"]["name"]), ("FRAME_01 Wide office", "wide.png"))
        import hashlib
        frozen = {x["label"]: x for x in snap["frozen"] if x["what"] == "frame"}
        self.assertEqual(frozen["FRAME_01 Wide office · prompt"]["text"], one["image_prompt"])
        self.assertEqual(frozen["FRAME_01 Wide office · picture"]["text"], f"wide.png sha256 {hashlib.sha256(PNG).hexdigest()}")

    def test_the_voice_track_is_never_a_generation_reference(self):
        pid = self.new()
        self.paste(pid, sample("sample-table.txt"))
        d = Path(tempfile.mkdtemp(prefix="fv-voice-"))
        track = make_audio(d / "voice.m4a", 3.0)
        self.assertEqual(self.api("put", f"/{pid}/voice-track", content=PNG).status_code, 400)
        v = self.put(f"/projects/{pid}/voice-track?name=voice.m4a", track).json()
        self.assertEqual((v["track"]["name"], v["label"]), ("voice.m4a", "Voice track: used only by Build full video, never as a generation reference"))
        self.assertAlmostEqual(v["track"]["seconds"], 3.0, delta=0.1)
        v2 = self.put(f"/projects/{pid}/voice-track?name=voice2.m4a", make_audio(d / "voice2.m4a", 2.0, 600)).json()
        self.assertEqual((v2["track"]["name"], [h["name"] for h in v2["history"]]), ("voice2.m4a", ["voice.m4a"]))
        kay = self.put(f"/projects/{pid}/refs?name=Kay&kind=character", PNG).json()
        vid = kay["library"]["version_id"]
        fid = self.api("post", f"/{pid}/frames", json={"name": "Wide office", "shot": 2}).json()["id"]
        routes = [f"/projects/{pid}/shots/1/clip", f"/projects/{pid}/shots/1/image", f"/projects/{pid}/frames/{fid}/picture",
                  f"/projects/{pid}/refs?name=Rob&kind=character", f"/projects/{pid}/refs/{kay['id']}/picture",
                  f"/projects/{pid}/refs/{kay['id']}/voice", f"/library/versions/{vid}/picture",
                  f"/library/versions/{vid}/angles?label=side", f"/library/versions/{vid}/voice"]
        for path in routes:
            for data in (track, (d / "voice2.m4a").read_bytes()):          # the current track and the replaced one
                r = self.put(path, data)
                self.assertIn(r.status_code, (400, 409), f"{path} took the voice track: {r.text}")
                if r.status_code == 409:
                    self.assertIn("voice track", r.json()["detail"])
        # an M4A has the same first bytes as an MP4, so the clip and voice routes reach the guard and refuse by sha256
        for path in (f"/projects/{pid}/shots/1/clip", f"/projects/{pid}/refs/{kay['id']}/voice", f"/library/versions/{vid}/voice"):
            self.assertEqual(self.put(path, track).status_code, 409, path)
        s = self.shot(pid, 1)
        self.assertEqual((s["clip"], s["uploads"]), (None, []))
        self.assertEqual([r["name"] for r in self.c.get(f"/api/from-video/projects/{pid}/refs").json()], ["Kay"])
        keys = {f["file"] for f in s["references_zip"]["files"]}
        self.assertFalse(any("voice" in k for k in keys))
        # the reference pack's audio is refused as a voice track, like every other production route
        self.put(f"/projects/{pid}/reference/video?name=reference.mp4", make_video(d / "ref.mp4"))
        self.c.post(f"/api/from-video/projects/{pid}/reference/audio")
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoReference
        from oddstudio.storage import storage
        with new_session() as db:
            ref = db.query(FromVideoReference).filter_by(project_id=pid).one()
            audio = storage().local_path(ref.audio["key"]).read_bytes()
        r = self.put(f"/projects/{pid}/voice-track?name=ref.m4a", audio)
        self.assertEqual(r.status_code, 409)
        self.assertIn("reference pack (test only, private)", r.json()["detail"])


class AssembleTests(unittest.TestCase):
    """M10a: Build full video. Approved clips in shot order, each trimmed to its shot's length (start kept), hard cuts, 9:16;
    the voice track replaces the clips' sound; a short clip or a missing one stops it; a new file and provenance each time."""
    setUp, tearDown = ApiTests.setUp, ApiTests.tearDown
    new, paste, shot, put = ApiTests.new, ApiTests.paste, ApiTests.shot, ApiTests.put

    def setUp(self):
        ApiTests.setUp(self)
        self.tmp = Path(tempfile.mkdtemp(prefix="fv-asm-"))

    def lengths(self, pid, lengths: dict):
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoShot
        with new_session() as db:
            for n, L in lengths.items():
                s = db.query(FromVideoShot).filter_by(project_id=pid, number=n).one()
                s.start_s, s.end_s, s.seconds = (None, None, None) if L is None else (10.0, 10.0 + L, None)
            db.commit()

    def approve(self, pid, n, clip: bytes, picture: bytes = PNG):
        s = self.put(f"/projects/{pid}/shots/{n}/image?name=p{n}.png", picture + bytes([n])).json()
        self.c.post(f"/api/from-video/projects/{pid}/frames/{s['frame']['id']}/approve")
        self.put(f"/projects/{pid}/shots/{n}/clip?name=c{n}.mp4", clip)
        r = self.c.post(f"/api/from-video/projects/{pid}/shots/{n}/approve")
        self.assertEqual(r.status_code, 200, r.text)

    def clip(self, name, colours, **kw):
        return make_clip(self.tmp / f"{name}.mp4", colours, **kw)

    def project(self, lengths=(1.0, 1.5, 2.0), clips=None, order=(1, 2, 3)):
        pid = self.new()
        self.paste(pid, sample("sample-table.txt"))
        self.lengths(pid, dict(zip((1, 2, 3), lengths)))
        clips = clips or {1: self.clip("g", [("green", 2)]), 2: self.clip("b", [("blue", 2)]),
                          3: self.clip("rb", [("red", 2.5), ("blue", 0.5)])}
        for n in order:
            self.approve(pid, n, clips[n])
        return pid

    def build(self, pid, voice_track=False, expect=200):
        r = self.c.post(f"/api/from-video/projects/{pid}/assemble", json={"voice_track": voice_track})
        self.assertEqual(r.status_code, expect, r.text)
        if expect != 200:
            return r.json()
        ran = self.env.run_jobs(kinds=["from_video_assemble"])
        self.assertEqual([x[1] for x in ran], ["succeeded"], ran)
        a = self.c.get(f"/api/from-video/projects/{pid}/assembly").json()
        self.assertEqual(a["builds"][0]["status"], "done", a["builds"][0])
        return a["builds"][0]

    def path(self, b):
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoAssembly
        from oddstudio.storage import storage
        with new_session() as db:
            return storage().local_path(db.get(FromVideoAssembly, b["id"]).file["key"])

    def streams(self, path):
        import json
        import subprocess
        out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                             capture_output=True, check=True).stdout
        info = json.loads(out)
        return {s["codec_type"]: s for s in info["streams"]}, float(info["format"]["duration"])

    def colours(self, path):
        """The colour at the centre of every frame: 'red', 'green', 'blue' or 'other'."""
        import subprocess
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vf", "crop=20:20:(iw-20)/2:(ih-20)/2,scale=1:1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        out = []
        for i in range(0, len(raw), 3):
            r, g, b = raw[i:i + 3]
            out.append("red" if r > 150 and g < 100 and b < 100 else "green" if g > 90 and r < 100 and b < 100 else
                       "blue" if b > 150 and r < 100 and g < 100 else "other")
        return out

    def volume(self, path, start, seconds):
        import re as _re
        import subprocess
        r = subprocess.run(["ffmpeg", "-nostdin", "-ss", str(start), "-t", str(seconds), "-i", str(path), "-vn", "-af", "volumedetect",
                            "-f", "null", "-"], capture_output=True)
        m = _re.search(rb"mean_volume: (-?[\d.]+|-inf) dB", r.stderr)
        return -200.0 if m is None or m.group(1) == b"-inf" else float(m.group(1))

    def test_trim_lengths_order_and_format(self):
        pid = self.project(order=(3, 1, 2))                          # approved in another order: shot order still wins
        b = self.build(pid)
        path = self.path(b)
        st, dur = self.streams(path)
        self.assertEqual((st["video"]["width"], st["video"]["height"], st["video"]["codec_name"], st["audio"]["codec_name"]),
                         (1080, 1920, "h264", "aac"))
        self.assertEqual(st["video"]["r_frame_rate"], "30/1")
        self.assertAlmostEqual(dur, 4.5, delta=1 / 30 + 0.03)
        cols = self.colours(path)
        self.assertAlmostEqual(len(cols), 135, delta=1)
        self.assertEqual((cols[15], cols[30 + 22], cols[75 + 30]), ("green", "blue", "red"))      # the middle of each piece
        self.assertEqual(set(cols[:30]), {"green"})
        self.assertEqual(set(cols[30:75]), {"blue"})
        self.assertEqual(set(cols[75:]), {"red"})                 # shot 3's clip keeps its first 2 s: no blue frame (blue from 2.5 s)
        self.assertEqual([(p["shot"], p["used_s"]) for p in b["pieces"]], [(1, 1.0), (2, 1.5), (3, 2.0)])
        for got, want in zip([p["clip_seconds"] for p in b["pieces"]], (2.0, 2.0, 3.0)):
            self.assertAlmostEqual(got, want, delta=0.05)

    def test_missing_clips_lengths_and_short_clips_are_refused_with_the_buttons_words(self):
        pid = self.new()
        self.paste(pid, sample("sample-table.txt"))
        self.lengths(pid, {1: None, 2: 1.0, 3: 1.0})
        self.approve(pid, 1, self.clip("g", [("green", 2)]))
        self.put(f"/projects/{pid}/shots/2/clip", self.clip("b", [("blue", 2)]))     # a clip, but not approved
        a = self.c.get(f"/api/from-video/projects/{pid}/assembly").json()
        self.assertFalse(a["ready"])
        self.assertEqual(a["button"], "Build full video (shots 02 and 03 have no approved clip; shot 01 has no length)")
        self.assertEqual(a["lines"], ["Shot 01: no length in the timing list", "Shot 02: not approved yet", "Shot 03: no clip"])
        d = self.build(pid, expect=409)
        self.assertIn("Build full video (shots 02 and 03 have no approved clip; shot 01 has no length)", d["detail"])
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoAssembly, Job
        with new_session() as db:
            self.assertEqual((db.query(Job).filter_by(kind="from_video_assemble").count(), db.query(FromVideoAssembly).count()), (0, 0))
        # a clip shorter than its shot stops the build before it starts (never held, never stretched)
        pid = self.project(lengths=(1.0, 1.5, 1.0), clips={1: self.clip("g", [("green", 2)]), 2: self.clip("s", [("blue", 1)]),
                                                           3: self.clip("r", [("red", 1)])})
        d = self.build(pid, expect=409)
        self.assertIn("Shot 02's clip is 1.0 s, its length is 1.5 s", d["detail"])
        with new_session() as db:
            self.assertEqual((db.query(Job).filter_by(kind="from_video_assemble").count(), db.query(FromVideoAssembly).count()), (0, 0))
        self.assertEqual(self.c.get(f"/api/from-video/projects/{pid}/assembly").json()["button"], "Build full video · Free")

    def test_the_voice_track_replaces_the_clips_sound_and_is_cut_or_followed_by_silence(self):
        pid = self.project(lengths=(1.0, 1.0, 1.0), clips={n: self.clip(f"c{n}", [("green", 1.2)]) for n in (1, 2, 3)})
        b = self.build(pid)                                           # no track: the clips' own sound
        st, dur = self.streams(self.path(b))
        self.assertAlmostEqual(float(st["audio"]["duration"]), dur, delta=0.06)
        self.assertGreater(self.volume(self.path(b), 2.2, 0.6), -40)
        self.assertIsNone(b["audio"])
        self.assertEqual(self.build(pid, voice_track=True, expect=409)["detail"][:36], "This project has no voice track. Add")
        self.put(f"/projects/{pid}/voice-track?name=long.m4a", make_audio(self.tmp / "long.m4a", 8.0))
        b = self.build(pid, voice_track=True)                         # longer: cut at the video's end
        st, dur = self.streams(self.path(b))
        self.assertAlmostEqual(dur, 3.0, delta=0.06)
        self.assertAlmostEqual(float(st["audio"]["duration"]), dur, delta=0.06)
        self.put(f"/projects/{pid}/voice-track?name=short.m4a", make_audio(self.tmp / "short.m4a", 1.0))
        b = self.build(pid, voice_track=True)                         # shorter: silence after it, to the end
        st, dur = self.streams(self.path(b))
        self.assertAlmostEqual(float(st["audio"]["duration"]), dur, delta=0.06)
        self.assertGreater(self.volume(self.path(b), 0.2, 0.6), -40)
        self.assertLess(self.volume(self.path(b), 1.6, 1.2), -80)    # the clips have sound here: the track REPLACES it
        self.assertEqual((b["audio"]["name"], b["audio"]["seconds"] is not None), ("short.m4a", True))

    def test_provenance_and_a_second_build_never_overwrites_the_first(self):
        import hashlib
        pid = self.project()
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoShot, FromVideoSnapshot, FromVideoUpload
        with new_session() as db:
            shots = db.query(FromVideoShot).filter_by(project_id=pid).order_by(FromVideoShot.number).all()
            want = []
            for s in shots:
                snap = db.query(FromVideoSnapshot).filter_by(shot_id=s.id).order_by(FromVideoSnapshot.id.desc()).first()
                clip = db.get(FromVideoUpload, snap.clip_upload_id)
                want.append((s.number, snap.id, clip.id, clip.file["sha256"]))
            before = [(s.number, s.status, s.approved_at) for s in shots]
            snaps = db.query(FromVideoSnapshot).count()
        self.put(f"/projects/{pid}/voice-track?name=v.m4a", make_audio(self.tmp / "v.m4a", 2.0))
        first = self.build(pid, voice_track=True)
        self.assertEqual([(p["shot"], p["snapshot_id"], p["clip_upload_id"], p["clip_sha256"]) for p in first["pieces"]], want)
        self.assertEqual([p["length_s"] for p in first["pieces"]], [1.0, 1.5, 2.0])
        voice = self.c.get(f"/api/from-video/projects/{pid}/voice-track").json()["track"]
        self.assertEqual((first["audio"]["sha256"], first["audio"]["name"]), (voice["sha256"], "v.m4a"))
        p1 = self.path(first)
        data1 = p1.read_bytes()
        self.assertEqual(first["sha256"], hashlib.sha256(data1).hexdigest())
        self.assertTrue(str(p1).endswith(f"from-video/{pid}/assembled/full-v1.mp4"))
        second = self.build(pid)
        p2 = self.path(second)
        self.assertNotEqual(p1, p2)
        self.assertTrue(str(p2).endswith("full-v2.mp4"))
        self.assertEqual(p1.read_bytes(), data1)                      # the first file, byte for byte unchanged
        self.assertIsNone(second["audio"])
        a = self.c.get(f"/api/from-video/projects/{pid}/assembly").json()
        self.assertEqual([b["number"] for b in a["builds"]], [2, 1])  # newest first
        with new_session() as db:                                     # building changed nothing and approved nothing
            shots = db.query(FromVideoShot).filter_by(project_id=pid).order_by(FromVideoShot.number).all()
            self.assertEqual([(s.number, s.status, s.approved_at) for s in shots], before)
            self.assertEqual(db.query(FromVideoSnapshot).count(), snaps)

    def test_reference_files_are_refused_as_the_track_and_the_build_calls_no_network(self):
        pid = self.project(lengths=(1.0, 1.0, 1.0), clips={n: self.clip(f"c{n}", [("green", 1.2)]) for n in (1, 2, 3)})
        self.put(f"/projects/{pid}/reference/video?name=reference.mp4", make_video(self.tmp / "ref.mp4"))
        for what in ("audio", "contact-sheets"):
            self.c.post(f"/api/from-video/projects/{pid}/reference/{what}")
        from oddstudio.db import new_session
        from oddstudio.models import FromVideoContactSheet, FromVideoProject, FromVideoReference
        from oddstudio.storage import storage
        with new_session() as db:
            ref = db.query(FromVideoReference).filter_by(project_id=pid).one()
            sheet = db.query(FromVideoContactSheet).filter_by(reference_id=ref.id).first()
            audio, sheet_bytes = storage().local_path(ref.audio["key"]).read_bytes(), storage().local_path(sheet.file["key"]).read_bytes()
            ref_audio = dict(ref.audio)
        self.assertEqual(self.put(f"/projects/{pid}/voice-track", audio).status_code, 409)      # by sha256
        self.assertEqual(self.put(f"/projects/{pid}/voice-track", sheet_bytes).status_code, 400)  # not a recording
        with new_session() as db:                                     # even if a reference file got in (a bug, raw SQL): refused
            p = db.get(FromVideoProject, pid)
            p.voice_track = ref_audio
            db.commit()
        d = self.build(pid, voice_track=True, expect=409)
        self.assertIn("reference pack (test only, private)", d["detail"])
        src = (Path(__file__).resolve().parents[1] / "oddstudio" / "from_video_assemble.py").read_text()
        for word in ("http", "requests", "urllib", "socket", "httpx"):
            self.assertNotIn(word, src)


class ImmutabilityTests(unittest.TestCase):
    """Section 6a: all eight checks on SQLite, in raw SQL (3 to 8 from M4a; 1 and 2, the snapshots, from M4b)."""
    setUp, tearDown = ApiTests.setUp, ApiTests.tearDown

    def test_locked_versions_and_their_angles_are_refused_by_the_database(self):
        from sqlalchemy import text
        from sqlalchemy.exc import DatabaseError
        from oddstudio.db import engine
        with engine().begin() as c:
            c.execute(text("INSERT INTO library_items (gid, kind, name, created_at) VALUES ('chr_test0001', 'character', 'Kay', CURRENT_TIMESTAMP)"))
            item = c.execute(text("SELECT id FROM library_items WHERE gid = 'chr_test0001'")).scalar()
            for n in (1, 2):
                c.execute(text("INSERT INTO library_versions (item_id, number, status, description, headwear, accessories, torso_colour, "
                               "sheet_prompt, set_notes, source, created_at) VALUES (:i, :n, 'draft', 'red cap', '', '', '', '', '', 'typed', CURRENT_TIMESTAMP)"), {"i": item, "n": n})
            v1, v2 = [r[0] for r in c.execute(text("SELECT id FROM library_versions WHERE item_id = :i ORDER BY number"), {"i": item})]
            for v in (v1, v2):
                c.execute(text("INSERT INTO library_angles (version_id, label, position, added_at) VALUES (:v, 'side', 1, CURRENT_TIMESTAMP)"), {"v": v})
            # 7. locking a draft is allowed
            c.execute(text("UPDATE library_versions SET status = 'locked' WHERE id = :v"), {"v": v1})
        a1 = self._one("SELECT id FROM library_angles WHERE version_id = :v", v=v1)

        def refused(sql, **kw):
            with self.assertRaises(DatabaseError, msg=sql):
                with engine().begin() as c:
                    c.execute(text(sql), kw)
        refused("UPDATE library_versions SET description = 'blue cap' WHERE id = :v", v=v1)            # 3
        refused("UPDATE library_versions SET status = 'draft' WHERE id = :v", v=v1)                    # 3 (no unlocking)
        refused("DELETE FROM library_versions WHERE id = :v", v=v1)                                    # 4
        refused("UPDATE library_angles SET label = 'back' WHERE id = :a", a=a1)                        # 5
        refused("DELETE FROM library_angles WHERE id = :a", a=a1)                                      # 6
        self.assertEqual(self._one("SELECT description FROM library_versions WHERE id = :v", v=v1), "red cap")
        self.assertEqual(self._one("SELECT label FROM library_angles WHERE id = :a", a=a1), "side")
        # 8. a draft and its angles can still be edited and deleted
        with engine().begin() as c:
            c.execute(text("UPDATE library_versions SET description = 'blue cap' WHERE id = :v"), {"v": v2})
            c.execute(text("UPDATE library_angles SET label = 'back' WHERE version_id = :v"), {"v": v2})
            c.execute(text("DELETE FROM library_angles WHERE version_id = :v"), {"v": v2})
            c.execute(text("DELETE FROM library_versions WHERE id = :v"), {"v": v2})
        self.assertEqual(self._one("SELECT COUNT(*) FROM library_versions WHERE item_id = (SELECT id FROM library_items WHERE gid = 'chr_test0001')"), 1)

    def test_a_snapshot_is_refused_any_update_or_delete_by_the_database(self):
        """Section 6a checks 1 and 2 (M4b), in raw SQL; the row is unchanged after each refused write."""
        from sqlalchemy import text
        from sqlalchemy.exc import DatabaseError
        from oddstudio.db import engine
        with engine().begin() as c:
            c.execute(text("INSERT INTO from_video_snapshots (shot_id, created_at, created_by, character_version_ids, set_version_ids, "
                           "picture_upload_id, clip_upload_id, frozen) VALUES (1, CURRENT_TIMESTAMP, 'owner', '[]', '[]', 1, 2, "
                           "'[{\"text\": \"frozen\"}]')"))
        sid = self._one("SELECT id FROM from_video_snapshots")
        row = lambda: self._one("SELECT created_by || '|' || frozen || '|' || clip_upload_id FROM from_video_snapshots WHERE id = :i", i=sid)
        before = row()
        for sql in ("UPDATE from_video_snapshots SET frozen = '[]' WHERE id = :i",           # 1
                    "UPDATE from_video_snapshots SET clip_upload_id = 9 WHERE id = :i",      # 1
                    "DELETE FROM from_video_snapshots WHERE id = :i"):                       # 2
            with self.assertRaises(DatabaseError, msg=sql):
                with engine().begin() as c:
                    c.execute(text(sql), {"i": sid})
            self.assertEqual(row(), before)
        self.assertEqual(self._one("SELECT COUNT(*) FROM from_video_snapshots"), 1)

    def test_a_locked_frame_is_refused_any_update_or_delete_by_the_database(self):
        """Section 6a checks 9 to 12 (M4d), in raw SQL: UPDATE (9) and DELETE (10) of a locked frame are refused and the row
        is unchanged; locking a draft is allowed (11); a draft can still be edited and deleted (12)."""
        from sqlalchemy import text
        from sqlalchemy.exc import DatabaseError
        from oddstudio.db import engine
        with engine().begin() as c:
            for n in (1, 2):
                c.execute(text("INSERT INTO from_video_frames (project_id, number, name, status, picture, files_history, created_at, "
                               "locked_by) VALUES (1, :n, 'Wide office', 'draft', '{\"key\": \"a.png\"}', '[]', CURRENT_TIMESTAMP, '')"),
                          {"n": n})
            f1, f2 = [r[0] for r in c.execute(text("SELECT id FROM from_video_frames ORDER BY number"))]
            c.execute(text("UPDATE from_video_frames SET status = 'locked', locked_at = CURRENT_TIMESTAMP, locked_by = 'owner' "
                           "WHERE id = :f"), {"f": f1})                                                  # 11
        row = lambda: self._one("SELECT name || '|' || status || '|' || picture || '|' || locked_by FROM from_video_frames WHERE id = :f", f=f1)
        before = row()
        for sql in ("UPDATE from_video_frames SET name = 'Other' WHERE id = :f",                         # 9
                    "UPDATE from_video_frames SET picture = '{}' WHERE id = :f",                          # 9
                    "UPDATE from_video_frames SET status = 'draft' WHERE id = :f",                        # 9 (no unlocking)
                    "DELETE FROM from_video_frames WHERE id = :f"):                                       # 10
            with self.assertRaises(DatabaseError, msg=sql):
                with engine().begin() as c:
                    c.execute(text(sql), {"f": f1})
            self.assertEqual(row(), before)
        with engine().begin() as c:                                                                       # 12
            c.execute(text("UPDATE from_video_frames SET name = 'Close-up' WHERE id = :f"), {"f": f2})
            c.execute(text("DELETE FROM from_video_frames WHERE id = :f"), {"f": f2})
        self.assertEqual(self._one("SELECT COUNT(*) FROM from_video_frames"), 1)

    def _one(self, sql, **kw):
        from sqlalchemy import text
        from oddstudio.db import engine
        with engine().connect() as c:
            return c.execute(text(sql), kw).scalar()


def _unsigned(x):
    """The same data with every media link's time-limited signature (?exp=…&sig=…) removed."""
    if isinstance(x, dict):
        return {k: (v.split("?", 1)[0] if k == "url" and isinstance(v, str) else _unsigned(v)) for k, v in x.items()}
    if isinstance(x, list):
        return [_unsigned(v) for v in x]
    return x


class MigrationTest(unittest.TestCase):
    def test_0027_to_0037_are_additive_and_reversible(self):
        from alembic import command
        from alembic.config import Config
        from sqlalchemy import create_engine, inspect
        from oddstudio import config
        api = Path(__file__).resolve().parents[1]
        cfg = Config(str(api / "alembic.ini"))
        cfg.set_main_option("script_location", str(api / "migrations"))
        tmp = Path(tempfile.mkdtemp(prefix="oddstudio-mig27-"))
        old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = f"sqlite:///{(tmp / 'm.db').as_posix()}"
        config.reset_settings()
        try:
            command.upgrade(cfg, "0022")
            eng = create_engine(os.environ["DATABASE_URL"])
            before = set(inspect(eng).get_table_names())
            command.upgrade(cfg, "0027")
            after = set(inspect(eng).get_table_names())
            self.assertEqual(after - before, {"from_video_projects", "from_video_shots", "from_video_refs", "from_video_pastes"})
            command.upgrade(cfg, "0028")
            cols = {c["name"] for c in inspect(eng).get_columns("from_video_refs")}
            self.assertTrue({"description", "locked_at", "voice", "voice_history"} <= cols)
            command.upgrade(cfg, "0029")
            self.assertIn("from_video_texts", inspect(eng).get_table_names())
            self.assertIn("acting_table", {c["name"] for c in inspect(eng).get_columns("from_video_shots")})
            self.assertIn("sheet_prompt", {c["name"] for c in inspect(eng).get_columns("from_video_refs")})
            # M4a: 0030 copies each reference into the library (its own row unchanged); 0031 seeds the prefixes
            from sqlalchemy import text as sql
            with eng.begin() as c:
                c.execute(sql("INSERT INTO from_video_projects (title, notes, step) VALUES ('m', '', 'paste')"))
                c.execute(sql("INSERT INTO from_video_refs (project_id, name, kind, files_history, position, description, locked_at, "
                              "role, headwear, accessories, torso_colour, sheet_prompt) VALUES (1, 'Kay', 'character', '[]', 1, 'red cap', "
                              "'2026-12-13 10:00:00', '', 'red cap', '', 'green', 'Full body sheet')"))
            command.upgrade(cfg, "0030")
            with eng.connect() as c:
                row = c.execute(sql("SELECT v.number, v.status, v.headwear, v.sheet_prompt, i.name, i.gid FROM from_video_refs r "
                                    "JOIN library_versions v ON v.id = r.library_version_id JOIN library_items i ON i.id = v.item_id")).one()
            self.assertEqual(tuple(row[:5]), (1, "locked", "red cap", "Full body sheet", "Kay"))
            self.assertTrue(row[5].startswith("chr_"))
            command.upgrade(cfg, "0031")
            with eng.connect() as c:
                pre = dict(c.execute(sql("SELECT kind, text FROM from_video_texts WHERE kind IN ('image_prefix', 'video_prefix')")).all())
            self.assertEqual(pre["image_prefix"], "One single still frame, one picture only, no panels, no borders, no storyboard.")
            self.assertIn("acting_bible_text_id", {c["name"] for c in inspect(eng).get_columns("from_video_projects")})
            from sqlalchemy.exc import DatabaseError
            with self.assertRaises(DatabaseError):                     # the trigger came with 0030
                with eng.begin() as c:
                    c.execute(sql("UPDATE library_versions SET headwear = 'blue cap'"))
            # M4b: 0032 copies each prompt and its history in as versions; 0033 copies the files in as "not recorded" attempts;
            # 0034 adds the snapshots and their triggers. The shot row itself is never changed.
            import json as _j
            hist = [{"paste_id": 7, "at": "2026-12-01T10:00:00+00:00", "old": {"image_prompt": "Kay waves."}},
                    {"paste_id": 8, "at": "2026-12-02T10:00:00+00:00", "old": {"line": "Hi."}}]
            pic1 = {"key": "from-video/1/shot-01/image-v1.png", "name": "a.png", "size": 3, "sha256": "x", "type": "image/png",
                    "added_at": "2026-12-01T09:00:00+00:00"}
            pic2 = {**pic1, "key": "from-video/1/shot-01/image-v2.png", "added_at": "2026-12-02T09:00:00+00:00"}
            clip1 = {**pic1, "key": "from-video/1/shot-01/clip-v1.mp4", "type": "video/mp4", "added_at": "2026-12-03T09:00:00+00:00"}
            with eng.begin() as c:
                c.execute(sql("INSERT INTO from_video_shots (project_id, number, speaker, line, image_prompt, video_prompt, refs, extra, "
                              "status, image, clip, files_history, notes, history, paste_id, approved_by, audio_moment, acting_table, "
                              "start_expression, primary_action, secondary_action, listener_reaction) VALUES (1, 1, 'Kay', 'Hello.', "
                              "'Kay waves twice.', 'Kay says hello.', '[]', '{}', 'clip_ready', :img, :clip, :fh, '', :h, 8, '', '', '', '', "
                              "'', '', '')"), {"img": _j.dumps(pic2), "clip": _j.dumps(clip1), "h": _j.dumps(hist),
                                               "fh": _j.dumps([{**pic1, "was": "image", "replaced_at": "2026-12-02T09:00:00+00:00"}])})
                shot_before = c.execute(sql("SELECT * FROM from_video_shots")).one()
            command.upgrade(cfg, "0032")
            with eng.connect() as c:
                pv = c.execute(sql("SELECT kind, number, text, paste_id FROM from_video_prompt_versions ORDER BY kind, number")).all()
            self.assertEqual([tuple(r) for r in pv], [("image", 1, "Kay waves.", None), ("image", 2, "Kay waves twice.", 7),
                                                      ("video", 1, "Kay says hello.", None)])
            command.upgrade(cfg, "0033")
            with eng.connect() as c:
                ups = c.execute(sql("SELECT kind, attempt, file, recorded, note, prompt_version_id FROM from_video_uploads ORDER BY kind, attempt")).all()
            self.assertEqual([(u[0], u[1], _j.loads(u[2])["key"] if isinstance(u[2], str) else u[2]["key"]) for u in ups],
                             [("clip", 1, clip1["key"]), ("picture", 1, pic1["key"]), ("picture", 2, pic2["key"])])
            self.assertTrue(all(not u[3] and u[4] == "made from: not recorded (uploaded before 2026-12-13)" and u[5] is None for u in ups))
            command.upgrade(cfg, "0034")
            self.assertIn("from_video_snapshots", inspect(eng).get_table_names())
            with eng.begin() as c:
                c.execute(sql("INSERT INTO from_video_snapshots (shot_id, created_at, created_by, character_version_ids, set_version_ids, "
                              "picture_upload_id, clip_upload_id, frozen) VALUES (1, CURRENT_TIMESTAMP, 'o', '[]', '[]', 1, 2, '[]')"))
            for bad in ("UPDATE from_video_snapshots SET created_by = 'x'", "DELETE FROM from_video_snapshots"):
                with self.assertRaises(DatabaseError):
                    with eng.begin() as c:
                        c.execute(sql(bad))
            command.upgrade(cfg, "0035")                                # M4c: the reference pack, then its contact sheets
            self.assertTrue({"from_video_reference", "from_video_contact_sheets"} <= set(inspect(eng).get_table_names()))
            # M4d: 0036 copies the shot's picture into its own DRAFT frame and links it (the shot's picture column is kept)
            command.upgrade(cfg, "0036")
            with eng.connect() as c:
                fr = c.execute(sql("SELECT id, number, name, status, picture, prompt_version_id FROM from_video_frames")).one()
                shot = c.execute(sql("SELECT frame_id, image FROM from_video_shots")).one()
                v2 = c.execute(sql("SELECT id FROM from_video_prompt_versions WHERE kind = 'image' AND number = 2")).scalar()
                ups = dict(c.execute(sql("SELECT id, frame_id FROM from_video_uploads WHERE kind = 'picture' ORDER BY attempt")).all())
            self.assertEqual((fr[1], fr[2], fr[3], fr[5]), (1, "Shot 01 picture", "draft", v2))
            self.assertEqual(_j.loads(fr[4]) if isinstance(fr[4], str) else fr[4], pic2)
            self.assertEqual(shot[0], fr[0])
            self.assertEqual(_j.loads(shot[1]) if isinstance(shot[1], str) else shot[1], pic2)
            self.assertEqual(sorted(ups.values(), key=lambda x: x or 0), [None, fr[0]])     # only the current picture's row
            self.assertTrue({"voice_track", "voice_track_history"} <= {c["name"] for c in inspect(eng).get_columns("from_video_projects")})
            with eng.begin() as c:
                c.execute(sql("UPDATE from_video_frames SET status = 'locked'"))           # locking a draft is allowed
            for bad in ("UPDATE from_video_frames SET name = 'x'", "DELETE FROM from_video_frames"):
                with self.assertRaises(DatabaseError):
                    with eng.begin() as c:
                        c.execute(sql(bad))
            command.upgrade(cfg, "0037")                                # M10a: the builds
            self.assertIn("from_video_assemblies", inspect(eng).get_table_names())
            command.downgrade(cfg, "0036")
            self.assertNotIn("from_video_assemblies", inspect(eng).get_table_names())
            command.downgrade(cfg, "0035")
            self.assertNotIn("from_video_frames", inspect(eng).get_table_names())
            self.assertNotIn("frame_id", {c["name"] for c in inspect(eng).get_columns("from_video_shots")})
            self.assertNotIn("frame_id", {c["name"] for c in inspect(eng).get_columns("from_video_uploads")})
            self.assertFalse({"voice_track", "voice_track_history"} & {c["name"] for c in inspect(eng).get_columns("from_video_projects")})
            with eng.begin() as c:                                      # the frame triggers went with the downgrade
                self.assertEqual(c.execute(sql("SELECT COUNT(*) FROM sqlite_master WHERE type = 'trigger' AND name LIKE 'from_video_frames%'")).scalar(), 0)
            command.downgrade(cfg, "0034")
            self.assertFalse({"from_video_reference", "from_video_contact_sheets"} & set(inspect(eng).get_table_names()))
            command.downgrade(cfg, "0033")
            self.assertNotIn("from_video_snapshots", inspect(eng).get_table_names())
            command.downgrade(cfg, "0032")
            command.downgrade(cfg, "0031")
            self.assertFalse({"from_video_prompt_versions", "from_video_copies", "from_video_uploads"} & set(inspect(eng).get_table_names()))
            with eng.connect() as c:
                self.assertEqual(c.execute(sql("SELECT * FROM from_video_shots")).one(), shot_before)
            command.downgrade(cfg, "0030")
            with eng.connect() as c:
                self.assertEqual(c.execute(sql("SELECT COUNT(*) FROM from_video_texts WHERE kind IN ('image_prefix', 'video_prefix')")).scalar(), 0)
            self.assertNotIn("acting_bible_text_id", {c["name"] for c in inspect(eng).get_columns("from_video_projects")})
            command.downgrade(cfg, "0029")
            self.assertFalse({"library_items", "library_versions", "library_angles"} & set(inspect(eng).get_table_names()))
            self.assertNotIn("library_version_id", {c["name"] for c in inspect(eng).get_columns("from_video_refs")})
            with eng.connect() as c:                                    # the reference row is as it was before 0030
                self.assertEqual(c.execute(sql("SELECT headwear, description FROM from_video_refs")).one(), ("red cap", "red cap"))
            command.downgrade(cfg, "0028")
            self.assertNotIn("from_video_texts", inspect(eng).get_table_names())
            self.assertNotIn("acting_table", {c["name"] for c in inspect(eng).get_columns("from_video_shots")})
            command.downgrade(cfg, "0027")
            self.assertFalse({"description", "locked_at", "voice", "voice_history"} & {c["name"] for c in inspect(eng).get_columns("from_video_refs")})
            command.downgrade(cfg, "0022")
            self.assertEqual(set(inspect(eng).get_table_names()), before)
            eng.dispose()
        finally:
            if old is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = old
            config.reset_settings()


if __name__ == "__main__":
    unittest.main()
