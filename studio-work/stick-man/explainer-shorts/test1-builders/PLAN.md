# Test 1: two builders (Path A, Explainer Short). REPLACED on 2026-11-29 by `../video1-perfectionist/PLAN.md` (kept for reference).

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

## Prices and alternative routes (read-only research, 2026-11-28; nothing bought, no account made)

### WaveSpeed (the planned route)
| Model | Price | Source |
|---|---|---|
| nano-banana 2.1 edit (sheets) | ~$0.04 + $0.002 per reference image | wavespeed.ai/pricing |
| Seedance 2.0 i2v / reference-to-video, 480p | ~$0.108-0.216/s (pages disagree) | wavespeed.ai/models/bytedance/seedance-2.0 |
| Seedance 2.5 i2v, 480p | ~$0.16/s; reference-to-video not confirmed | wavespeed.ai/models/bytedance/seedance-2.5/image-to-video |
| OpenAI gpt-image-2 / 2.5 / 2.6 (grid; all on our key) | $8 in / $30 out per M image tokens; ~$0.20-0.30 per 1536x1024 high | developers.openai.com/api/docs/pricing |

### Pollo API (docs.pollo.ai), alternative
| Model | Reference-to-video endpoint | Max refs | Duration | Resolutions | Audio | $/s 480p | $/s 720p |
|---|---|---|---|---|---|---|---|
| Seedance 2.5 | not listed on Pollo | - | - | - | - | - | - |
| Gemini Omni 1.2 Flash | POST /v1/generation/google/gemini-omni-1-2-flash/video (`input.refs`) | 13 (image or video) | 3-15 s (default 5) | 360p, 720p, 1080p, 4K (no 480p) | not stated | n/a | not stated |
| Wan 3.0 | POST /v1/generation/alibaba/wan-v3-0/video (`input.refs`) | 10 images (22 refs total incl. 5 videos, 5 audios) | 2-30 s (default 5) | 480p, 720p, 1080p | `generateAudio` (default ON: dialogue, music, SFX); voice via audio ref | not stated | not stated |
| Vidu Q4 Preview | not listed (Q3 Pro is the newest Vidu) | - | - | - | - | - | - |
| Kling 4.0 | POST /v1/generation/kling-ai/kling-v4/video (`input.refs`) | 10 images (+5 videos, 3 voice refs) | 3-30 s (default 10) | 720p, 1080p (no 480p) | no on/off field; voice via 5-30 s audio ref | n/a | not stated |

Sources: docs.pollo.ai/llms.txt, /google/gemini-omni-1-2-flash.md, /alibaba/wan-v3-0.md, /kling-ai/kling-v4.md, /pricing.md,
/quick-start.md. **Prices not verified:** api.pollo.ai/pricing returned HTTP 403 to automated fetches; the docs only say
"Top-up packages start at $80" (no per-model rate, no credit-to-USD rate). Generated videos are kept for two weeks.
**Terms not verified:** no Pollo terms of service, API terms or privacy policy could be reached (pollo.ai returned 403; the
docs link to none). Commercial use, output ownership and use of uploads/outputs (training, sharing) are UNKNOWN.
Before using Pollo: owner opens api.pollo.ai/pricing and the pollo.ai footer legal pages in a browser. Notes: Pollo's
minimum top-up ($80) is above this test's $10 ceiling; Wan 3.0 audio must be turned off (`generateAudio: false`) for
"no dialogue, no music"; Kling 4.0 and Gemini Omni have no 480p tier.
