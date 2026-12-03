# Kit video pipeline in the dashboard: spec for the Mac Claude Code session (3 Dec 2026)

Author: Claude (lead engineer/reviewer, chat). Implementer: the Mac Claude Code session (it can push to GitHub, ssh studio, deploy). Approver: the owner (iampryce). Nothing publishes without the owner.

## Goal
From the dashboard: type an idea, get a finished YouTube video (16:9 and 9:16 Shorts) built end to end by the kit, with a PREVIEW and an AI CHAT BOX for corrections BEFORE the full render. No paid generation in the default path; every paid call shows its price and waits for a "go".

## What already exists (do not rebuild)
Studio app in `studio-app/` (Next.js dashboard, FastAPI api + Celery/Redis-style worker, Postgres, Caddy), deploy via `deploy.sh <sha>`, provider keys in Settings, script generation (OpenAI/Anthropic). The worker image already has Node, ffmpeg, Piper, Kokoro, Rhubarb. See `ai-handoff-latest.md` for the rules (screenshots before deploy per docs/UX-STANDARD.md, straight to main, no AI author/co-author attribution on commits, keep legacy data, everything generic and data-driven).

## The kit (source of truth in outputs `bd/` and `bd/kit/`, to be committed under `studio-app/kit/`)
`engine.py`, `rig.py`, `director.py` (Blender headless, needs `bpy` or Blender), `draw_exact.py`, `draw_master.py`, `face2.py`, `overlay.py`, `sets.py`, `tools_art.py`, `typing_overlay.py`, `logo_card.py`, assets (`char_master_flatcap_s72.png`, `heads/`, `heads_fl/`, `profile_archibald_800.png`), `build_format.sh`. Python deps: numpy, scipy, Pillow. Details in `blender-wan-kit-pipeline-lessons.md`. Story format: `video1_v5walk.json` (schema_version 1: characters, panels with scene {piles, slots, start_x, set}, beats with per-panel steps {who, action, emotion, target, seconds}, end_card, caption).

## Pipeline stages (new job kind `kit_video`)
1. IDEA to STORY: LLM (existing provider adapter) writes story JSON from the idea, constrained to the kit's action library (`ACTING-BIBLE`, `ACTION-LIBRARY.md`) and emotion list; validate against a JSON schema; reject unknown actions with a clear message.
2. TRACKS: run `director.py` per panel/actor with stride 100000 (about 40 s each): produces `track.json` + `plan.json`. This is the "acting" and is fast and free.
3. PREVIEW (cheap): draw at low resolution (about 480 px panel height, 12 fps) the whole video or just the beats the user is checking; overlay + stack; no audio or music only. Target under 60 s. Stored as a versioned artifact.
4. CHAT CORRECTIONS (below). Each accepted edit changes the story JSON (new version) and re-runs only the affected beats' tracks + preview.
5. FINAL RENDER (on the owner's approval): `build_format.sh landscape` and `shorts` (about 8 min each; run on the worker, never block the API). Adds music (Atlas track) and effects.
6. REVIEW: both videos in the dashboard, owner approves; publishing stays a separate explicit action.

## AI chat box (preview corrections before regenerating)
- Placement: side panel next to the preview player, per project. Messages like "he should start closer to the pile", "make beat 2 slower", "no smiling in beat 3", "swap the shirt colours".
- The AI does NOT regenerate anything by itself. It returns a structured edit: a JSON Patch against the current story + a plain-language change list. The UI shows before/after (changed beats highlighted) with Apply / Discard.
- Apply creates `story_version n+1`, enqueues track + preview jobs for only the changed beats, and shows progress. Undo = switch back to version n (versions are immutable).
- Guardrails: patch must validate against the schema and the action/emotion/set/prop registries; if the user asks for something the kit cannot do, the AI says so and adds it to a visible "kit gaps" list instead of guessing. The AI sees the story JSON, the registries, and the last preview's event timeline, not the video pixels.
- Cost: chat calls only (cents); make provider and model selectable in Settings; show token cost per message.

## Upload input: audio or video, and everything follows (owner requirement, 3 Dec)
The dashboard must accept an uploaded AUDIO file (voice-over, narration, a recorded take) or a VIDEO file as the starting point, as an alternative to typing an idea. Whichever is uploaded, the rest of the pipeline follows from it:
- Audio upload: transcribe (existing faster-whisper) with word timings; the LLM turns the transcript into a story JSON whose beat lengths follow the audio; Rhubarb lip-sync drives the mouths from the uploaded audio itself; the uploaded audio becomes the voice track in the final mix (music ducks under it). Music-only uploads become the music bed (replacing the Atlas track for that project).
- Video upload: extract its audio track and treat it as an audio upload; the video frames are used only as reference or, if the owner chooses, as a timing guide. The kit still draws the characters; no AI restyle unless the owner asks and approves the price.
- Both enter the same project, story versions and chat-correction loop; the owner can re-upload to replace the audio, which re-times the affected beats and re-runs previews only.
- Rules: store uploads in the media store with size and duration limits; show detected duration and transcript for approval before drafting; the owner confirms they hold the rights to anything uploaded; no paid call without a shown price and a "go".
- API additions: `POST /kit/projects/{id}/upload` (kind audio|video|music), `GET /kit/projects/{id}/transcript`. Data: `kit_uploads` (project_id, kind, path, duration, transcript_json, role voice|music|reference). Acceptance: upload a 30 s voice clip, get a story whose beats match its timing, and a preview with mouths in sync.

## Publishing pack (owner requirement, 3 Dec): the dashboard writes the metadata
For every finished video the dashboard generates, from the story JSON and transcript: 3 title options (under 70 characters, hook first), a description (hook line, 2 to 3 lines of context, hashtags, channel call to action), tags, 3 hashtags, thumbnail text (2 to 4 words) with a still frame picked from the video, a pinned comment, and the platform fields for Shorts vs landscape. The owner edits and approves each field in the dashboard, picks the AI-content disclosure answer, then presses Publish as a separate step (YouTube API once connected in Settings; until then a copy-paste/download pack). Use the existing LLM provider adapter; cost is cents per video; the model sees the story and transcript, never makes claims the video does not support. Import of an already finished video file (made outside the dashboard, such as Video 1) must work through the same screen.

## Multi-platform publishing (owner requirement, 3 Dec): YouTube, TikTok, Instagram, Facebook
Targets: YouTube (Shorts and long-form), TikTok, Instagram Reels, Facebook (Reels and video). One finished project yields: the 9:16 cut (Shorts, TikTok, Reels, Facebook Reels) and the 16:9 cut (YouTube long, Facebook video). The Publishing pack is generated PER PLATFORM (caption length, hashtag count, title only where the platform has one, call to action, thumbnail or cover frame) and the owner approves each separately.
- Phase A (no approvals needed, ship first): per-platform copy-and-download pack with the right file, caption, hashtags and cover frame, plus a checklist of what to tick on upload (AI-content label on each platform).
- Phase B (API publishing, each needs its own app approval that can take days, so start the applications early): YouTube Data API (OAuth client in the owner's Google Cloud), TikTok Content Posting API (developer app review), Instagram and Facebook via Meta Graph API (a Meta developer app, business verification, Instagram professional account linked to a Facebook Page). Tokens stored encrypted like other provider keys; per-platform connect, test and disconnect in Settings; a Publish button per platform, never automatic; show exactly what will post before it posts; record post URL and status.
- Schedule posting is an owner choice per platform and stays off by default.
- Never post without the owner's click; never publish anything that has not passed the owner's review.

## Data model (Alembic migrations; keep legacy data)
`kit_projects` (id, title, idea, channel, set, format_flags), `kit_story_versions` (project_id, n, story_json, author user|ai, note, created_at), `kit_render_jobs` (project_id, story_version, kind preview|final, format landscape|shorts, scope beats[], status, progress, artifact_path, log), `kit_chat_messages` (project_id, role, text, patch_json, status proposed|applied|discarded, story_version_from/to). Artifacts under the existing media store (local first, S3 later).

## API (FastAPI)
`POST /kit/projects` (idea) · `GET /kit/projects/{id}` · `POST /kit/projects/{id}/story` (AI draft) · `POST /kit/projects/{id}/chat` (returns proposed patch) · `POST /kit/projects/{id}/patches/{pid}/apply|discard` · `POST /kit/projects/{id}/render` (preview|final, formats, scope) · `GET /kit/projects/{id}/jobs` (SSE or polling for progress) · `GET /kit/projects/{id}/artifacts`.

## Worker packaging
Blender headless inside the worker image (or a dedicated `kit-worker` image) plus numpy/scipy/Pillow/fonts (Inter in `/usr/share/fonts/opentype/inter/`). Check image size and CPU: the Contabo VPS has no GPU and the render is CPU-bound (about 8 min per format on 2 cores); queue final renders one at a time, previews in a separate lane.

## Frontend
New "Kit studio" page: idea box, story outline (beats list), preview player, chat box with proposed-edit cards, version history, Render final button (disabled until a preview is approved), progress, downloads. Follow docs/UX-STANDARD.md and take screenshots before deploy.

## Phases and acceptance
1. Kit runs in the worker from a story JSON file and produces the two formats (acceptance: output matches the current `video1_landscape.mp4` / `video1_shorts.mp4` within a visual check).
2. Preview lane + API + player (acceptance: preview under 60 s for Video 1).
3. Story versions + chat edits with patch validation and per-beat re-render (acceptance: three scripted corrections applied and undone correctly).
4. Idea to story drafting with the LLM; kit-gaps list.
5. Final render approval flow, artifacts page, per-platform Publishing pack (phase A), then API publishing per platform (phase B); the owner's click is always the final step.

## Known kit gaps to close alongside (so any story works, not just bricks)
Prop library (phone, laptop, book, mug, food, furniture); 17 untested everyday actions; hand gestures; background sets beyond construction; real sound effects (WaveSpeed sonilo text-to-sfx, downloaded from the owner's Terminal); story-to-JSON validation schema.

## Gates and risks
- Paid calls (WaveSpeed, Pollo, any provider): show estimated price, wait for the owner's "go".
- Atlas Audio music licence confirmed by the owner (3 Dec 2026, free to use). AI-content disclosure and channel terms still undecided; do not publish until the owner decides.
- Chat edits can drift the story if the model is loose: schema validation and versioning are the safety net.
- Render time on CPU is the main UX risk; keep previews cheap and never auto-run finals.

## Acting engine: the 12 principles of animation, per story (added 3 Dec 2026)

Problem found on episode 2: every story used the same body, the same walk and the same timing, so new videos felt like re-skins. Rule from the owner: **every story gets its own look AND its own performance, unless he chooses otherwise.**

### Engine (kit, already in `studio-app/kit/`: `acting.py`, `make_heads.py`, `draw_exact.py`, `face2.py`, `build_solo.sh`)
- `python3 acting.py <track_dir> <out_dir> <acting_profile.json>` post-processes the Blender track before drawing. It applies, per frame:
  - **Anticipation**: a short crouch before each action starts, a stretch as it begins.
  - **Squash and stretch**: about the feet, volume kept (narrower when taller). Plus a small squash on every grab and release.
  - **Follow-through / overlap**: spring-damped head and wrists that overshoot and settle. Held items stay locked to the hands.
  - **Secondary action**: breathing, sway, a joy hop with an arc at a chosen action.
  - **Exaggeration**: one multiplier `ex` scales all of the above.
- Profile keys: `ex`, `anticip`, `squash`, `lag`, `breath`, `sway`, `hop_at` (action name), `hop` (px).
- Appeal (character shape) is set by `STYLE` (`stick` or `round`), `HEADS` (head sheet dir from `make_heads.py` with a hair style), `HS` (head scale), `TORSO` (body width), `VARIANT` shirt colour, `SKIN`, `SHOE`.
- Not yet engine-level (Blender work): timing per story (retime), arcs on carries, truly different walk cycles (waddle, shuffle, bounce), new secondary gestures.

### Story brief (what the idea source must send with every idea)
```
STORY: one-line moment
EMOTION: the one feeling of the whole video
CHARACTER SHAPE: stick / round / tall-thin / small-head + one defining trait + hair + colours
WALK + TEMPO: e.g. heavy, slow, drags feet / bouncy, fast, tiny steps
SIGNATURE ACTIONS: 2-3 moves only this character does
ANTICIPATION: what he does right before each main action
SECONDARY ACTION: the small gesture that shows his mood
EXAGGERATION: low / medium / high  -> ex 0.6 / 1.0 / 1.5
ENDING BEAT: last held pose + typed line
```
The chat box turns the brief into: a story JSON, an acting profile JSON, a character spec (style, head, colours), and a set + props list.

### Dashboard changes
1. Story page gets an **Acting** panel with sliders for ex, anticipation, squash, lag, breath, a hop toggle and a character-shape picker (stick / round, hair style, head size, body width, colours), shown before "Make preview".
2. The chat box asks for the brief above (and fills missing fields itself, showing them for approval) before building.
3. Presets saved per channel: "Quiet pride", "Nervous", "Heavy and tired", "Bouncy joy" (each a profile plus a character spec). A story picks a different preset by default from the last one used.
4. Preview lane renders the acting layer too, so the owner sees the performance in the 1-minute preview.
