# CLAUDE.md: current direction (read first)

Updated 2026-11-28. Longer detail lives in the docs linked in section 5; this file only holds what a new session must know.

## 1. Workflow
- Work on `main` only. Small commits with clear messages ("docs: studios", "kit: add walk cycle"). Push straight to main.
  No feature branches, no PRs.
- Before each push: `git pull --rebase`, run the local tests, and check Actions. Do not push app code while a Deploy run
  is in progress (docs-only commits may skip that check). Never force-push. Never rewrite history.
- Commit messages carry no AI author or co-author lines.
- No paid API call without the owner's explicit go. Show the expected cost first, even for tiny calls.
- Nothing is deleted without the owner's explicit approval. Move to `_to_delete/` first and show its contents.
- Never mark an approval (script, storyboard, pose, publish) unless the owner says so.

## 2. Direction
- One dashboard with a studio switcher and a shared core. Three studios:
  1. **Stick Man Studio** (active), 2. **Cinematic Studio** (locked), 3. **Kids Stories Studio** (locked).
- The other two stay locked until Stick Man Studio passes these gates:
  (1) one finished 30 s Explainer Short approved; (2) one finished Remake Audio short approved;
  (3) animation engine chosen with real costs known; (4) licences checked and a variety guard in place.
- Stick Man Studio has two paths: **Explainer Shorts** (narrated, with action acting) and **Remake Audio** (talking,
  lip-sync). Both use the code-drawn sets and locked character masters.
- Goal: solve acting, lip-sync and character drift. Do not start the next studio before that is achieved.

## 3. Style
- Current stickman style (WaveSpeed-generated): large white head with soft grey shading, big eyes, pink blush,
  expressive face, thin black limbs, rounded black mitten hands and shoes, white blob torso, soft grey ground shadow,
  identity carried by hat and hair.
- The Episode 15 style, its nine masters and the storyboard frames are **legacy** (see the `_archive` plan in
  `docs/studios.md`). Do not use them for new work.
- AI draws still images only; code does the motion, unless the engine shootout shows otherwise.
- `docs/RIVET-STYLE-GUIDE.md` and `studio-app/api/oddstudio/house_style.py` still describe the old look; update
  them to this style (not done yet).

## 4. Current status (updated 2026-11-29, night)
**Live on main / production:** engine layer (`studio-app/api/oddstudio/engines.py`, `engine_adapters.py`): one interface,
capability data, spend guard (estimate first, per-run ceiling ODD_ENGINE_RUN_CEILING_USD $10, daily ODD_ENGINE_DAILY_CEILING_USD
$20, approve flag), JSONL generation records. Adapters: WaveSpeed Seedance 2.0 reference-to-video (terms unknown: off until
named in ODD_ENGINES_ENABLED), Kling 2.6 (existing fal route, wrapped), Pollo Wan 3.0 reference-to-video (implemented, off:
no key, terms unknown), fal stub. Migration **0018** (asset provenance + parent link, no pose dimension) is applied in
production. Studio switcher live. `categories.py` reconciled with `capabilities.py` (test).

**Explainer Shorts = CODE ENGINE (DECISIONS E-1..E-13), idea-driven:** idea -> ChatGPT prompt (dashboard, Copy) ->
story JSON with NEW character specs and a style per short -> compile (plain code, no paid call; unknown things are
FLAGGED, never guessed) -> stills -> render ($0, worker job `code_render`) -> Try music -> approve -> export (job
`explainer_export`: -15 LUFS mix, thumbnail, caption). Package `studio-app/api/oddstudio/code_engine/`: characters.py
(spec v1, no presets; saved characters optional), props.py (registry), sets.py (library + uploaded image sets),
actions.py (action registry + emotions), compiler.py (story schema v1), scene.py (any layout), styles.py (code_vector
ready; cutout_ai planned; ai_video = engine layer), music.py (licence rules), routes.py + explainer.py (API),
stories/video1_perfectionist.py (hand-keyed v6 port = pixel regression: 768/768 frames identical to render_set.py B),
stories/json/video1_perfectionist.json (Video 1 as story JSON). Migration **0019** (explainer_shorts, saved_characters,
music_tracks, music_usage). Dashboard: Explainer Shorts (top bar), /explainer/[id] flow, /explainer/library (sets,
characters, music, prompt template). Poppins Bold in the image; weekly maintenance cron runs with --apply.
**Owner tests everything in the dashboard** (no CLI-only features; each milestone report lists the clicks and a
non-Video-1 test idea). Plan: `studio-work/stick-man/explainer-shorts/video1-perfectionist/code-engine/BUILD_PLAN.md`.

**Pushed 2026-11-29:** M1 to M4 + the legacy relabel (`4ef152a`..`9f5cd3d`) went to main in one push; CI green on GitHub (x86).
Migration 0019 deploys behind the deploy-time backup (deploy.sh backs up first and aborts on failure). The old "New short"
flow is kept (code and data) but shown on the Episodes page as "Legacy (narrated, paid)".

**Watch item:** in one 66-minute full-suite run on the Mac (x86 emulation in Docker) `test_gpu` (cap reached while a clip
runs) and `test_audio_video_notes` (short window clip upload) failed once. Run alone, 3 of 3 passes on both origin/main and
the new commits, and GitHub CI passed. Treated as load/timing flakes; if either fails in CI again, fix the test's timing.

**Everyday library (built 2026-11-29, local commits on main, NOT pushed: waiting for the owner's visual review of
`~/Downloads/explainer-review/`):** 17 actions (sit, stand_up, sleep, wake_up, use_phone, type_laptop, read, eat, drink, run, jump,
point, wave, laugh, cry, celebrate, think; `code_engine/actions_everyday.py`), props (phone, laptop, book, mug, water_bottle, coin_stack,
alarm_clock, sandwich) and furniture (chair, desk, bed with back/front draw layers) in `props.py`, sets bedroom/office/kitchen/street in
`sets.py`. Rules (DECISIONS E-14..E-16): all registry data plus reusable code, no story-specific code; actions find objects by capability
tag (drinkable, edible, readable, phone, typeable), so a new prop with the tag works with no other change (the water bottle commit touches
only props.py); postures stand/sit/lie are checked by the compiler; a panel's `scene.items` place furniture and objects (`on` a desk, a
chair `at` a desk); the compiler flags overlaps, `at` numbers outside 120-880 and steps that would walk off stage; prompt lists every
registry entry and what works with what. Tests: `test_code_engine_everyday.py`, `test_code_engine_random.py` (10 stories built from the
registries, the real compiler as the validity oracle), `test_explainer_ideas_api.py` (the three review ideas through the dashboard's API
flow, one to the export); review fixtures in `tests/fixtures/ideas/` (test data only). Video 1 is pixel-identical (768/768, hand-keyed and
JSON) to the pushed version. Known visual limits: seated legs are cartoon-splayed (knees out), `side` layout (2 panels max) makes characters
small (prefer stack), sleep/wake transitions pass through an in-between pose.

**Waiting on the owner:** the Pixabay licence link for the AtlasAudio "Inspirational" track (upload it in Music);
running the flow with a new ChatGPT story.

**Next:** Phase 6 publishing (YouTube Private first), the OpenAI API story button (cost shown first), cutout_ai style.

**Known risks:** main deploys only when the NEWEST pushed commit touches `studio-app/` (Deploy diffs HEAD~1): push app commits
last or alone; the Mac cannot run the API suite (CI only); Homebrew does not work on this Mac.

## 5. Pointers
- `docs/studios.md`: studios, gates, target folder tree, migration list, open decisions.
- `DECISIONS.md` (repo root, the decisions register; there is no `docs/DECISIONS.md`): decisions, including 2026-11-28.
- `docs/character-and-set-kit.md`: identity layers, house-style rules, asset kit recipe.
- `studio-app/docs/`: deployment, maintenance, sets, voice, audio-first, GPU.
- Cast references: `studio-work/_shared/cast/` (empty; the new reference goes here). Legacy masters: `studio-work/_archive/legacy-ep15-style/masters/`.
- Kit code: `studio-work/_shared/kits/{kit-proof,cartoon-short-kit}/`; scenes in `studio-work/stick-man/explainer-shorts/`.
  Render: `WEB=<scene dir> node render-gpu.mjs <outdir> "0-719"` from `kits/kit-proof`. Not wired into the app or Docker.
- Style guide: `docs/RIVET-STYLE-GUIDE.md` (still the old style).

## 6. Handoff rule
At the end of each session, update section 4 (Current status) and commit it, so the next session starts correctly.
