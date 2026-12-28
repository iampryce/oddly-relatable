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
  (1) one finished 30 s Explainer approved; (2) one finished Voiced Skit approved;
  (3) animation engine chosen with real costs known; (4) licences checked and a variety guard in place.
- Stick Man Studio has two paths: **Explainer** (silent: music, captions, acting) and **Voiced Skit** (voiced, lip-sync; Remake from video is one of its inputs) (talking,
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

## 4. Current status (updated 2026-12-13; latest fixes 2026-12-28)
**2026-12-28 fixes (pushed to main, deployed; owner's go):** the repo now works through `fix/*`/`feat/*` branches merged into main, or
direct pushes on the owner's word. (1) `oddstudio/ffexpr.py`: FFmpeg on the server refuses expression trees deeper than 100, so the
crop path, face-track position, auto-fit gaps and emoji times are balanced sums (long clips with many shots now render; story 38
83 s / 29 shots rendered); `media.run` keeps ffmpeg's first error line. (2) Media links never point at the bucket: `S3Storage.url`
returns the signed `/api/media` link and the API streams from S3 with single byte ranges (Safari flagged
`eu2.contabostorage.com` as malware); Caddy sends `GET /api/media/*` straight to the API; `bucket_url()` for services that fetch
files themselves. (3) Speech: after the VAD pass, every silent stretch of 1 s or more is heard again without VAD
(`speech/providers.py` `_listen_again`, words kept at >= 0.5 confidence, Whisper phantoms dropped; `SPEECH_NOISY_PASS=false`
turns it off), because VAD dropped lines shouted over crowd noise. Known local test failures that also fail on untouched main:
two caption tests and three storage-settings tests (environment). Barnaby Studio MCP connector is live; the owner approves
subtitles and final videos (story 38's subtitles were approved by a Claude session, which should not happen again).

**Earlier status (2026-12-13):**
**Live on main / production:** engine layer (`studio-app/api/oddstudio/engines.py`, `engine_adapters.py`): one interface,
capability data, spend guard (estimate first, per-run ceiling ODD_ENGINE_RUN_CEILING_USD $10, daily ODD_ENGINE_DAILY_CEILING_USD
$20, approve flag), JSONL generation records. Adapters: WaveSpeed Seedance 2.0 reference-to-video (terms unknown: off until
named in ODD_ENGINES_ENABLED), Kling 2.6 (existing fal route, wrapped), Pollo Wan 3.0 reference-to-video (implemented, off:
no key, terms unknown), fal stub. Migration **0018** (asset provenance + parent link, no pose dimension) is applied in
production. Studio switcher live. `categories.py` reconciled with `capabilities.py` (test).

**Explainer = CODE ENGINE (DECISIONS E-1..E-13), idea-driven:** idea -> ChatGPT prompt (dashboard, Copy) ->
story JSON with NEW character specs and a style per short -> compile (plain code, no paid call; unknown things are
FLAGGED, never guessed) -> stills -> render ($0, worker job `code_render`) -> Try music -> approve -> export (job
`explainer_export`: -15 LUFS mix, thumbnail, caption). Package `studio-app/api/oddstudio/code_engine/`: characters.py
(spec v1, no presets; saved characters optional), props.py (registry), sets.py (library + uploaded image sets),
actions.py (action registry + emotions), compiler.py (story schema v1), scene.py (any layout), styles.py (code_vector
ready; cutout_ai planned; ai_video = engine layer), music.py (licence rules), routes.py + explainer.py (API),
stories/video1_perfectionist.py (hand-keyed v6 port = pixel regression: 768/768 frames identical to render_set.py B),
stories/json/video1_perfectionist.json (Video 1 as story JSON). Migration **0019** (explainer_shorts, saved_characters,
music_tracks, music_usage). Dashboard: Explainer (top bar), /explainer/[id] flow, /explainer/library (sets,
characters, music, prompt template). Poppins Bold in the image; weekly maintenance cron runs with --apply.
**Owner tests everything in the dashboard** (no CLI-only features; each milestone report lists the clicks and a
non-Video-1 test idea). Plan: `studio-work/stick-man/explainer-shorts/video1-perfectionist/code-engine/BUILD_PLAN.md`.

**Pushed 2026-11-29:** M1 to M4 + the legacy relabel (`4ef152a`..`9f5cd3d`) went to main in one push; CI green on GitHub (x86).
Migration 0019 deploys behind the deploy-time backup (deploy.sh backs up first and aborts on failure). The old "New short"
flow is kept (code and data) but shown on the Episodes page as "Legacy (narrated, paid)".

**Watch item:** in one 66-minute full-suite run on the Mac (x86 emulation in Docker) `test_gpu` (cap reached while a clip
runs) and `test_audio_video_notes` (short window clip upload) failed once. Run alone, 3 of 3 passes on both origin/main and
the new commits, and GitHub CI passed. Treated as load/timing flakes; if either fails in CI again, fix the test's timing.

**Everyday library + layout rules + style lock (owner reviewed 2026-12-01, pushed in one app push; docs after):** 17 everyday actions
(`actions_everyday.py`), props and furniture (chair, desk, bed, counter), sets bedroom/office/kitchen/street in `sets.py` (DECISIONS
E-14..E-16: registry data plus reusable code, no story-specific code; the compiler checks postures, the prompt lists every registry
entry). Layout rules, all generic: actors never overlap at any moment (`compiler.overlap_report`; start spots are spaced and other
start spots are tried before the author gets a flag); each set lists the furniture it allows (`furniture_not_allowed`; street holds only
a counter); feet are always on the floor: standing actors never end up on or in a desk or bed, nor on a prop lying on the floor
(`actions.clear_x`, `compiler.floor_report`, `floor` flag; floor props get their own spacing `_clear_floor_x`; heaps are worked from
beside); 9:16 allows at most 2 stacked panels (`layout.allow_more_panels` overrides) and **no `side` layout at all**; every panel
without a camera is auto-framed on its actors, their hair and headwear (measured `HEAD_TOP`) and the furniture they use
(`autoframe.py`), an explicit camera that crops is flagged (`crop`); end card = a solid dark band placed where it never covers a panel
label (Video 1's JSON keeps the classic dimmed card with `end_card.style: "classic"`); skin: a human tone by default, non-human needs
`non_human: true`, every face keeps 3:1 contrast with black and near-black or saturated-blue faces need `explicit_face_colour: true`;
panel labels like "P1" are dropped. Action fixes: type_laptop needs a surface, cry (hand at the cheek), run (opposite arm swing, long
stride), use_phone (eyes and head down), sandwich (round bites). Tests: `test_code_engine_everyday.py`, `test_code_engine_random.py`
(20 random stories with independent overlap/floor/crop/face/label checks), `test_explainer_ideas_api.py`; review fixtures in
`tests/fixtures/ideas/`. Video 1 is pixel-identical (768/768, hand-keyed and JSON; its JSON panels carry `camera: {zoom: 1}`). A saved
ChatGPT prompt template in the dashboard overrides DEFAULT_TEMPLATE: re-save it to get the new wording.
**Style lock (data):** `docs/STYLE-LOCK.md`, `code_engine/style_locks/stickman.json`, `style_lock.py`. Master = the owner's cap stickman
(white shaded head, no blush, single-line torso, thin limbs, open hook hands, line feet); the code engine draws the whole body,
WaveSpeed makes only the 8 expression heads per character. Enforced for `cutout_ai` now; `code_vector` follows once its body is
redrawn in this style (not done; Video 1 stays as published). WaveSpeed art goes through the studio's own `wavespeed.py` with
`art_guard.py` ($1 per character, price shown first) and `art_test.py`, run inside the api container.

**UX rule (owner 2026-12-01): every screen of every studio follows `docs/UX-STANDARD.md`** (chat-first input, one step at a time, one
plain status and one Continue button per item, no internal terms on screen, prices on buttons, clean lists with an Archive, menu =
Home / Library / Archive / Settings, errors that say the fix, same components everywhere, mobile-friendly, screenshots to the owner
BEFORE deploying any new or changed screen). Not yet applied: the new Home page and Explainer screens (next after the cap-stickman review).

**Video 1 (owner 2026-12-01): no remake.** Its old files are reference only (`studio-work/_archive/video1-reference/`; the pixel-identical test story
stays in `code_engine/stories/` with `"style_lock": null`). The first video is a brand-new story made through the dashboard once the
cap-stickman style is approved.

**Voiced Skit › From video (local commits 2026-12-13, NOT pushed, NOT deployed, screens not yet reviewed by the owner):**
ChatGPT (the owner's Go plan, copy and paste only) writes a shot table, image prompts and video prompts for a reference
video. The owner pastes the whole answer once per batch, and the dashboard does the rest. Plan:
`docs/voiced-from-video-plan-v2.md`.
- **API:** migration **0027** (`from_video_projects`, `_shots`, `_refs`, `_pastes`; `down_revision` 0022). When
  `feat/ai-shots-dashboard` (0023–0026) merges, set it to 0026.
- **Code:** `from_video.py` (plain-code parser: tables, `Shot 01` headings, labelled lines, fenced prompts; text is stored
  verbatim; what cannot be placed is flagged with its raw text, never guessed) and `from_video_routes.py`
  (`/api/from-video`).
- **Batches:** every paste is kept verbatim. A later batch adds shots or updates them by number, keeps attached files,
  and moves the old text to the shot's history.
- **Status and approval:** each shot is To do, Image ready, Clip ready, Approved or Redo. Approved comes only from the
  owner's Looks good click; a new file or changed text removes it.
- **Flags:** more than 2.5 words per second, the same line twice, a missing prompt, a reference with no picture.
- **Screens:** `/voiced/from-video` (list), `/[id]` (name and notes → paste → shots), `/[id]/shot/[n]` (Copy buttons, references,
  picture and clip slots, Looks good, Redo, correction message), `/[id]/refs`, `/archive`. The menu gains Archive, and Home
  lists the shot lists.
- **Tests:** `tests/test_from_video.py` on HAND-MADE `tests/fixtures/voiced/sample-*.txt`, and `web/lib/fromVideo.test.ts`.
  On the Mac, offline in Docker (`or-ci-replica:local`, about 6.5 min), the full fast API suite passes except
  `test_video1_pixels`, `test_blender_director` and `test_episode_sets`. Those three also fail on untouched main 92d6242 in
  that image. All 160 web tests and the typecheck pass. `next build` cannot run offline: this Intel Mac has only the macOS
  Next compiler (`swc-darwin-x64`), and the Linux one would need a download. Screenshots therefore use a static render
  (`docs/mockups/README.md`): the real pages with SAMPLE DATA, transpiled and rendered in Docker, shot with headless Chromium.
  The owner's first real ChatGPT answers (the fresh will-reading analysis) go in `tests/fixtures/voiced/` when he has them.
- **Note:** a `references/` folder is git-ignored repo-wide (`.gitignore` line 13), hence the `/refs` path.

**Flow-style dashboard (2026-12-13):** the owner chose `docs/UX-STANDARD-v2.md` for every screen (v1 kept, untouched) and the
plan `docs/dashboard-flow-style-plan.md`. Milestone 1 is built: every page of a From video shot list sits in a project frame
(`components/ProjectFrame.tsx`, `[id]/layout.tsx`) with a left menu (Shot list, References, Archived), the page in the middle
and a chat on the right where ChatGPT's answer is pasted (Read it · Free). A new page `[id]/archived` holds the archived
shots and references. On a phone: bottom tabs and a chat box. Milestone 2 is built too: All media, Images, Clips and
Uploads (`components/MediaView.tsx`, `[id]/{media,images,clips,uploads}`), read-only tiles and a newest-first list built
from the files already on the shots and references; the phone shows them under one Media tab. No backend or data change.
Milestone 3 is built (migration 0028): the References page became Characters: each character has a full-body picture, what
identifies it, an optional voice (the owner's recording or the voice library) and a Lock (changing it needs Unlock); the
studio-wide style lock is one editable setting (`settings voiced.style_lock`), never in code. The follow-on to milestone 3 is
built too (migration 0029): six optional acting fields per shot (audio moment, acting table, starting expression, primary and
secondary action, listener reaction), stored verbatim, shown in a collapsed Acting section with Copy; the parser ignores
web-research noise (image and link lines, image URLs, favicons, "[image]", citations) and lists it as not used; a Step 1 paste
(who speaks and listens, cast, character sheets, master room) fills Characters (role, headwear, accessories, torso colour, sheet
prompt) and keeps the speakers table; a new page Style and rules (`[id]/rules`, table `from_video_texts`) keeps the project's
style lock, acting bible, rules and speakers table word for word with every version, plus the studio-wide opening template, and
"Copy opening message for ChatGPT" (template, then the style lock). A project style lock, when set, is used instead of the
studio one. Typecheck and 172 web tests pass; From video API tests 30/30; screenshots `docs/mockups/m1-*`, `m2-*`, `m3-*`,
`fo-*.png` (static render, SAMPLE DATA). Scenes will export on this computer (Free).

**Clean-up done (owner's go, 2026-12-13):** both `_to_delete/` folders were deleted (here in the commit "chore: remove unused
files"; the old checkout's untracked `studio-work/_to_delete/` with `rm`), except `studio-app/docs/GPU-INFRASTRUCTURE.md`, moved
back. The stale `handoff-AP74` ignore lines are gone; one-line comments that named deleted files now say so. Kept by the owner:
`api/oddstudio/blender_director/`, `motion/`, the two loose MP4s, `studio-work/_archive/video1-reference/`. No branch deleted.
Fast API suite after the clean-up: the 3 known failures on main (`test_video1_pixels`, `test_blender_director`,
`test_episode_sets`) plus the timing-flaky `test_gpu` cap test (passes alone and in serial runs).

**Production dashboard plan (2026-12-13, plan only, nothing built):** `docs/production-dashboard-plan.md`, from the owner's
private brief (`docs/inbox/`, not committed), updated with the owner's 9 decisions: pasted transcripts only; one shared,
versioned acting bible in the Library pinned per project; exports only; a shared character and set library built now (locked
versions never change, edits and re-pastes make drafts); contact sheets "analysis only"; two locked, versioned prompt prefixes
used only for warnings; every picture and clip records what it was made from; Approve stores an immutable production
snapshot; ChatGPT writes every prompt. M4 is split: M4a library and locked texts (0030, 0031), M4b traceability and snapshot
(0032 to 0034), M4c reference pack (0035), M4d frames (0036), M10a assemble (0037), then M5 to M10 (0038 to 0042). M4b needs M4a approved; M5 needs M4c.
Review findings added: Step 1 never changes any existing version; prefixes stored byte for byte; Approve needs a picture
and a clip; reference audio and contact sheets never usable as assets; database triggers make snapshots and locked versions
immutable (PostgreSQL 16 in production, SQLite in tests); **Gate 0** (section 10): 0027 chains on 0022 (not 0026), the
AI shots branch holds 0023 to 0026, `push-app` has a second "0022"; options A and B and a scratch-database test plan.
**M4a built 2026-12-13 after "M4a go" (local commits, not pushed, not reviewed):** shared Library (Characters, Sets,
Acting bible) at `/voiced/library`, API `oddstudio/from_video_library.py` (`/api/from-video/library`); every project
reference points at a library version (`from_video_refs.library_version_id`); a locked version never changes ("Make a new
version" copies it into a draft; there is no Unlock); a Step 1 paste never changes any version (a differing text makes a draft,
a name already in the library is never linked by guess: the chat asks "use the library one or make a new one"); the acting
bible is one shared, versioned text, approved and pinned per project only by the owner's click; two locked, versioned prompt
prefixes (shared, changed only with a confirm) give warnings on the shot card and never rewrite a prompt. Migrations 0030
(library tables, copy of each reference into a version, immutability triggers) and 0031 (prefixes seeded, bible pin) chain on
0029. Triggers: `oddstudio/immutability.py` (attached to the models for SQLite tests); 0030 holds its own copy of the SQL.
Checks 3 to 8 of plan section 6a are tested on SQLite (`ImmutabilityTests`) and on PostgreSQL 16 (Gate 0 rerun). The stash
"M4a work in progress" is kept (applied, not dropped).
After the owner's review: the prefix check passes when the exact prefix sentence is a full line of its own anywhere in the
prompt (ChatGPT puts the style lock first), and otherwise warns "missing".
**P1 Providers and P2 shot card quick actions (2026-12-13, after the owner's go; local, not pushed):** P1 is plain links
(new tab, `noopener noreferrer`) to ChatGPT, Google Flow and Grok, in Settings and on the shot card. There is no login,
API, stored credential, automation or server call; the API never names the sites (tested). P2 adds three buttons to the
shot card:
- one big Copy prompt: the image prompt until there is a picture, then the video prompt, copied exactly as stored;
- Download references · Free: one zip per shot with each character's picture and the set picture from the library
  version the project uses, named "1 Kay.png", "3 Set - Flat living room.png", read-only; never reference video, audio,
  contact sheets or angles;
- Next shot (the main button once approved).
Upload stays one step per shot. No migration.
**M4b traceability and snapshot (2026-12-13, after "M4b go"; local, not pushed):** prompt versions (a paste that changes a
prompt adds a numbered version with sha256 and paste id); every Copy press of a prompt is logged with its version; each
picture and clip is an attempt with "Made from" (newest copied prompt version, the picture a clip came from, character and
set versions, style lock and prefix versions; older files say "not recorded"; "made from an older prompt (version N)" when
the prompt changed after the copy). Looks good became **Approve** (`shots/{n}/approve`): enabled only with a picture and a
clip, it stores one read-only production snapshot with a frozen copy and sha256 of every text; Redo keeps it, a later
Approve adds another. Migrations 0032 (prompt versions, copies), 0033 (uploads), 0034 (snapshots and their triggers: the
database refuses UPDATE and DELETE). Code: `oddstudio/from_video_trace.py`, web `lib/trace.ts`, `components/Trace.tsx`.
**M4c reference pack (2026-12-13, checkpoint 1; local, not pushed):** project menu Reference (test only, private; files under
`private/`): one reference video with its ffprobe read-out, a player (play and pause, one-frame steps, scrubbing, timecode),
"Extract the audio · Free" (ffmpeg; waveform peaks computed once), numbered contact sheets and a free automatic shot-cut
list (ffmpeg scene detection), both "analysis only" with Copy, and the transcript pasted word for word with history.
Every production upload goes through `from_video_routes._store`, which refuses any reference-pack file (by sha256) and any
`private/` destination; the references zip skips `private/` keys. Migration 0035. Code: `oddstudio/from_video_reference.py`,
web `lib/reference.ts`, `components/Reference.tsx`. M5 waits for "checkpoint 2 go".
**M4d frames and voice track (2026-12-13; local, not pushed):** project menu Frames: named master pictures (FRAME_01 Wide
office) that shots link to as their start picture (several shots share one; a shot's picture is its frame's). "Approve this
frame · Free" locks it; the database refuses UPDATE and DELETE of a locked frame (plan 6a checks 9 to 12). Copy prompt,
Download references (frame first), Approve (needs the frame approved; snapshot freezes it) and Made from use the frame.
One optional voice track per project, refused by every other upload route, never zipped. Migration 0036 copies each shot
picture into its own draft frame. Code: `oddstudio/from_video_frames.py`, web `lib/frames.ts`, `[id]/frames/page.tsx`.
**M10a Build full video (2026-12-13; local, not pushed):** on the Shot list page, "Build full video · Free" queues the
`from_video_assemble` worker job (ffmpeg, free): each shot's newest snapshot clip in shot order, trimmed to its length (start
kept), hard cuts, 1080×1920 30 fps; the voice track, when chosen, REPLACES the clips' sound (cut at the end or silence
after); a short clip or a shot without an approved clip or a length stops it (409 with the button's words). Each build is
a new file with its provenance row (migration 0037). Code: `oddstudio/from_video_assemble.py`, `components/Assemble.tsx`.

**Gate 0 (2026-12-13):** owner chose option B (From video migrations stay 0027 to 0029 on 0022; nothing renumbered).
Scratch PostgreSQL 16 test PASSED: one head, 0022 → 0027 → 0028 → 0029 and back, schema identical to 0022 after the downgrade.
Rerun for M4a PASSED: one head (0031) before, after the upgrade and after the downgrade; 0029 → 0030 → 0031 and back one step at a
time; schema (triggers and functions included) identical to 0029 after the downgrade; checks 3 to 8 behave as required.
Rerun for M4b PASSED: 0031 → 0032 → 0033 → 0034 and back, one head, schema identical to 0031 after the downgrade, all eight
checks of plan section 6a behave as required (snapshot UPDATE and DELETE refused). Rerun for M4c PASSED: 0034 → 0035 and
back, schema identical to 0034, the eight checks unchanged. Rerun for M4d and M10a PASSED: 0031 → 0037 and back, one head,
schema identical to 0031, the 0036 backfill as required, frame checks 9 to 12 as required.
**Waiting on the owner:** review of M4a, P1, P2, M4b, M4c, M4d and M10a and their `m4a-*`, `p1-*`, `p2-*`, `m4b-*`, `m4c-*`, `m4d-*` and `m10a-*` screenshots;
"push go" (after the credential rotation; the delta audit is `docs/pre-push-audit-delta-2026-12-13.md`); the production `alembic_version` check (should be 0022;
`ai_shot_runs` and `ai_shot_steps` present, `publish_packs` and `publish_posts` absent); review of the `m3-*` and `fo-*` screenshots before any deploy;
the Pixabay licence link for the AtlasAudio "Inspirational" track; the first real ChatGPT answers for the From video
fixtures (the `sample-*` files are hand-made); the `motion/` decision; the "Yeah." caption decision for the v6 film (stopped
until then); E-21; the security recovery before any push.

**Next:** Phase 6 publishing (YouTube Private first), the OpenAI API story button (cost shown first), cutout_ai style.
From video: a later milestone adds price-shown Generate buttons (picture and clip, through the engine layer's spend guard)
and branding (logo, intro and outro, captions), then the assembled export.

**Known risks:** main deploys only when the NEWEST pushed commit touches `studio-app/` (Deploy diffs HEAD~1): push app commits
last or alone; the Mac runs the fast API suite only in Docker with the `or-ci-replica:local` image (slow tests are CI only); Homebrew does not work on this Mac.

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
