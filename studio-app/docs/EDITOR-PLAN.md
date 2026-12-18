# Visual editor: what exists and the plan

Status: proposal. Nothing in it is built. Written 2026-12-18 after reading the code.

## Goal

Script → scenes → find footage → preview and choose → edit on a timeline → voice and audio → final preview → render →
export or publish, all in the dashboard. Claude (through MCP) assists and controls; the owner edits. Real footage only.

## What exists and will be reused

| Area | Today | Where |
|---|---|---|
| Scene search, thumbnails, playable preview, reject | Works (licence-neutral after PR #116) | `agents/research.py`, `Candidates.tsx` |
| Rights gate, permission records, credits | Works | `workflow.py`, `rights.py` |
| Download, storage, asset library, upload | Works | `jobs.py`, `assets.py`, `storage.py` |
| Job queue with progress, retry, cancel | Works | `jobs.py`, `worker.py` |
| Voiceover (Piper free, ElevenLabs paid) with word timings | Works, per scene | `voice.py` |
| FFmpeg render: 9:16 and 16:9, blur or crop, captions, music ducking, sfx, fade, loudness | Works | `render.py`, `captions.py` |
| Editor | A form, one card per scene: order, start/end, clip, transition, sfx, music, captions | `editor/[id]/page.tsx` |
| Approvals: script, final video, publish | Works | `workflow.py` |

## What is missing

- No timeline: no drag, split, tracks or playhead.
- **A voiced scene ignores its trim end.** Scene length is the narration length (`render.Scene.seconds`), and the last
  frame is held if the clip is shorter. Trimming in the editor therefore does not do what it says.
- No speed change, resize or free crop (only a left-right crop position), no per-clip volume or audio fades.
- One transition (fade through black). No text overlays; captions come only from the voiceover.
- No preview of the assembled video without a full render.
- Internet Archive results have no preview until the clip is resolved at approval, so they cannot be watched first.
- The editor cannot search or swap footage; that happens on the story page.

## Design

**One timeline document is what gets rendered.** New table `timelines` (project, revision, JSON, saved by, saved at)
and `timeline_revisions` for undo across sessions; migration `0041`. Renders record the revision they came from.

    {"video":  [{id, asset_id, in, out, speed, frame: {fit, x, y, scale}, volume, fade_in, fade_out, transition}],
     "voice":  [{id, at, clip_key | asset_id, volume}],
     "music":  [{id, at, asset_id, in, out, volume, fade_in, fade_out, duck}],
     "sfx":    [{id, at, asset_id, volume}],
     "text":   [{id, at, duration, text, style, position}],
     "captions": {on, words_per_line, edits}}

- The video track is one sequence (clips close up when one is removed). Audio and text items sit at any time.
- "Build timeline" creates it from the script, chosen clips and voiceover, matching today's render. Existing stories
  keep working.
- The script stays the approved words. Moving or trimming clips does not ask for script approval again; changing
  narration text does. Approving the finished render is still required before publishing.
- Only acquired (rights-cleared) files go on the timeline. A search result can be previewed and chosen; adding it opens
  the existing acquire step. So rights are enforced before use without limiting discovery.

**Preview, two levels.** Instant playback in the browser for timing and arrangement (close, not exact), and a "Preview
render" job at 540×960 through the same engine as the final render (exact).

**API.** `GET/PUT /api/stories/{id}/timeline` (PUT carries the revision it was based on, so Claude and the dashboard
cannot silently overwrite each other), `POST .../timeline/build`, `POST .../timeline/preview`; the existing
`POST .../render` renders the timeline. MCP gets `get_timeline` and `edit_timeline` over the same functions.

**Dependencies.** None new planned: FFmpeg has the filters (setpts, atempo, xfade, acrossfade, overlay, ASS), and the
timeline is built with React pointer events.

## Phases

Each phase ends with something usable, and a control appears only when the renderer honours it. Every control gets a
test that renders real files and measures the result (duration, frames, audio level).

| # | Deliverable | Main files |
|---|---|---|
| 1 | **Finished video from a timeline.** Model, migration, build-from-script, renderer reads the timeline, editor page with timeline: reorder, trim, split, delete, autosave, preview render, final render | `models.py`, `alembic/versions/0041`, new `timeline.py`, `render.py`, `jobs.py`, `routes.py`, new `components/editor/*` |
| 2 | **Footage inside the editor.** Per-scene results panel: preview, choose, replace, acquire. Preview for Internet Archive | editor components, `providers/archive.py`, `routes.py` |
| 3 | **Picture.** Crop, resize, position, speed, crossfade and other transitions; instant browser preview | `render.py`, editor components |
| 4 | **Sound.** Voice, music and sfx tracks, volume, fades, moving voiceover in time, uploading your own recording | `render.py`, `voice.py`, editor |
| 5 | **Words.** Editing caption text and timing, text overlays with styles and positions | `captions.py`, editor |
| 6 | **Assistant and finish.** MCP timeline tools, export and publish from the editor, phone layout | `mcp_server.py`, editor |

## Limits to know

- Server: 4 cores, 7.8 GB, 41 GB free disk; the worker runs one job at a time. Short vertical videos fit. A preview
  render waits behind a running download. Disk use should be shown in the dashboard; nothing is deleted automatically.
- Videos are capped at 180 seconds.
- One video track: no picture-in-picture or split screen in these phases.
- Timeline editing is designed for a computer screen. A phone gets preview, reorder and trim.
- Changes to MCP tools need the connector removed and re-added in claude.ai.
