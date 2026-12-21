# Claude-powered studio: setup and reference

## Rights policy

Rights checks never filter discovery. Every set-up source is searched whatever its licences, all results are kept, and
rights are shown beside each one. They are enforced when a clip is acquired: a blocked clip says why and what would
resolve it. A reusable-only filter applies only when asked for.

## How it fits together

    Claude app (your subscription) ── HTTPS :443 /mcp, OAuth ──► Caddy ──► mcp  (barnaby-studio-mcp)
    You, in a browser ─────────────── HTTPS :443 ──────────────► Caddy ──► web ──► api
                                                                               │
                           mcp, api ──► PostgreSQL (state) ◄── worker ──► FFmpeg, Piper, Whisper
                                    └─► Redis (job queue) ──┘
                           providers: Wikimedia, Internet Archive, Pexels, Pixabay, Coverr, YouTube (search only)

The studio calls no language model. No Anthropic API key exists anywhere in it. Claude does the judging and writing;
the server does search, rights checks, downloads, measurement, voice, rendering and upload.

`mcp` and `api` are separate services built from one code base: the MCP server calls the same functions as the
dashboard, directly, so there is no internal HTTP API to expose.

## Connect Claude (after deployment)

The server must be reachable on the public internet at `https://<host>/mcp`, on **port 443**, with a valid certificate
and a public IPv4 address. claude.ai connects on no other port. The dashboard shares the address: `https://<host>`. Check it first with
`python3 studio-app/deploy/check-connector.py https://<host>`.

| Setting in Claude | Value |
|---|---|
| Name | `Barnaby Studio` |
| Server URL | `https://<host>/mcp` (shown on the dashboard's Integrations page) |
| Sign-in | OAuth |
| OAuth client, if asked | Automatic registration (DCR) |
| Client ID, client secret, request headers, API key | none: leave empty |

- **Pro or Max:** <https://claude.ai/customize/connectors> → Add → Add custom connector → enter the URL → Continue →
  Add → Connect.
- **Team or Enterprise:** an Owner adds it at <https://claude.ai/admin-settings/connectors>; each member then presses
  Connect at <https://claude.ai/customize/connectors/yours>.

**Signing in:** Connect opens the studio's own page. Check that its address is your host, then enter `OWNER_EMAIL` and
the owner password. Type the password only there: never into a chat, a connector field or a file in the repository.
Then, in a new chat, turn the connector on. A connector added on the web also works in the desktop and mobile apps.

**Disconnecting:** press "Disconnect Claude" on the dashboard's Integrations page (ends every token at once), and remove
the connector in Claude. If you change the sign-in settings, remove the connector and add it again.

Test prompts, in order:

1. "Find three videos of volunteers helping after a flood and show me the best candidates."
2. "Use candidate two. Check the rights, acquire it, look at it, and write a 45-second narration."
3. "I approve that script. Generate the voiceover and create the Short."
4. "Render it and show me."

Then approve the video in the dashboard (Video Editor) before asking Claude to publish.

## Content formats

Each project has a `content_format` (`comedy`, `storytelling`, `action`, `education`, `facts`, `documentary`), a
destination `channel`, a length and a shape (9:16, 16:9, 1:1). Projects made before formats existed are documentaries.

- **Documentary** uses footage search (below), rights checks and acquisition.
- **The other five** plan a storyboard, then use footage found by scene search or pictures and clips the owner imports
  (a picture becomes a 15 s still clip). The script cannot be approved until every scene has a visual.
- The studio **does not generate** pictures, video, music or sound effects.
- A channel is a label. Uploads go to the single connected YouTube account.
- `create_story` requires `content_format`. Every tool refuses arguments it does not know, and the call log holds what
  was sent. (`search_footage` without a story still starts a documentary.)
- `update_story` (and "Video settings" on the story page) change them until the script is approved.

## Finding footage

Every format searches the same way, and results from all sources (Pexels and Pixabay included) appear scene by scene
on the story page: the server calls the sources; nobody has to visit them to search.

Scene first. Claude turns the idea or script into up to 10 scenes (subject, action, setting, shot type, category and
2-3 word searches) and calls `search_scene_footage`. The dashboard button "Find footage for each scene" does a plainer
version from the script's visual descriptions, or from the idea.

| Category | Sources, when set up |
|---|---|
| stock, broll | Pexels, Pixabay, Coverr |
| documentary | Wikimedia Commons |
| educational | Wikimedia Commons, Pexels, Pixabay, Coverr |
| historical, archival | Internet Archive, Wikimedia Commons |

If none of a category's sources is set up, Wikimedia Commons is used and the missing ones are named in the answer.
Internet Archive searches only these collections: Prelinger, FedFlix, NASA, US National Archives.

Then `preview_candidates` shows Claude each result's thumbnail beside its scene, source, licence and size, and
`reject_candidate` sets mismatches aside (nothing is deleted). Previewing downloads no video and clears no rights.
Stock footage is marked illustrative: never present it as evidence of a real event.

- **Ranking:** whole-word matches of subject, action and setting in the title, description and tags; then shot type,
  source, length, resolution and shape. The licence plays no part. News and political material is pushed down unless a scene asks.
- **Safety:** sexually explicit and extremist material is refused by its published text (title, description, creator,
  tags), for every source. Pixabay is also asked for safe results. Pictures are not classified automatically.
- **Politeness:** one request at a time per source, with a pause; a source that fails is left alone for that search.
  Answers are cached for up to 24 hours (Coverr 6) on the shared work volume, so restarts keep them, and the
  dashboard, worker and connector share one pace per source. Addresses called are not logged, as some carry keys.

**Keys:** paste them in the dashboard (Settings, Connections) or set `PIXABAY_API_KEY`, `COVERR_API_KEY` or
`PEXELS_API_KEY` in `.env`. Pexels has paused new keys. Pixabay allows 100 searches a minute. Coverr's free plan allows
50 an hour and asks for a "Videos by Coverr" link (shown with its results, and kept in a video's credits). Coverr's
AI-made and premium clips are left out. No source is required.

## What Claude cannot do

- Run commands, read server files, delete anything, or change settings or keys: there is no tool for it.
- Grant itself rights: a permission it records counts only after you confirm it in the dashboard.
- Publish an unapproved video: approval is a dashboard button, and publishing also needs `confirm=true`.
- Spend on a paid voice without first returning the price (`confirm_cost`), or past the monthly limit.

Script approval can be given in chat ("I approve that script"); Claude records your words with it.

## Tool catalogue

| Tool | What it does |
|---|---|
| `search_footage` | Plain-language search; filters for length, height, orientation, licence; paged |
| `search_story_footage` | Several chosen queries for one story |
| `search_scene_footage` | Searches scene by scene, routed by category, grouped results |
| `preview_candidates` | Thumbnails with source and licence, before any download |
| `reject_candidate` | Sets a mismatched result aside |
| `get_video_metadata` | Everything stored about a result |
| `inspect_video_source` | Asks the source again: origin, licence, download availability |
| `check_usage_rights` | Rights verdict; a permission-request message when not allowed |
| `register_permission` | Records written permission, pending your confirmation |
| `acquire_footage` | Queues the download with its rights record |
| `list_media_assets`, `get_asset_details` | The library |
| `analyse_video` | Shot changes, transcript, orientation (on the server, free) |
| `get_video_frames` | Still frames for Claude to look at |
| `record_video_observations` | Saves what Claude saw, apart from measurements |
| `create_story`, `get_story_project` | Projects and their state |
| `generate_narration_script` | The writing brief: footage, observations, rules |
| `update_script`, `approve_script` | Versioned script and your approval |
| `preview_voiceover`, `generate_voiceover` | Narration |
| `create_video_project`, `assemble_short` | Editing template; timeline and what is missing |
| `render_video`, `get_render_status`, `get_render_result` | 1080x1920 H.264/AAC render; link and frames |
| `generate_youtube_metadata`, `prepare_youtube_upload` | Title, description, credits; readiness check |
| `publish_to_youtube`, `get_youtube_publish_status` | Upload an approved video |
| `get_transcript`, `make_clips` | Read a long video's speech and cut clips from it |
| `find_clip_moments`, `suggest_clip_moments` | The Movie Clipper's suggestions, and Claude's own ([CLIPPER.md](CLIPPER.md)) |
| `get_editor_timeline`, `preview_editor_segment`, `update_editor_segment` | Read the video editor's timeline, watch a segment, and move its start and end after you approve the times ([below](#changing-cut-points-by-conversation)) |
| `get_caption_timeline`, `get_caption_styles`, `preview_caption`, `preview_caption_timeline` | Read every piece of text on a video and preview changes ([below](#captions-by-conversation)) |
| `create_caption`, `update_caption`, `delete_caption`, `update_caption_style`, `update_caption_timeline` | Save approved caption changes |
| `get_job_status`, `cancel_job`, `get_production_history` | Jobs and history |

Every call is logged (dashboard: Overview and Integrations). Limit: 120 calls a minute.

## Changing cut points by conversation

The connector edits the same timeline as the dashboard's video editor.

1. `get_editor_timeline(story_id)`: segments with their ids and source times, settings, render state and a
   `timeline_version`.
2. `preview_editor_segment(story_id, segment_id, start_seconds, end_seconds)`: a `watch_url` that plays the proposed
   range in your signed-in browser, and a `stream_url` (`/mcp/preview/…`) for a client that sends the connection's
   bearer token. Both answer byte ranges. No storage address or signed link is given out.
3. You approve the exact times.
4. `update_editor_segment(story_id, segment_id, start_seconds, end_seconds, timeline_version)`: changes that segment's
   start and end only. If anyone has edited since step 1, nothing is saved.

Saving renders, approves and publishes nothing. An earlier render shows as out of date. Every saved timeline is kept
in the story's revisions. Limits: inside the source file, at least 0.2 s, and not past the story's longest video length.

Your approval is asked for by the tool's instructions and the client's own confirmation prompt; the server cannot
check what was said in the chat.

## Captions by conversation

Everything written on a video can be read and changed from the connector. It is the same timeline the dashboard edits,
and previews are drawn by the renderer's own code.

| Element | Id | Can change |
|---|---|---|
| Headline | `headline` | words, style, start, end (default: the last frame) |
| A clip's text | `overlay:<clip>` | words, style, times within the clip |
| Subtitle line | `subtitle:<clip>:<line>` | words, times, style; add and delete |
| Narration captions | `narration:<scene>` | read only (they follow the script and voiceover) |
| Intro, end card | `intro`, `outro` | words, on or off |
| Credit | `credit` | read only (licence attribution) |

| Tool | Arguments (all take `story_id`; saving tools also `timeline_version`) |
|---|---|
| `get_caption_timeline` | |
| `get_caption_styles` | `story_id` optional |
| `preview_caption` | `changes[]`, `times[]?` |
| `preview_caption_timeline` | `times[]?` |
| `create_caption` | `type`, `text`, `clip_id?`, `start_seconds?`, `end_seconds?`, `style?` |
| `update_caption` | `caption_id`, `text?`, `start_seconds?`, `end_seconds?`, `to_end?`, `style?`, `reset_style?` |
| `delete_caption` | `caption_id` (`subtitles:<clip>`: back to the words as heard) |
| `update_caption_style` | `target` (`headline`, `overlays`, `subtitles` or an id), `style?`, `reset_style?` |
| `update_caption_timeline` | `changes[]` (all or none) |

A change is `{action: create|update|delete|style|settings, …}` with the arguments above; `settings` takes
`subtitles_enabled` and `words_per_line`. A style is any of `font`, `size`, `color`, `highlight_color`, `outline_color`,
`outline_width`, `background_color`, `background_opacity`, `align`, `position`, `band_gap`; only what is given changes,
and `null` returns a property to what it inherits. All times are seconds of the finished video.

Examples (the changes passed to `preview_caption`, then `update_caption_timeline`):

```json
[{"action": "create", "type": "headline", "text": "Worst timing ever"}]
[{"action": "update", "id": "headline", "style": {"align": "left", "band_gap": 60, "color": "#FFE426"}}]
[{"action": "update", "id": "subtitle:clip1:s12500", "text": "Not what I expected", "end_seconds": 6.2}]
[{"action": "create", "type": "overlay", "clip_id": "clip1", "text": "Wait for it", "start_seconds": 0, "end_seconds": 2}]
[{"action": "style", "target": "subtitles", "style": {"size": 60, "highlight_color": "#00FF00"}},
 {"action": "settings", "words_per_line": 2}]
```

In a square video the headline and clip text always sit in the black band above the picture (`band_gap` and `align`
move them); a change that would run off the canvas is refused and nothing in its batch is saved. Saving renders,
approves and publishes nothing. ChatGPT connects with the same address and sign-in as Claude.

## Sign-in and security

OAuth 2.1 authorization code with PKCE and dynamic client registration. Access tokens last 1 hour, refresh tokens 60
days and rotate on use; only hashes are stored. Redirect addresses must be https or localhost. Failed passwords are
rate-limited. Anyone can register a client (as claude.ai must); registering grants nothing, and at 200 the oldest
unused one is dropped. The library's `/revoke` rejects a public client that omits `client_secret`, so use the dashboard
button to disconnect. `AUTH_DISABLED` does not affect the connector. "Disconnect Claude" on the Integrations page signs it out.

## Environment variables

Required (server `.env`): `POSTGRES_PASSWORD`, `SESSION_SECRET`, `OWNER_EMAIL`, `OWNER_PASSWORD_HASH`
(`python -m oddstudio.auth hash`), `PUBLIC_HOST`.
Optional: `PUBLIC_PORT` (443), `MCP_PUBLIC_URL`, `PUBLIC_URL`, `COOKIE_SECURE`, `AUTH_DISABLED`,
`MAX_UPLOAD_MB`, `STORAGE_BACKEND`, `S3_BUCKET`, `S3_PREFIX`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, `ELEVENLABS_API_KEY`, `PEXELS_API_KEY`, `PIXABAY_API_KEY`, `COVERR_API_KEY`, `YOUTUBE_API_KEY`,
`YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`.

## Deployment

Merging to `main` deploys if CI passes (see DEPLOYMENT.md). `deploy.sh` backs up, builds, starts, and checks the
dashboard, the upload route and that `/mcp` refuses an anonymous caller; on failure it rolls back. Open the connector
port in the host's cloud firewall if it has one.

## Database migrations

- `0038`: stories, candidates, assets, rights records, renders, publications, jobs, events, paid usage.
- `0039`: MCP operation log, OAuth records, research sessions, script revisions, candidate permissions.

Both only add. The old studio's tables stay untouched.

## Tested, and not

Automated (in the production image): rights rules, providers (canned replies), the whole production path with real
FFmpeg, migrations, and the MCP server over real HTTP: OAuth, refused anonymous and wrong-password access, the tool list,
a full production through the tools, restart survival. Stand-ins there: footage download, voice, YouTube upload.

By hand, locally: live search through the connector; Claude Code connects to it; both built-in voices; transcription.

Not yet: deployment, a connection from claude.ai, a model-driven conversation using the tools, ElevenLabs, Pexels,
Pixabay, YouTube search and upload (no credentials).

## Limits

- Free sources hold little footage of small human moments; a creator's file imported with permission is often needed.
- Sources do not support filtering by date.
- Claude sees sampled frames and a transcript, not motion.
- A licence label is the uploader's claim, and does not clear the privacy of people shown.
