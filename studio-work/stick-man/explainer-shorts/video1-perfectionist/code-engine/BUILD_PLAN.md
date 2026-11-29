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

## Design rule (owner 2026-11-29, DECISIONS E-10): generic and data-driven
Video 1 is only a test case; nothing is hard-coded to it. Layout: any number of panels, vertical split / side by side /
single, labels and end card optional. Any number of beats and beat lengths. Cast per panel from the story (presets are
shortcuts). Prop registry (data + a draw function). Generic per-panel scene objects (piles, slots, positions). Action
registry with parameters (target, duration, emotion, position); new actions plug in without changing the compiler. Set
library: code-drawn and uploaded images. Music, thumbnail and caption from data and templates. Versioned story schema.
Test: besides Video 1, a deliberately different story (single panel, 3 beats, other set and props) renders with no
story-specific code.

## Build order (owner 2026-11-29): M0 v6 port + Poppins + maintenance --apply; M1 cast and sets; M2 action library and
compiler (story JSON -> render spec; ChatGPT JSON uses our action names, so no paid call); M3 music library; M4 the
Explainer Short screen (story -> review -> cast and set -> preview stills -> render -> Try music -> approve -> export).

## Status 2026-11-29 (evening)
M0 done (v6 port, Poppins, maintenance --apply). M1-M4 built as one dashboard flow, idea-driven (E-12, E-13): character
spec v1 + saved characters, set library + uploaded image sets with previews, prop registry, action registry (15 actions,
7 emotions), compiler for story schema v1 (+ the compact two-panel form), any layout, music library with the licence
rules, Try music, approve, export (mix, thumbnail, caption). Phase 5's Claude spec step is replaced by the compiler
(ChatGPT already writes our vocabulary); a Claude/OpenAI API step stays optional for later.

## Phase 2: cast builder and sets
Character spec: body width, shirt/shoe/glove colours, headgear (none / neat hair / hard hat / cap / messy hair),
accessories (glasses, tie, pencil, tool belt). Both Video 1 characters as presets. Sets = a library with ID + preview. Characters are per story: there is no fixed
cast. Presets are starting points, and every story can define new characters.

## Phase 3: action library and story spec
Named actions with parameters: walk_to, pick_up, carry, place, nudge, inspect, turn_over, frown, sigh, slump, shrug, nod,
proud_pose. A story = a JSON spec (cast, set, props, per-panel timed actions) rendered with no new code. Rebuild Video 1
from a spec and check it matches.

Music library (with Phase 3, DECISIONS E-9). No paid calls.
- Sources, all imported by hand (owner downloads, then uploads in the dashboard):
  - YouTube Studio Audio Library: no API. Licence "YouTube Audio Library" + an "allowed off YouTube" switch.
  - Pixabay Music: the official API (pixabay.com/api/docs) covers only images and videos, no audio endpoint
    (checked 2026-11-29), and Pixabay's terms bar scraping, so no search-and-import; manual import. Licence allows all
    platforms. Store the track's Pixabay page URL, the file name and the download date; tick "Content ID" if the track
    shows Pixabay's shield icon (registered with Content ID: a YouTube claim is likely, disputable; prefer tracks
    without it) and attach the licence certificate Pixabay offers for those.
  - Later: Rivet Records tracks, licence "owned".
- Track record: title, source, page URL, licence, platforms allowed (youtube | tiktok | facebook), content_id flag,
  mood tags (happy, funny, tense, calm, inspiring), duration, waveform peaks (computed by ffmpeg on upload), file.
- Library screen: list with play, waveform, duration, source, licence, platforms, moods; upload, tag, search, filter.
- "Try music" on a rendered video: 3 picks matching the story's mood, not used in the last 5 videos (oldest-used first
  if fewer remain, flagged); shuffle for 3 more; clicking plays a fast low-res preview with the track mixed in;
  "Use this track" makes the final with the 1 s fade (`code_engine/music.py`) and records the track on the video.
- No matching track: say so, stay silent; never fall back to a track not cleared for the platform.
- Safety (E-11): licence link and platforms are required; risk per source (Pixabay medium, YouTube Audio Library low,
  owned low); a "claimed" flag removes a track from auto-pick for good; final mix about -15 LUFS; start offset chosen
  so the loudest part lands on the last beat.
- Posting check (Phase 6): a track not allowed on TikTok or Facebook warns and keeps that switch off until swapped.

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
YouTube uploads go up Private; Public only after the owner confirms the copyright check is clear (E-11). After
publishing, the video ID is recorded and its status checked through the YouTube API where available.

## To record (CLAUDE.md + DECISIONS.md)
Explainer Shorts = code engine, a new cast and set per story, ChatGPT writes stories, Claude writes specs.
Remake Audio = WaveSpeed stickman style with Pollo.
