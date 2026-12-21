# Movie & Entertainment Clipper

Dashboard: **Movie Clipper**. Long videos in, vertical clips out. It adds no second editor or renderer: a clip is an
ordinary video project with a one-clip timeline.

## Using it

1. **Add a video.** Upload a file (up to `MAX_UPLOAD_MB`, 1024 by default; no licence step, its record says `unrecorded`), paste an address, or use **Find videos**.
2. Wait for the analysis (transcript, loud moments, scene changes). You can leave the page.
3. On the video's page: preview a suggestion, adjust its times, choose a caption template, **Make square clip**: a square picture in the middle of a black 1080×1920 screen, with the top caption on the black
   above it for the whole clip. Choose "Full reel" under "Shape of new clips" for a picture that fills the screen.
4. **Edit** opens the video editor: trim, framing, shape, top caption, hook, subtitle words, timing and style, volume.
5. **Render final video**, approve it, then download or publish.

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
| Transcription in 10-minute parts, framing, making clips | `clips.py` |
| Routes | `routes_clipper.py` (`/api/clipper/...`) |
| Jobs | `moments` (analysis), `transcribe`, `frame`, then the usual `render` |
| Stored data | media storage: `rf/speech/`, `rf/clipper/<asset>/` (signals, suggestions) |
| Caption templates | settings section `clip_captions` |

No database migration. A video in the library is a project marked `research.clipper`; a saved search result is a
footage candidate with no project.

## Limits to know

- One worker runs one job at a time, so a long analysis makes other renders wait.
- A retry keeps the transcript parts already done.
- Fonts are the three in the server image (DejaVu Sans, Serif, Mono).
- Framing moves left to right only: a wide picture cropped to 9:16 has nothing to move up or down.

## Deleting

**Delete** on a video removes it, the clips made from it and their files from the server. **Delete clip** removes one clip.
A published clip is kept, and so is the video file it uses. Nothing can be deleted while it is still being worked on.
