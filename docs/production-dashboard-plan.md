# Production dashboard plan (step 1: plan only)

Written 2026-12-13 from the owner's brief (`docs/inbox/chatgpt-dashboard-brief.md`, private, not committed). Updated the same
day with the owner's decisions. **Nothing in this plan is built. Milestone 4 starts only when the owner writes "M4 go".**

**Authority.** `docs/UX-STANDARD-v2.md` and `docs/dashboard-flow-style-plan.md` say what exists and how screens look. This plan
extends them and replaces neither.

**Rules this plan keeps:**
1. **The dashboard is a production management system.** ChatGPT writes every prompt. The dashboard stores, versions,
   copies, tracks and reviews them. No screen has a prompt-writing feature, and no acceptance criterion asks for one.
2. Google Flow and Grok have no public API. Every step that touches them is **manual copy and upload**: the owner copies the
   prompt, generates in the browser, then uploads the result.
3. No paid calls, no downloads, no installs. Everything here runs on this computer, free.
4. Nothing is approved, locked or snapshotted unless the owner clicks. Nothing is deleted: archive only, and old versions are kept.
5. Reference video and reference audio are TEST-ONLY and private. Contact sheets are for analysis only.
6. Texts the owner pastes (acting bible, prefixes, rules, prompts) are stored exactly as pasted. The studio never edits,
   trims, rewrites or prepends to them.

## 1. Owner decisions (2026-12-13)

| # | Topic | Decision |
|---|---|---|
| 1 | Speech-to-text | Keep pasted transcripts. Download and install nothing. A free local option may be a separate milestone later. |
| 2 | Acting bible | One shared, versioned text in the Library. Each project pins a specific approved version. A newer version reaches a project only when the owner chooses it there. Project-specific rules (family framing, solicitor framing, staging) go in the project's Rules box. The text is stored exactly as pasted. |
| 3 | Final assembly | Exports only: shot order and timing, acting breakdowns, audio and dialogue information, image and video prompts, a generated-asset manifest, and editing instructions. The local render (captions, end card, music) is deferred. |
| 4 | Character library | Built now, in milestone 4. One global identity per character; approved character sheets; versioned descriptions and accessories; locked approved versions. Projects point to specific versions. A Step 1 re-paste or any edit never changes an approved or locked version: it makes a new draft version marked "not yet locked". The same for sets. |
| 5 | Contact sheets | Allowed for upload to ChatGPT for analysis only (staging, timing, camera angles, acting). Labelled "analysis only" on screen. Never offered as an upload for Flow, WaveSpeed or Grok, and never as a character or style reference. Reference audio stays test-only. |
| 6 | Prompt prefixes | Two locked, versioned global prefixes on Style and rules, used only to check prompts. A prompt missing its prefix shows a warning. A pasted prompt is never rewritten, prepended to or altered. A changed prefix is a new version. Image: "One single still frame, one picture only, no panels, no borders, no storyboard." Video: "Animate the supplied start frame exactly as drawn, keeping every character's design, face, colours and the room unchanged." |
| 7 | Traceability | Every picture and clip records the exact character, set and prompt versions it was made from. |
| 8 | Production snapshot | When the owner presses Approve on a shot, one immutable record stores the exact versions of the style lock, acting bible, project rules, character references, set references, image prompt and video prompt. No snapshot and no approval without that click. |
| 9 | Roles | ChatGPT does reference analysis, acting breakdowns, character, set, image and video prompts. The dashboard stores, organises, versions, copies, tracks uploads, reviews and approves. |

## 2. What exists today (local main)

| Part | Where | Status |
|---|---|---|
| Project frame: left menu, page, chat on the right for ChatGPT's answers | `components/ProjectFrame.tsx` | milestone 1 |
| Shot list and shot card (prompts verbatim with Copy, picture and clip upload, Looks good / Redo, correction message, notes, history) | `[id]/page.tsx`, `[id]/shot/[n]` | milestone 1 |
| All media, Images, Clips, Uploads | `components/MediaView.tsx` | milestone 2 |
| Characters per project: picture, identity text, voice, Lock / Unlock, studio style lock | `[id]/refs`, migration 0028 | milestone 3 |
| Six acting fields per shot, Step 1 paste, Style and rules with versioned texts | migration 0029 | follow-on |
| Archived page | `[id]/archived` | milestone 1 |

Reused: ffmpeg and ffprobe in the app image; the `private/` refusal rule from `cast_from_video.safe_reference_files`;
`CopyButton`, `FileSlot`, `Text`, `RawFlag`, `MediaView` and the `pframe` frame; the `from_video_texts` table (already
append-only: a saved text is a new row and old rows are never changed).

## 3. Integration limits

| Need | Limit | What the plan does |
|---|---|---|
| Pictures (Google Flow; WaveSpeed) | Flow has no public API; WaveSpeed is paid | Manual copy and upload |
| Clips (Grok) | No public API | Manual copy and upload; several clips per shot |
| Lip-sync from supplied audio | Not proven | Mouth timing checked by eye in Review; no lip-sync claimed |
| Speech-to-text | Not available offline (checked 2026-12-13); owner decision: none | Transcripts are pasted and stored word for word |
| Waveform, audio extraction, contact sheets | ffmpeg in the app image | Local, free |
| ChatGPT | No API call | Owner pastes answers into the chat |
| Final edit | No editor integration | Export files only |

## 4. Menu

Top bar (studio-wide): Home · **Library** · Archive · Settings. Library gains three sections: **Characters**, **Sets**,
**Acting bible**.

| Brief item | Where | New or reused |
|---|---|---|
| Dashboard, Projects | Home and Archive | reused |
| Reference Videos | Project menu **Reference** | new (M4c) |
| Acting Analysis | Project menu **Acting** | new (M5) |
| Characters | **Library › Characters** (shared); project **Characters** shows the versions this project uses | M4a |
| Sets and Environments | **Library › Sets**; project **Sets** | M4a (library), M6 (project page split) |
| Shot List | Project **Shot list** | reused, extended |
| Image Generation, Video Generation | The shot card's Picture and Clip steps, the Images and Clips views | reused, extended (manual copy and upload) |
| Quality Control | Project **Review** | new (M8) |
| Final Assembly | Project **Export** | new (M10) |
| Acting Bible | **Library › Acting bible**; read-only beside the Acting editor; pinned on Style and rules | M4a |
| Prompt Templates | Style and rules (opening message, prefixes) | reused, extended |
| Settings | Settings (batch size default) | reused |

Project left menu: Shot list · Reference · Acting · Characters · Sets · All media (Images, Clips, Uploads) · Review · Export ·
Style and rules · Archived. Phone tabs: Shots · Acting · Cast · Review · More.

## 5. Milestones

Decision 4 (library), 7 (traceability) and 8 (snapshot) move to the front of milestone 4. That makes milestone 4 about
three times its planned size: 6 migrations instead of 1, 3 new Library pages, and changes to Characters, Style and rules,
the shot card and the chat paste. That is too much for one screenshot review, so it is split into three parts, each with
its own screenshots and the owner's go:

| Milestone | Contents | Migrations |
|---|---|---|
| **M4a Library and locked texts** | Shared character and set library with versions; existing per-project references moved into it (nothing deleted); Step 1 paste makes draft versions; acting bible in the Library with a project pin; the two prompt prefixes; prefix warnings on the shot card | 0030, 0031 |
| **M4b Traceability and snapshot** | Prompt versions; Copy presses logged; each picture and clip records what it was made from; Approve makes the production snapshot | 0032, 0033, 0034 |
| **M4c Reference pack** | Upload, read-out, audio extraction, contact sheets ("analysis only"), waveform, player, transcript paste | 0035 |
| M5 Acting beats | Beats editor, timeline, acting-table paste into beats, pinned bible shown beside | 0036 |
| M6 Who is on screen | Visible characters (left to right), listeners, camera, framing, project Sets page, angle per shot | 0037 |
| M7 Prompt checks | More flags: style lock word for word in image prompts, identity text present, no style lock in video prompts, words match the transcript | none |
| M8 Review | Six statuses, checklist, compare clip attempts | 0038 |
| M9 Batches | Batch size (default 8) and "Release batch N" | 0039 |
| M10 Export | Export files and a zip of approved clips | 0040 |

The old plan's milestone 4 (local render) is deferred (decision 3). Its milestone 5 (paid provider buttons) stays a
separate, later go.

## 6. Database changes

Every table is additive. Every down-migration removes only what its own up-migration added, and tests run each one up and
down. Existing data is copied, never moved out of its old place, so a down-migration loses nothing.

| Migration | Change |
|---|---|
| 0030 | `library_items`: global id (a stable text id such as `chr_7f3a`), kind (character or set), name, created_at, archived. `library_versions`: item id, version number, status (draft or locked), description, headwear, accessories, torso colour, sheet prompt, picture, voice, set notes (furniture, layout, lighting, continuity; sets only), source (typed, or Step 1 paste with its paste id), created_at, locked_at, draft text history. `library_angles`: version id, label, picture, position, archived. `from_video_refs` gains `library_version_id`; `role` stays on the project reference (a role belongs to one project). Data: each existing reference becomes one library item with version 1 (locked if the reference was locked). Two references with the same name in different projects become two items: nothing is merged by guess. |
| 0031 | `from_video_texts` gains `approved_at` (set only by the owner's click) and the studio-wide kinds `acting_bible`, `image_prefix` and `video_prefix`. The two prefixes are seeded as version 1 with the owner's exact sentences. `from_video_projects` gains `acting_bible_text_id` (the pinned version). Existing per-project acting-bible rows stay and are shown read-only in History. |
| 0032 | `from_video_prompt_versions`: shot id, kind (image or video), number, text, sha256, paste id, created_at. Backfilled from each shot's current prompts and its history. `from_video_copies`: shot id, prompt version id, copied_at (one row per Copy press). |
| 0033 | `from_video_uploads`: shot id, kind (picture or clip), attempt number, file, added_at, archived, and what it was made from: prompt version id, the picture upload id (clips), character version ids, set version ids, style lock text id, prefix text id. Existing pictures and clips are copied in with "made from: not recorded (uploaded before 2026-12-13)": nothing is guessed. |
| 0034 | `from_video_snapshots`: shot id, created_at, and the ids of the style lock, acting bible and rules texts, character versions, set versions, image and video prompt versions, the approved picture and clip, plus a frozen copy of every text with its sha256. There is no update or delete route for it. |
| 0035 | `from_video_reference` (one per project: private video, audio, duration, fps, size, waveform peaks, pasted transcript, its source) and `from_video_contact_sheets` (reference id, number, start and end time, file). |
| 0036 | `from_video_beats`: shot id, position, start_s, end_s, speaker, listener, words, intention, start expression, eyes, eyebrows, mouth, head, hands, primary movement, secondary movement, hold, ending expression, intensity (1 to 3), history. |
| 0037 | On `from_video_shots`: `visible` (names, left to right), `listeners`, `camera`, `framing`, `angle_choice` (reference name to angle id). |
| 0038 | `from_video_reviews`: upload id (a clip), checklist, status, notes, decided_at (owner's click only). The shot status gains the six review values. Old values map: todo → Pending; image_ready and clip_ready → Generated; redo → Needs correction; approved → Approved. |
| 0039 | `from_video_projects.batch_size` (default 8); `from_video_shots.batch_released_at` (owner's click only). |
| 0040 | `from_video_exports`: project id, kind, file, created_at, and the snapshot ids it was made from. |

**Relationships (one per line):**
- LibraryItem has many LibraryVersions.
- LibraryVersion has many Angles.
- LibraryVersion has at most one Voice (characters only).
- Project has many References.
- Reference points to exactly one LibraryVersion.
- Many References (in different projects) may point to the same LibraryVersion.
- Project has one pinned Acting bible version.
- Acting bible versions are studio-wide texts; a project never owns one.
- Image prefix and Video prefix are studio-wide texts, each with many versions.
- Project has many Texts (style lock, rules, speakers table), each with many versions.
- Project has many Shots.
- Shot has many PromptVersions (image and video).
- Shot has many Copies, each of one PromptVersion.
- Shot has many Uploads (pictures and clips; each one an attempt).
- Upload points to one PromptVersion.
- Upload points to many LibraryVersions (the characters and sets it was made from).
- Upload points to the Style lock version and Prefix version in force at upload.
- Clip Upload points to the Picture Upload it was animated from.
- Shot has many Snapshots (one per approval; a later approval adds a new one).
- Snapshot points to exactly one version of each text, prompt, character and set it lists, and to one picture and one clip.
- Shot has many ActingBeats.
- Clip Upload has many Reviews.
- Project has one Reference pack.
- Reference pack has many ContactSheets.
- Project has many Pastes.
- Project has many Exports.
- Export points to the Snapshots it was made from.

## 7. Screens and acceptance criteria

"(Manual copy and upload)" marks a criterion that depends on Google Flow or Grok.

### M4a. Library › Characters and Library › Sets (new)
- Each item shows its global id, name and every version: number, status (Draft, "not yet locked", or Locked), date and source.
- A locked version shows its picture, angles, identity texts and voice read-only. No route changes it; trying returns a plain refusal.
- "Make a new version" copies the newest version into a new draft. The locked version stays as it was.
- A draft can be edited; each saved edit is kept in the draft's history.
- "Lock this version · Free" needs a picture and, for characters, at least one identity text. It sets the lock only on the owner's click.
- Each item lists the projects using it, and which version each one uses.
- Archive hides an item that no project uses; nothing is deleted.
- Angle pictures can be added to a draft and are frozen with it when it is locked.

### M4a. Project › Characters (changed)
- Each character and set shows the library version this project uses, and its status.
- When a newer locked version exists, the card says so and offers "Use version N". The project changes only on that click.
- "Add from the library" lists items by name and global id; picking one points this project at its newest locked version.
- A new name makes a new library item with a draft version 1.
- Lock, Unlock and Archive from milestone 3 become: Lock (locks the draft), Make a new version, Archive.

### M4a. Chat paste, Step 1 (changed)
- A Step 1 paste never changes a locked version. When it differs, it makes a new draft version marked "not yet locked" and the chat says so by name.
- A Step 1 paste may change a draft only when nothing has been uploaded from it; otherwise it makes a new draft.
- A name that matches a library item used by no project in this paste is not linked by guess. The chat offers "Use the library's Kay (chr_7f3a)" or "Make a new Kay".
- Unplaced text is flagged with its raw text, as today.

### M4a. Library › Acting bible (new)
- Pasting a new text saves it as a new version exactly as pasted (byte for byte; tested).
- Every version is listed newest first, with Copy. Old versions cannot be edited.
- "Approve this version" sets approved_at, only on the owner's click.
- No route rewrites, trims or merges bible text.

### M4a. Style and rules (changed)
- The acting bible box becomes "Acting bible: version N (approved date)", with Copy and a link to the Library.
- "Use version M" appears when a newer approved version exists. The pin changes only on that click.
- The project's old per-project acting-bible versions stay in History, read-only.
- Image prefix and Video prefix boxes show the current version, read-only, with Copy and History.
- "Change the prefix" asks for confirmation and saves a new version. The old version stays.
- The Rules box holds project-specific rules (family framing, solicitor framing and other staging rules), stored as pasted.

### M4a. Shot card: prefix warnings (changed)
- An image prompt that does not begin with the current image prefix shows "Image prompt does not start with the image
  prefix". The same for the video prompt.
- The warning never changes the prompt, and Copy still copies the prompt byte for byte.
- The prefixes never appear in the acting fields or any other text.

### M4b. Shot card: traceability and approval (changed)
- "Copy image prompt" and "Copy video prompt" record which prompt version was copied. (Manual copy and upload)
- Uploading a picture records the newest copied image prompt version, the character and set versions the shot points to,
  and the style lock and prefix versions. (Manual copy and upload)
- Uploading a clip records the same for the video prompt, plus which picture it was made from. (Manual copy and upload)
- When the prompt changed after the last Copy, the upload shows "made from an older prompt (version N)".
- Each picture and clip has "Made from" with the version numbers and links.
- A shot's "Looks good" becomes **Approve**. Pressing it stores one snapshot. No other route makes a snapshot or sets Approved.
- The snapshot is shown read-only under the shot ("Approved 13 Dec, 14:02: style lock v2, bible v3, rules v1, Kay v2, …"), with Copy of each frozen text.
- Changing a character, the bible or a prompt later never changes an existing snapshot (tested by comparing sha256 values).
- Redo after approval keeps the old snapshot. A later Approve adds a new one.

### M4c. Reference (new)
- One reference video per project, stored under `private/` and labelled "Test only, private".
- Shows duration, fps (when ffprobe gives it), resolution and aspect ratio.
- "Extract the audio · Free" makes the audio file with ffmpeg; it plays on the page.
- "Make contact sheets · Free" makes numbered sheets with their time ranges. Each is labelled **"Analysis only: for ChatGPT, never for Flow, WaveSpeed or Grok"**, and has Open and Download.
- No contact sheet, frame or reference file is ever offered as a character, set, angle or style picture, or as a Flow, WaveSpeed or Grok upload. Routes refuse them (tested).
- The waveform is drawn from peaks computed once, locally.
- The player has play and pause, one-frame steps, scrubbing and the current timecode.
- The transcript box stores a pasted transcript word for word, with Copy and History.
- Every button says "· Free". The page makes no network call.

### M5. Acting (new)
- Picking a shot shows its time range, words and the waveform of that range.
- Beats have every field of the brief's beat list; intensity is Subtle, Expressive or Exaggerated.
- Beats can be added, reordered and archived; edits keep history.
- A beat outside its shot, or ending before it starts, shows a flag; its text is kept.
- Clicking a beat on the timeline plays the audio from its start.
- A pasted acting table becomes beats from labelled columns only; an unplaced column is flagged with its raw text.
- The project's pinned acting bible shows beside the editor, read-only, with its version.
- No button writes or rewrites acting text.

### M6. Shot list and Sets (changed)
- Each shot has speaker, visible characters (left to right) and listeners as separate fields. A speaker not visible shows "off screen".
- Each named character and set shows which angle picture to attach, with Open and Download. (Manual copy and upload)
- Project Sets page: the set references, split out of Characters.

### M7. Prompt checks (flags only)
- Image prompt is missing the style lock word for word.
- A visible character's identity text is missing from the image prompt.
- The video prompt contains the style lock.
- The spoken words differ from the pasted transcript for that time range.
- None of these changes any text.

### M8. Review (new)
- Lists shots with a clip, by batch, with status: Pending, Generated, In review, Needs correction, Approved, Rejected.
- Opening one shows, side by side: the reference shot (private), the start picture, the chosen clip attempt, the audio for that time, and the beats.
- The checklist has the brief's 12 questions, each Yes / No / Not checked, with notes.
- Approved (with its snapshot) and Rejected are set only by the owner's click.
- Clip attempts can be compared; the owner picks the one to approve. (Manual copy and upload, for new attempts)

### M9. Batches
- Shots are grouped in batches of 8 by default; the size can be changed per project.
- A batch opens only on the owner's "Release batch N" click.

### M10. Export (new)
- Lists approved shots in order, with duration and "missing" notes.
- "Make export files · Free" writes: shot order and timing (CSV), dialogue and audio information, acting breakdowns, image prompts, video prompts, the generated-asset manifest (file names, sizes, checksums, the "made from" versions), and editing instructions. It also writes one zip of the approved clips, named in order.
- Every exported text comes from the shots' snapshots, verbatim.
- Making an export changes nothing in the project. No video is rendered and no audio is mixed.

## 8. Flags still open

| # | Flag | Kind |
|---|---|---|
| 1 | "Made from" can only record what the owner copied and what the shot pointed to at upload time. The dashboard cannot see what was actually typed into Flow or Grok. | limit, stated on screen |
| 2 | Pictures and clips uploaded before M4b have no "made from" record. They are marked "not recorded" rather than guessed. | limit |
| 3 | Moving references into the library keeps same-named characters from different projects as separate items. The owner merges them by choosing "Use the library's Kay" in each project. | owner action |
| 4 | Splitting the current acting bible into the shared text and the project rules (family framing, solicitor framing) is the owner's paste. The studio does not cut the text. | owner action |
| 5 | Lip-sync and "audio synchronisation correct?" cannot be proven with Grok. They are checked by eye in Review. | tooling limit |
| 6 | The style lock exists twice: studio-wide (Characters) and per project (Style and rules; the project one wins when set). A project can drift from the studio lock. Proposal: show "differs from the studio lock". | drift risk |

## 9. Not done

- No code, migrations or screens for this plan. M4 waits for "M4 go".
- No speech-to-text model was downloaded or installed.
- The acceptance criteria are not yet tests. Each milestone turns its criteria into API and web tests.
