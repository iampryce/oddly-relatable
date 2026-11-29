# Code engine build plan (owner, 2026-11-29). Phase 1 built 2026-11-29 (see CLAUDE.md); Phase 2 waits for the owner's go.

Source needed on this Mac: `code-engine-v1.zip` (the v4 version: `anim.py` = characters, timeline and Video 1 story;
`bgs.py` = three sets; `render_set.py` = render with a chosen set), saved into this folder. Reference render:
`video1_code_v4.mp4`. Video 1 final = `render_set.py B` (sunset building site).
PERFECTIONIST = glasses, neat hair, blue shirt and tie; places ONE block and keeps fixing it.
CONSISTENCY = yellow hard hat, orange shirt, tool belt, tan gloves; builds the full wall.
Rules: main branch, small commits, no AI attribution, push when CI is green and no Deploy is running, no paid calls.

## Phase 1: port and run on the server (first; report, then wait for the owner's go)
1. Package `code_engine/` in studio-app: `timeline.py` (Track/Rig keyframes), `rig.py` (characters, IK, faces),
   `props.py` (blocks), `sets.py` (three sets), `layout.py` (two stacked panels, labels, end card), `render.py`
   (cairo frames to ffmpeg). Output must match `render_set.py B`.
2. Video 1 story (heap, wall, keyframes) in `stories/video1_perfectionist.py`, separate from the engine.
3. Engine layer provider `code`, $0 (spend guard skips it); renders run as a worker job; cairo + pycairo in the worker
   image (report the image size change).
4. Music via the existing `assemble.py` `music=` / `add_music()`.
5. Tests: 3 frames at fixed times (size, non-blank); a 2 s smoke render in CI.

## Phase 2: cast builder and sets
Character spec: body width, shirt/shoe/glove colours, headgear (none / neat hair / hard hat / cap / messy hair),
accessories (glasses, tie, pencil, tool belt). Both Video 1 characters as presets. Sets = a library with ID + preview. Characters are per story: there is no fixed
cast. Presets are starting points, and every story can define new characters.

## Phase 3: action library and story spec
Named actions with parameters: walk_to, pick_up, carry, place, nudge, inspect, turn_over, frown, sigh, slump, shrug, nod,
proud_pose. A story = a JSON spec (cast, set, props, per-panel timed actions) rendered with no new code. Rebuild Video 1
from a spec and check it matches.

Music library (with Phase 3, DECISIONS E-9): a dashboard page to upload tracks with title, source, licence
(`youtube_only` | `all_platforms`) and mood tags. The spec carries a `mood`; the render picks a matching track not used
in the last 5 rendered videos (ties: least recently used), trims it to the video and adds the 1 s fade (existing
`code_engine/music.py`). Which track went on which video is recorded, so the 5-video rule and licence checks have data.
No matching track: render silent and say so, never fall back to an unlicensed track. Phase 6 publish step: a
`youtube_only` track blocks the TikTok and Facebook switches with a visible flag until the owner swaps the track.

## Phase 4: dashboard
Explainer Short flow: script table -> cast (presets + builder) -> set picker -> beat actions -> preview stills -> render
-> approve -> export with music.

## Phase 5: story and spec automation
a. Story: OpenAI API with the stored story prompt -> beat table JSON (labels, end card, beats with seconds + per-panel
   action and emotion); editable; approved before the next step.
b. Spec: Anthropic API converts the approved beat table into the Phase 3 spec using only existing presets, set IDs and
   library actions; validated against the JSON schema; beats needing a missing action are flagged "new action needed",
   never guessed; approved before rendering.
c. Render with the code engine.
Both API keys as server secrets; each call's cost logged; both steps under the spend guard with a per-video cap.

## Phase 6: publishing (build after Phase 4)
A Publish step after Approve: per-platform switches (YouTube, TikTok, Facebook), title, caption, hashtags, scheduled
time. Facebook: Reels via the Graph API to our own Page. YouTube: videos.insert; one test upload, report whether it
lands private or public. TikTok: Content Posting API flow + the audit application; until it passes, the dashboard marks
TikTok "manual upload". Tokens are server secrets. Brand name: Mister Archibald (the account is the owner's studio
Google account; not written here while the repository is public).

## To record (CLAUDE.md + DECISIONS.md)
Explainer Shorts = code engine, a new cast and set per story, ChatGPT writes stories, Claude writes specs.
Remake Audio = WaveSpeed stickman style with Pollo.
