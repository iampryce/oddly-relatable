# Kit video pipeline

The kit (`studio-app/kit/`) turns a story JSON into a finished two-panel video, landscape (1920x1080) or shorts (1080x1920),
drawn entirely by code from the master character art. Free: no provider is called.

## Run it
* In the studio: **Kit studio** (`/kit`): new video, Wide or Tall, "Make preview" (free).
* API (`/api/kit`): `GET sample` · `GET|POST projects` · `GET projects/{id}` · `POST projects/{id}/render` (`kind` preview or final;
  a final needs a finished preview of that story version) · `GET projects/{id}/jobs` · `GET projects/{id}/artifacts`.
* By hand, inside the blender image: `python studio-app/kit/build.py studio-app/kit/video1_v5walk.json landscape out.mp4 [--preview]`

## Previews
Same picture, small (panel height about 480 px) and 12 fps: each panel is cut into pieces that are drawn and composited side by
side on every core. About 55-60 s for Video 1 on the 4 vCPU server when nothing else is rendering; slower while a final runs.

## Steps
director (Blender as a Python module: joint tracks and prop events, no frames rendered) -> `draw_exact` (character) ->
`overlay` (set, props, tools) -> stack with badges -> typed message -> channel card -> music.

## What is data
* Story: panels, beats, actions, `set`, and a `kit` block (character looks, badges, message, brand, music mix).
* `formats.json`: layout numbers per format. They are fitted to Video 1's walking range; a story that walks further may need others.
* A story may only name art files that are inside the kit folder.

## Where it runs
Both services use the app image plus bpy 5.2 LTS, SciPy, OpenCV and Inter, publish no port and delete intermediate frames.
* `blender-worker` (queue `blender`, 2 CPUs, 2 GB): finals, one at a time (about 10-20 minutes per format), and `blender_director`.
* `kit-preview-worker` (queue `preview`, 3.5 CPUs, 2 GB): previews, so one never waits in line behind a final.

## Data
`kit_projects`, `kit_story_versions` (never edited: a change is a new number), `kit_render_jobs` (migration 0021).

## Music
Video 1 uses the Atlas track `atlasaudio-inspirational-636499.mp3`, kept in `studio-app/kit/` and named in the story. A run can
choose a track from the music library instead (`music_track_id`). The owner confirmed the licence on 2026-12-03 (free, usable for
the channel). Publishing is still the owner's separate decision.

## Reference
`studio-app/kit/reference/` holds the accepted Video 1 builds; a rebuild is checked against them (SSIM about 0.99).

## Acting and character styles
Per character, in the story's `kit.actors`: `acting` (profile for `acting.py`), `style` (stick|round), `hair` (a new head sheet
from `make_heads.py`), `head_scale`, `torso`, `skin`, `shoe`. All optional: without them Video 1 is unchanged. `presets.json`
holds four starting presets; a new project takes the one after its channel's last. The story brief is saved with the story;
only its exaggeration answer changes the picture. Not built: drafting from the brief, owner-edited presets per channel.
Engine limits are in `kit/ENGINE-HANDOFF.md`; `build_solo.sh` (one-person layout) is not used by the dashboard.

## Publishing pack (phase A)
`/packs` and `/api/publish-packs`: import a finished video (or take Kit studio finals), then per platform (rules in
`oddstudio/publish_platforms.json`) edit the text, pick the cover frame, approve and download a zip. Nothing posts; there is
no publish route. Phase B (API posting, YouTube first) and AI drafting of the text are not built.

## Specs
`docs/kit-dashboard-integration-spec.md` (phases), `docs/blender-wan-kit-pipeline-lessons.md`, `docs/ai-handoff-latest.md`.

## Not done
Story drafting from an idea or an upload, chat corrections and the final-approval screen (spec phases 3-5).
`blender_director` still has its own older copies of engine, director, rig and overlay; the kit's are newer.
