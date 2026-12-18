# Rebuild record (2026-12-18)

## Checkpoints of the original studio

- Tag `original-studio-2026-12-18` and branch `backup/original-studio` (both at the old `main`, `79e86d1`).
- Branches `snapshot/pre-rebuild-spec-characters` and `snapshot/pre-rebuild-voiced-video`: work that was not committed.
- These are local branches until pushed.

## Retired (removed from this branch, all in the tag)

Animation studio API modules, tasks and tests; code engine, Blender director and kit pipeline; GPU worker and its
tooling; old dashboard pages, components and libraries; old studio documents.

## Kept and reused

Owner sign-in; encrypted key storage; database, Redis job dispatch and worker recovery; local/S3 media storage; YouTube
upload (extended with scheduling); deploy, rollback, backup, restore and maintenance scripts; CI and auto-deploy.

## Left in place, unused (your call)

`production/`, `bible/`, `skills/`, `studio/`, `studio-work/`, `motion/`, `handoff-AP74/`, `tests/` and the old root
documents hold approved artwork and history. The new studio reads none of them (one old database migration looks for
`production/animation/sets` and carries on without it).

## Production data

Nothing is dropped. Migrations `0038` and `0039` only create new tables (and columns on them). The old tables, the media volume and the saved settings
stay as they are; the new studio shows none of the old episodes. Saved ElevenLabs, AWS and YouTube upload
keys carry over because they are encrypted with the same `SESSION_SECRET`.

## Before deploying

Merging to `main` deploys automatically if CI passes. Deploying will:

1. Replace the live dashboard with this one.
2. Stop the Blender workers (`--remove-orphans`).
3. Take a backup first (`deploy.sh` does this itself).

Sign-in is currently off on the server (owner's choice), so the dashboard, including its approve and publish buttons,
is open to anyone with the address. The Claude connector asks for the owner password regardless.

The studio needs port 443 free and reachable (dashboard and connector share it); `deploy.sh` stops before changing anything if
something else holds it.

## Progress log

- 2026-12-18: inspection and checkpoints; architecture; old implementation removed; backend, providers, agents,
  dashboard, voice, rendering and publishing built; deploy files updated; automated tests passing.
- 2026-12-18: second directive: the in-app Claude API agent removed; MCP server and OAuth added (migration `0039`);
  dashboard re-arranged; connector added to deployment; speech transcription fixed (PyAV pinned).
