# Kit video pipeline

The kit (`studio-app/kit/`) turns a story JSON into a finished two-panel video, landscape (1920x1080) or shorts (1080x1920),
drawn entirely by code from the master character art. Free: no provider is called.

## Run it
* In the studio: `POST /api/explainer/kit/runs` (no body = Video 1, both formats), then `GET /api/explainer/kit/runs/{job}`.
  `GET /api/explainer/kit/sample` returns the Video 1 story. There is no dashboard screen yet.
* By hand, inside the blender image: `python studio-app/kit/build.py studio-app/kit/video1_v5walk.json landscape out.mp4`

## Steps
director (Blender as a Python module: joint tracks and prop events, no frames rendered) -> `draw_exact` (character) ->
`overlay` (set, props, tools) -> stack with badges -> typed message -> channel card -> music.

## What is data
* Story: panels, beats, actions, `set`, and a `kit` block (character looks, badges, message, brand, music mix).
* `formats.json`: layout numbers per format. They are fitted to Video 1's walking range; a story that walks further may need others.
* A story may only name art files that are inside the kit folder.

## Where it runs
The `blender-worker` service (queue `blender`, 2 CPUs, 2 GB, no port): the app image plus bpy 5.2 LTS, SciPy, OpenCV and Inter.
It also serves the `blender_director` jobs. Intermediate frames are deleted when a job ends. One format takes about 18-20 minutes
on the 4 vCPU server.

## Music
Video 1 uses the Atlas track `atlasaudio-inspirational-636499.mp3`, kept in `studio-app/kit/` and named in the story. A run can
choose a track from the music library instead (`music_track_id`). The owner confirmed the licence on 2026-12-03 (free, usable for
the channel). Publishing is still the owner's separate decision.

## Reference
`studio-app/kit/reference/` holds the accepted Video 1 builds; a rebuild is checked against them (SSIM about 0.99).

## Specs
`docs/kit-dashboard-integration-spec.md` (phases), `docs/blender-wan-kit-pipeline-lessons.md`, `docs/ai-handoff-latest.md`.

## Not done
`blender_director` still has its own older copies of engine, director, rig and overlay; the kit's are newer.
