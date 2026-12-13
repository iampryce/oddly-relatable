# Clean-up audit (2026-12-13)

**Status:** read-only audit for the owner. **Nothing has been moved or deleted.**

**What was checked:**
- the repo `main` at 92d6242 plus the local From video commits;
- the git-ignored `studio-work/` in the owner's working checkout `~/Documents/oddly-relatable`, which is where it
  actually lives (its 39 uncommitted changes were not touched);
- the docs, the scripts and the `~/Documents` folders.

**How "unused" was decided:**
- **Code:** nothing imports it (a script checked every web component and lib and every `oddstudio` module), or no route
  or menu reaches it.
- **Files and folders:** no code, Dockerfile or test names the path, or `CLAUDE.md`, `DECISIONS.md` or
  `docs/studios.md` calls it legacy.

**Risk:**
- **safe** = nothing refers to it and it can be made again, or it is a confirmed copy;
- **check first** = the owner should look before it moves;
- **keep** = listed for completeness only.

**Where it is:**
- **repo** = tracked on `main`;
- **WC** = only in `~/Documents/oddly-relatable` (git-ignored or untracked; it never reached GitHub).

**Never recommended for removal:**
- anything with production data (for example the narrated-short tables and the routes that serve them);
- migrations;
- the Video 1 pixel-regression story (`code_engine/stories/`) and `studio-work/_archive/video1-reference/`;
- the Kenney assets and their licences;
- the owner's own source material (`studio-work/_shared/cast/`, uploaded recordings and references);
- `bible/concepts/lookdev-richenv/`: 174 MB, copied by the API Dockerfile and read by `sets.py`;
- `production/characters/`, which `main.py` seeds from.

**The Documents duplicates from 28 Nov** (`oddly-relatable-{categories,ep5-banner,ep5-stills,moodboard,style-v2-test,spec-prototype}`)
are already gone from `~/Documents`, so there is nothing left to do there.

**How to fill in the decision column:** write **Keep** or **Move to _to_delete** (a whole group may be decided in one
line). After the owner's reply, the approved rows move into `_to_delete/` in one local commit ("chore: move unused files
to _to_delete"), with the folder contents printed. Nothing is deleted.

- **Repo files** move to `_to_delete/` at the repo root.
- **WC files** move to `studio-work/_to_delete/` inside `~/Documents/oddly-relatable`. They are untracked, so that move
  is not a commit.

## Totals

| Group | Files | MB | Recommended now |
|---|---|---|---|
| 1. Legacy Episode 15 style and masters | 413 | 337.0 | check first (studios.md open decision 4) |
| 2. Legacy narrated "New short" flow | 5 | 0.14 | 1 file safe; the rest keep (production data) |
| 3. 3D rig and Blender work | about 5,850 | about 5,165 | check first |
| 4. Old kit scratch and experiment folders | about 11,880 (plus the temp worktree) | about 6,930 | kit output safe; the rest check first |
| 5. Duplicate or stale docs | 11 (plus 13 listed as keep) | 0.4 | 1 safe duplicate; the rest check first |
| 6. Old test renders and evidence | 248 | 187.7 | check first (decisions cite the evidence) |
| 7. Unused providers and adapters | 13 | 0.26 | keep (Settings › Legacy can still select them) |
| 8. Dead routes and the old local dashboard | 43 | 0.6 | check first |
| 9. Dead components | 2 | 0.01 | safe |
| 10. Migrations | 23 | 0.1 | **keep, never removed** (listed only) |

**Size:** about 12.3 GB in all, 99% of it in the WC checkout or temporary folders, not in git.
- **Already in git history:** the repo rows of groups 1–9 total about 124 MB. Moving them shrinks a fresh checkout but
  not `.git`.

## The 10 biggest items

| # | Path | Size | Group | Risk |
|---|---|---|---|---|
| 1 | WC `motion/` (CMU and 100STYLE motion-capture FBX, `manifest.json`) | 3,882 MB, 3,385 files | 3 | check first |
| 2 | WC `studio-work/_archive/stick-cast-experiments/react/` | 2,848 MB, 2,821 files | 4 | check first |
| 3 | WC `studio-work/_archive/stick-cast-experiments/acting-test/` | 808 MB, 851 files | 4 | check first |
| 4 | WC `studio-work/episode-couples/` (Blender cast-motion output) | 689 MB, 917 files | 3 | check first |
| 5 | `/private/tmp/claude-501/s/394725457919/scratchpad/wt-29dc118` (a past session's scratch worktree, detached at 3785539) | 655 MB | 4 | check first |
| 6 | WC `.claude/worktrees/agent-a86ba0e5d041e5c90` (branch `backup/cinematic-mode`) | 599 MB | 4 | check first |
| 7 | WC `.claude/worktrees/agent-a019ec490c0d6c3bf` (branch `feat/clean-dashboard`) | 597 MB | 4 | check first |
| 8 | WC `.claude/worktrees/agent-a30969db7472ca6b1` (branch `backup/asset-import-pr1`) | 593 MB | 4 | check first |
| 9 | WC `.claude/worktrees/agent-a75e7540a9cbf6959` (branch `backup/3d-camera`) | 593 MB | 3 | check first |
| 10 | WC `studio-work/_archive/kit-proof-output/` (frames, frames-v2, frames-lie, out, stills) | 514 MB, 1,541 files | 4 | safe (reproducible) |

**Agent worktrees (rows 5–9).** These are git worktrees. Their branches stay in git, but moving a worktree folder by
hand breaks git's record of it. The clean way is `git worktree remove`, which deletes the folder, so it needs the
owner's explicit approval. A plain move to `_to_delete/` is not enough.

## 1. Legacy Episode 15 style and masters

| Path | Where | Size | What | Why it looks unused | Risk | Owner's decision |
|---|---|---|---|---|---|---|
| `studio-work/_archive/legacy-ep15-style/stick-cast-ep15/` | WC | 197 MB | Episode 15 stills, clips, two cuts | studios.md §4–5: legacy since 2026-11-28; CLAUDE.md §3 "do not use for new work" | check first: `ep15-audio` was kept for a Remake Audio test | |
| `studio-work/_archive/legacy-ep15-style/episode-15/` | WC | 128 MB | Storyboard frames-v1 (F01–F20, Codex-drawn) and stage-c1 | studios.md §5: drafts, not approved, drift from the masters | check first | |
| `studio-work/_archive/legacy-ep15-style/masters/` | WC | 3.7 MB, 9 files | The nine approved Episode 15 masters | studios.md: "keep intact for reference"; open decision 4 | **keep** unless the owner decides otherwise | |
| `bible/concepts/_archive-retired-femi/` | repo | 6.1 MB, 25 files | Retired Femi boards | DECISIONS 2026-11-11: moved aside by the owner's request | check first | |
| `bible/concepts/codex-plate-test/` | repo | 1.9 MB, 4 files | One Codex plate test | Codex-drawn art superseded (studios.md) | check first | |

## 2. Legacy narrated "New short" flow (code and data)

| Path | Where | Size | What | Why it looks unused | Risk | Owner's decision |
|---|---|---|---|---|---|---|
| `studio-app/web/lib/narratedShort.ts` | repo | 9 KB | Helpers for the narrated wizard | Nothing imports it except its own test | **safe** (move it together with its test, group 9) | |
| `studio-app/web/app/(studio)/shorts/[id]/page.tsx` | repo | 0.4 KB | Redirects old links Home | The flow is hidden (UX-STANDARD, owner 2026-12-01) | **keep**: old links keep working | |
| `studio-app/api/oddstudio/narrated_short.py` | repo | 112 KB | The narrated-short API and jobs | Hidden from the UI; CLAUDE.md "Legacy (narrated, paid)" | **keep**: production data is read through it | |
| `studio-app/api/oddstudio/short_autopilot.py` | repo | 11.5 KB | Narrated autopilot | Same flow | keep (imported by routes) | |
| `studio-app/api/oddstudio/categories.py` | repo | 2.2 KB | The "New short" wizard's first step | No module imports it; only `test_categories.py` | check first | |
| Narrated rows in `episodes` (kind `narrated_short`) and their assets | production DB | not measured | The flow's data | UI hidden | **keep**: never removed | |

## 3. 3D rig and Blender work

| Path | Where | Size | What | Why it looks unused | Risk | Owner's decision |
|---|---|---|---|---|---|---|
| `motion/` (`raw/100STYLE`, `raw/Anims_Only_FBX_V1`, `tools`, `out`) | WC (untracked) | 3,882 MB | Third-party motion-capture clips (CMU, 100STYLE) with a licence manifest | No code on main names `motion/`; 3D rig not in the current flows | check first: downloaded source data, licence noted | |
| `studio-work/episode-couples/` | WC | 689 MB | Blender cast-motion test episode and its output | Not referenced by the app; Blender director is a proposal (docs/BLENDER-DIRECTOR.md) | check first | |
| WC `.claude/worktrees/agent-a75e7540a9cbf6959` (`backup/3d-camera`) | WC | 593 MB | A checkout of the 3D camera branch | A backup branch, not in use | check first (see "Agent worktrees" above) | |
| `studio-app/api/oddstudio/blender_director/` | repo | 0.1 MB, 9 files | Blender director code, routes and job (no `bpy` needed) | Proposal, not deployed; its registry test fails on untouched main | check first: still routed in `main.py` | |
| `studio-app/docs/3D-RIG.md`, `docs/BLENDER-DIRECTOR.md`, `docs/blender-wan-kit-pipeline-lessons.md` | repo | 28 KB | 3D rig and Blender docs | Not part of the current flows | check first (history of a decision) | |

## 4. Old kit scratch and experiment folders

| Path | Where | Size | What | Why it looks unused | Risk | Owner's decision |
|---|---|---|---|---|---|---|
| `studio-work/_archive/kit-proof-output/` | WC | 514 MB, 1,541 files | Kit-proof frames and renders | studios.md §4: "frame folders are reproducible" | **safe** | |
| `studio-work/_archive/stick-cast-experiments/react/` | WC | 2,848 MB | Reaction experiments | studios.md §4: "review before deleting" | check first | |
| `studio-work/_archive/stick-cast-experiments/acting-test/` | WC | 808 MB | Acting test renders | Same | check first | |
| `studio-work/_archive/stick-cast-experiments/{build, build-final, talk-run, gpu-qwen-test, pose-test, s2v-test}` | WC | 131 MB | Experiments | studios.md: experiments | check first | |
| `studio-work/_archive/episode-14/` | WC | 120 MB | Episode 14 scene 02 | studios.md: "the owner decides if it is legacy" | check first | |
| `studio-work/_scratch/` | WC | 7.4 MB, 25 files | Scratch | The name; nothing refers to it | check first | |
| `studio-work/first-local-proof/` | WC | 29 MB, 295 files | First local proof | Early proof, superseded | check first | |
| `studio-work/poc-vertical-v3-ap72/`, `poc-vertical-canonical/`, `poc-vertical-pose03-ap74/`, `spike-layered-depth/`, `spike-layered-depth-placeholder/`, `phase0-b1-example/` | repo | 29 MB, 86 files | Early proofs (AP-72 to AP-74 era) | studios.md §4 planned them for `_archive/`, but they are still tracked | check first: DECISIONS rows cite some of them | |
| WC `.claude/worktrees/` (`feat/clean-dashboard`, `backup/asset-import-pr1`, `backup/cinematic-mode`) | WC | 1,789 MB | Agent checkouts of branches | Branches are kept in git | check first (worktree removal = delete; needs approval) | |
| `/private/tmp/claude-501/s/394725457919/scratchpad/wt-29dc118` | Mac temp | 655 MB | A past session's scratch worktree | Temporary | check first: the system may clear it on its own | |

## 5. Duplicate or stale docs

| Path | Where | Size | What | Why it looks unused | Risk | Owner's decision |
|---|---|---|---|---|---|---|
| `docs/oddly-relatable/RIVET-STYLE-GUIDE.md` | repo | 6 KB | An older copy of the style guide | `docs/RIVET-STYLE-GUIDE.md` exists (both describe the old look, CLAUDE.md §3) | **safe** (duplicate) | |
| `docs/AI_HANDOFF.md` | repo | 15 KB | 19 Nov handoff for the Fish Audio branch | Superseded by CLAUDE.md §4 | check first | |
| `docs/ai-handoff-latest.md` | repo | 4 KB | "Latest" handoff, dated 19 Nov | Stale; CLAUDE.md is the handoff now | check first | |
| `HANDOFF.md`, `PROGRESS_LOG.md`, `NEXT_STEPS.md`, `PROJECT_STATUS.md` | repo | 239 KB | AP-era status files (13–16 Nov) | CLAUDE.md and DECISIONS.md replaced them | check first: history | |
| `docs/GARAGE_STORAGE_ARCHITECTURE.md` | repo | 27 KB | Storage design, first version | `GARAGE_STORAGE_FINAL_ARCHITECTURE.md` supersedes it | check first | |
| `studio-app/docs/LONG-FORM-PLAN.md` | repo | 12 KB | Long-form plan | DECISIONS: long-form implementation not authorised | keep (an open decision) | |
| `studio-app/docs/MOTION-COMPARISON.md`, `studio-app/docs/GPU-INFRASTRUCTURE.md` | repo | 98 KB | GPU and motion-comparison docs | Their features sit under Settings › Legacy | check first | |
| `docs/superpowers/` | repo | 68 KB | August plans for the open-source skill | Belongs to the skill, not the studio | keep | |
| `README.*.md`, `CHANGELOG.zh-CN.md` | repo | 375 KB | The skill's translated READMEs | Not studio docs | keep | |

## 6. Old test renders and evidence

| Path | Where | Size | What | Why it looks unused | Risk | Owner's decision |
|---|---|---|---|---|---|---|
| `production/evidence/` (ap78, ap79, ap85 …) | repo | 51.6 MB, 39 files | Technical previews and evidence sheets | No code reads them; old engine | check first: DECISIONS acceptances (AP-79, AP-85) cite them | |
| `handoff-AP74/` | repo | 28.2 MB, 70 files | The AP-74 handoff package (videos, assets, scripts) | AP-era | check first | |
| `bible/concepts/technical-tests/` | repo | 6.1 MB, 24 files | AP-56 technical tests (Codex) | Codex art superseded | check first | |
| `studio-work/refs/wavespeed-history/` | WC | 70.4 MB, 73 files | Paid WaveSpeed outputs | Not referenced by code | check first: paid outputs | |
| `studio-work/runway-generations/` | WC | 8.2 MB, 19 files | Runway generations | Not referenced | check first: paid outputs | |
| `studio-work/character-lookdev-v2/`, `studio-work/reference-pilot/` | WC | 18.6 MB, 20 files | Look-development and reference pilot | Superseded by the style lock (docs/STYLE-LOCK.md) | check first | |
| `studio-work/_archive/gemini-tts-test.wav` | WC | 0.3 MB | A TTS test | One-off test | **safe** | |
| WC root `AQOwSzeO….MP4` (2.7 MB) and `stick-man-target.mp4` (1.6 MB) | WC (untracked) | 4.3 MB | Loose videos at the checkout root | Not referenced | **keep** unless the owner says they are not his source material | |

## 7. Unused providers and adapters

All of these are still imported and routed. The Settings page lists them under "Legacy" or as "off". Production settings
may point at them, so none is safe.

| Path | Where | Size | What | Why it looks unused | Risk | Owner's decision |
|---|---|---|---|---|---|---|
| `oddstudio/comfy.py`, `comfy_session.py`, `runpod.py`, `gpu.py`, `pose_remote.py`, `cutout_remote.py`, `gpu_workflows/` | repo | 66 KB | Rented-GPU / ComfyUI route | Settings › Legacy (GPU); current flows do not use it | keep for now | |
| `oddstudio/talking_s2v.py`, `talking_key.py`, `reactions.py`, `reaction_sheet.py` | repo | 189 KB | Guided-flow talking shots and reactions on the GPU | Guided episode flow is not in the new flows | keep for now (episodes may use them) | |
| `oddstudio/migrate_import.py` | repo | 2.6 KB | One-off import from the workstation database | Ran once (19 Nov migration) | check first | |
| Codex image provider (`providers.py` `codex-cli`, `codex_login.py`) | repo | not separate | Codex on the ChatGPT plan | Codex art superseded; P9 still open; Settings › Legacy | check first (the sign-in on the server is a separate decision) | |
| Engine adapters "off" (Pollo Wan 3.0, fal stub in `engine_adapters.py`) | repo | not separate | Off until named in `ODD_ENGINES_ENABLED` | No key, terms unknown | keep (engine layer) | |

## 8. Dead routes and the old local dashboard

| Path | Where | Size | What | Why it looks unused | Risk | Owner's decision |
|---|---|---|---|---|---|---|
| `studio/` (old local dashboard, AP-83) | repo | 0.6 MB, 42 files | The first local dashboard around `production/` | Superseded by `studio-app/` (AI_HANDOFF: "obsolete") | check first: `studio/config/ap84b3-experiment.json` is still referenced by AP-84B3 docs | |
| `/shorts/[id]` | repo | see group 2 | Redirect only | Kept for old links | keep | |

Every other page is reachable from the menu or from Settings › Advanced, and every API router is mounted in `main.py`.

## 9. Dead components

The script checked every file in `web/components` and `web/lib`; one is imported by nothing but its own test.

| Path | Where | Size | What | Why it looks unused | Risk | Owner's decision |
|---|---|---|---|---|---|---|
| `studio-app/web/lib/narratedShort.ts` and `narratedShort.test.ts` | repo | 12 KB | Narrated wizard helpers | Not imported by any page or component | **safe** | |

## 10. Migrations (list only, never removed)

`studio-app/api/migrations/versions/` holds 0001–0022 on `main` plus the new 0027 (From video, local commit). The
tables of the narrated flow (episodes, segments, script and outline versions …) and of the AI shots runs stay.
**No migration is ever removed or edited** (except, at merge time, 0027's `down_revision`, as its docstring says).
