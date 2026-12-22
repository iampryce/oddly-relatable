# Movie & Entertainment Clipper

Dashboard: **Movie Clipper**. Long videos in, vertical clips out. It adds no second editor or renderer: a clip is an
ordinary video project with a one-clip timeline.

## Using it

1. **Add a video.** Upload a file (up to `MAX_UPLOAD_MB`, 1024 by default; no licence step, its record says `unrecorded`), paste an address, or use **Find videos**.
2. Wait for the analysis (transcript, loud moments, scene changes). You can leave the page.
3. **Review** each suggestion: **Preview** plays it from the original video with sound. Move the start and end, replay
   the selection or the few seconds around either cut, then **Keep**, **Reject** or **Review later**. Changes save as you make them.
4. On a kept one, **Send to editor**. It is cut exactly at the approved times; nothing is rendered. The shape is chosen
   under "Shape in the editor": a square picture with the caption on the black above it, or a full reel.
5. **Open in editor**: trim, framing, shape, top caption, hook, subtitle words and timing, style, volume.
6. **Render final video**, approve it, then download or publish.

## Review states and playback

| State | Meaning |
|---|---|
| New | not opened yet |
| Reviewing | opened, adjusted or left for later |
| Kept | approved at its current times; only these can go to the editor. Changing the times returns it to Reviewing |
| Rejected | hidden from "All", listed under "Rejected", can be restored, and not suggested again |

The first suggested `start` and `end` are never changed: the owner's cut is stored beside them as `adjusted`, the approved
one as `approved`, all in the video's `suggestions.json`. Suggestions saved earlier as `used` or `dismissed` read as Kept
and Rejected.

`GET /api/clipper/videos/{id}/stream` needs the sign-in and serves byte ranges, so seeking does not download the film.
`/playback` says when the file is missing or damaged, or uses a codec a browser may not play (AC-3 or DTS sound is the
usual case). The studio does not convert the file for preview. Fine steps are 1/30 s, the frame rate of the exported
clip; a source at 24 or 25 frames a second lands on the nearest of its own frames.

## What can be imported

| Source | Find | Preview | Download by the studio |
|---|---|---|---|
| Internet Archive (feature films, classic TV, curated collections) | yes | yes | when the licence allows commercial use and editing |
| Wikimedia Commons | yes | yes | same |
| YouTube (needs the API key in Settings) | yes | yes | no: YouTube's terms forbid it |
| Dailymotion | yes | on Dailymotion | no |
| Your own upload | | yes | you say why you may use it: you made it, written permission, or a licence |

A file imported as "excerpts for commentary" cannot be clipped: clips keep the film's own sound and run longer than
the 8 s that commentary allows. A licence label on the Internet Archive or Commons is the uploader's claim; check it.

## How suggestions are chosen

`api/oddstudio/detect.py`, on the server, no model and no cost. It scores passages that start and end on sentences (or
shots, where nobody speaks) from words and punctuation, jumps in loudness, shot changes and movement. It does not
understand the story, the word lists are English, and speakers are not told apart. For judgement, ask Claude:
"Suggest clips for video 12 in the clipper" (`get_transcript`, then `suggest_clip_moments`). Claude reads the words; it
cannot see or hear the video.

## Where things are

| What | Where |
|---|---|
| Rules: search, import, library, suggestions | `clipper.py` |
| Review states, trimming, sending to the editor | `review.py` |
| Playing the source in ranges | `playback.py` |
| Transcription in 10-minute parts, framing, making clips | `clips.py` |
| Routes | `routes_clipper.py` (`/api/clipper/...`) |
| Jobs | `moments` (analysis), `transcribe`, `frame` (no render after a review), the usual `render` |
| Stored data | media storage: `rf/speech/`, `rf/clipper/<asset>/` (signals, suggestions) |
| Caption templates | settings section `clip_captions` |
| Checked subtitles for one clip (hear its own sound, review, approve) | `speech/`, `routes_speech.py`: see [SPEECH.md](SPEECH.md) |

One table (`clip_transcripts`, migration 0042) holds the checked subtitles. A video in the library is a project marked `research.clipper`; a saved search result is a
footage candidate with no project.

## Limits to know

- One worker runs one job at a time, so a long analysis makes other renders wait.
- A retry keeps the transcript parts already done.
- Fonts are the three in the server image (DejaVu Sans, Serif, Mono).
- Framing moves left to right only: a wide picture cropped to 9:16 has nothing to move up or down.

## Deleting

**Delete** on a video removes it, the clips made from it and their files from the server. **Delete clip** removes one clip.
A published clip is kept, and so is the video file it uses. Nothing can be deleted while it is still being worked on.
