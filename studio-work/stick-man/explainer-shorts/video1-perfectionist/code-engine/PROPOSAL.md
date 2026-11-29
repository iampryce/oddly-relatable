# Code engine: from `anim.py` to a reusable module (PROPOSAL, not built)

`anim.py` (the owner's Video 1 code-animation test) draws everything with vector shapes (pycairo), keyframes it and pipes
raw frames to ffmpeg. Measured 2026-11-29 in a throwaway Debian container on the studio server: 32.0 s, 1080x1920,
24 fps, 768 frames rendered in **68 s** of CPU, cost $0. Needs only pycairo + the cairo library + ffmpeg (no Chromium).

## 1. Module layout (`studio-app/api/oddstudio/code_engine/`, standard library + pycairo)
| File | Holds | From `anim.py` |
|---|---|---|
| `tracks.py` | `Track`, `Rig` (keyframes, smoothstep ease, `move`/`set`), `ss`, `clamp`, `ik`, `rot` | as is |
| `draw.py` | drawing primitives: `line`, `blob`, `quad`, `rgb`, rounded box, text label, end card | split out |
| `characters.py` | a `Character` spec (data): name, headgear (`cap` / `messy_hair` / ...), colours, limb lengths, blush; `draw_char(c, pose, spec)`; `draw_face` with the expression parameters (eye, brow, mouth curve/open, pupils, happy, shake) | `draw_char`, `draw_face`, headgear branches become spec-driven |
| `props.py` | `Block` (size, colours, grips), and the prop registry (later: tape measure, level, hammer) | `draw_block`, `grips` |
| `sets.py` | a `Set` spec: wall/floor colours, floor line, camera zoom, the heap layout and the wall slots as data | `draw_set`, `HEAP`, `WALL` |
| `actions.py` | the ACTION LIBRARY: one function per physical beat, each writing keyframes onto a rig for a time window, e.g. `pick_from_heap`, `inspect(emotion)`, `turn_over`, `set_down`, `sigh`, `stare`, `slump`, `carry_to_wall`, `place_block(crooked=False)`, `shrug`, `step_back_proud`, `blink(times)` | the bodies of `build_perf` / `build_cons`, cut into reusable beats |
| `timeline.py` | builds both rigs from a BEAT TABLE and resolves the per-frame pose | new |
| `render.py` | `render(spec, out, fps=24)`: frames to ffmpeg (or PNG stills for previews), two-panel or single layout, labels, end card | `frame`, `panel`, `__main__` |

## 2. The beat table drives the timeline
Input = the same table as the plan (beat, seconds, PERFECTIONIST action, CONSISTENCY action), with each action written as
`verb(args) + emotion` from the action library, e.g.
```json
{"layout": "two_panel", "labels": ["PERFECTIONIST", "CONSISTENCY"], "set": "heap_left",
 "characters": {"top": "flat_cap_man", "bottom": "messy_hair_builder"},
 "beats": [
   {"s": 6, "top": "pick_from_heap; inspect:frown", "bottom": "pick_from_heap; place_block; nod"},
   {"s": 6, "top": "turn_over:unsure",              "bottom": "place_block; calm"},
   {"s": 6, "top": "set_down; pick_up; sigh",       "bottom": "place_block:stack; pleased"},
   {"s": 6, "top": "stare:frown_harder",            "bottom": "place_block:crooked; shrug"},
   {"s": 6, "top": "slump:deflated",                "bottom": "place_block; step_back:proud"}],
 "end_card": {"s": 2, "text": "Consistency beats perfection. Just start."}}
```
`timeline.build(spec)` walks the beats, gives each action its window inside the beat, keeps prop state (which block is
where) across beats, and adds idle breathing and blinks. An unknown verb is refused with the list of known verbs (the
AI writer may only choose from the library, like the existing tone list). The script writer (GPT, per the studio rule)
then only has to produce this JSON from the beat table.

## 3. As an engine-layer provider
A `CodeEngine` adapter in `engine_adapters.py`: provider `code`, model `code-engine`, modes `("spec",)` (a new mode: the
request carries the beat-table JSON instead of a prompt), any duration up to e.g. 120 s, resolutions 720p/1080p, aspect
9:16 / 16:9 / 1:1, audio off. `price = Price(per_second={"720p": 0.0, "1080p": 0.0}, unit="local CPU", ...)`,
`terms = Terms("yes", note="our own code and drawings")`, `key_env` not needed (key_present returns True). So
`estimate_cost` returns $0 with the assumption "local CPU, about 2 s of render per output second on the worker", the
spend guard passes (ceilings and the approve flag do not apply to $0 calls: approve is only required when the estimate
is above $0), and the generation record is written as for every provider (spec hash as the input hash, output path,
render seconds). `submit()` runs `render.render(...)` in the worker job and returns the output path; music is added with
`assemble.add_music` (trim + 1 s fade).

## 4. What the server worker needs
- `python3-cairo` (pycairo) and `libcairo2` from Debian, plus `fonts-dejavu-core` (already there) or the chosen label
  font (Poppins, OFL licence) copied into the image.
- ffmpeg: already in the worker image.
- One Dockerfile line in `studio-app/api/Dockerfile` (`apt-get install ... python3-cairo`), which means one deploy; the
  venv must see the system package (or `pip install pycairo` with `libcairo2-dev` at build time).
- CPU: about 70 s per 32 s video at 1080x1920 (measured); one render at a time fits the existing single-heavy-job rule.

## 5. Order (each its own commit, after the owner's go)
1. `tracks.py`, `draw.py`, `characters.py`, `props.py`, `sets.py` split from `anim.py`; a test that the split renders
   the same frame as `anim.py` at a few timestamps (pixel hash).
2. `actions.py` + `timeline.py` + the beat-table spec; Video 1 rebuilt from the table renders like `anim.py`.
3. Dockerfile line + `CodeEngine` adapter + worker job; a dashboard button later.
