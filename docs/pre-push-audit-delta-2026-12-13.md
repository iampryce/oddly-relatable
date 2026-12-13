# Pre-push audit, delta, 2026-12-13

Read-only audit of the commits added after `dcd31cd` (`docs: pre-push audit 2026-12-13`). It extends
`docs/pre-push-audit-2026-12-13.md`, which covered everything from `origin/main` up to and including `dcd31cd`. Nothing was
pushed, pulled, fetched or deployed while writing it. `origin/main` is the local copy of the remote (no fetch was made).

- `origin/main`: `3785539` (unchanged since the first audit)
- `main` before this file and the docs commit that carries it: `637fe6c`
- **12 commits since `dcd31cd`**, 68 files, +4861 / −82 lines.
- **A push sends every local commit after origin/main: 56 when this audit was finished.** They are the 40 of the first
  audit, `dcd31cd` itself, these 12, and three Markdown-only docs commits on top (`6cdea52` adds this file with the plan
  and CLAUDE.md updates; two later commits only correct this count).

## Result

**No blocker found in the code.** None of the 12 commits adds a secret, a new network call, a download that is run, a
base64 decode into a shell, eval or exec, or a change to dependencies or deploy files. **A push would deploy**, and the
deploy would run migrations **0027 to 0037** on the production database (0032 to 0037 are new since the first audit).

Before any push, the owner still has to:
1. rotate the credentials from another device (the security recovery), then write "push go";
2. run the production `alembic_version` check (it should say `0022`; plan section 10e step 1);
3. review M4a, P1, P2, M4b, M4c, M4d and M10a and their screenshots in `docs/mockups` (nothing is approved).

## 1. History checks

- Author and committer of all 12 commits: `Oluwatobi`, with the repository's configured address (the address is not
  printed here).
- `Co-authored-by` or `Signed-off-by` lines: none.
- Merge commits: none. `origin/main` is still an ancestor of `main`: the push is a fast-forward (no force, no rewrite).

## 2. Commits since dcd31cd

| Commit | Date (+0100) | Message | Files |
|---|---|---|---|
| `0fa3aa8` | 2026-12-13 12:25 | voiced: prefix check passes when the prefix is a full line anywhere in the prompt; warns "missing" otherwise | 7 |
| `150a96f` | 2026-12-13 12:30 | docs: plan adds P1 Providers panel (not built) | 1 |
| `51a514c` | 2026-12-13 12:38 | docs: plan adds P2 shot card quick actions (not built) | 1 |
| `fd98427` | 2026-12-13 12:44 | web: Providers panel in Settings (P1): plain Open links to ChatGPT, Google Flow and Grok | 4 |
| `290ae85` | 2026-12-13 12:44 | voiced: one-click shot card (P2): Copy prompt, Download references zip, Next shot | 7 |
| `a53e014` | 2026-12-13 12:44 | docs: P1 and P2 built, and their mockup screenshots | 11 |
| `5205bd8` | 2026-12-13 14:11 | voiced: M4b traceability and snapshot (migrations 0032-0034) | 16 |
| `dc6eccf` | 2026-12-13 14:11 | docs: M4b built (Gate 0 rerun 0031-0034 PASS) and its mockup screenshots | 8 |
| `c3fc832` | 2026-12-13 14:12 | docs: plan adds M10a Assemble (plan only) | 2 |
| `99f73f2` | 2026-12-13 14:19 | voiced: M4c reference pack (migration 0035), test only and private | 12 |
| `2bb911d` | 2026-12-13 14:19 | docs: M4c built (Gate 0 rerun 0034-0035 PASS) and its mockup screenshots | 7 |
| `637fe6c` | 2026-12-13 16:06 | voiced: M4d frames and project voice track (migration 0036), M10a Build full video (migration 0037) | 34 |

(File counts include PNG screenshots; the doc messages are shortened here.)

## 3. What the added lines do and do not contain

| Check | Result |
|---|---|
| Secrets (keys, tokens, passwords, private URLs, `.env` content) | None. The only hits are prose ("stores no password, cookie or token"). |
| `.env`, key, token or credential files touched | None. |
| Dependency files (`requirements*`, `pyproject`, `package.json`, lockfiles) | Not changed. |
| Deploy files (`Dockerfile`, compose, `.github/workflows/*`, `ci-deploy.sh`, scripts) | Not changed. |
| New network calls (requests, httpx, urllib.request, sockets, `fetch` to a new host, boto3 to a new bucket) | None. The web code only calls the app's own API, as before. `urllib.parse.quote` in a test is string escaping only. |
| New addresses | Three plain links a person clicks in Settings (P1): `https://chatgpt.com/`, `https://grok.com/`, `https://labs.google/fx/tools/flow`. The app never requests them. |
| Download then run, pipe to a shell, base64 decode into a shell | None. |
| eval, exec, `new Function`, `window.open` | None. |
| New subprocess calls | Local `ffmpeg` and `ffprobe` only (M10a builds the full video; M4d reads the voice track's length), with argument lists, no shell. Both binaries are already in the API image (`/usr/bin/ffmpeg`, `/usr/bin/ffprobe`). |
| Paid or generation calls | None. M10a is "Free": it joins clips that are already uploaded. |

## 4. Would the push deploy

Yes. Nothing about this changed since the first audit:
- CI runs on a push to `main`; `Deploy` runs after CI passes and deploys the newest commit that passed, over ssh, with
  `ci-deploy.sh`.
- The API container runs `alembic upgrade head` when it starts (`studio-app/api/Dockerfile`, CMD).

## 5. Migrations a push would run

Production should be at `0022` (confirm with the `alembic_version` check first). Head is now `0037`, so the deploy runs:

| Migration | What it does | Since |
|---|---|---|
| 0027 to 0031 | From video projects and shots, characters, acting texts, library character sets, acting bible and prefixes | first audit |
| 0032 `prompt_versions_and_copies` | prompt versions and copy log | new |
| 0033 `uploads_made_from` | upload rows with Made-from provenance | new |
| 0034 `production_snapshots` | Approve snapshots, frozen by trigger | new |
| 0035 `reference_pack` | the private test-only reference pack | new |
| 0036 `frames_and_voice_track` | `from_video_frames` table with its lock trigger; `shots.frame_id`, `uploads.frame_id`; `projects.voice_track` and `voice_track_history`; backfills one draft frame per shot that already has a picture | new |
| 0037 `assemblies` | `from_video_assemblies` table (Build full video) | new |

All are additive (new tables, new nullable columns, triggers). Each has a downgrade. Gate 0 on PostgreSQL 16 passed for
0031 to 0037 and back down to 0031, with the schema identical to 0031 after the downgrade.

## 6. What would go live

The From video screens of M4a and these: P1 Providers panel in Settings, P2 shot card quick actions, M4b traceability and
Approve snapshots, M4c Reference (test only, private), M4d Frames and the project voice track, and M10a Build full video on
the project page. The worker gains the `from_video_assemble` job.
