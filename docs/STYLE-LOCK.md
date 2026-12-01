# Style lock

One drawing style per studio, enforced by code, so characters never drift. The lock is **data**, not code: a JSON file in
`studio-app/api/oddstudio/code_engine/style_locks/` (today `stickman.json`). A future studio (Cinematic, Kids) gets its own file
there; nothing in the compiler, the validator or the art prompts changes.

## The stickman lock (owner, 2026-12-01)

The master is the owner's **cap stickman** (a WaveSpeed image), saved as
`studio-work/_shared/cast/new-style/MASTER-cap-stickman.png`. It replaces the flat-cap man and the earlier mitten-hand master.

**Fixed for every character** (never varies, never described per character):

| Part | Rule |
|---|---|
| Head | large, round, plain **white**, soft grey shading, **no blush** |
| Face | this face style: expressive eyes with heavy lids or brows, a small simple mouth |
| Torso | a **single thin black line**, no torso blob, **no clothes at all** |
| Limbs | **thin black lines** of one even weight |
| Hands | small **open hook hands**: a thin curved line, no fingers, not filled mittens |
| Feet | simple **thin black line feet** |
| Shadow | soft grey ground shadow |

**Per character:** 1 or 2 identity details (headwear, hair strands, facial hair, glasses, one small accessory), with **one accent
colour** allowed on that item (black, white and dark hair browns are neutral).

## Who draws what

- The **code engine draws the whole body** in this style.
- **WaveSpeed supplies only heads:** 8 expressions per character (calm, happy, sad, angry, surprised, tired, unsure, proud), the same
  angle and size every time, generated on plain white and keyed to a transparent background. A new emotion is one registry entry plus
  one head image; the lock's `expressions` map each head to the emotion registry.

## How it is enforced

- A style names its lock (`styles.py`). `cutout_ai` -> `stickman` is enforced now: `compile_story` fills a character's fixed fields
  from the lock (a bare character is white, unclothed, black hands and feet) and flags anything that breaks it as `style_lock` (a
  coloured top, trousers, a skin tone, non-black hands or feet, a second accent colour, or a feature count outside 1-2).
- **`code_vector` is meant to follow the lock too**, so every video matches (owner 2026-12-01). It waits for the code-drawn body in
  this style (single-line torso, hook hands, line feet), which does not exist yet; switching the lock on before then would flag every
  existing code_vector character. Video 1 stays as published.
- **Every art prompt** is built from the lock's own text (`style_lock.prompt`): the identity details, the expression, the style line and
  a negative list. The image model has no negative-prompt field, so the list is written into the prompt.

## Adding another lock

Copy `stickman.json` to `style_locks/<id>.json`, change `fixed`, `spec_rules`, `choose`, `heads`, `expressions` and the `prompt`
templates, and name it in `styles.py`. `tests/test_style_lock.py` builds a second lock in a temp folder to prove no code is involved.
