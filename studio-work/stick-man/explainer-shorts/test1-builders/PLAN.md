# Test 1: two builders (Path A, Explainer Short). PLAN ONLY, nothing generated yet.

Message: "It doesn't have to be perfect, just start." 8 panels, 15 s, one set, no dialogue, no music.
Purpose: test the WHOLE-FRAME route (image model + Seedance) for drift, shaded (A) vs flat (B), against the puppet route.

## Inputs
- Perfectionist: `_shared/cast/new-style/MASTER-flat-cap-man.png` (approved).
- Just-starter: `_shared/cast/new-style/candidate-1751_fa0bbd.png` (yellow backwards cap). NOT approved yet: owner must approve.

## Character tags (pasted into every prompt)
FLATCAP: "Flat-cap man: a stickman with a large round white head, a brown herringbone flat cap, grey hair tufts sticking out
at both sides, big round eyes with black pupils, pink blush on both cheeks, thin black stick arms and legs, rounded black
mitten hands, rounded black shoes, a small white blob torso, a soft grey oval shadow under his feet."
YELLOWCAP: "Yellow-cap guy: the same stickman build with a large round white head, a mustard-yellow baseball cap worn
backwards, sleepy half-closed eyes with heavy lids, a small flat mouth, no blush, thin black stick arms and legs, black
hands, rounded black shoes, a small white blob torso, a soft grey oval shadow under his feet."

## Locked style paragraph
A (shaded): "Simple 2D cartoon. Clean bold black outlines of even weight. Characters keep the soft grey shading on the head
and torso exactly as in the reference images; everything else is flat solid colour. Background: one flat solid pale beige
colour (#F2EBDD) with a single dark floor line; no gradient, no texture. At most 3 props per panel. No fades, no motion
blur, no text, no speech bubbles, no logos. Avoid: redesigning the characters, changing cap colour or shape, adding hair,
clothes or fingers, 3D or photorealistic rendering, extra shading, lighting effects or shadows other than the grey oval
under each character."
B (flat): same paragraph, but the second sentence becomes: "Characters have NO shading: pure white head and torso, flat
solid fills only, black outlines."

## Panels (seconds)
1 (1.5) Wide: both builders stand beside a small pile of wooden planks; flat-cap man holds a yellow tape measure, yellow-cap guy holds a hammer.
2 (2.0) Flat-cap man measures one plank with the tape, squinting, tongue out in concentration.
3 (2.0) Yellow-cap guy hammers the first plank onto a low wooden frame, grinning.
4 (2.0) Flat-cap man rubs out a pencil mark and measures again, frowning.
5 (2.0) Yellow-cap guy stands next to a half-built small wooden shed frame, relaxed.
6 (2.0) Flat-cap man pulls his plank apart in frustration, the tape measure tangled round his arm.
7 (2.0) Yellow-cap guy stands proudly beside a finished small wooden shed, both arms up.
8 (1.5) Flat-cap man stares at the shed, then smiles and picks up a hammer.

## Calls (per version; versions A and B are identical except for the style paragraph)
1. Character sheet x2 (one per character): WaveSpeed google/nano-banana-2.1/edit, reference = that character's image.
   Prompt: "<TAG>. Character model sheet on a plain white background, five views in one row, evenly spaced, same size:
   front view neutral, side view facing right neutral, front view happy, front view frustrated, front view surprised.
   Keep the character exactly as in the reference image. <STYLE A|B>"
2. Storyboard grid x1: OpenAI images/edits, model gpt-image-2 (or 2.5/2.6, same token rates), references = both sheets.
   Prompt: "A storyboard grid of 8 equal panels, 4 columns x 2 rows, thin white gutters, panels numbered only by order (no
   text). The two characters are exactly the characters on the reference model sheets. <FLATCAP>. <YELLOWCAP>.
   Panel 1: ... Panel 8: (the 8 lines above, in order). <STYLE A|B>" size 1536x1024, quality high.
3. Video x1: WaveSpeed bytedance/seedance-2.0 reference-to-video, 480p, 15 s (verify the endpoint takes 2 references and
   15 s before running), references = [sheet(s), grid].
   Prompt: "Animate the story shown in the storyboard grid, panel by panel in reading order (left to right, top row then
   bottom row), about 2 seconds per panel, hard cuts between panels, one static flat set. The characters must match the
   model sheets exactly in every frame: <FLATCAP>. <YELLOWCAP>. Simple, snappy 2D cartoon motion. No dialogue, no lip
   movement, no music, no text. <STYLE A|B>"

## Drift check after the runs (A vs B)
Per panel and per second of video, score each character 0/1 on: cap shape and colour, hair tufts, blush, eye style, limb
thickness, hand shape, torso shape, ground shadow. Report the drift count for A and B and the worst frames.
