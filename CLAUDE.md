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

## 4. Current status (updated 2026-11-29, later)
**Live on main / production:** engine layer (`studio-app/api/oddstudio/engines.py`, `engine_adapters.py`): one interface,
capability data, spend guard (estimate first, per-run ceiling ODD_ENGINE_RUN_CEILING_USD $10, daily ODD_ENGINE_DAILY_CEILING_USD
$20, approve flag), JSONL generation records. Adapters: WaveSpeed Seedance 2.0 reference-to-video (terms unknown: off until
named in ODD_ENGINES_ENABLED), Kling 2.6 (existing fal route, wrapped), Pollo Wan 3.0 reference-to-video (implemented, off:
no key, terms unknown), fal stub. Migration **0018** (asset provenance + parent link, no pose dimension) is applied in
production. Studio switcher live. `categories.py` reconciled with `capabilities.py` (test).

**Explainer Shorts = CODE ENGINE (DECISIONS E-1..E-8):** new cast and set per story; ChatGPT writes stories, Claude
writes render specs (Phase 5, to build); Remake Audio = WaveSpeed stickman style with Pollo; brand Mister Archibald.
**Phase 1 built (2026-11-29):** package `studio-app/api/oddstudio/code_engine/` (draw, timeline, props, rig, sets, layout,
render, music, job; story in `stories/video1_perfectionist.py`), pixel-identical to the owner's `render_set.py B` (192 of
192 sampled frames). Engine provider `code-engine` (provider `code`, $0, enabled, recorded); worker job `code_render`
(payload story/set/seconds/music_key); `python3-cairo` in the worker image (+0.5 MB) linked into the venv; CI installs
pycairo and runs 3 fixed frames + a 2 s smoke render + music. Plan for Phases 2-6: `video1-perfectionist/code-engine/BUILD_PLAN.md`.

**Video 1 assets** (`studio-work/stick-man/explainer-shorts/video1-perfectionist/`): plan + script table (no voiceover),
kit set images (incl. `set-plate-heap.png`), wall stages, `assemble.py` (two-panel assembly + music), animatic, and the
earlier engine-layer CLI (`video1_core.py`, `run_video1.py`) from the AI-video route.

**Waiting on the owner:** a music track with a commercial-YouTube licence; the go to build the code-engine module.

**Next:** slice 2 continues (port `asset_import.py` from backup/asset-import-pr1 without the pose fields, then the Import
screen); Video 1 Stage A after the go; shorten the narration or accept 40 s.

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
