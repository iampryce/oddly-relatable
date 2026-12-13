# Voiced Skit: "From video" shot list (plan note v2)

Status: **being built locally, not approved, not deployed.** Written 2026-12-13 on `main` (92d6242).
Reference: `docs/voiced-from-video-plan.md` (41 KB, 2026-12-12, kept in the owner's other checkout, untracked). This note
lists only what is different. Where v2 says nothing, v1 applies, but only for what is built now (below).

## What is built now (and what is not)

- **Built:** a "From video" project under Stick Man Studio > Voiced Skit, a paste box for ChatGPT's answer, a plain-code
  parser, one card per shot (Copy buttons, references, attach the picture and the clip, Looks good, Redo, a correction
  message for ChatGPT), flags on the shot list, a References page, and an Archive page.
- **Not built (later milestones):** uploading the reference video, the analysis prompt template, the Assemble job,
  Brand settings, Export, price-shown Generate buttons. Nothing calls ChatGPT, OpenAI, Codex, WaveSpeed or any paid
  service. ChatGPT is used only by the owner, by copy and paste.

## Differences from v1

| Topic | v1 | v2 (this build) |
|---|---|---|
| Migration | 0023, or 0027 after the ai-shots branch | **0027**, `down_revision = "0022"` (Alembic chains by name, so the gap is fine; `test_single_head` passes). **When `feat/ai-shots-dashboard` (0023–0026) merges, set 0027's `down_revision` to `"0026"`**, or CI fails on two heads |
| Reuse of 0022 | – | Checked: `ai_shot_runs` and `ai_shot_steps` hold a paid WaveSpeed run (engine, prediction id, money gate). They don't fit a copy-and-paste shot list, so they aren't reused. Neither is `assets`, which is tied to episodes. Files go through the existing `storage()` |
| Answer format | Strict: five fenced JSON blocks | **Tolerant:** a Markdown table, `Shot 01` headings, and labelled lines (image prompt, video prompt, spoken line, speaker, characters, set, references, time, length, notes); prompts may sit in code fences |
| Bad input | A flag, nothing saved | The paste is **always stored verbatim**. Each part the parser can't place is flagged with its raw text beside it. Nothing is guessed, rewritten or shortened |
| Batches | One answer per project | **Many pastes.** A later batch adds shots or updates them by number. A re-pasted shot gets the new text, and its old text goes to the shot's history. Attached files are kept |
| Reference video | Uploaded and kept privately | **Not uploaded.** The project keeps the owner's own reference notes as text |
| Locks / P1 prefix rule | Rebuilt from locks | Not built: the dashboard stores ChatGPT's prompts exactly. The owner never edits a prompt; ChatGPT rewrites it after a correction |
| References | Character and set locks as text | **References page:** a name, a kind (character or set) and an uploaded picture (the project's own files, never frames from someone else's video). Shots name references in order |
| Shot status | Picture and clip slots | Each shot has one plain status: **To do, Image ready, Clip ready, Approved, Redo** |
| Speed flag | 3.5 words per second | **2.5 words per second**, counted over the whole shot, pauses included |
| Grok segments (3a, 3b) | Split long shots | Not built. A shot number like `3a` is flagged, not guessed |

## Data (migration 0027, four new tables, nothing existing changes)

| Table | Fields |
|---|---|
| `from_video_projects` | `title`, `notes` (the reference notes), `step` (`setup`, `paste`, `shots`), `channel_id`, `archived_at`, timestamps |
| `from_video_shots` | `project_id`, `number` (unique per project), `start_s`, `end_s`, `seconds`, `speaker`, `line`, `image_prompt`, `video_prompt`, `refs` (names in order), `extra` (other labelled details, verbatim), `status`, `image`, `clip` (stored file info), `files_history`, `notes`, `history` (earlier texts), `paste_id`, `approved_at`, `approved_by`, `archived_at` |
| `from_video_refs` | `project_id`, `name`, `kind`, `picture` (file info), `files_history`, `position` (upload order), `archived_at` |
| `from_video_pastes` | `project_id`, `text` (verbatim), `sha256`, `result` (shots added, updated and unchanged; parser flags) |

Nothing is deleted. Projects, shots and references are archived. A replaced file stays in storage under its own
versioned name and is listed in `files_history`.

## Rules

- **Approval:** only the owner's "Looks good" click (a dedicated route) sets Approved, and it needs a clip. Code never
  approves. Attaching a new picture or clip, or a re-paste that changes the shot's text, removes the approval. Redo
  stays until a new file is attached.
- **Copy:** the API returns the stored text, and the buttons copy it character for character. The correction box only
  composes a message for ChatGPT, and never changes a prompt.
- **Flags on the list** (computed when the page loads, plain words):
  - a line faster than 2.5 words per second;
  - the same line in two shots;
  - no image prompt, or no video prompt;
  - a reference with no picture yet.
- **Files:** pictures must be PNG, JPEG or WebP (checked by content, up to 30 MB). Clips must be MP4, MOV or WebM (up to
  300 MB).

## Screens (UX-STANDARD)

- **Home:** the Voiced Skit chip gains "Start a shot list from a reference video". The project shows in the recent list
  with one status and Continue.
- **Project page:** step 1, name and notes; step 2, paste ChatGPT's answer; step 3, the shot list (one status and
  Continue per shot). Finished steps collapse to one line. The paste history is under Details.
- **Shot card:** shown one shot at a time, with Previous and Next.
- **References page:** the project's characters and sets.
- **Menu:** gains **Archive** (UX-STANDARD rule 7), listing archived shot lists.

## Tests

- **API:** `tests/test_from_video.py`. Parser tests on the hand-made `tests/fixtures/voiced/sample-*.txt` (not real
  ChatGPT answers; the owner's first real answers go in the same folder later); flags; Copy byte for byte; approval only
  by the click; a re-paste keeps attached files and the history; and the migration upgrades and downgrades.
- **Web:** `lib/fromVideo.test.ts` (statuses, the correction message, progress).
