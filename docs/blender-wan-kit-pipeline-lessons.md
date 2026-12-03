# Blender director + Wan + kit: lessons and rules (updated 3 Dec 2026, evening)

## DECISION 3 Dec 2026: the kit-drawn rig replaces Wan for the character
Wan (WaveSpeed animate-2) kept inventing or losing the face when the head turned, brought back a grey shadow and cream background, spun the head, and cost $0.04 per generated second. The user chose the tutorial route (SHIN LOGIC, "How to make VIRAL 2D Stick figure Animation Shorts", Blender Grease Pencil with swappable drawings driven by switch bones), rebuilt in our own pipeline. Zero cost per clip, no face drift, no shadow.

How it works (files in outputs `bd/kit/`, `bd/engine.py`, `bd/rig.py`, `bd/overlay.py`, `bd/sets.py`, `bd/tools_art.py`, `bd/typing_overlay.py`, `bd/logo_card.py`):
1. Blender (headless, `director.py`) acts the story and writes `track.json` per frame: head, neck, root, shoulders, elbows, wrists, hips, knees, feet, head yaw, plus holding/tools. Pass a huge stride (100000) to get the track without rendering frames. `director.py <story.json> <panel> <actor> <outdir> [stride]`. Story scene fields: `piles[].x`, `slots[].x0off`, `start_x`, `set`.
2. The Blender rig carries the MASTER's proportions (`engine.PRO`). Never retarget; draw exactly at the joints.
3. `draw_exact.py` draws each frame: limbs as one polyline per limb, shoes and mitten hands cut from the master, flat-bottomed triangle torso (shirt colour from `VARIANT.shirt`), legs rooted at the torso's bottom corners and arms at its top corners, an always-drawn neck line from the torso top to the head, head view chosen from yaw. Env: `PW`/`PH` (panel size), `SCALE`, `CENTER`, `VARIANT` (cap recolor, glasses, shirt), `TORSO`, `BGC` (background key colour). It also writes a hands-only RGBA layer (`front/`) and `track_draw.json`. Scale about CENTER is p' = S*p + C*(1-S), so any similarity map is reachable by choosing C.
4. Faces (`face2.py`): generated FACELESS 5-view head sheet (`heads_fl/`) as base; eyes, lids, brows, mouth drawn per view with anchors; emotions from the plan (calm uses a neutral mouth, NOT a smile; happy, unsure, frustrated, tired, proud, satisfied); automatic blink.
5. `overlay.py` composites each frame: the set background (`sets.py`, chosen by the story's `set`), scenery (heap, wall plinth, placed blocks), contact shadows under the feet, the character (chroma-key cut-out, edge un-blend), then props: the tool bag, tape and level (`tools_art.py` sprites), and the hands layer ABOVE held props so things look gripped.
6. `build_format.sh <landscape|shorts>` runs the whole build for a YouTube-ready shape (about 8 minutes each on the 2-core workspace; `SKIP_RENDER=1` re-stacks and re-types without redrawing). Landscape: 1920x1080, panels 960x1080 side by side, SCALE 0.6525, CENTER 596.6,1033.4, `--bw 52 --bh 39`. Shorts: 1080x1920, panels 1080x960 stacked, SCALE 0.58, CENTER 708.6,760, `--bw 46 --bh 35`. Both add label pills, a thin divider, the typing end line, a dusk logo card and the Atlas music, 37 s total. `build_video.sh` (720x1920 stack) is the older form; `finish.sh` is its finishing pass.

## Look and style (decided this session)
- Set `construction_sunset` (`sets.ConstructionSunset`): layered dusk sky, sun glow, clouds, two hazy skylines with lit windows, half-built tower with scaffolding, tower crane, hoarding fence, cracked concrete. Layers move slightly against the character's walk (parallax), clouds drift, the sun glow breathes, the crane hook sways. Set functions are registered in `sets.SETS`; adding a set is one class.
- Shirts: Perfectionist blue [88,140,214] (light grey cap, glasses), Consistency orange hi-vis [240,140,40] (brown cap). Alternatives previewed: green/purple, red/yellow.
- Text: Inter (ExtraBold labels, Black end line) from `/usr/share/fonts/opentype/inter/`. Labels are dark rounded pills with a coloured dot (blue / yellow). The end line "Consistency beats perfection. / Just start." TYPES OUT over the last scene seconds on the empty concrete strip (no separate white message card; the user asked for this), then a dusk logo card (Mister Archibald, Follow for more) for 2 s.
- Channel brand: Mister Archibald (@misterarchibaldtv); logo `bd/profile_archibald_800.png`.

## Layout rules
Characters are small relative to the set: heap x=-0.46, wall `x0off=0.20` (columns 0.35 / 0.50 / 0.65), `start_x=-0.9` so both characters WALK IN from the left edge; the gap heap-to-wall is about five character widths. The first scale (0.74, heap -0.28) crowded everything and left no room to walk: the user flagged it twice ("the ratio is the issue"). Keep the character small relative to the set and spread the world distances.

Perfectionist acting (Video 1 beat 1, 11 s): walks in carrying a tool bag (`bring_bag`), sets it down, opens it (`unpack_bag`), takes the tape out (`tool_in_hand`), then measures. Held tools are drawn in the hands from `tool_in_hand` until `tool_off`; the bag hangs from the right wrist while `holding=='bag'`.

## Audio (decisions)
- Music: the user's licensed-looking Atlas Audio "inspirational" track (`atlasaudio-inspirational-636499.mp3`, 3:28) is THE studio music bed. First 37 s, volume 0.45, fade in 1.2 s, fade out under the logo card. Licence CONFIRMED by the owner on 3 Dec 2026 (free, usable for the channel).
- Synthesised effects (`bd/audio.py`, numpy) and the generated music sounded fake and noisy: the user rejected them. Do not use `audio.py` for the final mix.
- Real effects: WaveSpeed `sonilo/v1/text-to-sfx` ($0.002 per clip) with one-shots for footstep, bag set down, zip, tape ratchet, brick on brick, level tap; also `google/lyria-3-clip/music` ($0.04, not needed now). Seven predictions were generated (about $0.06). The output host (cloudfront) is blocked from the workspace AND from the Mac's connected shell, so files must be downloaded from a normal Terminal on the Mac to `~/Downloads/kit-sound/`, then staged. Status: not downloaded yet; v17/landscape/shorts have music only.
- Mix rules for the effects: sparse and quiet, music stays the main sound; footsteps much quieter; add a soft key click for the typing.
- Pollo (pollo.ai) account has 1 credit; the user was weighing about 17k NGN. Not needed for sound. A Pollo AI restyle of the kit video would reintroduce face drift, so only as a one-off test.

## Lessons
- Do not draw the Blender body shape; match the master (tiny pale triangle torso, long thin limbs, big head, black mitten hands, flat shoes).
- Yaw/bend rate limits in `engine.mv` (yaw |delta|/170 s, bend |delta|/230 s) remove 360-degree head spins.
- Hands and shoes cut from the master by morphological opening (15 px disc), smooth the alpha.
- Anything held must look held: hands above the prop, tools actually drawn (not rectangles), tools at the hands not floating at the block.
- Cutting the character out by "non-white" leaves white holes between the legs and fringes: draw on a key colour (magenta) and un-blend the edge. Keep the intermediate lossless (yuv444, crf 0) or h264 chroma bleeds the key colour.
- The head must always be joined to the torso by a neck line, or it floats off in a bent pose.
- Characters should not smile by default.
- Both panels share the same background, so add a thin divider line between them.
- The output shape matters: 720x1920 was not a YouTube shape. Build 16:9 (1920x1080) and 9:16 Shorts (1080x1920).
- A 5 s test is the right unit before a full render.
- Workspace limits: only package registries and a few hosts are reachable; WaveSpeed and Pollo output hosts are blocked, so any generated media needs the user's Terminal or an attachment.

## Still open
Hand gestures (open, fist, point, grip) as switchable sprites; looking-down head view unused; far eye in three-quarter views not narrowed; brows faint; side-view eye and mouth small; legs straight; head can move ~77 px in one frame at the fastest turn; camera moves; real sound effects (waiting on the user's download); prop library (phone, laptop, book, mug, food, furniture); 17 untested everyday actions; story-to-JSON; dashboard end-to-end build with a preview and AI chat-correction loop (see the dashboard spec doc); publishing terms. Optional: one Seedream background plate (about $0.03) as a more photographic set.

## Earlier rules (Wan era, still valid for the overlay and acting)
1. Driving videos contain only the body. No blocks, tools, phone, laptop, food, furniture. The kit draws them from `plan.json` events and `track.json`.
2. Every prop interaction needs a prop-less readable pose. Carry: both forearms out in front, hands together at chest/belly height.
3. Props are drawn where the hands were at the event (grab, release, tool_on), never at a fixed spot.
4. The actor walks along the wall and fills columns right to left, row by row from the bottom. The wall stands on a plinth. Scenery is drawn behind the character.
5. Wan-only facts kept for reference: outputs 544x736 at 30 fps, zooms and sizes the character from the reference (72%-height reference), invents a face on a blank head.
6. Self-hosting notes (if Wan is ever needed again): Wan 2.2 is Apache 2.0; 14B needs about 24 GB at fp8; Modal Starter ($30 monthly credit) is the best fit, RunPod network volumes as fallback.
