# Code-vector body upgrade to the cap-stickman style lock (plan)

Status: written 2026-12-10 against `origin/main` 3785539. **The owner decided the four open questions on 2026-12-10 (section 7);
nothing else in this plan is approved.** Work order set by the owner: commit 1 = the Video 1 pixel test, commit 2 = the `talk`
action, then the rest in this plan's order. No app-code push until the owner says go.

Read for this plan: `docs/STYLE-LOCK.md`, `code_engine/style_locks/stickman.json`, `code_engine/style_lock.py`,
`code_engine/characters.py`, `scene.py`, `actions.py`, `actions_everyday.py`, `heads.py`, `styles.py`, `compiler.py` (lock wiring),
`job.py` (`character_heads`), `art_guard.py`, `docs/RIVET-STYLE-GUIDE.md`, `docs/UX-STANDARD.md`, `oddstudio/house_style.py`,
DECISIONS E-1..E-16 (and E-17, E-18, because they change what this plan may do).

---

## 0. What is already on main (read this first)

Most of the body is already built and merged. The plan below is the **remaining gaps, a real pixel guard and a proof**, not a
rebuild.

| Piece | On main today |
|---|---|
| Line body | `characters.draw_char_line`: single-line torso, thin line limbs (`LINE_W` 7.5), line feet, soft shadow, head x1.06 |
| Switch | `draw_char` hands off to `draw_char_line` when `spec["body_style"] == "line"`; `"classic"` is the default |
| Lock on both styles | `styles.py`: `code_vector` and `cutout_ai` -> lock `stickman`; `compiler.py:587-599` fills and checks the lock |
| No blush | `draw_face` skips the blush when `spec["blush"]` is false (the lock sets it false) |
| Hands | `_hand`: C-hook plus thumb with 6 poses (open, point, fist, grip, wave, typing) on channels `hpl`/`hpr` |
| Expression heads | `heads.py` + `cast/cap/` (8 heads already made); the dashboard's **Faces** card (`HeadsPanel`) and the `character_heads` job, under the $1 guard |
| Video 1 opt-out | `stories/json/video1_perfectionist.json` has `"style_lock": null`, so it stays `classic` |

**Gaps found while reading:**

1. **The docs disagree on hands.** `STYLE-LOCK.md` and `stickman.json` say "small normal hands, a rounded palm with a thumb, white
   with a thin black outline". `CLAUDE.md` and this brief say "open hook hands". The code draws a black C-hook with a thumb curl.
   **Owner decision needed** (see section 7).
2. **`CLAUDE.md` is out of date.** It says `code_vector` "follows once its body is redrawn (not done)", while the code and
   `STYLE-LOCK.md` say it is on. Fix the docs only after decision 1.
3. **The body-position helpers still use the classic body's numbers.** `actions.shoulder_y`, `head_y` and `hand_rest` assume
   shoulders at neck +8 and 14 px out, and a head of radius 74. The line body has shoulders at neck +12, 5 px out, and a head of
   about 78 (74 x 1.06). Hand targets near the face (think, cry, eat, drink) are therefore a few pixels off on the line body.
4. **There is no `talk` action** in the code engine. Talking exists only in `posekit`.
5. **The AI heads have no shapes for code-face moments.** Closed eyes (sleep), the laugh squeeze, tears, an open talking mouth and
   looking down all live in `draw_face` channels, and an image head ignores them. The 8 heads are calm, happy, sad, angry,
   surprised, tired, unsure and proud.
6. **The 768/768 Video 1 check is not a committed test.** It was a hand-run hash script. `test_code_engine.py` only checks that
   Video 1 compiles and builds the wall.
7. **`house_style.py` is a different style system.** It is the legacy episode-image style (v1/v2: clothes, mitten hands, skin
   tones). The code engine does not use it, and this plan leaves it alone. It is not the reference for this lock.
8. **E-17 changes the picture.** The approved Explainer render path is now *AI pose sheet + kit* (`posekit`). This plan upgrades
   the other path, `code_vector`. Its role needs confirming (main path, or fallback; see section 7).

---

## 1. Which functions draw each body part, and what changes

All in `studio-app/api/oddstudio/code_engine/characters.py`; `scene.draw_panel` calls `draw_char` once per actor per frame.

| Part | Classic body (Video 1; unchanged) | Line body (the lock) | Change needed |
|---|---|---|---|
| Head | `draw_char` -> `draw_face` (gradient `_head_gradient`, blush) | `draw_char_line` -> `draw_head` -> `heads.draw_head_image` or `draw_face` | None to the drawing. White plus grey shading comes from `_head_gradient("#FFFFFF")`; no blush comes from the spec. |
| Hair, headwear, glasses, pencil | `draw_face` -> `HAIR_TOP`, `draw_cap`, `draw_hardhat`, `draw_beanie`, `draw_glasses`, `draw_pencil` | same | None. The lock limits a character to 1-2 of these. |
| Torso | ellipse blob plus tie, V-neck, tool belt (`draw_char`) | `line(c, [(x, hipy), neck], LINE_W)` | None. |
| Limbs | `line(..., 7)` plus `_draw_bottom` (trousers, shorts, skirt) | `line(..., LINE_W)`; the lock forces `bottom.type = none` | None. |
| Hands | ellipse mittens in `spec.hands.colour` | `_hand(c, wrist, fore, inward, pose)`, 6 poses | **Depends on decision 1.** If the answer is normal white hands, redraw `_hand` as a white palm plus thumb with a thin black outline, keeping the same 6 poses and channels. If it is open hooks, keep it as it is. Either way: line body only. |
| Feet | ellipse shoes | `line` from the ankle, `foot_len = 22 x shoes.size` | None. |
| Body positions used by actions | `actions.shoulder_y`, `head_y`, `hand_rest` (classic numbers) | same functions (wrong numbers) | **New**: a small per-body geometry table (`characters.BODY_GEOMETRY = {"classic": {...}, "line": {...}}`) that those three functions read through `actor.spec["body_style"]`. The `classic` row holds today's exact numbers, so Video 1 cannot move. |

---

## 2. How the 8 WaveSpeed expression heads plug in, and their cost

**How they plug in (already on main):**

1. Library -> a saved character -> **Faces** card. `GET /api/explainer/characters/saved/{id}/heads` returns `heads.plan()`:
   the missing heads, the price of each, what this character has spent so far, and the $1 cap.
2. The owner confirms. `POST` must repeat `confirm_usd`, and only then is the `character_heads` job queued. It calls
   `heads.make_heads` (the studio's `wavespeed.run`, the shared budget, a ledger at `cast/sc<id>/ledger.json`), keys each image
   with `heads.process_head` and writes `manifest.json` with the anchors.
3. Once all 8 exist, the saved spec gets `"heads": "sc<id>"`. At compile time `heads.attach` adds the image paths and the
   emotion -> head index. The actions call `_face` and `set_expression`, which make a **hard cut** between heads (`_ex_to`;
   no frame ever shows two faces). `draw_head` draws the head image at the body's head size, using the anchors.

**Cost (shown before anything is spent):** model `google/nano-banana-2.1/edit`, 1k, $0.036 + $0.0018 per reference image.

| Head | Refs | Price |
|---|---|---|
| calm (the first head; master only) | 1 | $0.0378 |
| the other 7 (master + calm) | 2 | 7 x $0.0396 = $0.2772 |
| **8 heads, one character** | | **$0.315** (cap $1.00 per character, every redo counted) |

The proof in section 5 uses the **Cap** character, whose 8 heads already exist in `code_engine/cast/cap/`. **It costs $0**, and
nothing in this plan calls WaveSpeed.

**Work for gap 5 (no new heads, $0):** for an image head, draw the few face moments the 8 heads cannot show as small code
overlays placed by the head's anchors: an open-mouth flap for `talk` (channel `mo`) and tears (channel `tear`). Closed eyes
during `sleep` use the `tired` head; looking down for `use_phone` and `read` uses a small head tilt (`htilt`). Adding real heads
such as `asleep` or `talking` later is one lock entry plus 1 image per character ($0.0396 each), offered with its price.
**Owner decision** (section 7).

---

## 3. The 17 everyday actions: pose change or re-skin

"Re-skin only" means no keyframe change: the line body already draws the action from the same rig channels. "Pose change" means
a hand target or hand pose has to be adjusted for the line body (through the geometry table, so the classic body keeps its
numbers). These labels are my reading of the code. **They are confirmed only when you look at the proof** (section 5).

| Action | Verdict | Why |
|---|---|---|
| sit | re-skin | hips and seat; hands to the lap use `hand_rest` (fixed by the table) |
| stand_up | re-skin | |
| run | re-skin | arm and leg swing come from the rig |
| jump | re-skin | |
| point | re-skin | already sets the `point` hand pose |
| wave | re-skin | `wave` pose; the hand at x+124 clears the bigger head (radius ~78) |
| laugh | re-skin (body); face gap | the eye squeeze shows only on code faces; image heads cut to `happy` |
| celebrate | re-skin | `fist` poses are already set |
| type_laptop | re-skin | `typing` pose is already set |
| read | re-skin (body); face gap | `grip` while holding; eyes-down needs `htilt` on image heads |
| think | **pose change** | the chin target `hy + 90` assumes radius 74; the hand needs a closed pose under the chin, not an open C |
| cry | **pose change** | the cheek-wipe target and the hand pose; tears need the overlay on image heads |
| eat | **pose change** | hand to the mouth: the mouth moves from y 42 to ~44.5 on the x1.06 head |
| drink | **pose change** | same as eat |
| use_phone | **pose change** | two-hand grip plus thumbs scrolling (`typing` pose on one hand); looking down on image heads |
| sleep | **pose change** | the line body lying and the bigger head on the pillow; closed eyes on image heads |
| wake_up | **pose change** | the yawn needs an open mouth (the overlay); the stretch arms against the line shoulders |

**First set of 7 actions for the proof:**

| Asked for | Engine action | State |
|---|---|---|
| stand | `idle` (actions.py) | re-skin |
| walk | `walk_to` (actions.py) | re-skin |
| wave | `wave` | re-skin |
| point | `point` | re-skin |
| sit | `sit` (needs a chair in the set) | re-skin, and the lap hands use the table |
| talk | **new `talk`** | new action: mouth flaps (channel `mo`) at about 4 per second, small head nods, one hand gesturing (`open` pose, a short arc). Params: `seconds`, optional `to` (who to face). Code faces flap the drawn mouth; image heads get the mouth-flap overlay. Silent (Explainers have no voice); a Voiced Skit later swaps the flap for the word timings. |
| think | `think` | pose change (see above) |

---

## 4. How Video 1 stays pixel-identical (768/768)

**Rule:** nothing on the classic path changes. Every change is behind `body_style == "line"` or behind a lock, and Video 1 has
neither: its JSON says `"style_lock": null`, and `stories/video1_perfectionist.py` builds classic specs directly.

Concretely:

- `draw_char`'s classic branch, `draw_face`, `_head_gradient`, `_draw_bottom` and the hair and headwear functions: not edited.
- The geometry table's `classic` row equals today's constants. `shoulder_y`, `head_y` and `hand_rest` return exactly the same
  floats for a classic spec, and a unit test checks this.
- The pose fixes in think, cry, eat, drink, use_phone, sleep and wake_up read their numbers from the table. Video 1 uses none of
  those actions anyway (it uses idle, walk_to, pick_up, carry, place, nudge, inspect, the tools, frown, sigh, slump, shrug, nod,
  proud_pose).
- `talk` is a new registry entry; adding it changes no existing keyframe.
- **Make the guard a committed test (first commit, before any engine change):** render all 768 frames of the hand-keyed story and
  of the JSON story at `origin/main` 3785539, and save one SHA-256 per frame in `tests/fixtures/video1_frames.sha256`.
  - `test_video1_pixels_full`: every frame of both stories must match. It is slow, so it goes on `tests/slow_tests.txt` (E-18).
  - `test_video1_pixels_sample`: 16 fixed frames (the beats and the end card) in the gating CI.

---

## 5. $0 proof render (one character, the 7 actions, one set; you review it in the dashboard)

- **Character:** Cap (the shipped `cast/cap`, 8 heads already made; spec: white head, one cap, `"heads": "cap"`). $0.
- **Set:** `office` (it allows a chair and a desk, so `sit` works).
- **Story:** a new fixture (not Video 1), `tests/fixtures/ideas/proof_line_body_office.json`, about 22 s, single panel, style
  `code_vector`, one beat per action:
  *"Cap's Monday": Cap stands at the door (stand), walks to the desk (walk), waves at the camera (wave), points at the clock on the
  wall (point), sits on the chair (sit), explains his plan to the viewer (talk), and thinks it over (think).*
- **Second pass, also $0 and optional:** the same story with the `"heads"` line removed, to see the code-drawn face on the same
  body.
- **Second proof story (owner 2026-12-10): "Planning vs Execution"**, `tests/fixtures/ideas/proof_planning_vs_execution.json`, two
  stacked panels (labels PLANNING / EXECUTION), the same office scene in both. The same start and the same beats, two outcomes: the
  top character only plans (sits, thinks, talks, types, never stands up to act); the bottom one makes a short plan and then acts (walks,
  points, works, celebrates). End card with the one-line lesson. Uses only registry actions; $0.
- **Not made by Claude:** no still or video is rendered for review outside the dashboard (E-13). The only images I may produce
  are the E-15/E-16 library sheets before a push.

**Clicks (current main screens; the Home page from the UX standard is not on main yet):**

1. Top bar **Explainer** -> type "Cap's Monday (line body proof)" in **New short: your idea** -> open it.
2. **Story** step -> paste the contents of `proof_line_body_office.json` -> **Story pasted** must show 7 beats and no flags.
   (If a flag appears, it names the fix; nothing is guessed.)
3. **Cast and sets** -> Cap shows the white head, the cap, the single-line body and **Faces: 8 of 8 ready**. The office set is
   chosen. Every button on this step says **Free**.
4. **Preview** -> check one still per action: hooked/normal hands (per decision 1), no blush, line feet, the hand under the chin
   in *think*, the lap hands in *sit*, the mouth moving in *talk*.
5. **Render** (Free) -> watch the 22 s render: walk, wave and point read at phone size; the face cuts are clean; nothing overlaps
   the chair or desk.
6. Optional: duplicate the short, delete the `"heads"` line in the Story step, **Render** again (Free) to compare with code faces.
7. Reply with what to change. Nothing is approved until you say so.

---

## 6. Risks, test changes and order of work

**Risks**

| Risk | Guard |
|---|---|
| A shared helper changes Video 1 | the classic row equals today's numbers; the committed 768-frame test (16 frames gating, all 768 in slow CI) |
| The hand style is built twice | decision 1 before any hand work |
| `code_vector` effort is wasted if posekit (E-17) is the only path | decision 3 before commits 4-8 |
| Accidental WaveSpeed spend | the proof uses Cap's existing heads; no code path in this plan calls `wavespeed.run`; the Faces card still needs `confirm_usd` |
| Image heads drift in size or position between expressions | anchors already cancel it; the proof shows all 8 cuts |
| `autoframe` (`HEAD_TOP`) was measured on the classic head; the x1.06 head plus cap could be cropped | a random-story check on the line body (crop flag) |
| Branches have diverged: `oddly-relatable-main-work` (uncommitted web UI), `feat/ai-shots-dashboard` (not pushed) | work on a fresh branch from `origin/main`; touch no web files in this plan; rebase per the conflict rule |
| Render time on the server CPU | the proof is 22 s, single panel |

**Test changes**

- `test_code_engine.py`: `test_video1_pixels_sample` (gating) and `test_video1_pixels_full` (slow) with the hash fixture.
- New `test_body_geometry.py`: the classic row equals the old constants; the line row puts the shoulders and head where
  `draw_char_line` draws them (computed from the same formulas, not copied numbers).
- `test_code_engine_everyday.py`: every one of the 17 actions plus `talk` compiles and renders one frame on a line-body + heads
  character; hand-to-face targets (think, cry, eat, drink) fall inside the head's lower half on both bodies.
- New `talk` tests: posture rules (stand and sit), `mo` flaps within the step, image heads get the overlay channel, the prompt
  lists `talk` (E-14: registry -> prompt with no extra code).
- `test_code_engine_random.py`: include line-body characters with and without heads (overlap, floor, crop and face checks).
- The proof fixture compiles with zero flags (`test_explainer_ideas_api.py`).
- `test_style_lock.py`: unchanged unless decision 1 changes the hands wording (then update the `fixed.hands` text check).

**Order of work (small commits on a new branch from `origin/main`; none of this has started)**

1. `test: commit Video 1 frame hashes (768 frames, hand-keyed + JSON) as the pixel guard` (no engine change)
2. `docs: hands wording in STYLE-LOCK/CLAUDE.md` (after decision 1)
3. `engine: per-body geometry table for shoulder/head/hand rest (classic unchanged)` + tests
4. `engine: hand drawing per decision 1 (line body only)` + tests, if needed
5. `actions: line-body fixes for think, cry, eat, drink, use_phone, sleep, wake_up` + tests
6. `heads: mouth-flap and tear overlays for image heads` (per decision 2) + tests
7. `actions: new talk action` + prompt/registry test
8. `fixture: proof story (Cap's Monday, office)` + the random-test change
9. Full checks per E-15/E-18 (the touched tests locally, the sharded CI for the rest), the library review sheets, then **your
   dashboard review** (section 5). Push only after you say so.

---

## 7. Owner decisions (2026-12-10)

1. **Hands: open hook hands.** Compared against the approved master (`studio-work/_shared/cast/new-style/MASTER-cap-stickman.png`):
   it shows open black C-hooks, as `characters._hand` draws them. The code stays; `STYLE-LOCK.md` is corrected. (Still saying
   "normal hands": `style_locks/stickman.json` `fixed.hands`; it is lock data and is not used by any prompt template today. Changing it
   is a separate owner call.)
2. **Face moments the 8 heads cannot show** (closed eyes, tears, talking mouth): **drawn in code over the head.** No paid art calls.
3. **The code engine is the main $0 Explainer path.** E-17 needs a new register entry (wording proposed to the owner; the register is
   not edited by Claude).
4. **Proof stories:** "Cap's Monday" in the office set, plus a second one: two stacked panels in the contrast format, **Planning vs
   Execution**, the same scene with two outcomes.
