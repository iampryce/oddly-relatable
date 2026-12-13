# Production dashboard plan (step 1: plan only)

Written 2026-12-13 from the owner's brief (`docs/inbox/chatgpt-dashboard-brief.md`, kept private and not committed). Nothing
in this plan is built. Step 2 starts only after the owner replies.

**Authority.** `docs/UX-STANDARD-v2.md` and `docs/dashboard-flow-style-plan.md` say what exists and how screens look. This plan
extends them and replaces neither. Where the brief asks for something those two documents or the owner's rules forbid, the
plan follows the owner's rules and lists the conflict under "Flags".

**The owner's rules this plan keeps:**
1. The dashboard only stores, splits, copies and tracks prompts. The owner writes every prompt (with ChatGPT). No screen
   has a "generate prompt" or "write prompt" feature, and no acceptance criterion asks for one.
2. Google Flow and Grok have no public API. Everything that touches them is **manual copy and upload**: the owner copies
   the prompt, generates it in Flow or Grok in the browser, then uploads the result.
3. No paid calls, no downloads, no installs. Everything in this plan runs on this computer for free.
4. Nothing is approved or locked unless the owner clicks. Nothing is deleted: archive only, and old versions are kept.
5. Reference video and reference audio are TEST-ONLY and private. They are never used as identity references and never
   sent to a generator.

## 1. What exists today (local main)

| Part | Where | Status |
|---|---|---|
| Project frame: left menu, page, chat on the right where ChatGPT's answer is pasted | `components/ProjectFrame.tsx` | milestone 1 |
| Shot list and shot card (prompts verbatim with Copy, picture and clip upload, Looks good / Redo, correction message, notes, history) | `[id]/page.tsx`, `[id]/shot/[n]` | milestone 1 |
| All media, Images, Clips, Uploads | `components/MediaView.tsx` | milestone 2 |
| Characters: full-body picture, what identifies it, voice, Lock / Unlock, studio style lock, character sheet Copy | `[id]/refs`, migration 0028 | milestone 3 |
| Six acting fields per shot (collapsed Acting section, verbatim, Copy) | migration 0029 | follow-on |
| Step 1 paste fills Characters (role, headwear, accessories, torso colour, sheet prompt) and keeps the speakers table | `from_video.parse_step1` | follow-on |
| Style and rules: style lock, acting bible, rules, speakers table, opening template, all versioned; Copy opening message | `[id]/rules`, table `from_video_texts` | follow-on |
| Parser: labelled lines, tables, web-research noise ignored and listed, never guesses | `from_video.py` | follow-on |
| Archived page, nothing deleted | `[id]/archived` | milestone 1 |

**Already available for reuse:** ffmpeg and ffprobe in the app's Docker image (`studio-app/api/Dockerfile` line 14); the
private-file rule from `cast_from_video.safe_reference_files` (nothing under `private/` can be used as a reference); `CopyButton`,
`FileSlot`, `Text`, `RawFlag`, `MediaView` and the `pframe` frame.

## 2. Integration limits

| Need | Limit | What the plan does |
|---|---|---|
| Image generation (Google Flow; WaveSpeed) | Flow has no public API. WaveSpeed has one, but it is paid. | Manual copy and upload. The plan has no WaveSpeed button: a paid call needs a separate go. |
| Video generation (Grok) | No public API. | Manual copy and upload. Several clips per shot are tracked. |
| Lip-sync from the supplied audio | Not proven. Grok animates from a picture and a prompt; nothing shows it follows an uploaded voice. | QC checks mouth timing by eye. Audio is laid under the clip only in the external editor. The plan claims no lip-sync. |
| Speech-to-text (timestamped transcript) | **Not available offline.** Checked 2026-12-13: no Whisper, faster-whisper, Vosk or whisper.cpp model or package in any local Docker image or cache, and no `whisper` command. The studio's existing transcription (`analysis.transcribe`) uses a paid provider. | **Stopped, as the owner asked. Nothing was downloaded.** Until the owner decides, the transcript is pasted (from ChatGPT or typed) and stored word for word. |
| Waveform, audio extraction, contact sheets, frame grabs | ffmpeg is in the app image. | Built locally for free. |
| Analysis by ChatGPT | No API call (paid). | The owner pastes ChatGPT's answers into the chat. The dashboard splits and stores them. |
| Final edit | No editor integration. | Export files only. |

## 3. Menu: the brief's 14 items on our two-level menu

Top bar (studio-wide, UX-STANDARD-v2): Home · Library · Archive · Settings. The project left menu holds everything for one
project. On a phone the left menu becomes bottom tabs (at most 5) plus a More tab.

| Brief item | Where it goes | New or reused |
|---|---|---|
| 1. Dashboard | Top bar **Home**: project list with status and next action | reused (add counts, see screen H) |
| 2. Projects | Home list and Archive | reused |
| 3. Reference Videos | Project menu **Reference** | new |
| 4. Acting Analysis | Project menu **Acting**: beats editor and timeline | new (the six acting fields stay on the shot card) |
| 5. Characters | Project menu **Characters** | reused (add angles and a review step) |
| 6. Sets and Environments | Project menu **Sets** (the set references move out of Characters) | split from the existing page |
| 7. Shot List | Project menu **Shot list** | reused (add batches, visible characters, listeners, camera) |
| 8. Image Generation | Not a separate page: each shot card's **Picture** step, plus the Images view | reused (manual copy and upload) |
| 9. Video Generation | Each shot card's **Clip** step (several clips per shot), plus the Clips view | reused, extended (manual copy and upload) |
| 10. Quality Control | Project menu **Review** | new |
| 11. Final Assembly | Project menu **Export** | new (export files only) |
| 12. Acting Bible | Top bar **Library › Acting bible** (studio-wide, versioned); read-only beside the Acting editor | moved from Style and rules |
| 13. Prompt Templates | **Library › Opening message** (already studio-wide); project texts stay on Style and rules | reused |
| 14. Settings | Top bar **Settings** (batch size default, style lock default) | reused |

Project left menu, in order: Shot list · Reference · Acting · Characters · Sets · All media (Images, Clips, Uploads) · Review ·
Export · Style and rules · Archived.
Phone tabs: Shots · Acting · Cast · Review · More (More holds the rest).

## 4. Database changes (migrations after 0029)

Every new table is additive. Every down-migration drops only what its own up-migration added. The tests check up and down,
as they do for 0027 to 0029.

| Migration | Change |
|---|---|
| 0030 | Acting bible becomes studio-wide: new rows go in `from_video_texts` with `project_id` NULL and kind `acting_bible`. A new `from_video_projects.acting_bible_text_id` pins the version a project uses. Existing per-project acting-bible rows are kept and shown in History. |
| 0031 | `from_video_reference` (one per project: private video file, audio file, duration, fps, width, height, waveform peaks JSON, transcript text stored verbatim, transcript source) and `from_video_contact_sheets` (reference id, number, start and end time, file). |
| 0032 | `from_video_beats` (shot id, position, start_s, end_s, speaker, listener, words, intention, start expression, eyes, eyebrows, mouth, head, hands, primary movement, secondary movement, hold, ending expression, intensity 1 to 3, history JSON). |
| 0033 | On `from_video_shots`: `visible` JSON (names, left to right), `listeners` JSON, `camera` text, `framing` text, `angle_choice` JSON (reference name → angle id). |
| 0034 | `from_video_ref_angles` (reference id, angle label, file, position, archived, added_at). |
| 0035 | `from_video_clips` (shot id, attempt number, file, tool label typed by the owner, prompt text as copied, added_at, archived) and `from_video_reviews` (clip id, checklist JSON, status, notes, `decided_at` set only by the owner's click). The shot's `status` gains the six review values. Old values map: todo → Pending; image_ready and clip_ready → Generated; redo → Needs correction; approved → Approved. |
| 0036 | `from_video_projects.batch_size` (default 8) and `from_video_shots.batch_released_at` (set only when the owner releases a batch). |
| 0037 | `from_video_exports` (project id, kind, file, created_at, the shot count and clip ids it was made from). |

**Relationships:**
- Project has one Reference.
- Reference has many ContactSheets.
- Project has many Shots.
- Shot has many ActingBeats.
- Shot has many Clips.
- Clip has many Reviews (one is current; older ones are kept).
- Shot names many References (characters and sets), in order, by name.
- Shot lists Visible characters (left to right) and Listeners by name. These are kept apart from the Speaker.
- Shot picks one Angle per named Reference.
- Project has many References (characters and sets).
- Reference has many Angles.
- Reference has one Voice (characters only; earlier voices are kept in voice_history).
- Project has many Texts (style lock, rules, speakers table), each with many versions.
- The studio has many Acting bible versions; Project pins one Acting bible version.
- The studio has one Opening message template, with many versions.
- Project has many Pastes (each with its flags).
- Project has many Exports.

## 5. Screens and acceptance criteria

"(Manual copy and upload)" marks a criterion that depends on Google Flow or Grok. Those have no public API: the owner copies,
generates in the browser, then uploads the result.

### R. Reference (new)
- The owner can upload one reference video. It is stored under `private/` and marked "Test only, private".
- After upload, the page shows its duration, fps (when ffprobe gives it), resolution and aspect ratio. All are read locally.
- "Extract the audio · Free" makes the audio file with ffmpeg. The file plays on the page.
- "Make contact sheets · Free" makes numbered sheets (for example 1 frame per second, 12 frames a sheet), each labelled
  with its time range. Each sheet can be opened and downloaded.
- The waveform of the reference audio is drawn from stored peaks. It is computed once, locally.
- The player has play and pause, a step of one frame back or forward, scrubbing, and the current timecode.
- "Grab this frame" saves a frame to the reference's private folder only.
- A transcript box stores a pasted transcript word for word, with Copy and History. No transcript is made by the dashboard
  until the owner decides on speech-to-text.
- No picture, sheet or frame from this page can be picked as a character, set or angle picture. Trying gives a plain refusal.
- Every button on the page says "· Free". The page makes no network call.

### A. Acting (new)
- Picking a shot shows its time range, its words and the waveform of that range from the reference audio.
- The shot has a list of beats. Each beat has all the fields from requirement b. Each field is a text box, and intensity is
  one of Subtle, Expressive or Exaggerated.
- Beats can be added, reordered and archived. An edited beat keeps its old text in History.
- A beat's start must be before its end, and both inside the shot. Otherwise the beat shows a flag, and its text is kept.
- The timeline shows the beats as blocks under the waveform. Clicking a block plays the audio from the beat's start.
- The owner can paste ChatGPT's acting table into the chat. The parser makes beats from labelled columns only. A column it
  cannot place is flagged with its raw text.
- The pinned Acting bible version shows beside the editor, read-only, with its version number and Copy.
- The six acting fields already on the shot card stay. They are shown above the beats, verbatim.
- The page has no button that writes or rewrites acting text.

### C. Characters (extended)
- Everything from milestone 3 still works: picture, what identifies it, voice, Lock and Unlock, character sheet Copy.
- Each character can hold several angle pictures (for example front, three-quarter, side, back), each labelled.
- Statuses: Draft (no picture) · Sheet added (picture, not locked) · Locked (approved by the owner's click) · Archived
  (retired). "Locked" is set only by the owner's click.
- A locked character's picture, angles and identity texts cannot change until Unlock is pressed. The refusal says so.
- A Step 1 paste never changes a locked character. It flags "locked" instead.

### S. Sets (split from Characters)
- Shows only references of kind set, with the same picture, angles, Lock and Archive as characters.
- Optional text fields, stored verbatim: description, furniture and props, layout, lighting, continuity rules.
- The room prompt from a Step 1 paste shows with Copy.

### L. Shot list (extended)
- Shots are grouped in batches of 8 by default. The batch size can be changed per project (Settings has the default).
- A batch opens only when the owner presses "Release batch N". Nothing opens on its own.
- Each row shows the shot number, time, speaker, the visible characters (left to right), listeners, status and batch.
- Speaker and visible characters are separate fields. A speaker who is not visible shows as "off screen".

### P. Shot card (extended)
- Picture step: "Copy image prompt" copies the stored prompt byte for byte. (Manual copy and upload)
- For each named character and set, the card shows which angle picture to attach, with Open and Download.
  (Manual copy and upload)
- Uploading the picture works as today. A replaced picture stays in files history. (Manual copy and upload)
- Clip step: "Copy video prompt" copies byte for byte. Each uploaded clip becomes a numbered attempt. Older attempts stay
  listed and playable. (Manual copy and upload)
- Prompt checks are shown as flags only. They never change the text:
  - the image prompt does not begin with the agreed first sentence;
  - the image prompt does not contain the style lock word for word;
  - a visible character's identity text is missing from the image prompt;
  - the video prompt does not begin with the agreed first sentence;
  - the video prompt contains the style lock (the Acting bible says it must not);
  - the spoken words do not match the transcript for that time range.
- The two agreed first sentences are project texts on Style and rules, not code.

### Q. Review (new)
- Lists shots with a clip, by batch, each with a status: Pending, Generated, In review, Needs correction, Approved, Rejected.
- Opening one shows, side by side: the reference shot (private), the start picture, the chosen clip attempt, the audio for
  that time, and the beats.
- The checklist has the brief's 12 questions, each Yes / No / Not checked, with notes.
- Approved and Rejected are set only by the owner's click. No check sets them.
- "Needs correction" offers the existing correction message for ChatGPT. It is the owner's words in a fixed frame, and the
  prompts are not rewritten.
- Several clip attempts can be compared; the owner picks which one is approved.

### E. Export (new; export files only)
- Lists approved clips in shot order, each with its duration and a "missing" note when a clip, picture or approval is missing.
- "Make export files · Free" writes: shot list (CSV), dialogue and timing sheet, acting breakdown, image prompts, video prompts,
  asset manifest (file names, sizes, checksums), and editing order. It also writes one zip of the approved clips with names
  in order.
- Export files hold the stored texts verbatim. Making them changes nothing in the project.
- No video is rendered and no audio is mixed by this page.

### B. Library › Acting bible (moved)
- Shows the studio's acting bible and all its versions, newest first.
- A new version is saved as a new row. An old version is never edited.
- Each project pins one version. A new version does not change a project until the owner presses "Use this version" there.

### H. Home (extended)
- Each project row shows: shots, characters locked, sets locked, pictures, clips, clips waiting for review, and the next
  action in plain words.

## 6. Milestones (each: screenshots, then the owner's go)

1. **M4 Reference pack:** upload, read-out, audio extraction, contact sheets, waveform, player, transcript paste
   (0031). Free.
2. **M5 Acting beats:** editor, timeline, acting-table paste into beats, Acting bible moved to the Library and pinned
   (0030, 0032).
3. **M6 Who is on screen:** visible characters, listeners, camera, Sets page split, angle pictures, angle per shot
   (0033, 0034).
4. **M7 Prompt checks:** flags only, using the agreed first sentences from Style and rules. No migration.
5. **M8 Clips and Review:** clip attempts, review page, six statuses, checklist (0035).
6. **M9 Batches:** batch size and release (0036).
7. **M10 Export:** files and zip (0037).

The old plan's milestone 4 (Scenes, local render with captions and music) and milestone 5 (paid provider buttons) are
**not** in this order. See question 3.

## 7. Flags

| # | Flag | Kind |
|---|---|---|
| 1 | The brief asks the dashboard to "generate" image and Grok prompts, and lets AI propose prompts (brief sections 1, 15, 16). This conflicts with the owner's rule 1. The plan stores, splits, copies and tracks only. | design problem (the brief) |
| 2 | The acting bible is per project today (follow-on), but requirement a and brief section 6 want it project-independent and reusable. M5 moves it to the studio and pins a version per project. | design problem (built) |
| 3 | Characters are per project. The brief wants a reusable character library across projects. A character re-made for each project can drift between episodes. | missing feature, drift risk |
| 4 | A Step 1 re-paste updates an unlocked character's identity texts (old texts are kept). If shots were already made from the old text, the character can drift. Proposal: after the first picture of any shot is uploaded, a Step 1 paste flags such changes instead of applying them. | design problem, drift risk |
| 5 | No record of which character version each shot picture was made from. Unlock, change, lock again, and older shots silently disagree. Proposal: store the lock time on each upload and flag shots made before the latest lock. | missing feature, drift risk |
| 6 | Acting bible sections 9 and 10 say image prompts carry the full style lock and video prompts must not. "Copy the locks for this shot" adds the style lock as a separate text, which is fine for pictures, but if pasted into Grok it breaks section 10. The card should say "for the picture only". | design problem |
| 7 | Acting bible section 8 includes project-specific rules ("Family close-ups…", "Tight solicitor shots…"). In a studio-wide bible these apply to every project. Proposal: move them to that project's Rules. | design problem (the bible text) |
| 8 | Acting bible section 5 says listeners stay silent unless the audio has their speech. Today a shot has one `speaker` and no listener or visible list. | missing feature (M6) |
| 9 | Character statuses in the brief (Draft, Sheet generated, Under review, Approved, Retired) map onto ours except "Under review". The plan keeps our four and uses Review only for clips. | design choice, owner to confirm |
| 10 | Brief sections 7 and 8 also ask for personality, approved poses and expressions, set lighting, camera positions and spatial layout. Only some are planned (as optional text). Poses and expressions as pictures are not planned. | missing feature |
| 11 | "Audio synchronisation correct?" and "mouth follows the audio" cannot be met by the tools. Grok gets no audio, and lip-sync is unproven. A clip will almost always need retiming in the editor. | design problem (tooling), drift of acting |
| 12 | No local speech-to-text. The transcript and the "spoken words match" check depend on a pasted transcript. | missing feature, blocked |
| 13 | Contact sheets of someone else's video may be shown to ChatGPT for analysis. The plan keeps them private and unusable as identity references, as the bible's section 10 and our rules require. Whether they may go to ChatGPT at all is the owner's call. | owner decision |
| 14 | The old plan's milestone 4 (local scene render) and this brief's "export only" assembly overlap and differ. | design problem, owner to choose |
| 15 | The style lock exists twice: one for the studio (Characters page) and one per project (Style and rules; the project one wins when set). A project with an older copy can drift from the studio lock. Proposal: show "differs from the studio lock" on Style and rules. | design problem, drift risk |

## 8. Questions for the owner

1. **Speech-to-text:** nothing is available offline. Keep pasting transcripts, or allow one free local model to be
   downloaded later (a separate go, since downloads are not allowed now)?
2. **Acting bible:** move it to the Library as one studio-wide, versioned text with a version pinned per project (flag 2)?
   And move section 8's family and solicitor rules into project rules (flag 7)?
3. **Assembly:** export files only (this plan), or also the old milestone 4 local render (captions, end card, music)?
4. **Characters across projects:** add a studio character library now (flag 3), or keep per-project characters until later?
5. **Contact sheets:** may the owner upload them to ChatGPT for analysis, or are they for the owner's eyes only (flag 13)?
6. **First sentences:** confirm the two agreed first sentences (image and video) should be stored as project texts on Style
   and rules and used only for flags.

## 9. Not done

- No code, no migrations, no screens for this plan. Step 2 waits for the owner's reply.
- The speech-to-text check stopped at "not available offline". Nothing was downloaded.
- The acceptance criteria are not yet tests. Each milestone turns its criteria into API and web tests.
