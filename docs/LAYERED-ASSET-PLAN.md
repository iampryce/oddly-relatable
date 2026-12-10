# Layered character assets: plan (step 1-3)

Status: **PLAN, not approved.** No OpenAI call has been made. Nothing runs without the owner's explicit go.
Owner decision 2026-12-10: the OpenAI API (gpt-image-2) draws the character layers once; our code engine cuts,
assembles, rigs and animates them. WaveSpeed is not used for this proof. Video 1 stays pixel-identical (768/768); the
old styles stay. E-21 stays unwritten.

## 1. What the reference repo does (github.com/kaomei/stickman-video-director, MIT)

Read: `skills/directing-stickman-videos/SKILL.md` and its references (b6-character-binding, b6-puppet-api,
b6-art-direction, b6-character-preflight, b6-actions, b5-art-kit, recommended-api-providers), and `docs/`.

**How it makes layers.** Its "B6 painted puppet" is a package per view (`b6-puppet/1`):
- RGBA **head** plus `heads{expression}`: the same head geometry, only the face changes;
- a **body** drawn as a closed coat with no arm holes, no arms and no legs;
- shared **hand.png** and **shoe-left / shoe-right.png**;
- cuff alpha masks.

Each image is generated once on a flat background and cut out. The cut-out flood-fills from the corner background colour,
then strips a 1 px halo.

**Layer list (per view):** head, 3-8 expression heads, body/coat, hand, left shoe, right shoe, cuff masks, plus props.
Arms and legs are **not** images: code draws them as ink strokes whose width varies with pressure, with a two-bone
control and an optional sagging curve.

**How it keeps consistency:**
- one approved reference image is attached to every later call;
- the same "style atom" text is repeated word for word in every prompt;
- the same identity choices hold across views, and only pose or expression changes between calls;
- each file's sha256 is recorded, and a guard refuses to overwrite approved media;
- a preflight validator checks anchors, sizes and alpha before anything is rendered.

**How it animates:**
- the head mounts on a neck attachment polygon and turns at most ±20°, and at most 7° per frame, about a head anchor;
- arms use five authored poses (rest, reach, offer, receive, retract) plus bounded IK;
- legs are a static stance with ankle targets, so walking is not guaranteed;
- a ContactTimeline handles props;
- layer order is fixed: far arm, body, sleeve, near arm, hand, table, prop;
- a render QA step runs after each render.

**Spending:** one submission per image, zero automatic paid retries, and a receipt with the cost.

**What we reuse (MIT; credit: "layer approach adapted from kaomei/stickman-video-director, MIT licence"):**
- the idea of one approved master plus the reference on every call, and the repeated style atom;
- expression heads that share one head geometry, kept in register;
- the closed torso with no arm holes, and shared hands and shoes;
- flat background, cut-out and halo strip; sha256 provenance; no automatic retries; a receipt for every call;
- the fixed layer order, and the head turn limits as a starting point.

**What we do not take:**
- its "YouTube channel replication" section: the Planner is our own design;
- its ink limbs: we use painted sleeve and trouser segments so the limbs match the drawn look;
- its static legs: we need a walk.

No code is copied. If any file is copied later, its MIT notice goes with it.

## 2. The earlier proof (POC)

`~/Desktop/api-poc-gpt-image-2` no longer exists. The same POC is archived at
`studio-work/_archive/episode-14/scene-02/art-generation/api-poc-gpt-image-2/` (in the `oddly-relatable` checkout).

**The run:** one `/v1/images/edits` call made on 2026-11-24 with the owner's go. It used gpt-image-2, high quality,
1536x864, and 3 references (identity, chair, line weight). There were no retries.

**Result:** HTTP 200 in 51 s.
- Usage was 4,580 image-input tokens, 691 text tokens and 4,312 image-output tokens.
- **Cost: $0.169.**

**What it showed (comparison sheet `output/compare-api-vs-codex-ralph-seated.png`):**
- The identity held well from references: the same hair, eyes, shirt, shoes and outline weight as the approved Codex
  image.
- The requested 16:9 size was honoured, where Codex had picked portrait.
- **Drift showed up in the small parts:** the hands became solid black blobs instead of the reference hands. That is why
  hands get their own layer here.

## 3. Key and price (step 2)

**Key.** The studio reads it with `secret("openai_api_key")` (`studio-app/api/oddstudio/secrets_store.py`):
- first a value saved in the dashboard's Settings (stored encrypted);
- otherwise the server env var **`OPENAI_API_KEY`** (`config.py`, `deploy/docker-compose.yml`, `deploy/.env.example`).

Presence check on this Mac, without reading any value or opening any secret file:
- `OPENAI_API_KEY` is **not set** in the shell;
- there is no local studio database and no running container;
- so **no key is present on this Mac**.

The key lives on the deployed server, in Settings or in env. Step 4 runs either on the server, or locally once the owner
sets `OPENAI_API_KEY` in the shell themselves.

**Price.** From developers.openai.com/api/docs/pricing, read 2026-12-10, per 1M tokens, standard tier:

| gpt-image-2 | rate |
| --- | --- |
| text input | $5.00 |
| image input | $8.00 |
| image output | $30.00 |

Batch is half price, but it can take up to 24 h, so it is not used.
- OpenAI publishes **no per-image price in text**; the page points to an interactive calculator. Per-image prices below
  therefore come from our measured tokens (4312 output tokens for 1536x864 high), scaled by pixel count, **+15% margin**.
- **High quality:** about **$0.134 for a 1024x1024 layer** with 1 reference, $0.148 with 2 references, and **$0.179
  for the 1536x1024 master**. Low and medium are not measured, so the guard refuses them.
- **Note:** **gpt-image-2 is deprecated**. Per developers.openai.com/api/docs/deprecations (read 2026-12-10):
  - notice date Nov 10, 2026; **shutdown Feb 10, 2027**;
  - covers `gpt-image-2` and `gpt-image-2-2026-04-21`;
  - replacement: `gpt-image-2.6-sunburst` or `gpt-image-2.6-flare`, at the same token prices.
  We keep gpt-image-2 as the owner decided.
- gpt-image-2 **refuses `background: "transparent"`** (HTTP 400). Asked for transparency in the prompt, it paints a fake
  checkerboard (our `providers.py` notes this). So every layer is drawn on **flat magenta #FF00FF**, a colour nowhere in
  the Planner's palette, and we key it out. The key covers enclosed holes too (inside the glasses, between arm and body),
  not only corner flood-fill. A 1 px halo strip follows.

## 4. The Planner (step 3, own design)

Calm, tidy office worker. The head is small and simple, about **1/7 of standing height**, roughly half the old head.

| part | design |
| --- | --- |
| head | warm off-white egg shape |
| hair | neat dark-slate cap with a side part |
| face | solid black oval eyes, thin expressive brows |
| glasses | thick black rounded-rectangle frames |
| shirt | muted teal button-up, small white collar, dark belt |
| trousers | charcoal |
| shoes | tan, rounded |
| hands | white mitten hands |

Faces stay restrained: there is no big smile.

The full prompt text is data in `studio-app/api/oddstudio/code_engine/layered/planner.plan.json`. Each prompt is:
- **style atom** (flat vector, ~6 px black outline, one soft shade, front view, wide margin, flat magenta background,
  "no checkerboard");
- **identity atom** (every colour as hex, every shape);
- the "same as reference" line;
- the **piece**.

`python -m oddstudio.code_engine.layered.plan` prints every layer with its estimate.

| # | layer | size | refs | what | est. |
| --- | --- | --- | --- | --- | --- |
| 1 | master | 1536x1024 | 0 | full body, neutral, glasses on: the identity sheet | $0.179 |
| 2 | head_neutral | 1024² | master | head only, no glasses, calm | $0.134 |
| 3 | head_talk | 1024² | master + head_neutral | mouth slightly open mid-word | $0.148 |
| 4 | head_worried | 1024² | same | inner brows up, wavy mouth | $0.148 |
| 5 | head_annoyed | 1024² | same | eye-roll: pupils up and aside, half lids | $0.149 |
| 6 | head_determined | 1024² | same | brows down, firm straight mouth | $0.148 |
| 7 | torso | 1024² | master | shirt and belt, closed shoulders, no arms or legs | $0.134 |
| 8 | upper_arm | 1024² | master | one sleeve segment, rounded ends (used both sides) | $0.134 |
| 9 | lower_arm | 1024² | master | forearm with cuff | $0.134 |
| 10 | hands | 1024² | master | 4 mittens on one sheet: relaxed, open, fist, palm-up | $0.134 |
| 11 | legs | 1024² | master | thigh and shin on one sheet | $0.134 |
| 12 | shoes | 1024² | master | left and right on one sheet | $0.134 |
| 13 | glasses | 1024² | master | frames only; lenses keyed out | $0.134 |
| | **first pass** | | | **13 calls** | **$1.85** |

**Why these choices:**
- **Glasses are a separate layer**, so the four expressions cannot redraw them differently. Code places them on the
  eye line.
- **Expression heads take head_neutral as a reference**, so they stay in register.

**Runs, with a check after each:**
- **A:** master only ($0.18). The owner looks at it and says go.
- **B:** head_neutral ($0.13). Go.
- **C:** the other 11 layers ($1.54).

**Total expected cost including retries:**

| case | what | cost |
| --- | --- | --- |
| first pass | 13 calls | $1.85 |
| expected | first pass plus about 4 redone layers (heads and hands drift most), 4 × ~$0.15 | **≈ $2.45** |
| worst case | every layer redone once | $3.70 |

There are no automatic retries: each redo is a new run the owner approves.

## 5. Spend guard (built, tested, no calls)

`studio-app/api/oddstudio/image_guard.py` follows the same pattern as `engines.py`.
- **Estimate first:** every call is priced, and the run total is shown before anything is sent.
- **Per-run ceiling:** `ODD_IMAGE_RUN_CEILING_USD`, default **$2.50**.
- **Daily ceiling:** `ODD_IMAGE_DAILY_CEILING_USD`, default **$4.00**, read from the records.
- **Approval:** `approve=True` is required. A dry run records and stops.
- **Before every call:** both ceilings are checked again against real spend.
- **Failures:** a failed send is never retried and stays counted.
- **Records:** every call, dry run and refusal is written as JSONL to `<work_dir>/image-records/YYYY-MM.jsonl`. Each
  record holds the model, size, quality, prompt sha256, reference sha256s, estimated cost, actual cost (from the
  response's usage) and the output sha256. Keys are never recorded.

Tests: `studio-app/api/tests/test_image_guard.py` (11 tests). One of them prices the 2026-11-24 receipt back to $0.1695.

## 6. Step 4 (after go only)

1. **Generate:** runs A, B and C through the guard.
2. **Cut:** magenta key plus halo strip, one PNG per piece; sheets are split by connected parts.
3. **Anchors:** neck, shoulders, hips, elbow/knee/wrist/ankle circle centres, eye line. Measured in code and checked on
   an overlay sheet for the owner.
4. **Layered style:** a generic, data-driven `"layered"` rig style in `code_engine`. A style JSON maps each bone of our
   existing rig to an image, a pivot and a z-order. Segments rotate about their round joint ends, which hide the seams.
   The existing actions and IK drive it unchanged.
5. **Proof:** a 6 s render in `office_night` with:
   - **walk:** thigh and shin forward-kinematics cycle;
   - **talk:** head_talk and head_neutral alternate;
   - **shrug:** shoulders up, palm-up hands, worried head;
   - **head shake:** annoyed head, ±10° about the neck.
6. **Output:** contact sheet plus mp4. Video 1 is re-checked at 768/768.

Files: plan `code_engine/layered/planner.plan.json`; art goes to
`studio-work/_scratch/layered/planner/art/` (not committed until approved).
