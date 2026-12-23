# Shot-by-shot framing (square exports)

A 1:1 export of a wide film shows only part of the picture (a 16:9-ish frame at full height shows about 42% of its width). Instead of one fixed centre crop, the studio can work out, **per shot**, where the square should sit.

## How it works
1. **Analyse** (Framing page → "Work out the framing", a background job; about 0.7× the clip length). It finds shot changes (FFmpeg scene detection plus picture comparison), detects faces (YuNet, bundled in `oddstudio/models/`, MIT licence) and movement about six times a second, and picks for each shot the window that keeps whole faces inside the square, with smooth, speed-limited movement and holds when nothing needs to move.
2. **Review**: each shot shows its picture with the crop, face count, "faces fit" warnings, and a slider to place the square by hand. A manual change needs approving again.
3. **Approve** (owner only; no MCP tool approves framing). Until then a render is refused with a clear message.
4. **Render** uses the approved path for the crop. It always fills the square: no blur, no padding. Caption previews use the same path.

## Limits
- Only faces and movement are used (no body detector). A full-body fight in a wide shot is framed by the faces and motion, not by body outline.
- "Wider composition" is impossible without padding; the planner chooses the best window and reports how many faces fit whole.
- The framing is tied to the clip's span; if the clip is trimmed outside it, the status becomes `stale` and it must be worked out again.
- Settings (`reframe.Settings`): fps, min shot length, priority (faces | action | balanced), speed, steadiness, minimum face size.

API: `/api/reframe/stories/{id}` (+ `/analyse`, `/clips/{clip}/shots/{n}`, `/approve`, `/discard`, `/shots/{n}.jpg`).

## Claude connector tools
`get_framing`, `analyse_framing`, `preview_framing_shot`, `adjust_framing_shot`, `approve_framing`, `discard_framing`. Approval is recorded under the connection's name; it renders and publishes nothing. Subtitles have the matching set: `get_subtitles`, `transcribe_clip`, `edit_subtitle_words`, `regenerate_subtitle_cues`, `edit_subtitle_cues`, `approve_subtitles`, `disable_subtitles`; and `retry_job` for failed jobs.

## Replacing, restoring, one position for all
- Working a framing out again is refused when the clip's framing is approved or was changed by hand, unless `replace` is set (the dashboard asks first). The framing it replaces is kept in `previous`; "Bring back the earlier framing" (`POST .../restore`, connector `restore_framing`) puts it back as a proposal that needs approving again.
- `PUT /api/reframe/stories/{id}/clips/{clip}/shots` (connector `set_framing_all_shots`) holds the square at one position for every shot.
- Shot pictures give their database connection back before ffmpeg draws, and at most three are drawn at once (a page of 29 used to exhaust the connection pool and made other requests, such as approving, fail with a 500).
