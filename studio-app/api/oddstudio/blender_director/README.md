# Blender Director: Action Library (generic, story-JSON driven)

Input: any story JSON (`panels[].scene` piles/slots/furniture, `beats[].steps[panel][]` with `who`, `action`, `emotion`, `target`, `seconds`).
Output per actor: a full-length driving video (720x960, 24 fps), `track.json` (per-frame head, wrists, held object, active tools) and `plan.json` (every grab, release and tool event with its time and slot).
Wan only repaints the look. The kit draws every prop, the faces, captions and the end card from the events.

## How a step is compiled
1. Time: `seconds` if given, otherwise the beat length is shared out by the default durations below.
2. Place: `target` is looked up in the scene (pile, slot grid, furniture). The actor walks there first if he is away from it, turning to face it.
3. Emotion sets amplitude and standing posture (see table). The same action looks different when tired, frustrated or proud.
4. Slots fill automatically (row by row from the bottom); a placed block's row sets how high he reaches.
5. Every action ends by returning to rest posture (plus the emotion posture), so actions chain cleanly.

## Emotions (same names as the engine)
| Emotion | Amplitude | Standing posture |
|---|---|---|
| calm | 1.00 | neutral |
| happy | 1.15 | head slightly up |
| unsure | 0.85 | head tilted, nodded forward |
| frustrated | 1.30 | shoulders raised, head forward |
| tired | 0.70 | slouched, head low, shoulders down, knees soft |
| proud | 1.10 | chest out, head up, shoulders up |
| satisfied | 1.05 | head slightly up |

## Actions (32)
Default duration in seconds. "Events" are what the kit receives.

| Action | Default | What he does | Events |
|---|---|---|---|
| idle | 2.0 | stands facing camera, breathing, slow head glances | none |
| walk_to | 1.0 | turns to the target and walks (arms swing) | none |
| pick_up | 1.3 | walks to the pile, crouches with feet planted, grips, lifts to carrying height | grab (object, source) |
| carry | 0.8 | turns and walks holding the object at chest height, leaning back a little | none |
| place | 1.1 | carries if needed, reaches the slot height, sets it down, lets go, relaxes | release (destination, slot, row, col) |
| nudge | 1.2 | draws the hand back, pushes, overshoots, recovers | none |
| inspect | 2.0 | leans in, hand to chin, head scans | none |
| measure_tape | 2.5 | bends in, takes the tape end, pulls along the edge with head following, holds and leans closer, slides back, taps twice | tool_on / tool_off tape |
| spirit_level | 2.5 | lays the level with both hands, rocks it, head follows the bubble | tool_on / tool_off level |
| frown | 1.5 | faces camera, fists, raised shoulders, head shake | none |
| sigh | 2.5 | faces camera, breathes in (shoulders up), long breath out (shoulders drop, sag) | none |
| slump | 2.0 | rounds the spine, shoulders fall, knees soften, head sinks | none |
| shrug | 1.5 | faces camera, shoulders up, forearms out, hold, release | none |
| nod | 1.0 | two nods | none |
| proud_pose | 2.0 | hands on hips, chest out, small heel rock | none |
| sit | 1.5 | walks to the chair, lowers to seated, hands on lap | none |
| stand_up | 1.2 | leans forward and rises | none |
| sleep | 3.0 | sits, lies down along the bed, slow breathing | none |
| wake_up | 2.5 | sits up, stretches, yawns, rubs an eye | none |
| use_phone | 3.0 | phone at chest, head down, thumb moves | tool_on / tool_off phone |
| type_laptop | 3.0 | both hands forward, fast wrist movement, head on the screen | tool_on / tool_off laptop |
| read | 3.0 | holds a book, head scans, turns a page | tool_on / tool_off book |
| eat | 3.0 | two bites: hand to mouth, hold, back | tool_on / tool_off food |
| drink | 2.5 | lifts a mug, tips the head back, lowers | tool_on / tool_off mug |
| run | 1.5 | long fast stride, forward lean, bent arms pumping | none |
| jump | 1.2 | crouch with arms back, launch with arms up, land absorbing | none |
| point | 1.5 | turns to the target, arm out toward it, head looks too | none |
| wave | 2.0 | faces camera, arm out, forearm waves | none |
| laugh | 2.5 | head back, hand on belly, shoulders and body shake | none |
| cry | 3.0 | head down, hands to face, shoulders shake | none |
| celebrate | 2.5 | arms up in a V, two jumps | none |
| think | 2.5 | hand on chin, head tilted, eyes drift up | none |

## Adding a new action
Write one function in `engine.py`: `@action("name", default_seconds, min_seconds)`. Use the channel helpers (`P` to move poses, `osc` for repeated motion, `crouch` for planted-feet bends, `ev` to emit kit events). No compiler change is needed.

## Not in the driving video on purpose
Blocks, tape, level, phone, laptop, book, mug, food, heap, wall, furniture, faces and captions. Wan would invent a different shape each time, so the kit draws them from the events and tracks.

## Where it lives and how it runs (in the studio)
* Code: `studio-app/api/oddstudio/blender_director/` (`engine.py` and `director.build()` are pure Python; `rig.py` and the render loop need `bpy`).
* The pipeline step is the `blender_director` job (`job.py`): story JSON -> one run per actor per panel -> `driving.mp4`, `track.json`, `plan.json` stored with the job
  (`blender-director/job<id>/<panel>/<actor>/`). `render: false` compiles only (plan.json, no bpy): a fast, free check of the acting and of the kit events.
* API: `POST /api/explainer/blender-director/runs {story, render}` (a story that cannot be acted is refused at once with its reason) and `GET .../runs/{job}`.
* The job has its OWN queue (`oddstudio:jobs:blender`): the default worker never receives it. Deployment proposal: `docs/BLENDER-DIRECTOR.md`.
* Tests (no bpy, no paid call): `tests/test_blender_director.py`. One of them fails CI when `code_engine/actions*.py` gets an action that has no Blender version here.
* No paid provider is called anywhere in this package. The image-to-video repaint (Wan 2.2 Animate) is a LATER step that needs the owner's go and a price shown first.
