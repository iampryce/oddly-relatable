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

## 4. Current status (updated 2026-11-28, end of session)
**Live:** studio switcher (dbd9e1c, Deploy green); 3D camera (#109) reverted (42d31b0); restructure done (log:
`studio-work/MOVES.md`); server disk ~53%. `categories.py` (#108) is dead code, no test, names providers missing from
`capabilities.py`. Backups on the remote (never merge `backup/*`): asset-import-pr1 (migration 0016 must become 0018+),
cinematic-mode (locked), 3d-camera, clean-dashboard.

**Target and method:** `stick-man-target.mp4` (repo root, untracked) is cut-out puppet animation, not AI video: one wide flat
set with camera pan/zoom/drift and punch-ins, rigid puppets snapping pose to pose, whole-face and mouth swaps on the beat,
word-by-word captions, title banner. Copy the method only (it contains a real-person likeness and song lyrics).
Free proofs: `stick-man/explainer-shorts/flat-set-test/` (flat set), `beat-rebuild/` (one 5 s beat rebuilt in the kit
canvas, 0.04 s/frame), `blender-test/` (Blender 4.5.17 in ~/Applications; works but 2.5 s/frame on CPU).

**Characters:** code-drawn stickmen look worse than the WaveSpeed art, so the plan is HYBRID: WaveSpeed draws parts
(heads per expression, hands, poses) from an approved master; code moves them; Rhubarb mouth swaps for talking.
The new-style cast was found in the WaveSpeed account history (2026-11-25) and saved to `studio-work/refs/wavespeed-history/`
(links expire after ~7 days). **Approved master:** `studio-work/_shared/cast/new-style/MASTER-flat-cap-man.png` (owner,
2026-11-28). The other 15 `candidate-*.png` are unnamed and unapproved.

**Waiting on the owner:** WaveSpeed top-up (balance $0.05) and a go for the flat-cap man's parts sheet (about $0.97,
ceiling $1.50, ~$0.042 per nano-banana 2.1 edit); naming and approving the other candidates.

**Cost options for the parts (2026-11-28, owner not yet decided):** WaveSpeed nano-banana 2.1 edit ~$0.042/image
(recommended now; same model as the master). Gemini API nano-banana 2.1 ~$0.034/image, Batch about half; no free tier,
needs Google billing (recommended for the full cast later, ~320 parts). nano-banana is closed and cannot run on RunPod;
RunPod is for the Wan acting test and a Qwen-Image-Edit side-by-side.

**Next, in order:** (1) parts sheet after the go; owner approves each part; (2) cut parts to transparent and swap them
into `beat-rebuild`; compare with the target; (3) Rhubarb lip-sync from real audio; (4) acting test with Wan 2.2 Animate
(needs a GPU top-up and a go); (5) later: land asset-import, variety guard, fix `categories.py`, update
`docs/RIVET-STYLE-GUIDE.md` and `house_style.py` to the new style, decide parent brand name.

**Known risks:** main deploys to production on any `studio-app` change; the Mac cannot run API tests (CI only);
Homebrew does not work on this Mac.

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
