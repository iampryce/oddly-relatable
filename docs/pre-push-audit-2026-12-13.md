# Pre-push audit, 2026-12-13

Read-only audit of what a push of `main` would send. It was written before any push; nothing was pushed, pulled, fetched or
deployed. `origin/main` is the local copy of the remote (last fetched earlier; no fetch was made for this audit).

- `origin/main`: `3785539 2026-12-06 09:31:25 +0100`
- `main`: `2cd7918 2026-12-13 11:37:20 +0100`
- **40 local commits are not on origin/main.** All of them are after 2026-12-06 10:11 (Africa/Lagos, +0100); the first is
  2026-12-10 16:39. So every commit below gets the full check.
- The commit that adds this file (`docs: pre-push audit 2026-12-13`) comes on top. It changes this one Markdown file only.

## Result

**No blocker found in the code.** Nothing in the added lines downloads and runs code, decodes base64, uses eval or exec,
opens a new network connection or sends data to a new address. **A push would deploy** (see "Would the push deploy"), and
the deploy runs migrations 0027 to 0031 on the production database. Before any push, the owner still has to:
1. rotate the credentials from another device (the security recovery);
2. run the production `alembic_version` check (it should say `0022`; plan section 10e step 1);
3. review M4a and the `m4a-*` screenshots (nothing in M4a is approved).

## 1. History checks

- Author of every commit: `Oluwatobi`, with the repository's configured address (one address for all 40 commits, equal to
  `git config user.email`; the address is not printed here). The committer is the same on every commit.
- `Co-authored-by` or `Signed-off-by` lines: none.
- Merge commits: none. `origin/main` is an ancestor of `main`, so the push is a fast-forward (no force, no history rewrite).

## 2. Commits not on origin/main

| Commit | Date (+0100) | Author | Message | Files |
|---|---|---|---|---|
| `b1f8e63` | 2026-12-10 16:39 | Oluwatobi | test: Video 1 pixel guard (768 frames, hand-keyed + JSON), and restore Video 1's proud_pose hands | 6 |
| `68143df` | 2026-12-10 16:39 | Oluwatobi | code engine: talk action (silent talking loop for Explainers) | 4 |
| `1fa219e` | 2026-12-10 16:39 | Oluwatobi | docs: STYLE-LOCK hands match the master (open hook hands); code-vector upgrade plan with the owner's decisions of 2026-12-10 | 2 |
| `e4963b1` | 2026-12-10 16:50 | Oluwatobi | style lock: stickman fixed.hands = open black C-hook hands, as the master draws them (data only; lock test updated) | 2 |
| `8f5e874` | 2026-12-10 16:58 | Oluwatobi | code engine: per-body measurement table (shoulder, standing hand rest, head scale); classic row = Video 1's numbers | 3 |
| `acd3ba8` | 2026-12-10 16:59 | Oluwatobi | code engine: line-body pose fixes - think, cry, eat and drink aim at the drawn head (offsets scale with the head), think props the chin on a closed hand | 2 |
| `1d3a12b` | 2026-12-10 17:02 | Oluwatobi | heads: face moments the 8 heads cannot show are drawn in code over the head (closed eyes and blinks, tears, an open talking/chewing mouth) | 2 |
| `268460c` | 2026-12-10 17:05 | Oluwatobi | code engine: speech bubbles - a step's "say" (1-8 words) shows in a bubble with a tail at the speaker while the step runs | 5 |
| `ccf8100` | 2026-12-10 17:06 | Oluwatobi | code engine: per-beat timestamp label - a beat's "label" ("DAY 2", or per panel {"top": "MON 6:02 PM"}) changes the panel pill from that beat on | 4 |
| `43d6cc1` | 2026-12-10 17:43 | Oluwatobi | code engine: caption bar between stacked panels - layout "bars": [{"after": <panel id>, "text": "6 MONTHS LATER"}] | 4 |
| `b0fa2f8` | 2026-12-10 18:51 | Oluwatobi | code engine: lit night sets - lighting pass (navy grade, lamp cones, window glow, rim light, floor reflection) as registry data; office_night and bedroom_night | 4 |
| `53ccefa` | 2026-12-10 18:51 | Oluwatobi | docs: lit night sets note (proposed, not approved) | 1 |
| `7703c3b` | 2026-12-10 19:01 | Oluwatobi | image guard: per-run and daily ceilings, estimate first, approve flag and JSONL records for OpenAI image calls (no calls made) | 2 |
| `617f4c9` | 2026-12-10 19:01 | Oluwatobi | layered assets: Planner layer plan (13 layers, prompts as data, free cost table) and plan doc - not approved, nothing generated | 4 |
| `92d6242` | 2026-12-10 19:14 | Oluwatobi | docs: gpt-image-2 shutdown date (Feb 10, 2027) and named replacements | 1 |
| `ee4161d` | 2026-12-13 06:57 | Oluwatobi | docs: voiced from-video plan note v2 | 1 |
| `7605d2e` | 2026-12-13 06:57 | Oluwatobi | voiced: from-video shot list intake (migration 0027, parser, API, tests) | 12 |
| `d8454f5` | 2026-12-13 07:03 | Oluwatobi | voiced: from-video screens (shot list, shot card, references, archive) | 11 |
| `8595a54` | 2026-12-13 07:10 | Oluwatobi | docs: CLAUDE.md status for voiced from-video | 1 |
| `6fa030d` | 2026-12-13 07:12 | Oluwatobi | docs: clean-up audit 2026-12-13 (read-only, nothing moved) | 1 |
| `e378ec2` | 2026-12-13 07:12 | Oluwatobi | docs: CLAUDE.md waiting items (clean-up audit, flow doc) | 1 |
| `e920755` | 2026-12-13 07:16 | Oluwatobi | chore: move unused files to _to_delete | 350 |
| `f20708f` | 2026-12-13 07:24 | Oluwatobi | docs: flow-style dashboard plan, UX standard v2 proposal, sample-data mockups | 31 |
| `bb645f9` | 2026-12-13 07:32 | Oluwatobi | chore: move group 4 kit scratch to _to_delete | 172 |
| `4005b60` | 2026-12-13 07:37 | Oluwatobi | voiced: project frame for from-video (milestone 1: menu, paste chat, archived page) | 22 |
| `7da5b15` | 2026-12-13 07:37 | Oluwatobi | docs: UX standard v2 in use, milestone 1 status, clean-up status | 3 |
| `9f8b804` | 2026-12-13 08:05 | Oluwatobi | docs: studios.md folder tree after the clean-up moves | 1 |
| `ed2154b` | 2026-12-13 08:08 | Oluwatobi | voiced: from-video media views (milestone 2: all media, images, clips, uploads) | 21 |
| `d244a2d` | 2026-12-13 08:08 | Oluwatobi | docs: milestone 2 and clean-up status | 2 |
| `d964c87` | 2026-12-13 08:19 | Oluwatobi | chore: remove unused files | 266 |
| `8acf941` | 2026-12-13 08:40 | Oluwatobi | voiced: from-video characters (milestone 3: style lock, description, voice, lock; migration 0028) | 18 |
| `22dd896` | 2026-12-13 08:54 | Oluwatobi | voiced: from-video acting fields, Step 1 paste, Style and rules (migration 0029) | 30 |
| `33c6a97` | 2026-12-13 08:54 | Oluwatobi | docs: production dashboard plan (step 1, plan only) | 2 |
| `e0a9be4` | 2026-12-13 09:07 | Oluwatobi | docs: production dashboard plan with the owner's decisions (M4 split into M4a, M4b, M4c) | 2 |
| `be363fc` | 2026-12-13 09:15 | Oluwatobi | docs: production plan review findings, database immutability and Gate 0 migration baseline | 2 |
| `4ddef06` | 2026-12-13 09:22 | Oluwatobi | migrations: 0027 note says it chains on 0022 (Gate 0 option B); plan records the scratch-database test | 3 |
| `b635aef` | 2026-12-13 09:26 | Oluwatobi | docs: plan lists the eight database immutability checks (6a, M4a, M4b, Gate 0) | 1 |
| `93afe3a` | 2026-12-13 09:28 | Oluwatobi | chore: remove unused old work | 2 |
| `0c72818` | 2026-12-13 11:37 | Oluwatobi | voiced: M4a shared library, Step 1 drafts, pinned acting bible, locked prompt prefixes (migrations 0030, 0031) | 26 |
| `2cd7918` | 2026-12-13 11:37 | Oluwatobi | docs: M4a mockup screenshots (m4a-*) with sample library data | 15 |

The files of each commit are listed in the appendix.

## 3. Sensitive files changed after 2026-12-06 10:11

These commits touch 6 files in the classes checked: scripts, Dockerfiles, compose files, CI workflows, deploy or backup
scripts, `package.json` and lock files, requirements files, `.gitignore` and dockerignore files.

**Not changed:**
- any Dockerfile;
- any compose file;
- `deploy.yml`, `deploy.sh`, `ci-deploy.sh`, `backup.sh` or any other deploy or backup script;
- any `package.json`, lock file, `requirements*.txt` or `pyproject.toml`.

**Changed:** the 6 files below.

| File | Change | Assessment |
|---|---|---|
| `.github/workflows/ci.yml`, `slow-tests.yml` | one new step | Copies the Poppins Bold font from the repository into the runner's font folder, then runs `fc-cache`. It downloads nothing. The font files (`Poppins-Bold.ttf`, a real TrueType font; `OFL.txt`, its licence) have been on origin since 2026-11-29 and are not changed here. |
| `.gitignore` | lines removed | Drops an ignore rule for a deleted folder, and rewords comments. |
| `studio-app/api/Dockerfile.dockerignore` | one line removed | The deleted folder `handoff-AP74`; the image gets nothing new. |
| `docs/mockups/render/shoot.sh` | new file | Takes screenshots of local HTML files with headless Chrome; it is run only by hand, with `--network none`. |
| `scripts/optimize-readme-previews.sh` | deleted | Unused (Phase 2 clean-up). |

Full diffs:

#### `.github/workflows/ci.yml` (commit b1f8e63)

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 36ccfb3..a74f7a6 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -40,6 +40,9 @@ jobs:
             || { sudo apt-get update && sudo apt-get install -y --no-install-recommends ffmpeg libcairo2-dev pkg-config; }
       - name: Install dependencies (pip is cached by requirements.txt)
         run: pip install -r requirements.txt pycairo==1.27.0
+      - name: Code engine label font (Poppins Bold, as the server image installs it; the Video 1 pixel guard needs it)
+        run: |
+          mkdir -p ~/.local/share/fonts/poppins && cp oddstudio/code_engine/fonts/* ~/.local/share/fonts/poppins/ && fc-cache -f
       - name: Unit and workflow tests (this shard, without the slow files)
         run: python tests/run_shard.py --shard ${{ matrix.shard }} --of 4 --exclude-slow
       - name: Backup, restore and housekeeping scripts (simulation)
```

#### `.github/workflows/slow-tests.yml` (commit b1f8e63)

```diff
diff --git a/.github/workflows/slow-tests.yml b/.github/workflows/slow-tests.yml
index 55d3267..4662bf4 100644
--- a/.github/workflows/slow-tests.yml
+++ b/.github/workflows/slow-tests.yml
@@ -38,5 +38,8 @@ jobs:
           sudo apt-get install -y --no-install-recommends ffmpeg libcairo2-dev pkg-config \
             || { sudo apt-get update && sudo apt-get install -y --no-install-recommends ffmpeg libcairo2-dev pkg-config; }
           pip install -r requirements.txt pycairo==1.27.0
+      - name: Code engine label font (Poppins Bold, as the server image installs it; the Video 1 pixel guard needs it)
+        run: |
+          mkdir -p ~/.local/share/fonts/poppins && cp oddstudio/code_engine/fonts/* ~/.local/share/fonts/poppins/ && fc-cache -f
       - name: Slow tests (this shard)
         run: python tests/run_shard.py --slow-only --shard ${{ matrix.shard }} --of 3
```

#### `.gitignore` (commit d964c87)

```diff
diff --git a/.gitignore b/.gitignore
index 3e62634..e4f6664 100644
--- a/.gitignore
+++ b/.gitignore
@@ -31,15 +31,13 @@ desktop.ini
 # studio-work: keep projects, assets and rendered videos; drop rebuildable cache/frames (references/ is already ignored above)
 studio-work/**/output/cache/
 studio-work/**/output/frames/
-# handoff-AP74/evidence duplicates bible/concepts/lookdev-richenv evidence
-handoff-AP74/evidence/
 
-# AP-78 toolkit build output (reproducible with: node production/cli.mjs build ...); evidence is kept in production/evidence/ap78/
+# AP-78 toolkit build output (reproducible with: node production/cli.mjs build ...); its evidence folder was removed in the 2026-12-13 clean-up
 studio-work/short-001-v2-compat-test/
-# AP-79 toolkit build outputs (reproducible with node production/cli.mjs build ...); evidence is kept in production/evidence/ap79/
+# AP-79 toolkit build outputs (reproducible with node production/cli.mjs build ...); its evidence folder was removed in the 2026-12-13 clean-up
 studio-work/short-001-v2-ap79/
 studio-work/synthetic-two-member-cast-ap79/
-# AP-82 production run output (reproducible with node production/cli.mjs produce ...); evidence is kept in production/evidence/ap82/
+# AP-82 production run output (reproducible with node production/cli.mjs produce ...); its evidence folder was removed in the 2026-12-13 clean-up
 studio-work/short-001-production/
 # AP-83 studio workspaces (SQLite database, production runs, logs): local data, never committed
 studio-work/studio/
```

#### `studio-app/api/Dockerfile.dockerignore` (commit d964c87)

```diff
diff --git a/studio-app/api/Dockerfile.dockerignore b/studio-app/api/Dockerfile.dockerignore
index d24ab23..9a6ba19 100644
--- a/studio-app/api/Dockerfile.dockerignore
+++ b/studio-app/api/Dockerfile.dockerignore
@@ -3,7 +3,6 @@
 **/.venv
 .git
 studio-work
-handoff-AP74
 studio
 studio-app/web
 **/*.mp4
```

#### `docs/mockups/render/shoot.sh` (commit f20708f)

```diff
diff --git a/docs/mockups/render/shoot.sh b/docs/mockups/render/shoot.sh
new file mode 100755
index 0000000..9a356e0
--- /dev/null
+++ b/docs/mockups/render/shoot.sh
@@ -0,0 +1,9 @@
+#!/bin/sh
+# Screenshots /work/html/*.html into /shots with headless Chrome (zenika/alpine-chrome:124, run with --network none).
+set -e
+while read -r name w h; do
+  [ -n "$name" ] || continue
+  chromium-browser --headless --no-sandbox --disable-gpu --hide-scrollbars --force-device-scale-factor=1 \
+    --window-size="$w,$h" --screenshot="/shots/$name.png" "file:///work/html/$name.html" >/dev/null 2>&1
+  echo "shot $name ${w}x${h}"
+done < /work/html/sizes.txt
```

#### `scripts/optimize-readme-previews.sh` (commit 93afe3a)

```diff
diff --git a/scripts/optimize-readme-previews.sh b/scripts/optimize-readme-previews.sh
deleted file mode 100644
index 185b56c..0000000
--- a/scripts/optimize-readme-previews.sh
+++ /dev/null
@@ -1,29 +0,0 @@
-#!/usr/bin/env bash
-set -euo pipefail
-
-# Run from any directory. Source GIFs and videos are never overwritten.
-preview_root=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
-command -v ffmpeg >/dev/null || { printf 'ffmpeg is required.\n' >&2; exit 1; }
-mkdir -p "$preview_root/assets/readme/previews"
-
-for demo in light-theme-demo dark-theme-demo style-2a-demo style-2b-demo style-3-demo style-3-community-fire style-4-cozy-station style-4-cozy-cafe; do
-  ffmpeg -hide_banner -loglevel error -y \
-    -i "$preview_root/assets/readme/$demo.gif" \
-    -filter_complex '[0:v]fps=8,scale=400:225:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=96:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle' \
-    -loop 0 "$preview_root/assets/readme/previews/$demo.gif"
-done
-
-# Use short, lightweight excerpts for the new video sources.
-for demo in style-5-japan style-5-egypt; do
-  ffmpeg -hide_banner -loglevel error -y \
-    -i "$preview_root/assets/readme/$demo.mp4" -t 10 \
-    -filter_complex '[0:v]fps=6,scale=400:225:flags=lanczos,split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle' \
-    -loop 0 "$preview_root/assets/readme/previews/$demo.gif"
-done
-
-ffmpeg -hide_banner -loglevel error -y \
-  -i "$preview_root/assets/readme/style-5-japan.mp4" -t 10 \
-  -filter_complex '[0:v]fps=6,scale=640:360:flags=lanczos,split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle' \
-  -loop 0 "$preview_root/assets/readme/previews/style-5-japan-hero.gif"
-
-printf 'Built lightweight README previews; original media unchanged.\n'
```

## 4. Search of every added line

10,222 added text lines (pictures and videos left out) were searched:

| Pattern | Hits | What they are |
|---|---|---|
| `curl` or `wget` piped to a shell | 0 | (two lines say "curl" about drawn hands) |
| base64 decoding (`base64 -d`, `b64decode`, `atob`, `Buffer.from(…, 'base64')`) | 0 | |
| `eval(`, `exec(`, `new Function(`, `child_process`, `os.system`, `subprocess` | 0 | |
| new network calls (`requests`, `httpx`, `urllib`, `aiohttp`, `http.client`, sockets, `fetch(`, `boto3`, `smtplib`) | 0 | one hit is the word "socket" in the plan text |
| environment-variable reads | 10 | `ODD_IMAGE_RUN_CEILING_USD`, `ODD_IMAGE_DAILY_CEILING_USD`, `ODD_IMAGE_RECORDS_DIR` (image cost guard: limits and a records folder; `image_guard.py` imports no HTTP library and makes no calls); `DATABASE_URL` in a test (a temporary SQLite file); `ODD_SLOW_TESTS` and `GITHUB_ACTIONS` in a test |
| outbound URLs | 11 | the SVG namespace in the mockup sample pictures; `example.com` lines in a parser test fixture (to check that links in pasted text are dropped); the OpenAI pricing page as a written source note in `image_guard.py` (text, not fetched) |

No secret, key or token was found in the added lines, and none was printed for this audit.

## 5. Would the push deploy

- `CI` (`ci.yml`) runs on every push to `main`, with no path filter.
- `Deploy` (`deploy.yml`) runs when CI on `main` completes. Its job runs when CI succeeded for a push event, and
  "Decide whether to deploy" always says go: it has **no path filter**.
- The server side (`ci-deploy.sh`) refuses a commit that is not on origin/main and skips a tree that is already
  deployed. Otherwise it runs `deploy.sh`, which:
  1. makes a backup first, and stops when the backup fails;
  2. builds the images;
  3. starts them. **The API applies the database migrations when it starts.**
  4. checks health, and on a failed check restarts the previous release. A rollback does not undo migrations that
     already ran.
- The newest commit that touches `studio-app/` is `0c72818` (M4a). These commits change 81 files under `studio-app/`.
- **So yes: a push deploys, and production would run migrations 0027, 0028, 0029, 0030 and 0031** on a database that
  should be at 0022, and the M4a screens would go live. A docs-only last commit does not prevent this: Deploy always
  deploys the newest commit that passed CI, which carries every earlier change.

## 6. Migration chain

Checked on the committed tree:
- One head: `0031`. No branch points.
- Chain: `0001 … 0022 → 0027 → 0028 → 0029 → 0030 → 0031`. The numbers 0023 to 0026 are left free on purpose (Gate 0,
  option B).
- `tests/test_migrations.py` and the Gate 0 PostgreSQL 16 scratch tests passed: 0022 → 0029 earlier, and 0029 → 0031 for
  M4a. Both are recorded in `docs/production-dashboard-plan.md`, section 10.

## Appendix: files of each commit (A added, M modified, D deleted)

#### `b1f8e63` test: Video 1 pixel guard (768 frames, hand-keyed + JSON), and restore Video 1's proud_pose hands

```
M	.github/workflows/ci.yml
M	.github/workflows/slow-tests.yml
M	studio-app/api/oddstudio/code_engine/actions.py
A	studio-app/api/tests/fixtures/video1_frames.json
M	studio-app/api/tests/slow_tests.txt
A	studio-app/api/tests/test_video1_pixels.py
```

#### `68143df` code engine: talk action (silent talking loop for Explainers)

```
M	studio-app/api/oddstudio/code_engine/actions.py
M	studio-app/api/oddstudio/code_engine/actions_everyday.py
M	studio-app/api/oddstudio/code_engine/compiler.py
M	studio-app/api/tests/test_code_engine_everyday.py
```

#### `1fa219e` docs: STYLE-LOCK hands match the master (open hook hands); code-vector upgrade plan with the owner's decisions of 2026-12-10

```
A	docs/CODE-VECTOR-UPGRADE-PLAN.md
M	docs/STYLE-LOCK.md
```

#### `e4963b1` style lock: stickman fixed.hands = open black C-hook hands, as the master draws them (data only; lock test updated)

```
M	studio-app/api/oddstudio/code_engine/style_locks/stickman.json
M	studio-app/api/tests/test_style_lock.py
```

#### `8f5e874` code engine: per-body measurement table (shoulder, standing hand rest, head scale); classic row = Video 1's numbers

```
M	studio-app/api/oddstudio/code_engine/actions.py
M	studio-app/api/oddstudio/code_engine/characters.py
A	studio-app/api/tests/test_body_geometry.py
```

#### `acd3ba8` code engine: line-body pose fixes - think, cry, eat and drink aim at the drawn head (offsets scale with the head), think props the chin on a closed hand

```
M	studio-app/api/oddstudio/code_engine/actions_everyday.py
M	studio-app/api/tests/test_body_geometry.py
```

#### `1d3a12b` heads: face moments the 8 heads cannot show are drawn in code over the head (closed eyes and blinks, tears, an open talking/chewing mouth)

```
M	studio-app/api/oddstudio/code_engine/heads.py
M	studio-app/api/tests/test_heads.py
```

#### `268460c` code engine: speech bubbles - a step's "say" (1-8 words) shows in a bubble with a tail at the speaker while the step runs

```
M	studio-app/api/oddstudio/code_engine/compiler.py
M	studio-app/api/oddstudio/code_engine/explainer.py
A	studio-app/api/oddstudio/code_engine/overlays.py
M	studio-app/api/oddstudio/code_engine/scene.py
A	studio-app/api/tests/test_overlays.py
```

#### `ccf8100` code engine: per-beat timestamp label - a beat's "label" ("DAY 2", or per panel {"top": "MON 6:02 PM"}) changes the panel pill from that beat on

```
M	studio-app/api/oddstudio/code_engine/compiler.py
M	studio-app/api/oddstudio/code_engine/explainer.py
M	studio-app/api/oddstudio/code_engine/scene.py
M	studio-app/api/tests/test_overlays.py
```

#### `43d6cc1` code engine: caption bar between stacked panels - layout "bars": [{"after": <panel id>, "text": "6 MONTHS LATER"}]

```
M	studio-app/api/oddstudio/code_engine/compiler.py
M	studio-app/api/oddstudio/code_engine/explainer.py
M	studio-app/api/oddstudio/code_engine/scene.py
M	studio-app/api/tests/test_overlays.py
```

#### `b0fa2f8` code engine: lit night sets - lighting pass (navy grade, lamp cones, window glow, rim light, floor reflection) as registry data; office_night and bedroom_night

```
A	studio-app/api/oddstudio/code_engine/lighting.py
M	studio-app/api/oddstudio/code_engine/scene.py
M	studio-app/api/oddstudio/code_engine/sets.py
A	studio-app/api/tests/test_lit_sets.py
```

#### `53ccefa` docs: lit night sets note (proposed, not approved)

```
A	docs/LIT-NIGHT-SETS.md
```

#### `7703c3b` image guard: per-run and daily ceilings, estimate first, approve flag and JSONL records for OpenAI image calls (no calls made)

```
A	studio-app/api/oddstudio/image_guard.py
A	studio-app/api/tests/test_image_guard.py
```

#### `617f4c9` layered assets: Planner layer plan (13 layers, prompts as data, free cost table) and plan doc - not approved, nothing generated

```
A	docs/LAYERED-ASSET-PLAN.md
A	studio-app/api/oddstudio/code_engine/layered/__init__.py
A	studio-app/api/oddstudio/code_engine/layered/plan.py
A	studio-app/api/oddstudio/code_engine/layered/planner.plan.json
```

#### `92d6242` docs: gpt-image-2 shutdown date (Feb 10, 2027) and named replacements

```
M	docs/LAYERED-ASSET-PLAN.md
```

#### `ee4161d` docs: voiced from-video plan note v2

```
A	docs/voiced-from-video-plan-v2.md
```

#### `7605d2e` voiced: from-video shot list intake (migration 0027, parser, API, tests)

```
A	studio-app/api/migrations/versions/0027_from_video.py
A	studio-app/api/oddstudio/from_video.py
A	studio-app/api/oddstudio/from_video_routes.py
M	studio-app/api/oddstudio/main.py
M	studio-app/api/oddstudio/models.py
A	studio-app/api/tests/fixtures/voiced/README.md
A	studio-app/api/tests/fixtures/voiced/sample-headings.txt
A	studio-app/api/tests/fixtures/voiced/sample-labelled-fences.txt
A	studio-app/api/tests/fixtures/voiced/sample-messy.txt
A	studio-app/api/tests/fixtures/voiced/sample-next-batch.txt
A	studio-app/api/tests/fixtures/voiced/sample-table.txt
A	studio-app/api/tests/test_from_video.py
```

#### `d8454f5` voiced: from-video screens (shot list, shot card, references, archive)

```
A	studio-app/web/app/(studio)/archive/page.tsx
M	studio-app/web/app/(studio)/page.tsx
A	studio-app/web/app/(studio)/voiced/from-video/[id]/page.tsx
A	studio-app/web/app/(studio)/voiced/from-video/[id]/refs/page.tsx
A	studio-app/web/app/(studio)/voiced/from-video/[id]/shot/[n]/page.tsx
A	studio-app/web/app/(studio)/voiced/from-video/page.tsx
A	studio-app/web/components/FromVideo.tsx
M	studio-app/web/components/Shell.tsx
A	studio-app/web/lib/fromVideo.test.ts
A	studio-app/web/lib/fromVideo.ts
M	studio-app/web/lib/home.ts
```

#### `8595a54` docs: CLAUDE.md status for voiced from-video

```
M	CLAUDE.md
```

#### `6fa030d` docs: clean-up audit 2026-12-13 (read-only, nothing moved)

```
A	docs/cleanup-audit-2026-12-13.md
```

#### `e378ec2` docs: CLAUDE.md waiting items (clean-up audit, flow doc)

```
M	CLAUDE.md
```

#### `e920755` chore: move unused files to _to_delete

```
D	HANDOFF.md
D	NEXT_STEPS.md
D	PROGRESS_LOG.md
D	PROJECT_STATUS.md
A	_to_delete/HANDOFF.md
A	_to_delete/NEXT_STEPS.md
A	_to_delete/PROGRESS_LOG.md
A	_to_delete/PROJECT_STATUS.md
A	_to_delete/bible/concepts/_archive-retired-femi/A-inkblock-femi-sheet.png
A	_to_delete/bible/concepts/_archive-retired-femi/A-inkblock-scene-doom-tint.png
A	_to_delete/bible/concepts/_archive-retired-femi/A-inkblock-scene.png
A	_to_delete/bible/concepts/_archive-retired-femi/B-level-cel.png
A	_to_delete/bible/concepts/_archive-retired-femi/B-level-flat.png
A	_to_delete/bible/concepts/_archive-retired-femi/B-level-lit.png
A	_to_delete/bible/concepts/_archive-retired-femi/B-levels-flat-vs-lit.png
A	_to_delete/bible/concepts/_archive-retired-femi/B-modernpop25d-femi-sheet.png
A	_to_delete/bible/concepts/_archive-retired-femi/B-modernpop25d-scene.png
A	_to_delete/bible/concepts/_archive-retired-femi/C-thinlimb-femi-sheet.png
A	_to_delete/bible/concepts/_archive-retired-femi/C-thinlimb-scene.png
A	_to_delete/bible/concepts/_archive-retired-femi/COMPARE_A_vs_B.png
A	_to_delete/bible/concepts/_archive-retired-femi/README.md
A	_to_delete/bible/concepts/_archive-retired-femi/codex-plate-test/femi-flat-on-codex-plate.png
A	_to_delete/bible/concepts/_archive-retired-femi/spike-layered-depth-frames.png
A	_to_delete/bible/concepts/_archive-retired-femi/svg/A-inkblock-femi-sheet.svg
A	_to_delete/bible/concepts/_archive-retired-femi/svg/A-inkblock-scene-doom-tint.svg
A	_to_delete/bible/concepts/_archive-retired-femi/svg/A-inkblock-scene.svg
A	_to_delete/bible/concepts/_archive-retired-femi/svg/B-level-cel.svg
A	_to_delete/bible/concepts/_archive-retired-femi/svg/B-level-flat.svg
A	_to_delete/bible/concepts/_archive-retired-femi/svg/B-level-lit.svg
A	_to_delete/bible/concepts/_archive-retired-femi/svg/B-modernpop25d-femi-sheet.svg
A	_to_delete/bible/concepts/_archive-retired-femi/svg/B-modernpop25d-scene.svg
A	_to_delete/bible/concepts/_archive-retired-femi/svg/C-thinlimb-femi-sheet.svg
A	_to_delete/bible/concepts/_archive-retired-femi/svg/C-thinlimb-scene.svg
A	_to_delete/bible/concepts/codex-plate-test/README.md
A	_to_delete/bible/concepts/codex-plate-test/codex-final-message.md
A	_to_delete/bible/concepts/codex-plate-test/codex-plate-B-livingroom.png
A	_to_delete/bible/concepts/codex-plate-test/input-layout-reference-empty.png
A	_to_delete/bible/concepts/technical-tests/A-inkblock-character-sheet.png
A	_to_delete/bible/concepts/technical-tests/A-inkblock-scene-doom-tint.png
A	_to_delete/bible/concepts/technical-tests/A-inkblock-scene.png
A	_to_delete/bible/concepts/technical-tests/B-level-cel.png
A	_to_delete/bible/concepts/technical-tests/B-level-flat.png
A	_to_delete/bible/concepts/technical-tests/B-level-lit.png
A	_to_delete/bible/concepts/technical-tests/B-levels-flat-vs-lit.png
A	_to_delete/bible/concepts/technical-tests/B-modernpop25d-character-sheet.png
A	_to_delete/bible/concepts/technical-tests/B-modernpop25d-scene.png
A	_to_delete/bible/concepts/technical-tests/C-thinlimb-character-sheet.png
A	_to_delete/bible/concepts/technical-tests/C-thinlimb-scene.png
A	_to_delete/bible/concepts/technical-tests/COMPARE_A_vs_B.png
A	_to_delete/bible/concepts/technical-tests/codex-plate-test/placeholder-flat-on-codex-plate.png
A	_to_delete/bible/concepts/technical-tests/spike-layered-depth-frames.png
A	_to_delete/bible/concepts/technical-tests/svg/A-inkblock-character-sheet.svg
A	_to_delete/bible/concepts/technical-tests/svg/A-inkblock-scene-doom-tint.svg
A	_to_delete/bible/concepts/technical-tests/svg/A-inkblock-scene.svg
A	_to_delete/bible/concepts/technical-tests/svg/B-level-cel.svg
A	_to_delete/bible/concepts/technical-tests/svg/B-level-flat.svg
A	_to_delete/bible/concepts/technical-tests/svg/B-level-lit.svg
A	_to_delete/bible/concepts/technical-tests/svg/B-modernpop25d-character-sheet.svg
A	_to_delete/bible/concepts/technical-tests/svg/B-modernpop25d-scene.svg
A	_to_delete/bible/concepts/technical-tests/svg/C-thinlimb-character-sheet.svg
A	_to_delete/bible/concepts/technical-tests/svg/C-thinlimb-scene.svg
A	_to_delete/docs/AI_HANDOFF.md
A	_to_delete/docs/BLENDER-DIRECTOR.md
A	_to_delete/docs/GARAGE_STORAGE_ARCHITECTURE.md
A	_to_delete/docs/ai-handoff-latest.md
A	_to_delete/docs/blender-wan-kit-pipeline-lessons.md
A	_to_delete/docs/oddly-relatable/RIVET-STYLE-GUIDE.md
A	_to_delete/handoff-AP74/START_HERE.md
A	_to_delete/handoff-AP74/assets/canon/lookdev-scene-01.png
A	_to_delete/handoff-AP74/assets/character/candidate-04_corrected-v3.png
A	_to_delete/handoff-AP74/assets/character/character-01_master-v3_cutout_test.png
A	_to_delete/handoff-AP74/assets/character/character-01_pose-03-shocked_skin-only_test.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/README.md
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_01-neutral.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_02-worried-phone.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_03-shocked-frozen.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_04-laughing.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_05-pleading.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_06-deadpan-arms-crossed.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/contact-sheet-extracted-poses.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/manifest.json
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_01-neutral.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_02-worried-phone.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_03-shocked-frozen.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_04-laughing.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_05-pleading.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_06-deadpan-arms-crossed.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/contact-sheet-extracted-poses.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/manifest.json
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_01-neutral.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_02-worried-phone.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_03-shocked-frozen.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_04-laughing.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_05-pleading.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_06-deadpan-arms-crossed.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/contact-sheet-extracted-poses.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/manifest.json
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_01-neutral.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_02-worried-phone.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_03-shocked-frozen.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_04-laughing.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_05-pleading.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_06-deadpan-arms-crossed.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/contact-sheet-extracted-poses.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/manifest.json
A	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_01-neutral.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_02-worried-phone.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_03-shocked-frozen.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_04-laughing.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_05-pleading.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_06-deadpan-arms-crossed.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/contact-sheet-extracted-poses.png
A	_to_delete/handoff-AP74/assets/character/extracted-poses/manifest.json
A	_to_delete/handoff-AP74/assets/character/lookdev-character-test-02.png
A	_to_delete/handoff-AP74/assets/character/review-sheet-v3.png
A	_to_delete/handoff-AP74/assets/environment/lookdev-room-empty-03.png
A	_to_delete/handoff-AP74/assets/environment/production-candidate-05-environment-master.png
A	_to_delete/handoff-AP74/docs/ASSET_MANAGEMENT.md
A	_to_delete/handoff-AP74/docs/ASSET_REGISTER.md
A	_to_delete/handoff-AP74/docs/POSE_LIBRARY_ASSESSMENT.md
A	_to_delete/handoff-AP74/records/DECISIONS.md
A	_to_delete/handoff-AP74/records/HANDOFF.md
A	_to_delete/handoff-AP74/records/NEXT_STEPS.md
A	_to_delete/handoff-AP74/records/PROGRESS_LOG.md
A	_to_delete/handoff-AP74/records/PROJECT_STATUS.md
A	_to_delete/handoff-AP74/scripts/ap72-build-vertical.cjs
A	_to_delete/handoff-AP74/scripts/ap72-compare.cjs
A	_to_delete/handoff-AP74/scripts/ap72-cutout.cjs
A	_to_delete/handoff-AP74/scripts/ap74-build-shot2.cjs
A	_to_delete/handoff-AP74/scripts/ap74-compare.cjs
A	_to_delete/handoff-AP74/scripts/ap74-pose03-skin.cjs
A	_to_delete/handoff-AP74/scripts/ap74-render-compare.cjs
A	_to_delete/handoff-AP74/scripts/correct-candidate04.cjs
A	_to_delete/handoff-AP74/scripts/poc-build-vertical.cjs
A	_to_delete/handoff-AP74/videos/AP-60_original-8s.mp4
A	_to_delete/handoff-AP74/videos/AP-72_v3-8s.mp4
A	_to_delete/handoff-AP74/videos/AP-74_pose03-shot2-2s.mp4
A	_to_delete/production/evidence/ap78/short-001-v2-compat-preview.mp4
A	_to_delete/production/evidence/ap78/short-001-v2-layout-report.json
A	_to_delete/production/evidence/ap78/short-001-v2-motion-frames.png
A	_to_delete/production/evidence/ap78/short-001-v2-render-summary.json
A	_to_delete/production/evidence/ap78/short-001-v2-storyboard.png
A	_to_delete/production/evidence/ap79/render-summary.json
A	_to_delete/production/evidence/ap79/short-001-ap78-vs-ap79.png
A	_to_delete/production/evidence/ap79/short-001-ap79-layout-report.json
A	_to_delete/production/evidence/ap79/short-001-ap79-storyboard.png
A	_to_delete/production/evidence/ap79/short-001-ap79-technical-preview.mp4
A	_to_delete/production/evidence/ap79/synthetic-two-member-layout-report.json
A	_to_delete/production/evidence/ap79/synthetic-two-member-technical-preview.mp4
A	_to_delete/production/evidence/ap79/synthetic-two-member-transitions-camera.png
A	_to_delete/production/evidence/ap82/short-001-production-manifest.json
A	_to_delete/production/evidence/ap82/short-001-production-run.json
A	_to_delete/production/evidence/ap82/short-001-qa-report.json
A	_to_delete/production/evidence/ap85/regression-baseline.json
A	_to_delete/production/evidence/ap85/review/A1-annotated.png
A	_to_delete/production/evidence/ap85/review/A1-clean.png
A	_to_delete/production/evidence/ap85/review/A2-annotated.png
A	_to_delete/production/evidence/ap85/review/A2-clean.png
A	_to_delete/production/evidence/ap85/review/A3a-annotated.png
A	_to_delete/production/evidence/ap85/review/A3a-clean.png
A	_to_delete/production/evidence/ap85/review/A3b-annotated.png
A	_to_delete/production/evidence/ap85/review/A3b-clean.png
A	_to_delete/production/evidence/ap85/review/A4-annotated.png
A	_to_delete/production/evidence/ap85/review/A4-clean.png
A	_to_delete/production/evidence/ap85/review/README.md
A	_to_delete/production/evidence/ap85/review/fingerprint-frames.mjs
A	_to_delete/production/evidence/ap85/review/generate-review-sheets.mjs
A	_to_delete/production/evidence/ap85/review/manifest.json
A	_to_delete/production/evidence/ap85/review/unchanged-check.json
A	_to_delete/production/evidence/ap85/shadow-correction/A4-annotated.png
A	_to_delete/production/evidence/ap85/shadow-correction/A4-clean.png
A	_to_delete/production/evidence/ap85/shadow-correction/A4-shadow-before-after.png
A	_to_delete/production/evidence/ap85/shadow-correction/README.md
A	_to_delete/production/evidence/ap85/shadow-correction/compare-shadows.mjs
A	_to_delete/production/evidence/ap85/shadow-correction/difference.json
A	_to_delete/production/evidence/ap85/shadow-correction/manifest.json
A	_to_delete/studio-app/docs/3D-RIG.md
A	_to_delete/studio-app/docs/GPU-INFRASTRUCTURE.md
A	_to_delete/studio-app/docs/MOTION-COMPARISON.md
D	bible/concepts/_archive-retired-femi/A-inkblock-femi-sheet.png
D	bible/concepts/_archive-retired-femi/A-inkblock-scene-doom-tint.png
D	bible/concepts/_archive-retired-femi/A-inkblock-scene.png
D	bible/concepts/_archive-retired-femi/B-level-cel.png
D	bible/concepts/_archive-retired-femi/B-level-flat.png
D	bible/concepts/_archive-retired-femi/B-level-lit.png
D	bible/concepts/_archive-retired-femi/B-levels-flat-vs-lit.png
D	bible/concepts/_archive-retired-femi/B-modernpop25d-femi-sheet.png
D	bible/concepts/_archive-retired-femi/B-modernpop25d-scene.png
D	bible/concepts/_archive-retired-femi/C-thinlimb-femi-sheet.png
D	bible/concepts/_archive-retired-femi/C-thinlimb-scene.png
D	bible/concepts/_archive-retired-femi/COMPARE_A_vs_B.png
D	bible/concepts/_archive-retired-femi/README.md
D	bible/concepts/_archive-retired-femi/codex-plate-test/femi-flat-on-codex-plate.png
D	bible/concepts/_archive-retired-femi/spike-layered-depth-frames.png
D	bible/concepts/_archive-retired-femi/svg/A-inkblock-femi-sheet.svg
D	bible/concepts/_archive-retired-femi/svg/A-inkblock-scene-doom-tint.svg
D	bible/concepts/_archive-retired-femi/svg/A-inkblock-scene.svg
D	bible/concepts/_archive-retired-femi/svg/B-level-cel.svg
D	bible/concepts/_archive-retired-femi/svg/B-level-flat.svg
D	bible/concepts/_archive-retired-femi/svg/B-level-lit.svg
D	bible/concepts/_archive-retired-femi/svg/B-modernpop25d-femi-sheet.svg
D	bible/concepts/_archive-retired-femi/svg/B-modernpop25d-scene.svg
D	bible/concepts/_archive-retired-femi/svg/C-thinlimb-femi-sheet.svg
D	bible/concepts/_archive-retired-femi/svg/C-thinlimb-scene.svg
D	bible/concepts/codex-plate-test/README.md
D	bible/concepts/codex-plate-test/codex-final-message.md
D	bible/concepts/codex-plate-test/codex-plate-B-livingroom.png
D	bible/concepts/codex-plate-test/input-layout-reference-empty.png
D	bible/concepts/technical-tests/A-inkblock-character-sheet.png
D	bible/concepts/technical-tests/A-inkblock-scene-doom-tint.png
D	bible/concepts/technical-tests/A-inkblock-scene.png
D	bible/concepts/technical-tests/B-level-cel.png
D	bible/concepts/technical-tests/B-level-flat.png
D	bible/concepts/technical-tests/B-level-lit.png
D	bible/concepts/technical-tests/B-levels-flat-vs-lit.png
D	bible/concepts/technical-tests/B-modernpop25d-character-sheet.png
D	bible/concepts/technical-tests/B-modernpop25d-scene.png
D	bible/concepts/technical-tests/C-thinlimb-character-sheet.png
D	bible/concepts/technical-tests/C-thinlimb-scene.png
D	bible/concepts/technical-tests/COMPARE_A_vs_B.png
D	bible/concepts/technical-tests/codex-plate-test/placeholder-flat-on-codex-plate.png
D	bible/concepts/technical-tests/spike-layered-depth-frames.png
D	bible/concepts/technical-tests/svg/A-inkblock-character-sheet.svg
D	bible/concepts/technical-tests/svg/A-inkblock-scene-doom-tint.svg
D	bible/concepts/technical-tests/svg/A-inkblock-scene.svg
D	bible/concepts/technical-tests/svg/B-level-cel.svg
D	bible/concepts/technical-tests/svg/B-level-flat.svg
D	bible/concepts/technical-tests/svg/B-level-lit.svg
D	bible/concepts/technical-tests/svg/B-modernpop25d-character-sheet.svg
D	bible/concepts/technical-tests/svg/B-modernpop25d-scene.svg
D	bible/concepts/technical-tests/svg/C-thinlimb-character-sheet.svg
D	bible/concepts/technical-tests/svg/C-thinlimb-scene.svg
D	docs/AI_HANDOFF.md
D	docs/BLENDER-DIRECTOR.md
D	docs/GARAGE_STORAGE_ARCHITECTURE.md
D	docs/ai-handoff-latest.md
D	docs/blender-wan-kit-pipeline-lessons.md
D	docs/oddly-relatable/RIVET-STYLE-GUIDE.md
D	handoff-AP74/START_HERE.md
D	handoff-AP74/assets/canon/lookdev-scene-01.png
D	handoff-AP74/assets/character/candidate-04_corrected-v3.png
D	handoff-AP74/assets/character/character-01_master-v3_cutout_test.png
D	handoff-AP74/assets/character/character-01_pose-03-shocked_skin-only_test.png
D	handoff-AP74/assets/character/extracted-poses/README.md
D	handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_01-neutral.png
D	handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_02-worried-phone.png
D	handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_03-shocked-frozen.png
D	handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_04-laughing.png
D	handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_05-pleading.png
D	handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_06-deadpan-arms-crossed.png
D	handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/contact-sheet-extracted-poses.png
D	handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/manifest.json
D	handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_01-neutral.png
D	handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_02-worried-phone.png
D	handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_03-shocked-frozen.png
D	handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_04-laughing.png
D	handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_05-pleading.png
D	handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_06-deadpan-arms-crossed.png
D	handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/contact-sheet-extracted-poses.png
D	handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/manifest.json
D	handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_01-neutral.png
D	handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_02-worried-phone.png
D	handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_03-shocked-frozen.png
D	handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_04-laughing.png
D	handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_05-pleading.png
D	handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_06-deadpan-arms-crossed.png
D	handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/contact-sheet-extracted-poses.png
D	handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/manifest.json
D	handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_01-neutral.png
D	handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_02-worried-phone.png
D	handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_03-shocked-frozen.png
D	handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_04-laughing.png
D	handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_05-pleading.png
D	handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_06-deadpan-arms-crossed.png
D	handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/contact-sheet-extracted-poses.png
D	handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/manifest.json
D	handoff-AP74/assets/character/extracted-poses/canonical-character-01_01-neutral.png
D	handoff-AP74/assets/character/extracted-poses/canonical-character-01_02-worried-phone.png
D	handoff-AP74/assets/character/extracted-poses/canonical-character-01_03-shocked-frozen.png
D	handoff-AP74/assets/character/extracted-poses/canonical-character-01_04-laughing.png
D	handoff-AP74/assets/character/extracted-poses/canonical-character-01_05-pleading.png
D	handoff-AP74/assets/character/extracted-poses/canonical-character-01_06-deadpan-arms-crossed.png
D	handoff-AP74/assets/character/extracted-poses/contact-sheet-extracted-poses.png
D	handoff-AP74/assets/character/extracted-poses/manifest.json
D	handoff-AP74/assets/character/lookdev-character-test-02.png
D	handoff-AP74/assets/character/review-sheet-v3.png
D	handoff-AP74/assets/environment/lookdev-room-empty-03.png
D	handoff-AP74/assets/environment/production-candidate-05-environment-master.png
D	handoff-AP74/docs/ASSET_MANAGEMENT.md
D	handoff-AP74/docs/ASSET_REGISTER.md
D	handoff-AP74/docs/POSE_LIBRARY_ASSESSMENT.md
D	handoff-AP74/records/DECISIONS.md
D	handoff-AP74/records/HANDOFF.md
D	handoff-AP74/records/NEXT_STEPS.md
D	handoff-AP74/records/PROGRESS_LOG.md
D	handoff-AP74/records/PROJECT_STATUS.md
D	handoff-AP74/scripts/ap72-build-vertical.cjs
D	handoff-AP74/scripts/ap72-compare.cjs
D	handoff-AP74/scripts/ap72-cutout.cjs
D	handoff-AP74/scripts/ap74-build-shot2.cjs
D	handoff-AP74/scripts/ap74-compare.cjs
D	handoff-AP74/scripts/ap74-pose03-skin.cjs
D	handoff-AP74/scripts/ap74-render-compare.cjs
D	handoff-AP74/scripts/correct-candidate04.cjs
D	handoff-AP74/scripts/poc-build-vertical.cjs
D	handoff-AP74/videos/AP-60_original-8s.mp4
D	handoff-AP74/videos/AP-72_v3-8s.mp4
D	handoff-AP74/videos/AP-74_pose03-shot2-2s.mp4
D	production/evidence/ap78/short-001-v2-compat-preview.mp4
D	production/evidence/ap78/short-001-v2-layout-report.json
D	production/evidence/ap78/short-001-v2-motion-frames.png
D	production/evidence/ap78/short-001-v2-render-summary.json
D	production/evidence/ap78/short-001-v2-storyboard.png
D	production/evidence/ap79/render-summary.json
D	production/evidence/ap79/short-001-ap78-vs-ap79.png
D	production/evidence/ap79/short-001-ap79-layout-report.json
D	production/evidence/ap79/short-001-ap79-storyboard.png
D	production/evidence/ap79/short-001-ap79-technical-preview.mp4
D	production/evidence/ap79/synthetic-two-member-layout-report.json
D	production/evidence/ap79/synthetic-two-member-technical-preview.mp4
D	production/evidence/ap79/synthetic-two-member-transitions-camera.png
D	production/evidence/ap82/short-001-production-manifest.json
D	production/evidence/ap82/short-001-production-run.json
D	production/evidence/ap82/short-001-qa-report.json
D	production/evidence/ap85/regression-baseline.json
D	production/evidence/ap85/review/A1-annotated.png
D	production/evidence/ap85/review/A1-clean.png
D	production/evidence/ap85/review/A2-annotated.png
D	production/evidence/ap85/review/A2-clean.png
D	production/evidence/ap85/review/A3a-annotated.png
D	production/evidence/ap85/review/A3a-clean.png
D	production/evidence/ap85/review/A3b-annotated.png
D	production/evidence/ap85/review/A3b-clean.png
D	production/evidence/ap85/review/A4-annotated.png
D	production/evidence/ap85/review/A4-clean.png
D	production/evidence/ap85/review/README.md
D	production/evidence/ap85/review/fingerprint-frames.mjs
D	production/evidence/ap85/review/generate-review-sheets.mjs
D	production/evidence/ap85/review/manifest.json
D	production/evidence/ap85/review/unchanged-check.json
D	production/evidence/ap85/shadow-correction/A4-annotated.png
D	production/evidence/ap85/shadow-correction/A4-clean.png
D	production/evidence/ap85/shadow-correction/A4-shadow-before-after.png
D	production/evidence/ap85/shadow-correction/README.md
D	production/evidence/ap85/shadow-correction/compare-shadows.mjs
D	production/evidence/ap85/shadow-correction/difference.json
D	production/evidence/ap85/shadow-correction/manifest.json
D	studio-app/docs/3D-RIG.md
D	studio-app/docs/GPU-INFRASTRUCTURE.md
D	studio-app/docs/MOTION-COMPARISON.md
```

#### `f20708f` docs: flow-style dashboard plan, UX standard v2 proposal, sample-data mockups

```
M	CLAUDE.md
A	docs/UX-STANDARD-v2.md
A	docs/dashboard-flow-style-plan.md
A	docs/mockups/README.md
A	docs/mockups/flow-characters.png
A	docs/mockups/flow-home.png
A	docs/mockups/flow-project-mobile.png
A	docs/mockups/flow-project-shots.png
A	docs/mockups/flow-scenes.png
A	docs/mockups/fv-archive.png
A	docs/mockups/fv-home.png
A	docs/mockups/fv-index.png
A	docs/mockups/fv-project-mobile.png
A	docs/mockups/fv-project-paste.png
A	docs/mockups/fv-project.png
A	docs/mockups/fv-refs.png
A	docs/mockups/fv-shot-mobile.png
A	docs/mockups/fv-shot.png
A	docs/mockups/render/build.mjs
A	docs/mockups/render/fixtures.mjs
A	docs/mockups/render/flow/FlowCharacters.tsx
A	docs/mockups/render/flow/FlowFrame.tsx
A	docs/mockups/render/flow/FlowHome.tsx
A	docs/mockups/render/flow/FlowProject.tsx
A	docs/mockups/render/flow/FlowScenes.tsx
A	docs/mockups/render/mockup.css
A	docs/mockups/render/pages.mjs
A	docs/mockups/render/shoot.sh
A	docs/mockups/render/stubs/hooks.js
A	docs/mockups/render/stubs/link.js
A	docs/mockups/render/stubs/navigation.js
```

#### `bb645f9` chore: move group 4 kit scratch to _to_delete

```
A	_to_delete/studio-work/phase0-b1-example/narration.m4a
A	_to_delete/studio-work/phase0-b1-example/output/approval.json
A	_to_delete/studio-work/phase0-b1-example/output/checkpoint.json
A	_to_delete/studio-work/phase0-b1-example/output/film-contact-sheet.png
A	_to_delete/studio-work/phase0-b1-example/output/film-report.json
A	_to_delete/studio-work/phase0-b1-example/output/film.mp4
A	_to_delete/studio-work/phase0-b1-example/output/film.srt
A	_to_delete/studio-work/phase0-b1-example/output/film.vtt
A	_to_delete/studio-work/phase0-b1-example/output/preview-contact-sheet.png
A	_to_delete/studio-work/phase0-b1-example/output/preview-report.json
A	_to_delete/studio-work/phase0-b1-example/output/preview.mp4
A	_to_delete/studio-work/phase0-b1-example/output/preview.srt
A	_to_delete/studio-work/phase0-b1-example/output/preview.vtt
A	_to_delete/studio-work/phase0-b1-example/project.json
A	_to_delete/studio-work/poc-vertical-canonical/assets/plate.png
A	_to_delete/studio-work/poc-vertical-canonical/assets/pose-02-worried-phone.png
A	_to_delete/studio-work/poc-vertical-canonical/assets/pose-03-shocked-frozen.png
A	_to_delete/studio-work/poc-vertical-canonical/assets/pose-05-pleading.png
A	_to_delete/studio-work/poc-vertical-canonical/assets/pose-06-deadpan-arms-crossed.png
A	_to_delete/studio-work/poc-vertical-canonical/assets/shadow.png
A	_to_delete/studio-work/poc-vertical-canonical/output/checkpoint.json
A	_to_delete/studio-work/poc-vertical-canonical/output/preview-contact-sheet.png
A	_to_delete/studio-work/poc-vertical-canonical/output/preview-report.json
A	_to_delete/studio-work/poc-vertical-canonical/output/preview.mp4
A	_to_delete/studio-work/poc-vertical-canonical/output/preview.srt
A	_to_delete/studio-work/poc-vertical-canonical/output/preview.vtt
A	_to_delete/studio-work/poc-vertical-canonical/project.json
A	_to_delete/studio-work/poc-vertical-canonical/silent.wav
A	_to_delete/studio-work/poc-vertical-pose03-ap74/assets/character-01_pose-03-shocked_skin-only_test.png
A	_to_delete/studio-work/poc-vertical-pose03-ap74/assets/plate.png
A	_to_delete/studio-work/poc-vertical-pose03-ap74/assets/shadow.png
A	_to_delete/studio-work/poc-vertical-pose03-ap74/output/checkpoint.json
A	_to_delete/studio-work/poc-vertical-pose03-ap74/output/preview-contact-sheet.png
A	_to_delete/studio-work/poc-vertical-pose03-ap74/output/preview-report.json
A	_to_delete/studio-work/poc-vertical-pose03-ap74/output/preview.mp4
A	_to_delete/studio-work/poc-vertical-pose03-ap74/output/preview.srt
A	_to_delete/studio-work/poc-vertical-pose03-ap74/output/preview.vtt
A	_to_delete/studio-work/poc-vertical-pose03-ap74/project.json
A	_to_delete/studio-work/poc-vertical-pose03-ap74/silent.wav
A	_to_delete/studio-work/poc-vertical-v3-ap72/assets/character-01_master-v3_cutout_test.png
A	_to_delete/studio-work/poc-vertical-v3-ap72/assets/plate.png
A	_to_delete/studio-work/poc-vertical-v3-ap72/assets/shadow.png
A	_to_delete/studio-work/poc-vertical-v3-ap72/output/checkpoint.json
A	_to_delete/studio-work/poc-vertical-v3-ap72/output/preview-contact-sheet.png
A	_to_delete/studio-work/poc-vertical-v3-ap72/output/preview-report.json
A	_to_delete/studio-work/poc-vertical-v3-ap72/output/preview.mp4
A	_to_delete/studio-work/poc-vertical-v3-ap72/output/preview.srt
A	_to_delete/studio-work/poc-vertical-v3-ap72/output/preview.vtt
A	_to_delete/studio-work/poc-vertical-v3-ap72/project.json
A	_to_delete/studio-work/poc-vertical-v3-ap72/silent.wav
A	_to_delete/studio-work/spike-layered-depth-placeholder/assets/doom-tint.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-frozen-shadow.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-frozen.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-plead-shadow.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-plead.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-text-shadow.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-text.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/assets/room-back.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/assets/room-front.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/assets/room-mid.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/output/checkpoint.json
A	_to_delete/studio-work/spike-layered-depth-placeholder/output/preview-contact-sheet.png
A	_to_delete/studio-work/spike-layered-depth-placeholder/output/preview-report.json
A	_to_delete/studio-work/spike-layered-depth-placeholder/output/preview.mp4
A	_to_delete/studio-work/spike-layered-depth-placeholder/output/preview.srt
A	_to_delete/studio-work/spike-layered-depth-placeholder/output/preview.vtt
A	_to_delete/studio-work/spike-layered-depth-placeholder/project.json
A	_to_delete/studio-work/spike-layered-depth-placeholder/silent.wav
A	_to_delete/studio-work/spike-layered-depth/assets/doom-tint.png
A	_to_delete/studio-work/spike-layered-depth/assets/femi-frozen-shadow.png
A	_to_delete/studio-work/spike-layered-depth/assets/femi-frozen.png
A	_to_delete/studio-work/spike-layered-depth/assets/femi-plead-shadow.png
A	_to_delete/studio-work/spike-layered-depth/assets/femi-plead.png
A	_to_delete/studio-work/spike-layered-depth/assets/femi-text-shadow.png
A	_to_delete/studio-work/spike-layered-depth/assets/femi-text.png
A	_to_delete/studio-work/spike-layered-depth/assets/room-back.png
A	_to_delete/studio-work/spike-layered-depth/assets/room-front.png
A	_to_delete/studio-work/spike-layered-depth/assets/room-mid.png
A	_to_delete/studio-work/spike-layered-depth/output/checkpoint.json
A	_to_delete/studio-work/spike-layered-depth/output/preview-contact-sheet.png
A	_to_delete/studio-work/spike-layered-depth/output/preview-report.json
A	_to_delete/studio-work/spike-layered-depth/output/preview.mp4
A	_to_delete/studio-work/spike-layered-depth/output/preview.srt
A	_to_delete/studio-work/spike-layered-depth/output/preview.vtt
A	_to_delete/studio-work/spike-layered-depth/project.json
A	_to_delete/studio-work/spike-layered-depth/silent.wav
D	studio-work/phase0-b1-example/narration.m4a
D	studio-work/phase0-b1-example/output/approval.json
D	studio-work/phase0-b1-example/output/checkpoint.json
D	studio-work/phase0-b1-example/output/film-contact-sheet.png
D	studio-work/phase0-b1-example/output/film-report.json
D	studio-work/phase0-b1-example/output/film.mp4
D	studio-work/phase0-b1-example/output/film.srt
D	studio-work/phase0-b1-example/output/film.vtt
D	studio-work/phase0-b1-example/output/preview-contact-sheet.png
D	studio-work/phase0-b1-example/output/preview-report.json
D	studio-work/phase0-b1-example/output/preview.mp4
D	studio-work/phase0-b1-example/output/preview.srt
D	studio-work/phase0-b1-example/output/preview.vtt
D	studio-work/phase0-b1-example/project.json
D	studio-work/poc-vertical-canonical/assets/plate.png
D	studio-work/poc-vertical-canonical/assets/pose-02-worried-phone.png
D	studio-work/poc-vertical-canonical/assets/pose-03-shocked-frozen.png
D	studio-work/poc-vertical-canonical/assets/pose-05-pleading.png
D	studio-work/poc-vertical-canonical/assets/pose-06-deadpan-arms-crossed.png
D	studio-work/poc-vertical-canonical/assets/shadow.png
D	studio-work/poc-vertical-canonical/output/checkpoint.json
D	studio-work/poc-vertical-canonical/output/preview-contact-sheet.png
D	studio-work/poc-vertical-canonical/output/preview-report.json
D	studio-work/poc-vertical-canonical/output/preview.mp4
D	studio-work/poc-vertical-canonical/output/preview.srt
D	studio-work/poc-vertical-canonical/output/preview.vtt
D	studio-work/poc-vertical-canonical/project.json
D	studio-work/poc-vertical-canonical/silent.wav
D	studio-work/poc-vertical-pose03-ap74/assets/character-01_pose-03-shocked_skin-only_test.png
D	studio-work/poc-vertical-pose03-ap74/assets/plate.png
D	studio-work/poc-vertical-pose03-ap74/assets/shadow.png
D	studio-work/poc-vertical-pose03-ap74/output/checkpoint.json
D	studio-work/poc-vertical-pose03-ap74/output/preview-contact-sheet.png
D	studio-work/poc-vertical-pose03-ap74/output/preview-report.json
D	studio-work/poc-vertical-pose03-ap74/output/preview.mp4
D	studio-work/poc-vertical-pose03-ap74/output/preview.srt
D	studio-work/poc-vertical-pose03-ap74/output/preview.vtt
D	studio-work/poc-vertical-pose03-ap74/project.json
D	studio-work/poc-vertical-pose03-ap74/silent.wav
D	studio-work/poc-vertical-v3-ap72/assets/character-01_master-v3_cutout_test.png
D	studio-work/poc-vertical-v3-ap72/assets/plate.png
D	studio-work/poc-vertical-v3-ap72/assets/shadow.png
D	studio-work/poc-vertical-v3-ap72/output/checkpoint.json
D	studio-work/poc-vertical-v3-ap72/output/preview-contact-sheet.png
D	studio-work/poc-vertical-v3-ap72/output/preview-report.json
D	studio-work/poc-vertical-v3-ap72/output/preview.mp4
D	studio-work/poc-vertical-v3-ap72/output/preview.srt
D	studio-work/poc-vertical-v3-ap72/output/preview.vtt
D	studio-work/poc-vertical-v3-ap72/project.json
D	studio-work/poc-vertical-v3-ap72/silent.wav
D	studio-work/spike-layered-depth-placeholder/assets/doom-tint.png
D	studio-work/spike-layered-depth-placeholder/assets/figure-frozen-shadow.png
D	studio-work/spike-layered-depth-placeholder/assets/figure-frozen.png
D	studio-work/spike-layered-depth-placeholder/assets/figure-plead-shadow.png
D	studio-work/spike-layered-depth-placeholder/assets/figure-plead.png
D	studio-work/spike-layered-depth-placeholder/assets/figure-text-shadow.png
D	studio-work/spike-layered-depth-placeholder/assets/figure-text.png
D	studio-work/spike-layered-depth-placeholder/assets/room-back.png
D	studio-work/spike-layered-depth-placeholder/assets/room-front.png
D	studio-work/spike-layered-depth-placeholder/assets/room-mid.png
D	studio-work/spike-layered-depth-placeholder/output/checkpoint.json
D	studio-work/spike-layered-depth-placeholder/output/preview-contact-sheet.png
D	studio-work/spike-layered-depth-placeholder/output/preview-report.json
D	studio-work/spike-layered-depth-placeholder/output/preview.mp4
D	studio-work/spike-layered-depth-placeholder/output/preview.srt
D	studio-work/spike-layered-depth-placeholder/output/preview.vtt
D	studio-work/spike-layered-depth-placeholder/project.json
D	studio-work/spike-layered-depth-placeholder/silent.wav
D	studio-work/spike-layered-depth/assets/doom-tint.png
D	studio-work/spike-layered-depth/assets/femi-frozen-shadow.png
D	studio-work/spike-layered-depth/assets/femi-frozen.png
D	studio-work/spike-layered-depth/assets/femi-plead-shadow.png
D	studio-work/spike-layered-depth/assets/femi-plead.png
D	studio-work/spike-layered-depth/assets/femi-text-shadow.png
D	studio-work/spike-layered-depth/assets/femi-text.png
D	studio-work/spike-layered-depth/assets/room-back.png
D	studio-work/spike-layered-depth/assets/room-front.png
D	studio-work/spike-layered-depth/assets/room-mid.png
D	studio-work/spike-layered-depth/output/checkpoint.json
D	studio-work/spike-layered-depth/output/preview-contact-sheet.png
D	studio-work/spike-layered-depth/output/preview-report.json
D	studio-work/spike-layered-depth/output/preview.mp4
D	studio-work/spike-layered-depth/output/preview.srt
D	studio-work/spike-layered-depth/output/preview.vtt
D	studio-work/spike-layered-depth/project.json
D	studio-work/spike-layered-depth/silent.wav
```

#### `4005b60` voiced: project frame for from-video (milestone 1: menu, paste chat, archived page)

```
M	docs/mockups/README.md
A	docs/mockups/m1-archived.png
A	docs/mockups/m1-project-mobile.png
A	docs/mockups/m1-project-paste-mobile.png
A	docs/mockups/m1-project-paste.png
A	docs/mockups/m1-project.png
A	docs/mockups/m1-refs.png
A	docs/mockups/m1-shot-mobile.png
A	docs/mockups/m1-shot.png
M	docs/mockups/render/build.mjs
M	docs/mockups/render/fixtures.mjs
M	docs/mockups/render/mockup.css
M	docs/mockups/render/pages.mjs
A	studio-app/web/app/(studio)/voiced/from-video/[id]/archived/page.tsx
A	studio-app/web/app/(studio)/voiced/from-video/[id]/layout.tsx
M	studio-app/web/app/(studio)/voiced/from-video/[id]/page.tsx
M	studio-app/web/app/(studio)/voiced/from-video/[id]/refs/page.tsx
M	studio-app/web/app/(studio)/voiced/from-video/[id]/shot/[n]/page.tsx
M	studio-app/web/app/globals.css
A	studio-app/web/components/ProjectFrame.tsx
M	studio-app/web/lib/fromVideo.test.ts
M	studio-app/web/lib/fromVideo.ts
```

#### `7da5b15` docs: UX standard v2 in use, milestone 1 status, clean-up status

```
M	CLAUDE.md
M	docs/UX-STANDARD-v2.md
M	docs/dashboard-flow-style-plan.md
```

#### `9f8b804` docs: studios.md folder tree after the clean-up moves

```
M	docs/studios.md
```

#### `ed2154b` voiced: from-video media views (milestone 2: all media, images, clips, uploads)

```
M	docs/mockups/README.md
A	docs/mockups/m2-clips.png
A	docs/mockups/m2-empty.png
A	docs/mockups/m2-images.png
A	docs/mockups/m2-media-mobile.png
A	docs/mockups/m2-media.png
A	docs/mockups/m2-project.png
A	docs/mockups/m2-uploads-mobile.png
A	docs/mockups/m2-uploads.png
M	docs/mockups/render/fixtures.mjs
M	docs/mockups/render/pages.mjs
M	studio-app/web/app/(studio)/voiced/from-video/[id]/archived/page.tsx
A	studio-app/web/app/(studio)/voiced/from-video/[id]/clips/page.tsx
A	studio-app/web/app/(studio)/voiced/from-video/[id]/images/page.tsx
A	studio-app/web/app/(studio)/voiced/from-video/[id]/media/page.tsx
A	studio-app/web/app/(studio)/voiced/from-video/[id]/uploads/page.tsx
M	studio-app/web/app/globals.css
A	studio-app/web/components/MediaView.tsx
M	studio-app/web/components/ProjectFrame.tsx
M	studio-app/web/lib/fromVideo.test.ts
M	studio-app/web/lib/fromVideo.ts
```

#### `d244a2d` docs: milestone 2 and clean-up status

```
M	CLAUDE.md
M	docs/dashboard-flow-style-plan.md
```

#### `d964c87` chore: remove unused files

```
M	.gitignore
D	_to_delete/HANDOFF.md
D	_to_delete/NEXT_STEPS.md
D	_to_delete/PROGRESS_LOG.md
D	_to_delete/PROJECT_STATUS.md
D	_to_delete/bible/concepts/_archive-retired-femi/A-inkblock-femi-sheet.png
D	_to_delete/bible/concepts/_archive-retired-femi/A-inkblock-scene-doom-tint.png
D	_to_delete/bible/concepts/_archive-retired-femi/A-inkblock-scene.png
D	_to_delete/bible/concepts/_archive-retired-femi/B-level-cel.png
D	_to_delete/bible/concepts/_archive-retired-femi/B-level-flat.png
D	_to_delete/bible/concepts/_archive-retired-femi/B-level-lit.png
D	_to_delete/bible/concepts/_archive-retired-femi/B-levels-flat-vs-lit.png
D	_to_delete/bible/concepts/_archive-retired-femi/B-modernpop25d-femi-sheet.png
D	_to_delete/bible/concepts/_archive-retired-femi/B-modernpop25d-scene.png
D	_to_delete/bible/concepts/_archive-retired-femi/C-thinlimb-femi-sheet.png
D	_to_delete/bible/concepts/_archive-retired-femi/C-thinlimb-scene.png
D	_to_delete/bible/concepts/_archive-retired-femi/COMPARE_A_vs_B.png
D	_to_delete/bible/concepts/_archive-retired-femi/README.md
D	_to_delete/bible/concepts/_archive-retired-femi/codex-plate-test/femi-flat-on-codex-plate.png
D	_to_delete/bible/concepts/_archive-retired-femi/spike-layered-depth-frames.png
D	_to_delete/bible/concepts/_archive-retired-femi/svg/A-inkblock-femi-sheet.svg
D	_to_delete/bible/concepts/_archive-retired-femi/svg/A-inkblock-scene-doom-tint.svg
D	_to_delete/bible/concepts/_archive-retired-femi/svg/A-inkblock-scene.svg
D	_to_delete/bible/concepts/_archive-retired-femi/svg/B-level-cel.svg
D	_to_delete/bible/concepts/_archive-retired-femi/svg/B-level-flat.svg
D	_to_delete/bible/concepts/_archive-retired-femi/svg/B-level-lit.svg
D	_to_delete/bible/concepts/_archive-retired-femi/svg/B-modernpop25d-femi-sheet.svg
D	_to_delete/bible/concepts/_archive-retired-femi/svg/B-modernpop25d-scene.svg
D	_to_delete/bible/concepts/_archive-retired-femi/svg/C-thinlimb-femi-sheet.svg
D	_to_delete/bible/concepts/_archive-retired-femi/svg/C-thinlimb-scene.svg
D	_to_delete/bible/concepts/codex-plate-test/README.md
D	_to_delete/bible/concepts/codex-plate-test/codex-final-message.md
D	_to_delete/bible/concepts/codex-plate-test/codex-plate-B-livingroom.png
D	_to_delete/bible/concepts/codex-plate-test/input-layout-reference-empty.png
D	_to_delete/bible/concepts/technical-tests/A-inkblock-character-sheet.png
D	_to_delete/bible/concepts/technical-tests/A-inkblock-scene-doom-tint.png
D	_to_delete/bible/concepts/technical-tests/A-inkblock-scene.png
D	_to_delete/bible/concepts/technical-tests/B-level-cel.png
D	_to_delete/bible/concepts/technical-tests/B-level-flat.png
D	_to_delete/bible/concepts/technical-tests/B-level-lit.png
D	_to_delete/bible/concepts/technical-tests/B-levels-flat-vs-lit.png
D	_to_delete/bible/concepts/technical-tests/B-modernpop25d-character-sheet.png
D	_to_delete/bible/concepts/technical-tests/B-modernpop25d-scene.png
D	_to_delete/bible/concepts/technical-tests/C-thinlimb-character-sheet.png
D	_to_delete/bible/concepts/technical-tests/C-thinlimb-scene.png
D	_to_delete/bible/concepts/technical-tests/COMPARE_A_vs_B.png
D	_to_delete/bible/concepts/technical-tests/codex-plate-test/placeholder-flat-on-codex-plate.png
D	_to_delete/bible/concepts/technical-tests/spike-layered-depth-frames.png
D	_to_delete/bible/concepts/technical-tests/svg/A-inkblock-character-sheet.svg
D	_to_delete/bible/concepts/technical-tests/svg/A-inkblock-scene-doom-tint.svg
D	_to_delete/bible/concepts/technical-tests/svg/A-inkblock-scene.svg
D	_to_delete/bible/concepts/technical-tests/svg/B-level-cel.svg
D	_to_delete/bible/concepts/technical-tests/svg/B-level-flat.svg
D	_to_delete/bible/concepts/technical-tests/svg/B-level-lit.svg
D	_to_delete/bible/concepts/technical-tests/svg/B-modernpop25d-character-sheet.svg
D	_to_delete/bible/concepts/technical-tests/svg/B-modernpop25d-scene.svg
D	_to_delete/bible/concepts/technical-tests/svg/C-thinlimb-character-sheet.svg
D	_to_delete/bible/concepts/technical-tests/svg/C-thinlimb-scene.svg
D	_to_delete/docs/AI_HANDOFF.md
D	_to_delete/docs/BLENDER-DIRECTOR.md
D	_to_delete/docs/GARAGE_STORAGE_ARCHITECTURE.md
D	_to_delete/docs/ai-handoff-latest.md
D	_to_delete/docs/blender-wan-kit-pipeline-lessons.md
D	_to_delete/docs/oddly-relatable/RIVET-STYLE-GUIDE.md
D	_to_delete/handoff-AP74/START_HERE.md
D	_to_delete/handoff-AP74/assets/canon/lookdev-scene-01.png
D	_to_delete/handoff-AP74/assets/character/candidate-04_corrected-v3.png
D	_to_delete/handoff-AP74/assets/character/character-01_master-v3_cutout_test.png
D	_to_delete/handoff-AP74/assets/character/character-01_pose-03-shocked_skin-only_test.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/README.md
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_01-neutral.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_02-worried-phone.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_03-shocked-frozen.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_04-laughing.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_05-pleading.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/canonical-character-01_06-deadpan-arms-crossed.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/contact-sheet-extracted-poses.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v1-halo-defect/manifest.json
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_01-neutral.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_02-worried-phone.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_03-shocked-frozen.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_04-laughing.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_05-pleading.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/canonical-character-01_06-deadpan-arms-crossed.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/contact-sheet-extracted-poses.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v2-eye-holes-defect/manifest.json
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_01-neutral.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_02-worried-phone.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_03-shocked-frozen.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_04-laughing.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_05-pleading.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/canonical-character-01_06-deadpan-arms-crossed.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/contact-sheet-extracted-poses.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v3-grey-slivers-defect/manifest.json
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_01-neutral.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_02-worried-phone.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_03-shocked-frozen.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_04-laughing.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_05-pleading.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/canonical-character-01_06-deadpan-arms-crossed.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/contact-sheet-extracted-poses.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/_v4-eye-marks-defect/manifest.json
D	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_01-neutral.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_02-worried-phone.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_03-shocked-frozen.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_04-laughing.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_05-pleading.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/canonical-character-01_06-deadpan-arms-crossed.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/contact-sheet-extracted-poses.png
D	_to_delete/handoff-AP74/assets/character/extracted-poses/manifest.json
D	_to_delete/handoff-AP74/assets/character/lookdev-character-test-02.png
D	_to_delete/handoff-AP74/assets/character/review-sheet-v3.png
D	_to_delete/handoff-AP74/assets/environment/lookdev-room-empty-03.png
D	_to_delete/handoff-AP74/assets/environment/production-candidate-05-environment-master.png
D	_to_delete/handoff-AP74/docs/ASSET_MANAGEMENT.md
D	_to_delete/handoff-AP74/docs/ASSET_REGISTER.md
D	_to_delete/handoff-AP74/docs/POSE_LIBRARY_ASSESSMENT.md
D	_to_delete/handoff-AP74/records/DECISIONS.md
D	_to_delete/handoff-AP74/records/HANDOFF.md
D	_to_delete/handoff-AP74/records/NEXT_STEPS.md
D	_to_delete/handoff-AP74/records/PROGRESS_LOG.md
D	_to_delete/handoff-AP74/records/PROJECT_STATUS.md
D	_to_delete/handoff-AP74/scripts/ap72-build-vertical.cjs
D	_to_delete/handoff-AP74/scripts/ap72-compare.cjs
D	_to_delete/handoff-AP74/scripts/ap72-cutout.cjs
D	_to_delete/handoff-AP74/scripts/ap74-build-shot2.cjs
D	_to_delete/handoff-AP74/scripts/ap74-compare.cjs
D	_to_delete/handoff-AP74/scripts/ap74-pose03-skin.cjs
D	_to_delete/handoff-AP74/scripts/ap74-render-compare.cjs
D	_to_delete/handoff-AP74/scripts/correct-candidate04.cjs
D	_to_delete/handoff-AP74/scripts/poc-build-vertical.cjs
D	_to_delete/handoff-AP74/videos/AP-60_original-8s.mp4
D	_to_delete/handoff-AP74/videos/AP-72_v3-8s.mp4
D	_to_delete/handoff-AP74/videos/AP-74_pose03-shot2-2s.mp4
D	_to_delete/production/evidence/ap78/short-001-v2-compat-preview.mp4
D	_to_delete/production/evidence/ap78/short-001-v2-layout-report.json
D	_to_delete/production/evidence/ap78/short-001-v2-motion-frames.png
D	_to_delete/production/evidence/ap78/short-001-v2-render-summary.json
D	_to_delete/production/evidence/ap78/short-001-v2-storyboard.png
D	_to_delete/production/evidence/ap79/render-summary.json
D	_to_delete/production/evidence/ap79/short-001-ap78-vs-ap79.png
D	_to_delete/production/evidence/ap79/short-001-ap79-layout-report.json
D	_to_delete/production/evidence/ap79/short-001-ap79-storyboard.png
D	_to_delete/production/evidence/ap79/short-001-ap79-technical-preview.mp4
D	_to_delete/production/evidence/ap79/synthetic-two-member-layout-report.json
D	_to_delete/production/evidence/ap79/synthetic-two-member-technical-preview.mp4
D	_to_delete/production/evidence/ap79/synthetic-two-member-transitions-camera.png
D	_to_delete/production/evidence/ap82/short-001-production-manifest.json
D	_to_delete/production/evidence/ap82/short-001-production-run.json
D	_to_delete/production/evidence/ap82/short-001-qa-report.json
D	_to_delete/production/evidence/ap85/regression-baseline.json
D	_to_delete/production/evidence/ap85/review/A1-annotated.png
D	_to_delete/production/evidence/ap85/review/A1-clean.png
D	_to_delete/production/evidence/ap85/review/A2-annotated.png
D	_to_delete/production/evidence/ap85/review/A2-clean.png
D	_to_delete/production/evidence/ap85/review/A3a-annotated.png
D	_to_delete/production/evidence/ap85/review/A3a-clean.png
D	_to_delete/production/evidence/ap85/review/A3b-annotated.png
D	_to_delete/production/evidence/ap85/review/A3b-clean.png
D	_to_delete/production/evidence/ap85/review/A4-annotated.png
D	_to_delete/production/evidence/ap85/review/A4-clean.png
D	_to_delete/production/evidence/ap85/review/README.md
D	_to_delete/production/evidence/ap85/review/fingerprint-frames.mjs
D	_to_delete/production/evidence/ap85/review/generate-review-sheets.mjs
D	_to_delete/production/evidence/ap85/review/manifest.json
D	_to_delete/production/evidence/ap85/review/unchanged-check.json
D	_to_delete/production/evidence/ap85/shadow-correction/A4-annotated.png
D	_to_delete/production/evidence/ap85/shadow-correction/A4-clean.png
D	_to_delete/production/evidence/ap85/shadow-correction/A4-shadow-before-after.png
D	_to_delete/production/evidence/ap85/shadow-correction/README.md
D	_to_delete/production/evidence/ap85/shadow-correction/compare-shadows.mjs
D	_to_delete/production/evidence/ap85/shadow-correction/difference.json
D	_to_delete/production/evidence/ap85/shadow-correction/manifest.json
D	_to_delete/studio-app/docs/3D-RIG.md
D	_to_delete/studio-app/docs/GPU-INFRASTRUCTURE.md
D	_to_delete/studio-app/docs/MOTION-COMPARISON.md
D	_to_delete/studio-work/phase0-b1-example/narration.m4a
D	_to_delete/studio-work/phase0-b1-example/output/approval.json
D	_to_delete/studio-work/phase0-b1-example/output/checkpoint.json
D	_to_delete/studio-work/phase0-b1-example/output/film-contact-sheet.png
D	_to_delete/studio-work/phase0-b1-example/output/film-report.json
D	_to_delete/studio-work/phase0-b1-example/output/film.mp4
D	_to_delete/studio-work/phase0-b1-example/output/film.srt
D	_to_delete/studio-work/phase0-b1-example/output/film.vtt
D	_to_delete/studio-work/phase0-b1-example/output/preview-contact-sheet.png
D	_to_delete/studio-work/phase0-b1-example/output/preview-report.json
D	_to_delete/studio-work/phase0-b1-example/output/preview.mp4
D	_to_delete/studio-work/phase0-b1-example/output/preview.srt
D	_to_delete/studio-work/phase0-b1-example/output/preview.vtt
D	_to_delete/studio-work/phase0-b1-example/project.json
D	_to_delete/studio-work/poc-vertical-canonical/assets/plate.png
D	_to_delete/studio-work/poc-vertical-canonical/assets/pose-02-worried-phone.png
D	_to_delete/studio-work/poc-vertical-canonical/assets/pose-03-shocked-frozen.png
D	_to_delete/studio-work/poc-vertical-canonical/assets/pose-05-pleading.png
D	_to_delete/studio-work/poc-vertical-canonical/assets/pose-06-deadpan-arms-crossed.png
D	_to_delete/studio-work/poc-vertical-canonical/assets/shadow.png
D	_to_delete/studio-work/poc-vertical-canonical/output/checkpoint.json
D	_to_delete/studio-work/poc-vertical-canonical/output/preview-contact-sheet.png
D	_to_delete/studio-work/poc-vertical-canonical/output/preview-report.json
D	_to_delete/studio-work/poc-vertical-canonical/output/preview.mp4
D	_to_delete/studio-work/poc-vertical-canonical/output/preview.srt
D	_to_delete/studio-work/poc-vertical-canonical/output/preview.vtt
D	_to_delete/studio-work/poc-vertical-canonical/project.json
D	_to_delete/studio-work/poc-vertical-canonical/silent.wav
D	_to_delete/studio-work/poc-vertical-pose03-ap74/assets/character-01_pose-03-shocked_skin-only_test.png
D	_to_delete/studio-work/poc-vertical-pose03-ap74/assets/plate.png
D	_to_delete/studio-work/poc-vertical-pose03-ap74/assets/shadow.png
D	_to_delete/studio-work/poc-vertical-pose03-ap74/output/checkpoint.json
D	_to_delete/studio-work/poc-vertical-pose03-ap74/output/preview-contact-sheet.png
D	_to_delete/studio-work/poc-vertical-pose03-ap74/output/preview-report.json
D	_to_delete/studio-work/poc-vertical-pose03-ap74/output/preview.mp4
D	_to_delete/studio-work/poc-vertical-pose03-ap74/output/preview.srt
D	_to_delete/studio-work/poc-vertical-pose03-ap74/output/preview.vtt
D	_to_delete/studio-work/poc-vertical-pose03-ap74/project.json
D	_to_delete/studio-work/poc-vertical-pose03-ap74/silent.wav
D	_to_delete/studio-work/poc-vertical-v3-ap72/assets/character-01_master-v3_cutout_test.png
D	_to_delete/studio-work/poc-vertical-v3-ap72/assets/plate.png
D	_to_delete/studio-work/poc-vertical-v3-ap72/assets/shadow.png
D	_to_delete/studio-work/poc-vertical-v3-ap72/output/checkpoint.json
D	_to_delete/studio-work/poc-vertical-v3-ap72/output/preview-contact-sheet.png
D	_to_delete/studio-work/poc-vertical-v3-ap72/output/preview-report.json
D	_to_delete/studio-work/poc-vertical-v3-ap72/output/preview.mp4
D	_to_delete/studio-work/poc-vertical-v3-ap72/output/preview.srt
D	_to_delete/studio-work/poc-vertical-v3-ap72/output/preview.vtt
D	_to_delete/studio-work/poc-vertical-v3-ap72/project.json
D	_to_delete/studio-work/poc-vertical-v3-ap72/silent.wav
D	_to_delete/studio-work/spike-layered-depth-placeholder/assets/doom-tint.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-frozen-shadow.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-frozen.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-plead-shadow.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-plead.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-text-shadow.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/assets/figure-text.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/assets/room-back.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/assets/room-front.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/assets/room-mid.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/output/checkpoint.json
D	_to_delete/studio-work/spike-layered-depth-placeholder/output/preview-contact-sheet.png
D	_to_delete/studio-work/spike-layered-depth-placeholder/output/preview-report.json
D	_to_delete/studio-work/spike-layered-depth-placeholder/output/preview.mp4
D	_to_delete/studio-work/spike-layered-depth-placeholder/output/preview.srt
D	_to_delete/studio-work/spike-layered-depth-placeholder/output/preview.vtt
D	_to_delete/studio-work/spike-layered-depth-placeholder/project.json
D	_to_delete/studio-work/spike-layered-depth-placeholder/silent.wav
D	_to_delete/studio-work/spike-layered-depth/assets/doom-tint.png
D	_to_delete/studio-work/spike-layered-depth/assets/femi-frozen-shadow.png
D	_to_delete/studio-work/spike-layered-depth/assets/femi-frozen.png
D	_to_delete/studio-work/spike-layered-depth/assets/femi-plead-shadow.png
D	_to_delete/studio-work/spike-layered-depth/assets/femi-plead.png
D	_to_delete/studio-work/spike-layered-depth/assets/femi-text-shadow.png
D	_to_delete/studio-work/spike-layered-depth/assets/femi-text.png
D	_to_delete/studio-work/spike-layered-depth/assets/room-back.png
D	_to_delete/studio-work/spike-layered-depth/assets/room-front.png
D	_to_delete/studio-work/spike-layered-depth/assets/room-mid.png
D	_to_delete/studio-work/spike-layered-depth/output/checkpoint.json
D	_to_delete/studio-work/spike-layered-depth/output/preview-contact-sheet.png
D	_to_delete/studio-work/spike-layered-depth/output/preview-report.json
D	_to_delete/studio-work/spike-layered-depth/output/preview.mp4
D	_to_delete/studio-work/spike-layered-depth/output/preview.srt
D	_to_delete/studio-work/spike-layered-depth/output/preview.vtt
D	_to_delete/studio-work/spike-layered-depth/project.json
D	_to_delete/studio-work/spike-layered-depth/silent.wav
M	studio-app/api/Dockerfile.dockerignore
M	studio-app/api/oddstudio/narrated_short.py
A	studio-app/docs/GPU-INFRASTRUCTURE.md
M	studio/lib/experiment-spec.mjs
```

#### `8acf941` voiced: from-video characters (milestone 3: style lock, description, voice, lock; migration 0028)

```
M	docs/dashboard-flow-style-plan.md
M	docs/mockups/README.md
A	docs/mockups/m3-characters-empty.png
A	docs/mockups/m3-characters-mobile.png
A	docs/mockups/m3-characters.png
A	docs/mockups/m3-shot.png
M	docs/mockups/render/fixtures.mjs
M	docs/mockups/render/pages.mjs
A	studio-app/api/migrations/versions/0028_from_video_characters.py
M	studio-app/api/oddstudio/from_video_routes.py
M	studio-app/api/oddstudio/models.py
M	studio-app/api/oddstudio/settings_store.py
M	studio-app/api/tests/test_from_video.py
M	studio-app/web/app/(studio)/voiced/from-video/[id]/refs/page.tsx
M	studio-app/web/app/(studio)/voiced/from-video/[id]/shot/[n]/page.tsx
M	studio-app/web/app/globals.css
M	studio-app/web/lib/fromVideo.test.ts
M	studio-app/web/lib/fromVideo.ts
```

#### `22dd896` voiced: from-video acting fields, Step 1 paste, Style and rules (migration 0029)

```
M	CLAUDE.md
M	docs/dashboard-flow-style-plan.md
M	docs/mockups/README.md
A	docs/mockups/fo-characters.png
A	docs/mockups/fo-rules-empty.png
A	docs/mockups/fo-rules-mobile.png
A	docs/mockups/fo-rules.png
A	docs/mockups/fo-shot-acting-mobile.png
A	docs/mockups/fo-shot-acting.png
A	docs/mockups/fo-shot-closed.png
M	docs/mockups/render/build.mjs
M	docs/mockups/render/fixtures.mjs
M	docs/mockups/render/pages.mjs
A	studio-app/api/migrations/versions/0029_from_video_acting_texts.py
M	studio-app/api/oddstudio/from_video.py
M	studio-app/api/oddstudio/from_video_routes.py
M	studio-app/api/oddstudio/models.py
M	studio-app/api/tests/fixtures/voiced/README.md
A	studio-app/api/tests/fixtures/voiced/sample-acting-table.txt
A	studio-app/api/tests/fixtures/voiced/sample-acting.txt
A	studio-app/api/tests/fixtures/voiced/sample-research-noise.txt
A	studio-app/api/tests/fixtures/voiced/sample-step1.txt
M	studio-app/api/tests/test_from_video.py
M	studio-app/web/app/(studio)/voiced/from-video/[id]/refs/page.tsx
A	studio-app/web/app/(studio)/voiced/from-video/[id]/rules/page.tsx
M	studio-app/web/app/(studio)/voiced/from-video/[id]/shot/[n]/page.tsx
M	studio-app/web/app/globals.css
M	studio-app/web/components/ProjectFrame.tsx
M	studio-app/web/lib/fromVideo.test.ts
M	studio-app/web/lib/fromVideo.ts
```

#### `33c6a97` docs: production dashboard plan (step 1, plan only)

```
M	CLAUDE.md
A	docs/production-dashboard-plan.md
```

#### `e0a9be4` docs: production dashboard plan with the owner's decisions (M4 split into M4a, M4b, M4c)

```
M	CLAUDE.md
M	docs/production-dashboard-plan.md
```

#### `be363fc` docs: production plan review findings, database immutability and Gate 0 migration baseline

```
M	CLAUDE.md
M	docs/production-dashboard-plan.md
```

#### `4ddef06` migrations: 0027 note says it chains on 0022 (Gate 0 option B); plan records the scratch-database test

```
M	CLAUDE.md
M	docs/production-dashboard-plan.md
M	studio-app/api/migrations/versions/0027_from_video.py
```

#### `b635aef` docs: plan lists the eight database immutability checks (6a, M4a, M4b, Gate 0)

```
M	docs/production-dashboard-plan.md
```

#### `93afe3a` chore: remove unused old work

```
D	CHANGELOG.zh-CN.md
D	scripts/optimize-readme-previews.sh
```

#### `0c72818` voiced: M4a shared library, Step 1 drafts, pinned acting bible, locked prompt prefixes (migrations 0030, 0031)

```
M	CLAUDE.md
M	docs/production-dashboard-plan.md
A	studio-app/api/migrations/versions/0030_library_characters_sets.py
A	studio-app/api/migrations/versions/0031_acting_bible_and_prefixes.py
M	studio-app/api/oddstudio/from_video.py
A	studio-app/api/oddstudio/from_video_library.py
M	studio-app/api/oddstudio/from_video_routes.py
A	studio-app/api/oddstudio/immutability.py
M	studio-app/api/oddstudio/main.py
M	studio-app/api/oddstudio/models.py
M	studio-app/api/tests/test_from_video.py
M	studio-app/web/app/(studio)/explainer/library/page.tsx
M	studio-app/web/app/(studio)/voiced/from-video/[id]/refs/page.tsx
M	studio-app/web/app/(studio)/voiced/from-video/[id]/rules/page.tsx
M	studio-app/web/app/(studio)/voiced/from-video/[id]/shot/[n]/page.tsx
A	studio-app/web/app/(studio)/voiced/library/acting-bible/page.tsx
A	studio-app/web/app/(studio)/voiced/library/item/[gid]/page.tsx
A	studio-app/web/app/(studio)/voiced/library/page.tsx
A	studio-app/web/app/(studio)/voiced/library/sets/page.tsx
M	studio-app/web/app/globals.css
A	studio-app/web/components/LibraryViews.tsx
M	studio-app/web/components/ProjectFrame.tsx
M	studio-app/web/components/Shell.tsx
M	studio-app/web/lib/fromVideo.ts
A	studio-app/web/lib/library.test.ts
A	studio-app/web/lib/library.ts
```

#### `2cd7918` docs: M4a mockup screenshots (m4a-*) with sample library data

```
A	docs/mockups/m4a-acting-bible.png
A	docs/mockups/m4a-characters-mobile.png
A	docs/mockups/m4a-characters.png
A	docs/mockups/m4a-library-characters-mobile.png
A	docs/mockups/m4a-library-characters.png
A	docs/mockups/m4a-library-item-mobile.png
A	docs/mockups/m4a-library-item.png
A	docs/mockups/m4a-library-sets.png
A	docs/mockups/m4a-rules-mobile.png
A	docs/mockups/m4a-rules.png
A	docs/mockups/m4a-shot-prefix.png
A	docs/mockups/m4a-step1-library-match-mobile.png
A	docs/mockups/m4a-step1-library-match.png
M	docs/mockups/render/fixtures.mjs
M	docs/mockups/render/pages.mjs
```
