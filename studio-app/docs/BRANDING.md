# Branding kits

A branding kit is a reusable look for videos: logo, colours, text styles, watermark, intro, outro and end card. A story can
use a kit, change it for itself, or use none.

## What a user can do

* **Branding kits** in the sidebar (`/branding`): create, edit, duplicate, delete (with confirmation), preview. Each card is drawn
  by the video engine. **Channels** lists each channel with a default-kit selector.
* **Editor** (`/branding/{id}`): 1 Brand identity (logo, optional watermark picture), 2 Colours and typography,
  3 Headlines and subtitles, 4 Watermark, 5 Intro and outro (plus call to action and end screen), 6 Format settings,
  7 Preview and save. The preview switches between 9:16, 16:9 and 1:1 and between the video, the intro and the end card.
  **Positions** are set with sliders or by dragging the round handles on the preview.
* **New video** (home page): a "Branding kit" selector. The channel's default is offered, never applied unasked; "No kit" is a choice.
* **Existing video** (story page, "Branding"): see the kit in use, pick another kit and preview it before applying, change the
  branding for this video only, or go back to the kit's settings.

## What a kit holds (schema 1, validated in `api/oddstudio/branding.py`)

| Part | Settings |
|---|---|
| `identity` | `logo`, `watermark_image` (pictures), `colors` (primary, secondary, accent, background), `font` |
| `text.headline`, `text.subtitles`, `text.overlay` | font, size, colour, outline and outline colour, **height** (`position`), line-up (`align`), side space (`margin`), background box; subtitles also `highlight` (the spoken word) |
| `watermark` | `enabled`, `x`, `y` (0..1), `size` (share of the width), `opacity` |
| `intro` / `outro` | `mode` (`inherit` = the video's own, `off`, `custom`), `text`, `seconds`, font, size, colour, outline, **`x`, `y`**, optional coloured box; outro also `background` (the card's colour) |
| `cta` | call to action: `enabled`, `text`, `seconds` (shown for the last N seconds), same text and position settings |
| `end_screen` | `enabled`, `seconds`, `logo`, `logo_x`, `logo_y`, `logo_size`: a card with the logo |
| `formats` | `"9:16"`, `"16:9"`, `"1:1"`: any of `text`, `watermark`, `intro`, `outro`, `cta`, `end_screen`, replacing the shared value for that shape only |

Unknown or out-of-range settings are refused with a message, not ignored. Pictures are checked (PNG, JPEG or WebP, up to 5 MB, 16 to
4096 px a side), stripped of metadata, shrunk to at most 1024 px and kept as PNG under `rf/brand/` in the studio's ordinary storage.
Fonts are the three the server image has; custom font upload is not supported.

### Positions

Headline, subtitles and clip text are positioned by **height** plus **line-up and side space** (left, centre or right, and how far
from the edge). Intro, outro, call to action, watermark and end-screen logo are positioned by exact **x and y**. A shape can have its
own positions, so a vertical layout never has to be forced on landscape video.

## How a story uses a kit

* Applying a kit stores on the story `{kit_id, kit_name, kit_version, snapshot, overrides}` (`story_projects.branding`). The
  **snapshot** is a validated copy of the kit as it was. Later changes to the kit do not reach the story until the owner applies the
  kit again (the story page says when the kit has moved on). Applying again clears the story's own changes.
* **Overrides** are the story's own changes (a partial config of the same shape). Saving them never touches the kit.
* **Deleting** a kit that no story uses removes it. A kit that stories use is **archived**: hidden from lists, still readable by the
  stories that hold its snapshot, and can be duplicated. Channel defaults pointing to it are removed.
* The story's effective branding is `snapshot` with `overrides` on top, then the part for the story's shape.
* A render is made from one frozen `Brand` built from that. The render records a stamp of it (`renders.branding`), so applying or
  changing branding makes an earlier render **out of date** and it must be rendered and approved again. Stories without a kit
  have an empty stamp and are unaffected.

## In the renderer

Nothing changes for a story with no kit. With a kit:

* Text looks: the kit's headline, subtitle and clip-text styles are laid under whatever the owner set on the timeline; a timeline
  value that is only the built-in default does not hide the kit's. Highlighting of the spoken word, the approved subtitle lines and
  the original audio are untouched.
* The watermark (and the end screen's logo) are pictures laid over the video by FFmpeg, scaled and made see-through beforehand.
* Intro, outro text and call to action are drawn as subtitle-file text at exact positions. The **intro** is text over the first
  seconds (it does not add a separate title segment, so narration and subtitle timing are never shifted). The outro and end screen
  are the end card after the video, in the kit's colour and length.
* What the owner set on the video itself (its own intro or outro text) beats the kit's.

## API (`/api/branding`, signed in as the owner)

| Method and path | |
|---|---|
| `GET /kits?archived=` | list kits, channel defaults, shapes, fonts |
| `GET /defaults` | a new kit's starting settings |
| `POST /kits` `{name, description, config}` | create |
| `GET /kits/{id}` · `PATCH /kits/{id}` `{name?, description?, config?, version?}` | read · edit (a stale `version` is refused) |
| `POST /kits/{id}/duplicate` · `DELETE /kits/{id}` | copy · delete or archive |
| `POST /images?kind=logo\|watermark` (raw body) | upload a picture; returns what to put in the kit |
| `POST /preview` `{config, aspect, moment}` | a PNG drawn by the video engine |
| `PUT /channels` `{channel, kit_id}` | default kit for a channel (`null` removes it) |
| `GET /stories/{id}` | effective branding of a story, whether the kit has moved on, the channel's suggested kit |
| `PUT /stories/{id}` `{kit_id}` | apply a kit (fresh snapshot) or take it off |
| `PUT /stories/{id}/overrides` `{overrides}` | story-only changes (`{}` clears them) |
| `POST /stories` accepts `branding_kit_id` | choose a kit when creating |

## Database

Migration `0043`: tables `branding_kits`, `channel_kits`; columns `story_projects.branding` (JSON, default `{}`) and `renders.branding`
(string, default empty). No existing data is changed.

## Limits

* The preview is drawn on a stand-in picture with sample text; it shows fonts, colours and positions as the engine will draw them,
  not your footage.
* Three fonts only. No custom font upload.
* The intro is an overlay on the first seconds, not a separate card before the video.
* Kit text sizes and heights are clamped to what the renderer supports (size 36 to 140 for headline, subtitles and clip text).
* Applying a kit does not edit timelines, scripts, subtitles or audio.

## Through the Claude connector

The connector has tools for everything the dashboard does with kits:

| Tool | What it does |
|---|---|
| `list_branding_kits`, `get_branding_kit`, `get_story_branding` | Read kits, channel suggestions and a story's branding |
| `preview_branding` | A picture drawn by the real video engine (a kit, or a story's kit plus its own changes) |
| `create_branding_kit`, `update_branding_kit`, `duplicate_branding_kit`, `remove_branding_kit` | Make and change kits. An edit made on an older version is refused; a kit used by stories is archived, not deleted |
| `add_branding_picture` | Logo or watermark from a public https address (PNG/JPEG/WebP, up to 5 MB). Loopback, private, link-local and metadata addresses are refused, on redirects too |
| `set_channel_branding_kit` | The kit suggested for new stories of a channel (never applied by itself) |
| `apply_branding_kit`, `set_story_branding_changes` | Put a kit on a story (a fresh copy), or change it for that story only |
| `approve_final_video` | Approves the story's newest render, only while it still matches the script, timeline and branding. Recorded in the story's history |

Publishing still needs `publish_to_youtube` with its own confirmation.
