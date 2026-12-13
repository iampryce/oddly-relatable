# Production dashboard plan (step 1: plan only)

Written 2026-12-13 from the owner's brief (`docs/inbox/chatgpt-dashboard-brief.md`, private, not committed). Updated the same
day with the owner's decisions and review findings. **Status: M4a is built (2026-12-13, after "M4a go"; local commits, not
pushed, waiting for the owner's review). P1 (Providers) and P2 (shot card quick actions) are built the same way
(2026-12-13, after the owner's go; local, not pushed). M4b and M4c are built (2026-12-13, after "M4b go", checkpoint 1; local,
not pushed). M4d (frames and the voice track) and M10a (Build full video) are built (2026-12-13, after the owner's go with the
two M10a answers; local, not pushed). M5 to M10 are not built.** The paused M4a stash was checked against this
plan first; it lacked the database triggers, the "Step 1 never changes a version" rule and the prefixes, which were added.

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
| Opening ChatGPT, Flow, Grok | The owner signs in there, in the browser | Providers panel (P1): plain links that open a new tab; no login, API, stored credentials, automation or server call |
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
| Settings | Settings (batch size default; **Providers** panel, P1) | reused, extended |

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
| **M4d Frames and voice track** (owner's go 2026-12-13) | Named master pictures (FRAME_01 …) locked by the owner's Approve; shots link to one; the project's optional voice track | 0036 |
| M5 Acting beats | Beats editor, timeline, acting-table paste into beats, pinned bible shown beside | 0038 |
| M6 Who is on screen | Visible characters (left to right), listeners, camera, framing, project Sets page, angle per shot | 0039 |
| M7 Prompt checks | More flags: style lock word for word in image prompts, identity text present, no style lock in video prompts, words match the transcript | none |
| M8 Review | Six statuses, checklist, compare clip attempts | 0040 |
| M9 Batches | Batch size (default 8) and "Release batch N" | 0041 |
| M10a Assemble (planned 2026-12-13; build waits for "assemble go") | "Build full video · Free" on the project page: one 9:16 MP4 from the approved clips in shot order, each trimmed to its shot's length, hard cuts, optional one audio track; stored as a new asset with provenance | 0037 |
| M10 Export | Export files and a zip of approved clips | 0042 |
| P2 Shot card quick actions (small, free) | One big Copy prompt button, Download references (one zip per shot) and Next shot | none |
| P1 Providers panel (small, free) | Three plain Open buttons (ChatGPT, Google Flow, Grok) in Settings and on the shot card; each opens the site in a new browser tab | none |

**Dependencies:** M4b starts only after M4a is complete and approved by the owner. M5's waveform and timeline need the
reference audio and waveform peaks from M4c, so M5 starts after M4c. Before any push or production migration, Gate 0
(section 10) must be settled.

**P2** depends on nothing either. If it comes before M4b, M4b logs presses of its Copy prompt button like the other
Copy buttons. **P1** depends on nothing and can be built whenever the owner says go. It is not the old plan's "paid provider buttons": it
calls nothing and costs nothing.

The old plan's milestone 4 (local render) is deferred (decision 3). Its milestone 5 (paid provider buttons) stays a
separate, later go.

## 6. Database changes

Every table is additive. Every down-migration removes only what its own up-migration added, and tests run each one up and
down. Existing data is copied, never moved out of its old place, so a down-migration loses nothing.

| Migration | Change |
|---|---|
| 0030 | `library_items`: global id (a stable text id such as `chr_7f3a`), kind (character or set), name, created_at, archived. `library_versions`: item id, version number, status (draft or locked), description, headwear, accessories, torso colour, sheet prompt, picture, voice, set notes (furniture, layout, lighting, continuity; sets only), source (typed, or Step 1 paste with its paste id: an id in `from_video_pastes`), created_at, locked_at, draft text history. `library_angles`: version id, label, picture, position, archived. `from_video_refs` gains `library_version_id`; `role` stays on the project reference (a role belongs to one project). Data: each existing reference becomes one library item with version 1 (locked if the reference was locked). Two references with the same name in different projects become two items: nothing is merged by guess. The database rejects UPDATE and DELETE of a locked version and of the angle pictures of a locked version (section 6a). |
| 0031 | `from_video_texts` gains `approved_at` (set only by the owner's click) and the studio-wide kinds `acting_bible`, `image_prefix` and `video_prefix`. The two prefixes are seeded as version 1 with the owner's exact sentences. `from_video_projects` gains `acting_bible_text_id` (the pinned version). Existing per-project acting-bible rows stay and are shown read-only in History. |
| 0032 | `from_video_prompt_versions`: shot id, kind (image or video), number, text, sha256, paste id (an id in `from_video_pastes`), created_at. Backfilled from each shot's current prompts and its history. `from_video_copies`: shot id, prompt version id, copied_at (one row per Copy press). |
| 0033 | `from_video_uploads`: shot id, kind (picture or clip), attempt number, file, added_at, archived, and what it was made from: prompt version id, the picture upload id (clips), character version ids, set version ids, style lock text id, prefix text id. Existing pictures and clips are copied in with "made from: not recorded (uploaded before 2026-12-13)": nothing is guessed. |
| 0034 | `from_video_snapshots`: shot id, created_at, and the ids of the style lock, acting bible and rules texts, character versions, set versions, image and video prompt versions, the approved picture upload and clip upload (both required: a snapshot is only made when the shot has both, from the owner's Approve click), plus a frozen copy of every text with its sha256. There is no update or delete route for it, and the database rejects UPDATE and DELETE on it (section 6a). |
| 0035 | Created in this order: first `from_video_reference` (one per project: private video, audio, duration, fps, size, waveform peaks, pasted transcript, its source) then `from_video_contact_sheets` (reference id, number, start and end time, file), which points to it. |
| 0036 (M4d) | `from_video_frames`: project id, number, name, status (draft or locked), prompt version id, picture, files_history, created_at, locked_at, locked_by, archived_at. `from_video_shots.frame_id`; `from_video_uploads.frame_id`; `from_video_projects.voice_track` and `voice_track_history`. Data: each shot with a picture gets its own draft frame (same file, no copy of the bytes) and is linked to it; the shot's picture column is kept. The database refuses UPDATE and DELETE of a locked frame (section 6a). The downgrade drops the triggers first, then the columns, then the table. |
| 0038 (M5) | `from_video_beats`: shot id, position, start_s, end_s, speaker, listener, words, intention, start expression, eyes, eyebrows, mouth, head, hands, primary movement, secondary movement, hold, ending expression, intensity (1 to 3), history. |
| 0039 (M6) | On `from_video_shots`: `visible` (names, left to right), `listeners`, `camera`, `framing`, `angle_choice` (reference name to angle id). |
| 0040 (M8) | `from_video_reviews`: upload id (a clip), checklist, status, notes, decided_at (owner's click only). The shot status gains the six review values. Old values map: todo → Pending; image_ready and clip_ready → Generated; redo → Needs correction; approved → Approved. |
| 0041 (M9) | `from_video_projects.batch_size` (default 8); `from_video_shots.batch_released_at` (owner's click only). |
| 0042 (M10) | `from_video_exports`: project id, kind, file, created_at, and the snapshot ids it was made from. |
| 0037 (M10a) | `from_video_assemblies`: project id, job id, status, file (a new key every time; never overwritten), duration, created_at, and the provenance: for each shot in order its number, snapshot id, clip upload id, clip sha256, the shot length used and the clip's own length; the audio track's upload (file, name, sha256, length) or none. Additive; the downgrade drops the table only. |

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
- Reference pack has many ContactSheets (the reference pack row is created first; each sheet points to it).
- Project has many Pastes (table `from_video_pastes`, created by migration 0027; every paste stored verbatim).
- LibraryVersion made by a Step 1 paste points to one Paste in `from_video_pastes` (0030, `source_paste_id`).
- PromptVersion points to the Paste in `from_video_pastes` it came from (0032, `paste id`).
- Project has many Exports.
- Export points to the Snapshots it was made from.
- Project has many Frames (M4d); Shot points to at most one Frame (its start picture); many Shots may share one Frame.
- Frame points to the PromptVersion it was made with (optional); Upload (picture) points to the Frame it went into; Upload
  (clip) points to the Frame it started from.
- Project has at most one current Voice track (older ones kept in its history).
- Project has many Assemblies (M10a); each Assembly lists, in shot order, the Snapshot and clip Upload of every piece.

## 6a. Immutability in the database

Having no edit route is not enough: a bug or a later route could still write. So the two immutable things are also
protected by the database itself.

**Which database:** production runs **PostgreSQL 16** (`studio-app/deploy/docker-compose.yml`, image `postgres:16-alpine`).
The tests and local development use **SQLite**. Both support row triggers that reject a write, so this can be done.

| Protected | Rule (both engines) |
|---|---|
| `from_video_snapshots` (0034) | A BEFORE UPDATE trigger and a BEFORE DELETE trigger that always reject: "A production snapshot never changes." |
| `library_versions` (0030) | A BEFORE UPDATE trigger that rejects when the old row's status is `locked` (locking a draft is allowed: that update starts from `draft`), and a BEFORE DELETE trigger that rejects a locked row. |
| `library_angles` (0030) | BEFORE UPDATE and BEFORE DELETE triggers that reject when the angle's version is locked. |
| `from_video_frames` (0036, M4d) | A BEFORE UPDATE trigger that rejects when the old row's status is `locked` (locking a draft is allowed), and a BEFORE DELETE trigger that rejects a locked row: "An approved frame never changes." |

- PostgreSQL: a PL/pgSQL trigger function that runs `RAISE EXCEPTION`, attached `BEFORE UPDATE OR DELETE ... FOR EACH ROW`.
- SQLite: `CREATE TRIGGER ... BEFORE UPDATE ON ... WHEN OLD.status = 'locked' BEGIN SELECT RAISE(ABORT, '...'); END`.
- The migration creates the triggers with `op.execute`, choosing the SQL by dialect. The downgrade drops the triggers
  before it drops anything else.
- Tests: the same eight checks run on SQLite in every test run and on PostgreSQL in the Gate 0 scratch database. Each
  write is raw SQL (not through the app), and after every rejected write the row must be unchanged:
  1. UPDATE of a snapshot is rejected.
  2. DELETE of a snapshot is rejected.
  3. UPDATE of a locked library version is rejected.
  4. DELETE of a locked library version is rejected.
  5. UPDATE of an angle that belongs to a locked version is rejected.
  6. DELETE of such an angle is rejected.
  7. Locking a draft (its one UPDATE from draft to locked) is still allowed.
  8. A draft and its angles can still be edited and deleted.
  Checks 3 to 8 arrive with M4a (0030). Checks 1 and 2 arrive with M4b (0034), when the snapshots table exists.
  M4d (0036) adds four checks for frames: 9. UPDATE of a locked frame is rejected (name, picture, or back to draft);
  10. DELETE of a locked frame is rejected; 11. locking a draft frame is allowed; 12. a draft frame can still be edited
  and deleted.
- **The limit, stated plainly:** triggers stop the app and any ordinary SQL. They do not stop a database administrator,
  who can drop or disable a trigger (`ALTER TABLE ... DISABLE TRIGGER`), or a downgrade that drops the table. They protect
  against mistakes, not against someone with full access to the database. The sha256 kept in every snapshot lets a later
  check show that a frozen text was changed.
- Revoking UPDATE and DELETE from the app's database role is a stronger PostgreSQL option, but the app connects as the
  role that owns the tables, and an owner keeps those rights. It would need a separate role; that is not planned.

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
- Database protection (section 6a), tested on SQLite in every run and on PostgreSQL in the Gate 0 scratch database:
  checks 3 to 8 pass (UPDATE and DELETE of a locked version rejected; UPDATE and DELETE of an angle of a locked version
  rejected; locking a draft allowed; a draft and its angles can still be edited and deleted).

### M4a. Project › Characters (changed)
- Each character and set shows the library version this project uses, and its status.
- When a newer locked version exists, the card says so and offers "Use version N". The project changes only on that click.
- "Add from the library" lists items by name and global id; picking one points this project at its newest locked version.
- A new name makes a new library item with a draft version 1.
- Lock, Unlock and Archive from milestone 3 become: Lock (locks the draft), Make a new version, Archive.

### M4a. Chat paste, Step 1 (changed)
- A Step 1 paste never changes any existing version, locked or draft. A paste whose text differs from the version the
  project uses always makes a new draft version marked "not yet locked", and the chat says so by name and version number.
- A paste identical to an existing version makes nothing new (so pasting the same answer twice adds no versions).
- Typed edits by the owner to a draft stay allowed, and each saved edit is kept in that draft's history.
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
- A newly pasted prefix is stored exactly as pasted, byte for byte (no trimming, no change of quotes or spaces; tested by
  comparing the bytes saved with the bytes sent and with what Copy returns).
- The Rules box holds project-specific rules (family framing, solicitor framing and other staging rules), stored as pasted.

### M4a. Shot card: prefix warnings (changed)
- An image prompt passes when the exact current image prefix sentence appears in it as a full line of its own, anywhere in
  the text (ChatGPT puts the style lock paragraph first, then the prefix line, then the shot text). Only blank space at the
  two ends of that line is ignored; words, case, punctuation and quotes must match. When the line is missing, the card shows
  "Image prompt is missing the image prefix line". The sentence inside a longer line, or only part of it, counts as
  missing. The same for the video prompt. (Changed 2026-12-13 after the owner's M4a review; it first checked the start.)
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
- Approve is enabled only when the shot has a picture upload and a clip upload. If one is missing, the button is disabled
  and says which: "Approve (add the picture first)", "Approve (add the clip first)" or "Approve (add the picture and the
  clip first)". The route refuses the same way (409), so a snapshot always has both.
- The snapshot is shown read-only under the shot ("Approved 13 Dec, 14:02: style lock v2, bible v3, rules v1, Kay v2, …"), with Copy of each frozen text.
- Changing a character, the bible or a prompt later never changes an existing snapshot (tested by comparing sha256 values).
- Redo after approval keeps the old snapshot. A later Approve adds a new one.
- Database protection (section 6a), tested on SQLite in every run and on PostgreSQL in the Gate 0 scratch database: all
  eight checks pass, including 1 and 2 (UPDATE and DELETE of a snapshot rejected).
- **As built (2026-12-13, local, not pushed):**
  - Prompt versions: a paste that adds a shot or changes its image or video prompt adds a version (1, 2, …) with its
    sha256 and paste id; an unchanged paste adds none. 0032 copies the existing prompts in from each shot's history; the paste
    id is filled only where the history says it (version 1 of a changed prompt has none).
  - Copy: the big Copy prompt (P2), Copy image prompt and Copy video prompt each POST `shots/{n}/copies` with the version
    shown. The shot itself never changes (tested). The prompt heading shows "version 2 · you last copied version 1".
  - Upload: each picture and clip becomes an attempt with "Made from" under it: the newest COPIED prompt version of its
    kind (when nothing was copied: "No prompt was copied from this card before this upload", nothing guessed), the picture
    attempt a clip was animated from, the character and set versions (links to the Library), the style lock version (or
    "studio style lock" when the project has none of its own) and the prefix version. Flag 1's limit is shown in Details.
    Extra columns beyond the table in section 6: `recorded` and `note` on uploads (0033), `created_by` on snapshots (0034).
  - Approve replaces Looks good (route `shots/{n}/approve`; `looks-good` is gone). Refused (409) on an already approved
    shot: Redo first. Frozen texts: style lock, pinned acting bible, rules, each non-empty identity or set text of every
    character and set version, image and video prompt. The approval is still removed by a new file or a changed text, as
    before; the snapshot stays.
  - Code: `oddstudio/from_video_trace.py`, triggers in `oddstudio/immutability.py` (0034 keeps its own copy), web
    `lib/trace.ts` and `components/Trace.tsx`. Screenshots: `docs/mockups/m4b-*.png`.

### M4c. Reference (new)
- One reference video per project, stored under `private/` and labelled "Test only, private".
- Shows duration, fps (when ffprobe gives it), resolution and aspect ratio.
- "Extract the audio · Free" makes the audio file with ffmpeg; it plays on the page.
- "Make contact sheets · Free" makes numbered sheets with their time ranges. Each is labelled **"Analysis only: for ChatGPT, never for Flow, WaveSpeed or Grok"**, and has Open and Download.
- No contact sheet, frame or reference file is ever offered as a character, set, angle or style picture, or as a Flow, WaveSpeed or Grok upload. Routes refuse them (tested).
- The waveform is drawn from peaks computed once, locally.
- The player has play and pause, one-frame steps, scrubbing and the current timecode.
- The transcript box stores a pasted transcript word for word, with Copy and History.
- The extracted reference audio is labelled **"Test only, private"** wherever it appears.
- No route can use the reference video, its audio, a frame or a contact sheet as a production asset (a shot picture or
  clip, a character, set or angle picture, a voice, an export file) or as a generation reference. Each such route checks
  the file's storage key and refuses anything under the reference pack's private folder (tested for every route).
- Every button says "· Free". The page makes no network call.
- Added by the owner (2026-12-13, checkpoint 1): a free automatic **shot-cut list** from ffmpeg scene detection on this
  computer, labelled "analysis only" (it can miss a cut or find one that is not there), with a Copy button.
- **As built (2026-12-13, local, not pushed):**
  - Project menu **Reference** after Shot list (a phone tab too: "Ref"). Badge "Test only, private" on the page, the
    video and the audio. Files under `private/from-video/{id}/reference/`; a new video keeps the old file (files_history),
    archives the old sheets and clears the audio, waveform and cuts that came from it; the transcript stays.
  - Read-out by ffprobe: duration, fps (when given; one-frame steps then assume 30 and say so), size, aspect ratio.
  - Audio: ffmpeg extracts mono AAC (M4A); the waveform peaks (50 a second, 0 to 100) are computed once, at extraction,
    and stored; the page draws them and a click on the waveform moves the player there.
  - Contact sheets: one frame a second, 16 to a sheet (4×4), each frame stamped with its time when the DejaVu font is
    present (it is in the app image); sheet N covers (N−1)×16 s to N×16 s. Made again: the old sheets are archived.
  - Shot cuts: ffmpeg `select='gt(scene,0.3)'`; stored with the reference (column `cuts` on `from_video_reference`, not in
    the table of section 6); the copied text is numbered "1. 0:00.0 – 0:09.0 (9.0 s)" under the analysis-only warning.
  - Transcript: stored word for word; every saved version kept (`transcript_history`); Copy and History.
  - The guard: every production upload is stored through one function (`from_video_routes._store`), which refuses a file
    whose sha256 is any reference-pack file (video, audio, sheets, replaced ones) and any destination under `private/`;
    the references zip leaves out any key under `private/`. Tested for the shot picture and clip, the project character and
    set picture, the reference picture replace, the voice, and the library picture, angle and voice. Limit: a picture the
    owner makes by hand from the video (a screenshot) has new bytes and cannot be recognised.
  - Extra columns beyond section 6: `cuts`, `transcript_source`, `transcript_history`, `files_history`, `updated_at` on the
    reference; `archived_at` on contact sheets; one pack per project (unique constraint).
  - Code: `oddstudio/from_video_reference.py`, web `lib/reference.ts`, `components/Reference.tsx`, page
    `[id]/reference/page.tsx`. Screenshots: `docs/mockups/m4c-*.png`.

### M4d. Frames and the voice track (new; owner's go 2026-12-13, with checkpoint 2's first part)
Added by the owner on 2026-12-13. A **frame** is a named master picture (for example "FRAME_01 Wide office"). Shots link to a
frame as their start picture instead of each holding its own copy, so several shots can share one picture.
- Project menu **Frames** after Shot list. Each frame shows its label (FRAME_01, FRAME_02, … numbered per project), its
  name, its picture, its image prompt (the shot prompt version it was made with, verbatim, with Copy), its status (Draft,
  "not yet approved", or Approved and locked), and the shots that use it.
- "New frame" takes a name and, optionally, a shot: the frame keeps that shot's current image prompt version as its prompt
  and the shot is linked to it. Adding a picture on a shot card that has no frame makes a new frame ("Shot 03") and links
  the shot; nothing else makes a frame.
- A draft frame can be renamed and its picture replaced (the old file stays stored). A replaced picture reaches every shot
  that uses the frame; each of those shots goes back to "Picture ready" and loses an approval it had (its snapshots stay).
- **"Approve this frame · Free"** (the owner's click only, needs a picture) locks the frame. A locked frame never changes:
  no route renames it, replaces its picture or archives it (409 with the fix: pick another frame or make a new one), and
  the database refuses UPDATE and DELETE of a locked frame row, like a locked library version (section 6a, checks 9 to 12).
- Each shot links to at most one frame (**"Start frame"** on the shot card: the frame's label, name, picture, status and the
  other shots that use it, with a picker to link another frame or none). Linking changes the shot's start picture only;
  the shot's own prompts are kept.
- The shot card's picture is the linked frame's picture. **Copy prompt** (P2) and Copy image prompt use the frame's prompt
  when the frame has one (logged as a copy of that prompt version); **Download references** puts the frame's picture first
  ("0 Start frame - FRAME_01 Wide office.png", a draft frame listed as a draft); **Approve** needs the frame approved
  ("Approve (approve FRAME_01 first)") and the snapshot freezes the frame (label, prompt and the picture's sha256).
- **Made from** records the frame: a picture upload records the frame it went into, a clip records the start frame it was
  animated from, and both show "FRAME_01 Wide office (approved)".
- Migration 0036 copies each existing shot picture into its own draft frame (named "Shot NN picture") and links the shot;
  the shot's own picture column is kept unchanged (a downgrade loses nothing). Nothing is approved by the migration.
- **Voice track:** the project holds one optional voice track (MP3, WAV, M4A, OGG or FLAC; a new upload makes a new key and
  the old one stays in its history). It is shown on the Shot list page under Build full video, labelled "Voice track: used
  only by Build full video, never as a generation reference". Every picture, clip, character, set, angle and voice upload
  route refuses its bytes (by sha256), it is never in a references zip, and the voice-track route refuses a reference-pack
  file like every other production route.
- **Tests:** frame create, link, share, rename and replace; the Approve lock and the refusals; the 12 database checks on
  SQLite (and on PostgreSQL in Gate 0); Copy, the zip and the snapshot using the frame; Made from; the voice track refused
  by every upload route and never zipped; the migration up and down with the backfill.
- **As built (2026-12-13, local, not pushed):**
  - Approve on a shot that has a frame needs the frame approved first ("Approve (approve FRAME_01 first)"; the route says
    "… on Frames: a snapshot keeps only an approved, locked start frame"). A shot with no frame (its own pre-0036 picture)
    approves as before.
  - The snapshot table is not changed by 0036: the frame is recorded through the snapshot's picture upload
    (`from_video_uploads.frame_id`) and two frozen entries, "FRAME_01 Wide office · prompt" (the frame's prompt text) and
    "… · picture" (file name and sha256). A snapshot's frozen list now can hold `what: "frame"`.
  - The shot's frame link goes through the shot route (`PUT shots/{n}/frame`), because `shots/{n}/{what}` is matched first.
  - The voice track is stored under `from-video/{id}/voice-track/`; its length is read with ffprobe. The guard is in
    `from_video_routes._store` (every production upload passes there); only the voice-track route skips it.
  - A shot's Details list the frame's replaced pictures with "picture of FRAME_01 …". The shot list row shows the start frame.
  - Code: `oddstudio/from_video_frames.py`, triggers in `oddstudio/immutability.py` (0036 keeps its own copy), web
    `lib/frames.ts`, page `[id]/frames/page.tsx`; the shot card's Start frame card. Screenshots: `docs/mockups/m4d-*.png`.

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

### M10a. Assemble (new; planned 2026-12-13; built 2026-12-13 after the owner's go and answers, local)
Added by the owner on 2026-12-13, after M9. It renders one video; M10's export files and zip of approved clips stay as they
are (M10's "no video is rendered" is about the export files only).
- The project page (Shot list) gets one button, **"Build full video · Free"**. It is the main button only when every shot
  is approved; otherwise it is disabled and says what is missing, for example "Build full video (shots 03 and 05 have no
  approved clip)". The same list is shown plainly under it, one line per shot: "Shot 03: not approved yet", "Shot 05: no
  clip", "Shot 06: no length in the timing list". The route refuses the same way (409), so nothing is built with a gap.
- It queues one job in the existing worker, the same pattern as `explainer_export` (`queue.enqueue(db,
  "from_video_assemble", payload={"project_id": …})`), with ffmpeg on this computer. Free: no paid call, no network, no
  download. The page shows the job's status (waiting, building, done, failed with the reason) and never blocks.
- Input: for each active shot in shot order, the clip of its newest snapshot (M4b), never a clip that was not approved.
- Each clip is trimmed to its shot's length from the timing list (`end_s - start_s`, else `seconds`): the start is kept
  and the end is cut. A clip shorter than its length is not stretched or padded by guess: the build stops before it starts
  and names the shot ("Shot 04's clip is 2.6 s, its length is 3.0 s"); see the open question below.
- The pieces are joined with hard cuts (no fades, no transitions), in shot order, into one MP4: H.264, 1080×1920 (9:16),
  30 fps, AAC sound. A clip that is not 9:16 is scaled to fit and padded with black, never stretched or cropped.
- Optional: one audio track uploaded for this build (MP3, WAV, M4A, OGG, FLAC; stored with a new key, never overwriting)
  is laid over the whole timeline from 0:00. A longer track is cut at the video's end; a shorter one is followed by
  silence; the track is never looped or time-stretched. The reference audio (M4c, test only) is refused as a track, by its
  storage key and by its sha256, like every other production route.
- The result is stored as a NEW asset (`from-video/{pid}/assembled/full-vN.mp4`) with its provenance row: which snapshot
  and which clip upload (with sha256) each piece came from, the length used, and which audio track (or none). A second
  build makes a new file and a new row; the earlier ones stay, listed newest first with Open and Download.
- Building changes nothing in the shots, snapshots or uploads, and approves nothing.
- UX-STANDARD-v2: one plain status, one main button, "· Free" on the button, works on a phone.
- **Tests (API, with small clips made by ffmpeg inside the test, no files downloaded):**
  - Trim lengths: three approved shots of 1.0, 1.5 and 2.0 s with clips of 2 s each give a 4.5 s video (within one frame);
    a 3 s clip for a 2 s shot keeps its first 2 s (checked by colour: the clip turns from red to blue at 2.5 s, so no
    blue frame appears).
  - Order: clips of different solid colours; a frame sampled in the middle of each piece has that shot's colour, in shot
    order, also when the shots were approved in another order.
  - Missing clips: an unapproved shot, a shot without a clip and a shot without a length each give the button's words and
    a 409 from the route, and no job and no file are made.
  - Audio length: with a longer track the output's audio equals the video's length; with a shorter one the audio stream
    still runs to the end (silence after); without a track, the clips' own sound is kept.
  - Provenance: the row lists every snapshot id, clip upload id and clip sha256 in order, the lengths used and the audio
    track's sha256; a second build adds a new file and row and leaves the first file byte for byte unchanged.
  - Refusals: the reference audio and a contact sheet are refused as the track; the route makes no network call.
  - Web: the button's words for each missing case, and "· Free" on it.
- **Owner's answers (2026-12-13):** (1) with an audio track, the track REPLACES the clips' own sound (no track: the clips'
  sound is kept). (2) A clip shorter than its shot: stop and say so; never hold the last frame.
- **As built (2026-12-13, local, not pushed):**
  - The track is the project's **voice track** (M4d), chosen per build with "Lay it over the video" (on by default when a
    track exists). It is stored with a new key on upload (never overwritten; older tracks kept), so "one audio track
    uploaded for this build" is that upload; the build's provenance keeps its name, sha256 and length.
  - The section is "4 · Build full video" on the Shot list page, under the shots, with the voice track inside it.
  - The route probes every approved clip before queuing (409 "Shot 02's clip is 1.0 s, its length is 1.5 s. A clip is
    never stretched or held: …"); the job checks again before ffmpeg runs. Tolerance: 0.02 s.
  - Lengths are whole frames at 30 fps (round(length × 30)); the provenance keeps the length asked and the length used.
  - "Approved before snapshots: press Redo, then Approve again" is shown for a shot approved before M4b (no snapshot).
  - Files: `from-video/{id}/assembled/full-vN.mp4` on local storage (N bumped if a file is there); on S3, where the key
    cannot be checked, `full-vN-b{build id}.mp4`. A failed build keeps its reason on the row and the page.
  - Code: `oddstudio/from_video_assemble.py` (routes and the `from_video_assemble` job), migration 0037, web
    `lib/assemble.ts`, `components/Assemble.tsx`. Screenshots: `docs/mockups/m10a-*.png`.

### M10. Export (new)
- Lists approved shots in order, with duration and "missing" notes.
- "Make export files · Free" writes: shot order and timing (CSV), dialogue and audio information, acting breakdowns, image prompts, video prompts, the generated-asset manifest (file names, sizes, checksums, the "made from" versions), and editing instructions. It also writes one zip of the approved clips, named in order.
- Every exported text comes from the shots' snapshots, verbatim.
- Making an export changes nothing in the project. No video is rendered and no audio is mixed.

### P2. Shot card quick actions (changed; small, free; built 2026-12-13, local)
Follows `docs/UX-STANDARD-v2.md`:
- one plain status and one main button (rule 3);
- "Free" on the button (rule 5);
- the same buttons in every studio (rule 9);
- phone-friendly (rule 10).

Three buttons sit in one row at the top of the shot card, above "What ChatGPT wrote".

**1. Copy prompt** (the big, main button):
- It copies the prompt the shot needs next. That is the image prompt until the shot has a picture, then the video prompt.
  The label says which: "Copy prompt (image)" or "Copy prompt (video)".
- The clipboard gets the prompt exactly as stored, byte for byte: nothing trimmed, added, prepended or reworded; line
  breaks and quotes kept; no style lock or prefix inserted.
- The small "Copy image prompt" and "Copy video prompt" buttons beside each text stay, for copying the other one.
- When the prompt it would copy is empty, the button is disabled and says "No image prompt yet" (or video).
- After a press it shows "Copied" for 2 seconds.

**2. Download references · Free:**
- It gives one zip for the shot, `shot-03-references.zip`.
- What goes in: each character in the shot's references gets its full-body character picture, and each set gets its set
  picture. Both come from the library version this project uses ("Uses version N" on Characters).
- File names are by name, in the shot's order: `1 Kay.png`, `2 Rob.png`, `3 Set - Flat living room.png`. The original
  file extension is kept, and characters a file name cannot hold (`/ \ : * ? " < > |`) become `-`.
- The files are the stored bytes, unchanged.
- Angle pictures are not included.
- Reference video, reference audio and contact sheets are never included: they are TEST-ONLY and analysis only (rule 5 of
  this plan).
- A reference with no picture is left out. Before the download, the button's note names it: "Kitchen has no picture
  yet: it is not in the zip". When nothing has a picture, the button is disabled ("No reference pictures yet").
- A version that is still a draft goes in, and the note says so: "Rob is a draft, not locked".
- How it works: the server builds the zip from its own storage. It reads files only: no network call, no paid call, no
  change to the project, and nothing is stored.

**3. Next shot →:**
- It opens the next shot that is not archived.
- On the last shot it says "Back to the shot list".
- It stays a normal button. When the shot needs nothing more (approved), it becomes the main button instead of Copy
  prompt, so there is still one main button.
- The small "← Shot 02" link stays at the top.

**Upload-back stays one step per shot:**
- The Picture and Clip slots stay on each shot card, one upload per step.
- There is no upload of many shots at once, and an upload never goes to a different shot than the open card.

**On a phone:** Copy prompt is full width at the top of the card. Download references and Next shot share the row under it.

Acceptance criteria:
- Copy prompt on a shot without a picture copies the image prompt, exactly as stored. After a picture is added, it copies
  the video prompt, exactly as stored. (Pasting into Flow or Grok is manual.)
- No screen or route changes a prompt to make it copyable.
- Download references gives one zip containing exactly the shot's references that have a picture, named and ordered as
  above, each with the same bytes as the stored file.
- The zip never contains reference video, reference audio, contact sheets or angle pictures.
- Downloading changes nothing in the project, and the button says "Free".
- Next shot opens the following non-archived shot. On the last shot it goes back to the shot list.
- The Picture and Clip uploads work one step at a time, on the open shot only.
- The card has one main button at a time.
- The page works on a 390 px phone screen.

Tests (when built):
- **Web unit, which prompt:** `mainPrompt(shot)` picks the image prompt before the picture and the video prompt after it,
  and returns the stored string unchanged (equal, whitespace and line breaks included). The labels are "Copy prompt
  (image)", "Copy prompt (video)", and the disabled "No … prompt yet".
- **Web unit, Next shot:** `nextShotHref` skips archived shots, and on the last shot goes to the shot list.
- **Web unit, one main button:** there is exactly one primary button for each step (image, clip, review, done).
- **API, zip contents:**
  - the zip route returns `application/zip` with the expected names in order;
  - each file's sha256 equals the stored file's;
  - unsafe characters in a name are replaced, and two references with the same name both get in;
  - a reference without a picture is left out and named in the route's `missing` list;
  - a draft version goes in and is listed as a draft;
  - archived references are left out;
  - an unknown or archived shot gives 404.
- **API, no TEST-ONLY files:** a project with a reference video and audio uploaded gives a zip without them.
- **API, read-only:** the project's `updated_at`, shot status and every table's row count are the same before and after a
  download. The test runs in `--network none` like every test.
- **Web render:** the three buttons are present, and on 390 px the layout matches the phone rule. There are mockup
  screenshots `p2-shot-card` (desktop and phone) for the owner's review.

As built:
- The API sends `references_zip` with each shot: the file names, missing names and drafts, without storage keys. The zip
  route `GET /api/from-video/projects/{id}/shots/{n}/references.zip` uses the same list, so the note and the zip agree.
- The small "Shot 04 →" link at the top and the old "Continue to shot N" button were replaced by Next shot.
- The shot card also shows the three Providers links (P1), small, under the buttons.
- Tests:
  - API: `ReferencesZipTests` (3 tests);
  - web: `lib/shotQuickActions.test.ts` (5 tests), including Copy against a stubbed clipboard: the exact bytes, and the
    shot unchanged.
- Screenshots: `p2-shot-card`, `p2-shot-card-approved`, `p2-shot-card-mobile`.

### P1. Providers panel (new; small, free; built 2026-12-13, local)
Where: a **Providers** panel in Settings, and the same three buttons in one row on the shot card under the prompts (where
the owner copies). One shared component and one list of links, so both places stay the same.

| Button | Opens (new tab) |
|---|---|
| Open ChatGPT | `https://chatgpt.com/` |
| Open Google Flow | `https://labs.google/fx/tools/flow` |
| Open Grok | `https://grok.com/` |

The owner confirms these three addresses before the build. Changing one later is a one-line edit of the list.

Acceptance criteria:
- Each button is a plain link (`<a href>`) styled as a button, with `target="_blank"` and `rel="noopener noreferrer"`. It
  opens the site in a new browser tab, and the studio tab stays where it was.
- The link is exactly the address in the table. Nothing is added: no prompt text, project or shot id, query string or
  fragment. `noreferrer` means the site is not told which studio page the owner came from.
- No login, no API, no stored credentials, no automation. The studio stores no password, cookie or token for these sites,
  and fills in nothing there. The owner signs in on the site itself, as today.
- No network call from the server: no new API route, no proxy, no server-side fetch. Pressing a button makes no request
  to the studio at all, and nothing is logged.
- Pressing a button changes nothing in the project: no status, no "made from" record, no copy log.
- A short note under the buttons: "Opens in a new tab. You sign in there; the studio stores nothing and sends nothing."
- On a phone the buttons wrap onto two lines, and each still opens a new tab.
- Generating in ChatGPT, Flow or Grok stays manual: copy, generate, then upload. (Manual)

Tests (when built):
- Web unit test: the list has exactly the three names and addresses. Each address is `https://`, with no query string,
  fragment or placeholder.
- Web render test: each button renders as an `<a>` with that exact `href`, `target="_blank"`, and `rel` containing
  `noopener` and `noreferrer`. It has no `onClick`, is not a `<button>` and is not inside a `<form>`.
- Web source check: the Providers component and its list file contain none of `fetch(`, `api(`, `useApi`, `useAction`,
  `window.open`, `localStorage`, `sessionStorage` or `document.cookie`.
- API test: the route table has no new route for providers, and the three addresses appear nowhere in the API code (so
  the server never calls them).

As built:
- Code: `lib/providers.ts` (the list), `components/Providers.tsx` (links only), the Settings page (Providers after
  Channels), and the shot card (a small row).
- Tests: `lib/providers.test.ts` (3 tests) and the API's `ProvidersTests`.
- Screenshots: `p1-providers-settings` and `p1-providers-settings-mobile`. The full Settings page needs its whole API, so
  a small mockup wrapper shows only its heading and the real Providers section.

## 7a. Story 02 requirements (owner, 2026-12-13; plan only, not built)

The owner's requirements for making Story 02 in the studio. A "story" is one From video project. Each requirement is
placed under the milestone it belongs to, with what the current plan and code already cover and what is **new**. Nothing
here is built by this section; M5, M6 and M7 wait for "checkpoint 2 go".

**(g) Approvals are the owner's only (all milestones).** Already rule 4 of this plan and how M4a to M10a are built: only
the owner's click locks a version or a frame, approves a shot or makes a snapshot. New: nothing; it stays a rule every new
milestone is tested against (no route, migration, paste or job sets an approval).

### M4d (built, `637fe6c`)
**(b) Frame setups.** A frame ID (FRAME_01 …), shots linked to one frame, and reuse visible (the frame's "used by shots
…" list, the Frames page, the start frame on each shot row and shot card). Covered by M4d as built. New: nothing.

### M5 Acting beats
**(a) Story idea and shot list per story.** Covered: the shot list is stored per project with shot number, length
(`start_s`, `end_s`, `seconds`), speaker and spoken line (`line`), word for word from the paste. **New:**
- the story idea: one versioned text per project (stored as pasted, with History), shown at the top of the Shot list;
- reaction triggers with timestamps: per shot, a list of {time in the shot, who reacts, what the reaction is}, stored as
  pasted; a trigger outside its shot is flagged (like a beat outside its shot). They live beside the M5 beats and feed
  Assemble (e).

### M6 Who is on screen
**(f) Voice step.** Covered: each character has one voice (project character and library version, upload or library voice,
replaced voices kept). **New:** a Voices step on the project's Characters page: one row per character that speaks in the
shot list (by speaker), with its voice or **"missing"**, and a missing-voice list ("Rob speaks in shots 02 and 05 and has no
voice") shown before Build full video. One voice per character is enforced: a second voice replaces the first (kept in
history), never sits beside it.

### M7 Prompt checks (flags only)
**(c) Versioned rule set.** Covered: the style lock is a versioned text (studio-wide and per project), the acting bible is
versioned in the Library, the prefixes are versioned, and project rules are stored as pasted. **New:**
- a named, versioned **rule set** that holds the style lock V2 and the seven animation rules as separate items (each stored
  as pasted; a change makes a new rule-set version; the owner's click approves one; a project pins an approved version, as
  with the acting bible);
- M7 checks that every image prompt contains the style lock V2 word for word and every video prompt contains each of the
  seven animation rules word for word (which prompt kind each rule applies to is set per rule). A miss is a flag on the shot
  card naming the rule; the prompt is never changed.

### M7, continued: the shot card (extends P2 and M4b)
**(d) Shot card.** Covered: the image prompt, the video prompt, the spoken line and the six acting fields (audio moment,
acting table, start expression, primary action, secondary action, listener reaction), each with Copy; the big Copy prompt;
provider links (P1: ChatGPT, Google Flow, Grok); a clip upload slot. **New:**
- the clip slot is labelled as the Grok clip ("Grok clip");
- a **clip check** on the card right after upload: the clip's length (ffprobe) against the shot's target length, flagged
  "2.6 s, target 3.0 s: too short" or "4.0 s, target 3.0 s: too long (Assemble keeps the first 3.0 s)". Short clips are
  never padded or held on the last frame. Today only Build full video (M10a) checks this, and it trims a long clip without
  a flag on the card.

### M10a Assemble (built, `637fe6c`; extensions are new)
**(e) Assemble.** Covered: shot order, target lengths (trim from the start, hard cuts), one voice track (replaces the clips'
own sound), refusal of a short clip, provenance per piece. **New:**
- a per-shot **start hold**: the shot's first frame is held until its trigger time (from (a)), then the clip plays; set per
  shot, off by default, and shown in the shot map;
- an optional **frozen region** per shot: a rectangle of the picture kept still (taken from the first frame) while the
  rest moves;
- a **step-reaction** option per shot: the reaction plays as steps, each pose held for 3 frames (at 30 fps);
- a **music track** beside the voice track (voice at full level; music under it at a set level; neither looped or
  stretched; the reference audio still refused);
- an **end report** stored with each build: the shot map (shot, start and end in the video, which clip, hold and region
  used), short or long clips, and sync (each spoken line's time against the voice track and the trigger times).
- Holds are only a start hold until a trigger time chosen by the owner; the "never hold the last frame" answer stays.

## 7b. Gap list from ChatGPT spec (2026-12-13; plan only, not built)

ChatGPT wrote a 27-section "Production Dashboard Specification". **The studio is not rebuilt from it.** Kept as they are:
PostgreSQL 16 in production (the spec's SQLite or local-first direction is not adopted; SQLite stays for tests only), the
UX standard top menu Home · Library · Archive · Settings (not the spec's 10-item menu), and the Library with versions,
which already exists (the spec's Phase 1 is not done again). Only the six items below are taken from it, each under its
milestone, with what is covered and what is missing.

| # | Item | Milestone | Already covered | Missing (new) |
|---|---|---|---|---|
| a | Story-specific rules per story, shown separately from global rules | M7 (with the rule set of 7a c) | Project Rules box on Style and rules (M4a): per project, versioned, stored as pasted, separate from the Library acting bible and the global prefixes. | Style and rules shows two labelled groups, **"This story's rules"** (editable, versioned) and **"Global rules"** (style lock, rule set, acting bible, prefixes; read-only, with the version pinned). M7 flags name which group a missed rule belongs to. |
| b | Dialogue and voice records per shot: speaker, exact line, start and end time, audio file, one voice per character, missing-voice list | M6 (with the voice step of 7a f) | Speaker, exact line (word for word) and the shot's start and end time on every shot; one voice per character (character and library voice, replaced voices kept); the project's voice track (M4d). | A **dialogue record** per spoken line in a shot (a shot can hold more than one): speaker, exact line, start and end time inside the voice track, and an optional audio file for that line (stored with a new key; refused if it is reference audio). The missing-voice list of 7a f. |
| c | Version comparison of an old and a new clip for the same shot | M8 | M8 already plans "clip attempts can be compared; the owner picks the one to approve". M4b keeps every attempt with Made from, and the snapshot keeps the approved one. | Not new. Detail added: the comparison plays two attempts side by side, in sync, with their Made from and lengths, including the approved (snapshot) clip against a newer attempt. |
| d | Export package: ordered clips, target durations, audio notes, assembly notes | M10 | M10 plans a zip of approved clips named in order, shot order and timing (CSV, so target durations), dialogue and audio information, and editing instructions. | Not new. Detail added: the package includes the newest M10a build's end report (7a e) as the assembly notes, and the dialogue records (b) as the audio notes. |
| e | Prompt check: a close-up prompt mentions the blinking of visible neighbouring characters | M7 (needs M6's visible characters and framing) | Nothing. | **New flag:** when a shot's framing is a close-up and M6 lists other visible characters, the video prompt must mention blinking for each of them (by name); otherwise "Close-up: Kay is visible and her blinking is not described". A flag only; the prompt is never changed. |
| f | A Home card per story: status, shot count, approved shots, shots awaiting review | M8 (awaiting review is M8's status) | Home lists each story with its status; the API already counts shots and approved shots, and the project list page shows them. | The Home card shows "12 shots · 4 approved · 3 awaiting review" (awaiting review: a clip is in and the owner has not approved it). |

**Notes.**
- **Optional gates for short stories:** for a story under 60 seconds, the outline and script approval gates are optional:
  the owner may skip them, and the studio never blocks shot work on them. Longer stories keep them. Skipping is the owner's
  choice, never automatic approval.
- **Reference analysis is optional:** a story can start from an original idea with no reference video. M4c (Reference) is
  then simply empty; no step, button or check needs a reference video, and Build full video does not need one.

**Rule: Story 01 records stay proposed.** Story 01's records (the room, the four-seated-four-standing layout, FRAME_01 to
FRAME_05 and the cast) are stored as **"proposed"** until the owner approves them. In the studio, "proposed" is the draft
state: draft frames (M4d), draft library versions ("not yet locked") and unapproved shots. Nothing from Story 01 is marked
approved, locked or snapshotted by any import, migration or paste; only the owner's click does that.

**Proposed build order for Story 02 (none of it started):**
1. M4d Frames and M10a Assemble: built (`637fe6c`), waiting for the owner's review.
2. Checkpoint 2, after the owner writes "checkpoint 2 go": M5 acting beats and reaction triggers (with the story idea);
   M6 who is on screen (with the dialogue records and the voice step); M7 prompt checks (with the versioned rule set,
   story rules shown apart from global rules, the close-up blinking check and the shot card's clip check).
3. Export: M10, then the M10a extensions of 7a e (start hold, frozen region, step reaction, music track, end report).

M8 Review and M9 Batches are not in this order; they keep their place in section 5 until the owner places them.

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

- M4a, P1, P2, M4b, M4c, M4d and M10a are built and committed locally (not pushed, waiting for the owner's review). M5 to
  M10 are not built (M5 waits for "checkpoint 2 go").
- Gate 0: option B chosen; the scratch-database tests (0022 → 0029, 0029 → 0031 for M4a, 0031 → 0034 for M4b, 0034 → 0035
  for M4c, 0031 → 0037 for M4d and M10a) passed.
  Production is not touched.
- No speech-to-text model was downloaded or installed.
- The acceptance criteria are not yet tests. Each milestone turns its criteria into API and web tests.

## 10. Gate 0: migration baseline (before any push or production migration)

Read-only analysis, 2026-12-13. Nothing was run against any database, no migration was changed, and nothing was marked as
applied (`alembic stamp`) or skipped.

**Owner decision (2026-12-13): Option B.** The From video migrations stay numbered 0027, 0028 and 0029, chained on 0022.
Nothing is renumbered. 0027's docstring now says so: it chains on 0022, the numbers 0023 to 0026 are left free on purpose,
and if feat/ai-shots-dashboard ever merges, its migrations are renumbered after the newest migration at that time. Only that
docstring changed; no code. The paused M4a work stays in `git stash` as it is.

**Production check, for the owner to run (read-only):**
- `SELECT version_num FROM alembic_version;` returns exactly one row: `0022`.
- The tables `ai_shot_runs` and `ai_shot_steps` exist (made by `0022_ai_shots`).
- The tables `publish_packs` and `publish_posts` do not exist (they belong to `0022_publish_packs` on the `push-app` branch).

**The push-app branch:** it has its own `0022_publish_packs`, revising 0021, with the same revision id "0022" as main's
`0022_ai_shots`. It can never merge as it is: its migration must first get a new id after the newest migration on main,
with its down_revision set to that migration.

**Scratch-database test, run 2026-12-13: PASS.** Throwaway PostgreSQL 16.16 (local image `postgres:16-alpine`, nothing
downloaded), `--network none`, data in memory, reached over a unix socket from the app's CI image (`or-ci-replica:local`,
also `--network none`). Script and log: kept outside the repo (scratchpad `gate0/`). Results:
- Migration heads in the code: **1** (`0029`) before, after the upgrade and after the downgrade; branch points: none.
- `alembic upgrade 0022`: 26 tables (with `alembic_version`). `ai_shot_runs` and `ai_shot_steps` present; `publish_packs`
  and `publish_posts` absent.
- One sample row was inserted into each of 24 tables. One table, `character_assets`, refused the plain sample row
  (IntegrityError: it needs a real parent row), so it was skipped.
- Upgrade one step at a time: 0022 → 0027 → 0028 → 0029. `alembic_version` had exactly one row after every step. No
  stamp, no skipped revision.
- History chain: 0001 → … → 0022 → 0027 → 0028 → 0029 (as expected).
- At 0029: 30 tables, exactly the 30 in the models; no column differences. Added: `from_video_projects`,
  `from_video_shots`, `from_video_refs`, `from_video_pastes`, `from_video_texts`. The sample rows were unchanged.
- Downgrade one step at a time: 0029 → 0028 → 0027 → 0022. The schema was identical to the 0022 schema (tables, columns,
  types, defaults, primary keys, indexes, unique constraints, foreign keys, sequences, custom types, triggers). Tables
  left over: none. The sample rows were unchanged.
- The container was removed afterwards (`docker rm -f -v gate0-pg`); nothing else was removed.

Not covered: production's real data and schema (needs the owner's check and, ideally, a schema-only dump), and 0030 and
0031 (they are not committed; they will get the same test, triggers included, when M4a is built).

### a. Every migration, with its parent

| Revision | File | down_revision | local main | origin/main | feat/ai-shots-dashboard |
|---|---|---|---|---|---|
| 0001 | 0001_initial_studio_schema | (none) | yes | yes | yes |
| 0002 to 0021 | one each, 0002_character_voice … 0021_kit_projects | the number before (0002 → 0001, …, 0021 → 0020) | yes | yes | yes |
| 0022 | 0022_ai_shots | 0021 | yes | yes | yes |
| 0023 | 0023_ai_shot_projects | 0022 | no | no | yes |
| 0024 | 0024_ai_shot_layout | 0023 | no | no | yes |
| 0025 | 0025_ai_shot_sound | 0024 | no | no | yes |
| 0026 | 0026_ai_shot_assemble | 0025 | no | no | yes |
| 0027 | 0027_from_video | **0022** | yes | no | no |
| 0028 | 0028_from_video_characters | 0027 | yes | no | no |
| 0029 | 0029_from_video_acting_texts | 0028 | yes | no | no |

(0002 to 0021 were each read: every one revises the number just before it, on all three branches.) There is no remote
copy of feat/ai-shots-dashboard. A third branch, `push-app` (11 commits ahead of main, 41 behind), has its own
`0022_publish_packs` revising 0021: the **same revision id "0022"** as main's `0022_ai_shots`. Alembic cannot hold two
revisions with one id, so that branch can never merge as it is; its 0024 note already says so.

### b. Production and origin/main

- Production is at **0022** (the owner's statement; not checked from here, because this Mac has no access to it).
- origin/main ends at **0022_ai_shots** (0001 to 0022, one head). So origin/main and production agree, provided
  production's 0022 is `0022_ai_shots` and not `0022_publish_packs` (see the test plan, step 1).
- Local main adds 0027, 0028 and 0029 on top of 0022 (not pushed).

### c. Does 0027 point at 0026?

**No. On every branch that has it, 0027's down_revision is "0022", not "0026".** Its docstring explains the number:
"Numbered 0027 because the unmerged branch feat/ai-shots-dashboard holds 0023-0026: when that branch merges, set
down_revision here to '0026'". So 0027 skips the numbers 0023 to 0026 to leave room for that branch, but chains directly
on 0022 today. Alembic orders by the down_revision chain, not by the number, so the gap is harmless.

What 0023 to 0026 hold on feat/ai-shots-dashboard (all additive, all about "AI shots"; nothing touches From video):
- 0023: new table `ai_shot_projects` (idea chat, beats, cast, part pictures, imports).
- 0024: column `layout` on `ai_shot_projects` (default "stack2").
- 0025: new tables `ai_sounds` and `ai_music`; column `sound` (JSON, default "{}") on `ai_shot_projects`.
- 0026: column `assemble` (JSON, default "{}") on `ai_shot_projects`.

The branch is 15 commits ahead of main and 34 behind (merge base 3785539). Its commits include AI shots M1 to M5 (paid
calls through the engine layer, engines off) and decision documents E-21 to E-24 marked PROPOSED.

### d. Options (the owner chose B)

**Option A: merge feat/ai-shots-dashboard (0023 to 0026) first, then set 0027's down_revision to "0026".**
- Chain: 0022 → 0023 → 0024 → 0025 → 0026 → 0027 → 0028 → 0029.
- Risks:
  - It brings 15 commits of AI shots code, including paid-call features and screens, that the owner has not reviewed
    for production. With this repo's deploy rule, a push of main would ship that code.
  - Its decision documents (E-21 to E-24, PROPOSED) collide with the pending "approve E-21" (the lit night sets).
  - It is 34 commits behind main, including the clean-up that removed `_to_delete/`, so expect merge conflicts.
  - It changes one line in an existing migration (0027's down_revision).
  - Production would then run four more migrations (two new tables, three new columns) in the same deploy.

**Option B: keep the From video migrations on 0022.** As the owner wrote it, "renumber 0027 and later so they chain on
0022". They already chain on 0022, so **no renumbering is needed**: 0027's down_revision is "0022" today. Option B
therefore means: leave the files as they are, and change only the docstring note in 0027 that says to re-point it at
0026 later. A renumber to 0023 to 0025 would gain nothing, and it would collide with the AI shots numbers if that branch
ever merges.
- Chain: 0022 → 0027 → 0028 → 0029 (→ 0030, 0031 for M4a).
- Risks:
  - If feat/ai-shots-dashboard merges later, its 0023 to 0026 must be given new ids after the head at that time
    (for example 0032 to 0035), with 0023's down_revision set to that head. Its own migration tests must be updated.
  - Any database that ever ran that branch's migrations (a developer's copy at 0026) would hold revision ids unknown to
    main. It would need its own careful repair. Production never did, per the owner.
  - The numbers stay out of order on disk (0022, then 0027). That is cosmetic only.

### e. Test plan (run 2026-12-13 for 0022 → 0029, PASS; rerun for M4a, step 6a, PASS)

All inside Docker with `--network none`, on a scratch database that is thrown away after:
1. **Production check (owner, read-only):** the owner runs `SELECT version_num FROM alembic_version;` on production and
   confirms it says `0022`, and that the tables `ai_shot_runs` and `ai_shot_steps` (made by `0022_ai_shots`) exist
   and `publish_packs` / `publish_posts` (made by `0022_publish_packs`) do not.
   Optionally a schema-only dump (`pg_dump --schema-only`, no data, no passwords) so the scratch database can be compared.
2. **Scratch PostgreSQL 16 at 0022:** start `postgres:16-alpine` with `--network none` and its socket folder on a shared
   Docker volume. Run the app image (`or-ci-replica:local`, which has psycopg 3 and alembic), also with `--network none`,
   with the same volume, connecting over the socket. `alembic upgrade 0022`, then insert a few rows in every table that
   has data in production (episodes, characters, ai shots) so the upgrade runs over real-looking rows.
3. **Apply the chosen chain:** `alembic upgrade head` one revision at a time (`alembic upgrade +1`), recording each step.
   No `stamp`, no skipped revision.
4. **Verify:**
   - `alembic heads` shows one head.
   - `alembic current` equals the head.
   - `alembic_version` has exactly one row.
   - `alembic history` lists every revision from 0001 to the head with no gaps in the chain.
   - Every expected table and column exists (compared with SQLAlchemy's `inspect` against the models, and with the
     production schema dump when the owner provides one).
   - The rows inserted at 0022 are all still there and unchanged.
   - The triggers from section 6a reject a raw UPDATE and DELETE.
5. **Reverse and repeat:** `alembic downgrade 0022` one step at a time, then check that the schema equals the 0022 schema
   from step 2, and the step-2 rows are intact. Then upgrade to head again.
6. Run the same steps on SQLite, which the existing `test_migrations.py` and `test_from_video.py` already partly cover.
6a. **For 0030 and 0031 (M4a):** step through 0029 → 0030 → 0031 and back, one step at a time, one head throughout, schema
    identical to 0029 after the downgrade (triggers included), and at 0031 run checks 3 to 8 of section 6a in raw SQL:
    UPDATE and DELETE of a locked library version rejected; UPDATE and DELETE of an angle of a locked version rejected;
    locking a draft allowed; a draft and its angles can still be edited and deleted. From 0034 (M4b) on, add checks 1 and 2.
7. Report the full log to the owner. Nothing touches production until the owner reads it and gives a separate go.

### f. M4a rerun (2026-12-13), result PASS

Throwaway `postgres:16-alpine` (PostgreSQL 16.16, local image, `--network none`, data in tmpfs); the runner shared its
loopback-only network namespace (no outside network) instead of a socket folder, because a Unix socket does not work across
the macOS folder mount. Removed after.
- Heads: 1 (0031) before, after the upgrade and after the downgrade; no branch points.
- Path 0029 → 0030 → 0031, one row in `alembic_version` at each step; chain 0001…0022, 0027…0031.
- At 0031: 33 tables, equal to the models, no column differences; triggers `library_versions_guard` and `library_angles_guard`.
- Sample rows at 0029 in 29 tables (`character_assets` refused a row of plain values, as before): none changed or lost; the
  only new rows are the two seeded prefixes. A locked character became a locked version 1, an unlocked set a draft version 1.
- Checks 3 to 6 refused (SQLSTATE 23001), a just-locked draft refused too; checks 7 and 8 allowed.
- Down 0031 → 0030 → 0029: schema identical to 0029 (triggers and functions included), no table left, sample rows intact.

### g. M4b rerun (2026-12-13), result PASS

Same setup as f (throwaway `postgres:16-alpine`, data in tmpfs, `--network none`, loopback only; removed after). Script and
log kept outside the repo (scratchpad `gate0/gate0_m4.py`, `gate0_m4b.txt`).
- Heads: 1 (0034) before, after the upgrade and after the downgrade; no branch points.
- Path 0031 → 0032 → 0033 → 0034, one row in `alembic_version` at each step; chain 0001…0022, 0027…0034.
- At 0034: 37 tables, equal to the models, no column differences, every model index present. Triggers
  `from_video_snapshots_guard`, `library_angles_guard`, `library_versions_guard`.
- Sample rows at 0031 in 32 tables (`character_assets` refused a row of plain values, as before): none changed or lost, none
  added. A shot with a changed image prompt, a replaced picture and a clip became image prompt versions 1 and 2 (2 from paste
  7), video prompt version 1, and three "not recorded" uploads (picture attempts 1 and 2, clip attempt 1).
- All eight checks of section 6a: 1 and 2 (UPDATE and DELETE of a snapshot) and 3 to 6 refused (SQLSTATE 23001), the snapshot
  unchanged after; 7 and 8 allowed; a just-locked draft refused too.
- Down 0034 → 0033 → 0032 → 0031: schema identical to 0031 (triggers and functions included), no table left, sample rows intact.
- Reported only: PostgreSQL lists unique-constraint indexes (for example `uq_library_version_number`) as indexes, and
  `music_usage` has an index `ix_music_usage_used_at` that the models do not name (older, not from these migrations).

### h. M4c rerun (2026-12-13), result PASS

Same setup and script as g (`GATE0_BASE=0034`, log `gate0_m4c.txt`), PostgreSQL 16.16.
- Heads: 1 (0035) before, after the upgrade and after the downgrade; path 0034 → 0035; chain 0001…0022, 0027…0035.
- At 0035: 39 tables, equal to the models, no column differences, every model index present.
- Sample rows at 0034 in 36 tables: none changed, lost or added by the upgrade.
- All eight checks of section 6a behave as before (1 to 6 refused with SQLSTATE 23001, 7 and 8 allowed).
- `from_video_reference` and `from_video_contact_sheets` take a row each; a second pack for the same project is refused
  (unique constraint, SQLSTATE 23505).
- Down 0035 → 0034: schema identical to 0034 (triggers and functions included), no table left, sample rows intact.

### i. M4d and M10a rerun (2026-12-13), result PASS

Same script (`GATE0_BASE=0031`, steps 0032 to 0037, so the 0032 and 0033 backfills run before 0036; extra checks in
`gate0_m4d_extra.py`; log `gate0_m4d.txt`), PostgreSQL 16.16, no network.
- Heads: 1 (0037) before, after the upgrade and after the downgrade; path 0031 → 0032 → … → 0037; chain 0001…0022, 0027…0037.
- At 0037: 41 tables, equal to the models, no column differences, every model index present.
- Sample rows at 0031: none changed, lost or added by the upgrade.
- 0036 backfill: one DRAFT frame "Shot 01 picture" with the shot's current picture key and its newest image prompt version;
  the shot linked and its own picture kept; only the upload row of that picture records the frame.
- The eight checks of section 6a behave as before; the four frame checks: 9 (UPDATE of name, picture, back to draft) and
  10 (DELETE) refused with SQLSTATE 23001, 11 and 12 allowed; the locked frame unchanged.
- `from_video_assemblies` takes a row.
- Down 0037 → 0031 one step at a time: schema identical to 0031 (triggers and functions included), no table left.
