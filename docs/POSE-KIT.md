# Pose-sheet kit (explainer render path, owner decision 2026-12-01)

A character = a **pose set** (AI-drawn blank-face body poses, one PNG each, made with the WaveSpeed image model from the v3 master) plus a
**manifest** of anchors (`code_engine/cast/<id>/manifest.json`). The kit owns everything else, so a new character is new data, no code.

| Piece | Where | What |
|---|---|---|
| Keyer | `posekit/keyer.py`, `posekit/build.py` | white background -> transparent (flood fill from the border), head circle, feet, bbox; hand-set anchors (hip, hands) and flood seeds for enclosed pockets live in `build.py` |
| Face | `figure_v3.draw_face_features` | the v3 eyes/brows/mouth per emotion drawn on the blank head, hard cuts, blinks |
| Set | `posekit/bedroom.py` | kit-drawn v3 bedroom: back and front layers + anchors (chair seat, keyboard, desk surface, bed top, door, floor lines) |
| Render | `posekit/render.py`, `posekit/stories/*.json` | beats -> frames: pose switching, eased slide, bob, soft shadow, snap to anchors, video |

Snapping: the sitting pose's hip point -> the chair seat; the typing pose's hands land on the keyboard (checked in `tests/test_posekit.py`);
the laptop is behind the hands, the desk's front panel is on the FRONT layer so it covers the legs.
Walk: key poses switched (never blended) as contact A, pass, contact B, pass at a fixed hold (3 frames at 24 fps); the slide is exactly one
stride per step (`speed = stride / step time`), so the planted foot does not skate. The 6-frame AI walk did not make a clean loop, so only
three of its frames are used (w1 with w4's rounded mitten patched in, w2, w4).

Pose prompt (standard, all poses): the character shell + "No chair, no desk, no laptop, no props, nothing but the character. Plain white
mitten hands without separate fingers. BLANK face: head outline only ... Pose: <pose>." Cost: $0.0396 per 1k image with 2 references;
per-character cap raised to $1.50 (ledger `art_guard`).

## Head angles, facing and layout rules (generic, in `posekit/rules.py`)

- **Five head angles** (`figure_v3.ANGLES`): front, 3q_left, 3q_right, side_left, side_right. The v3 face is drawn per angle on the blank
  head: features sit on a sphere and are rotated by the yaw, the far eye narrows, a feature past the silhouette is hidden (side view: one
  eye near the edge, the mouth at the edge). All 8 emotions work at all 5 angles (tested), with blinks.
- **Bun:** removed from the pose PNGs in the key step (`keyer.strip_bun`); the kit draws it by angle (`figure_v3.draw_bun`): on top at the
  front, at the back in turned views, behind the head in a side view.
- **Facing:** poses are mirrored for the other side (`native_facing` in the manifest). Beats may say `"facing"` and `"look"`; missing ones
  default by rule (a walker faces his travel, a seated figure faces the desk, front poses face the camera; the head follows the body, the
  LAST beat looks at the camera). A head turn over two or more steps gets 3/4 in-between frames, never a hard snap.
- **Walk:** hold >= 4 frames per key, longer when needed to keep the speed under 450 px/s at 720 wide; exactly one stride per step; a path
  too long for its beat starts closer, never faster.
- **Sit-down:** a snap, hip -> chair seat, no in-between frame. **Standing beats:** the head and torso boxes avoid the set's `obstacles`
  (lamp, chair back, desk front) and the whole pose stays inside the frame: nearest free spot. **Bottom 18 %** of the frame stays free of
  anything important (`ui_safe_bottom`). **A story may start mid-entrance:** the character is on screen at frame 0.
- **Wide sets + camera follow:** the set is 1.5x the frame width (1080 vs 720); the camera tracks the character (`render.follow_camera`: aims at 42 % of the screen width, eased, clamped to the set edges), so a walk can be 1.5-2 s at the capped speed. **Standing spots are DOWNSTAGE** (`stand_spot` y just above the bottom-18 % zone, scaled 1.06) and clear of the furniture obstacles for head, torso and legs.
- **Side-view faces:** eye ~70 % toward the facing edge, brow above it, a mouth that notches the outline.
- **Set depth:** contact shadows, a warm rim light on the edges facing the window, floor props, a woven rug with fringe.

## The cast step and the set library (dashboard)

- **Cast step** (Library > Characters > a saved character > *Pose sheet*): `posekit/sheet.py`, routes `/api/explainer/characters/saved/<id>/posesheet`
  (+ `/redo`, `/approve`, `/<pose>.png[?raw=1]`), job `posekit_sheet`. The button shows the character name, the pose count and the price
  ($0.71 for 18 poses); a confirm repeats the price; the per-character cap is **$1.50** and every redo counts inside it (ledger in
  `poses/ledger.json`, tries per pose shown). The review sheet shows each pose **as the kit renders it** (v3 face, kit-drawn bun, the default
  head angle), with toggles for the anchors and for the raw cut-out; a redo opens a bottom sheet with its price; any change un-approves the
  sheet. `sheet.approved_manifest(folder)` is what later videos load. No paid call is made in development or tests (the existing stick-v3
  sheet answers the test hook; `sheet.adopt` loads it into a saved character).
- **Head outline:** the key step fits the head circle on each pose (centre fitted, radius and thickness from the stand pose), clears the old
  outline in the redrawn span and draws one anti-aliased arc, so there is no doubled arc (`tests/test_posekit.py` checks the thickness along
  the circle stays within +-15 % of the median).
- **Set library** (`posekit/sets.py`): bedroom and office, one anchors contract (`REQUIRED_ANCHORS`, `sets.validate`), wide sets, stand spots,
  obstacles. A story names a set by id or `sets.pick(text)` chooses the nearest by tag overlap. API: `GET /api/explainer/posekit/sets`,
  `POST .../sets/pick`, `GET .../sets/<id>.png`.

## Slice 3 and 3b: from a story to a video (dashboard + API)

- **Story in the kit's schema** (`posekit-1`, `posekit/prompt.py`): the ChatGPT prompt is BUILT from the registries (the approved poses of every character,
  the face's emotions, the set library); "pose" prefers the list and may be plain words; "characters" lists new ones with a one-line look. Paste-back
  (`/posekit/validate`): close misses are mapped to the nearest real name with a plain note; a plain-words action is a CHOICE (the closest pose, free, or a
  new pose, $0.04 with the owner's go, `posesheet/custom`); anything else comes with a ready-made fix-it prompt. One copy, one paste. The Home box detects
  idea / rough story / finished story (`lib/intake.ts`) and has Get ideas.
- **Compile** (`posekit/compile.py`): beats -> pose, face, facing, look, set, seat per beat; flags say what to change. **Render** (`render.py`): 1-3 actors in
  one set, each planned from its own beats plus holds, standing spots from the set's obstacles and the other actors' BODY boxes (head, torso, legs, with an air
  gap that scales with the head size; arms may reach out but not across a body), the camera follows whoever acts, captions per beat, then music.
  **Seats are data** (`anchors["seats"]`: bedroom = chair + bed edge, office = desk chair + visitor chair); someone stands up only when no seat that fits is free.
- **Every character has its own look:** the cast step's one-line look goes verbatim into every pose prompt; a bun and glasses are drawn by the KIT at every
  head angle (the prompt tells the model not to draw them); two characters with the same look get a note. A test pairing that reuses one sheet for two
  characters is labelled TEST in the tests.
- **Copy fallback** (`lib/clipboard.ts`, `components/CopyFallback.tsx`): if the browser blocks copying, the full text appears in a selectable box with Select all.
- **Tests:** `tests/run_shard.py` deals the test files out by size so the suite uses every core (`--jobs 8` locally, a matrix of 4 shards in CI); the slow
  files (`tests/slow_tests.txt`) run in the separate `Slow tests` workflow, which does not gate the Deploy.

Known limits: the `lie` pose has an oversized head (failed the check, unused); the `jump` feet are angular; poses are rigid images (no
limb bending), so reaching a new spot is a pose switch plus slide. Seedance/green-screen/chaining and the code rig (`figure_v3`) are
held, not deleted.

## Acting layer v1 (silent explainers, 2026-12-02)

Everything about HOW a beat is acted is optional data in the story the ChatGPT prompt writes (`posekit/acting.py`, prompt in `posekit/prompt.py`). Stories stay silent: no dialogue fields (dialogue mode is backlog BL-2).

* **Per beat:** `intent`, `hold`, `emphasis` (one caption word), `sfx` (library: alarm, ding, thud, whoosh, pop, buzz, sigh, tada; synthesised by ffmpeg), `eyes` (camera, left, right, up, down, other, away), `secondary` (sigh, fidget, nod), optional `reaction`. **Story:** `hook` (title bubble, first 2 s). Wrong values are mapped to the nearest real one or dropped, with a plain note (compile never blocks on acting).
* **Timing rules (compile):** a beat lasts at least its caption's reading time (3 words/s + 0.2 s); first beat >= 1.5 s; last beat (punchline) >= 2 s; hold <= 40 % of the beat.
* **Captions:** chunks of 2-4 words at ~3 words/s from the beat's start, 4-frame pop-in (scale 0.6 -> 1.15 -> 1.05 -> 1.0), emphasis word in the accent colour, bottom edge at 76 % of the frame height (clear of the bottom 18 % UI zone). **Hook bubble:** below the top bar (from 11.5 % of the height), popping in, fading out at 2 s.
* **Listener reactions:** while one character acts, every other character gets a silent bit chosen from the speaker's intent (complaining -> wince, surprise -> eyebrow raise, asking -> head tilt, lying/embarrassed -> glance away, phone/alarm -> shake; default head tilt), starting 3-6 frames after the frame the emphasis word pops in. Bits are made only of what the kit draws: head angle, gaze, brow lift, an expression for a moment, a small body shift.
* **Motion:** a pose change blends over 4 frames (5 for sit-down / stand-up: crossfade, the face glides, a small hop); the camera is a critically damped spring with a dead zone (eases in and out; two or three characters that fit the frame are framed together); idle life while a pose is held (slow weight shift, gaze drift), none inside a hold. A real in-between pose for sitting would cost about $0.04 and is not drawn (asks first).
* **Standing spots:** the character who never sits takes the spot nearest the seat, so the listener and the sitter share the frame.

### Acting v2 (2026-12-02)
* **Layout solver** (`render.solve_spots`): for every beat the whole pose of each actor (arms included) is inside the set, no two actors come within 26 px, and all actors fit one screen (the camera frames them together and is clamped so nobody is cropped). A walker that would cross a character already on the set: that character fades in once the walker is past.
* **Captions** sit in the free band between the platform top bar and the highest character of the beat (the font shrinks to fit; never below 76 % of the height); the hook bubble is one line at 10.5 % and the first caption starts after it (`lead`).
* **Pose changes** are hard cuts with a 3-frame hop (a cross-fade shows a see-through double). **No pose is still for more than ~3 s** (`acting.fill_still`). **Every beat has a body action** (compile adds one by emotion: lean in, recoil, bounce, weight shift, sigh) and the motion stays above 4 body events per 10 s (sample story: 7.5).
* **Body poses for bits:** a bit with a body pose (head tilt -> think, wince/recoil -> flinch, sigh -> sigh, lean in -> lean_forward) shows that pose when the character's sheet has it and the layout rules still hold; otherwise it stays face and body shift. The EXTRA ACTING PACK (not drawn; see the proposal in DECISIONS BL-4) would add: flinch, lean_forward, facepalm, arms_crossed, reach, slump and the in-betweens for sit-down and stand-up.
* **Zoom:** a punch-in (x1.06) on every emphasis word and a slow push (x1.04) on stillness longer than 2 s, capped so nobody is cropped.
