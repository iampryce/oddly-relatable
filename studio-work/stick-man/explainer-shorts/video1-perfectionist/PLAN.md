# Video 1: Perfectionist vs Just Started. PLAN ONLY, nothing generated. Replaces Test 1 (`../test1-builders/PLAN.md`).

**Format:** 30-32 s, 9:16 (1080x1920), two stacked panels on the SAME set, one character per panel, never both in one
frame. Panel labels (owner, 2026-11-29): top = **PERFECTIONIST** (flat-cap man), bottom = **CONSISTENCY** (the consistency builder). Message: "Consistency beats perfection. Just start."

## Cast
- Perfectionist: flat-cap man, `_shared/cast/new-style/MASTER-flat-cap-man.png` (approved 2026-11-28).
- Consistency builder: **[file the owner picks]** from `_shared/cast/new-style/candidate-*.png` (must be approved before any run).

## Set (free, drawn by the kit)
One flat outlined set rendered ONCE by the code kit (`_shared/kits/kit-proof`, like `flat-set-test/`): plain pale beige
wall (#F2EBDD), one floor line, a stack of grey concrete blocks on the left, nothing else. Rendered 1:1 at 1024x1024 as
`set-plate.png`; the same plate is the set reference for every clip of both panels, so the set cannot drift.

## Shot list (clips about 6 s; both panels cut on the same beats)
Each clip = one Seedance 2.0 reference-to-video call, 480p, 1:1, 6 s, audio OFF. References: @Image 1 = the panel's
character master, @Image 2 = set plate, @Image 3 = last frame of the panel's previous clip (from clip 2 on, for
continuity of the wall and the pose).

| # | Time | TOP: PERFECTIONIST (flat-cap man) | BOTTOM: CONSISTENCY (consistency builder) |
|---|---|---|---|
| 1 | 0-6 | Stands by the block pile, picks up block 1, turns it over, frowns | Picks up a block and drops it in place on the floor line, nods |
| 2 | 6-12 | Holds a yellow tape measure against block 1, squints, measures again | Lays blocks 2-4 in a row, quick and relaxed; the first row is done |
| 3 | 12-18 | Lifts block 1, rotates it, sets it back down, checks it with a spirit level | Second row: one block goes in crooked; he looks at it, shrugs, keeps going |
| 4 | 18-24 | Erases a pencil mark on block 1, measures it again; still only block 1 | Wall now waist high, crooked block still visible, he keeps stacking |
| 5 | 24-30 | Looks down off the bottom of his panel, sighs, finally reaches for block 2 | Places the last block, steps back beside a finished chest-high wall, dusts off his hands |
| end | 30-32 | (frozen last frame) | (frozen last frame) + end card over both panels: "Consistency beats perfection. Just start." |

**Prompt template per clip:** "@Image 1 is the only character: <TAG>. @Image 2 is the set: keep it exactly (plain beige
wall, floor line, block pile). [From clip 2: @Image 3 is where the previous shot ended: continue from that pose and wall.]
Action: <clip action>. One character only, static camera, simple snappy 2D cartoon motion. No dialogue, no lip movement,
no music, no text. Simple 2D cartoon, clean bold black outlines of even weight, flat solid colours, the character's soft
grey head shading exactly as in @Image 1. Avoid: redesigning the character, changing the cap, adding fingers or clothes,
3D or photorealistic rendering, extra shading or lighting, any second character."
Tags: FLATCAP as in `../test1-builders/PLAN.md`; the consistency builder's tag is written once the owner picks the file.

## Narration (74 words; at about 2.5 words per second about 30 s, timed to the clips; line 6 is the end card)
1. (0-6 s) "Two builders. Same pile of blocks. Same wall to build. Different habits."
2. (6-12 s) "This one wants every block perfect, so he measures it. Then measures it again."
3. (12-18 s) "This one just lays a block down. Then another. Then another, every single day."
4. (18-24 s) "Sure, one of his blocks goes in crooked. He shrugs and keeps on building."
5. (24-30 s) "By the end, perfect is still stuck on block one. Consistent has a whole wall."
6. (30-32 s) "Consistency beats perfection. Just start."

**Voice:** studio TTS = Gemini `gemini-2.5-flash-preview-tts`, voice **Charon** (tts.py default; owner-tested 2026-11-27),
style "warm, calm narrator, slight smile". About 32 s of audio = about 1,000 audio tokens, about $0.01; it needs the
Gemini paid tier. Free fallback: Kokoro (local) or the owner's own voice.

## Assembly (ffmpeg on the server worker; the Mac has no ffmpeg)
1. Concatenate each panel's 5 clips, then hold the last frame 2 s.
2. Scale each panel to 1080x1080 and crop to 1080x960 (the top 60 px and bottom 60 px are wall/floor only).
3. `vstack` top over bottom = 1080x1920.
4. Labels: `drawtext` "PERFECTIONIST" (top-left of the top panel) and "CONSISTENCY" (top-left of the bottom panel),
   bold white with a black outline.
5. Captions: word-by-word from the TTS word timings, burned in as ASS subtitles across the seam between the panels.
6. End card 30-32 s: a white box with "Consistency beats perfection. Just start." over both panels.
7. Voiceover mixed at full level; no music yet.
```
ffmpeg -i top.mp4 -i bottom.mp4 -i voice.wav -filter_complex \
 "[0]scale=1080:1080,crop=1080:960[t];[1]scale=1080:1080,crop=1080:960[b];[t][b]vstack=inputs=2,\
  drawtext=text='PERFECTIONIST':x=40:y=40:fontsize=54:fontcolor=white:borderw=5,\
  drawtext=text='CONSISTENCY':x=40:y=1000:fontsize=54:fontcolor=white:borderw=5,\
  subtitles=captions.ass[v]" -map "[v]" -map 2:a -c:v libx264 -crf 18 -pix_fmt yuv420p -c:a aac -shortest video1.mp4
```
Known limit: 480p clips upscaled to 1080 px wide will look soft; 720p doubles the video price.

## Cost (retry factor 1.5 = one in two clips redone)
| Provider | Item | Price | Seconds / calls | Base | x1.5 |
|---|---|---|---|---|---|
| WaveSpeed Seedance 2.0 reference-to-video, 480p | 10 clips x 6 s | $0.12/s list ($0.108 after 10% off) | 60 s | $7.20 ($6.48) | **$10.80** ($9.72) |
| Gemini TTS (Charon) | narration, about 32 s | about $0.01 | 1-2 takes | $0.01 | $0.02 |
| Code kit (set plate), ffmpeg assembly | | free | | $0 | $0 |
| **Total (planned route)** | | | | **$7.21** | **$10.82** |
| *Note: Pollo Wan 3.0 reference-to-video, 480p (DISABLED)* | 10 clips x 6 s | $0.0498/s (api.pollo.ai/pricing, owner-checked 2026-11-28) | 60 s | $2.99 | $4.48 |

Pollo stays off: no key, terms unknown, and top-ups start at $80. Prices are from the engine layer's adapter data
(`studio-app/api/oddstudio/engine_adapters.py`).

## How it runs (after the owner's go)
Each clip goes through the engine layer and its spend guard (`engines.generate`, engine `wavespeed-seedance-2.0-reference`,
mode reference, 6 s, 480p, aspect 1:1, audio off): capability check, estimate shown, per-run ceiling (each clip $0.72),
daily ceiling, and `approve=True` only after the owner's go. Before that:
1. The owner picks and approves the consistency builder.
2. The owner enables Seedance by name (`ODD_ENGINES_ENABLED=wavespeed-seedance-2.0-reference`; its terms are still
   "unknown"), and tops up WaveSpeed (balance $0.05 on 2026-11-28).
3. Raise the daily ceiling to cover the run (default $20 covers the base cost; the 1.5x case is $10.82).
4. The total above is shown again and the owner says go.

## Pollo test results, 29 Nov (owner's own test on the Pollo free tier)
a. **Setup:** Pollo Wan 3.0 Reference to Video, 480p, 4 s, audio off, two references (character master + set image).
   The character, the set colours and the floor line held across the whole clip.
b. **Blocks:** the model changes the pile instead of adding blocks one at a time. So the set image must show blocks
   scattered on the floor (new set image: `set-plate-scattered.png`), and each clip is ONE beat.
c. **Acting passed:** one mood arc (puzzled, frown, set down, sigh) was readable, shoulders included. Exact gestures
   ("measure with both hands", "shake head") were ignored. Prompts name one beat and one emotion per clip; expect to
   regenerate some clips.
d. **Free tier adds a watermark:** these test clips are not usable in the final video.

Open risks: the second character (the consistency builder is still not picked) and the shrug beat (to test: he lays a
block, one lands crooked, he shrugs, he carries on laying blocks).

## Risks
- Wall continuity between clips (block counts, the crooked block) is not guaranteed by Seedance; the last-frame
  reference helps but may not hold.
- The perfectionist looking "down off his panel" may read oddly; the alternative is a sigh to camera.
- Seedance's output terms for commercial use are not yet checked.
