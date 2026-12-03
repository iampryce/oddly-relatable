# AI_HANDOFF — latest (19 Nov 2026, 21:35 WAT)

Project: **Oddly Relatable Studio** (adult relatable-humour stickman shorts). Lead engineer: Claude. Creative/architecture partner: ChatGPT. Final approver: owner (iampryce).

## 1. One source of truth (resolved 19 Nov)

- **GitHub `iampryce/oddly-relatable` `main` = 34cb68a = exactly what runs on the server.** Proof: the commit's tree is `cf43210764335a4dd4a6b2332384f654b7ea49ca`, the same tree the server's `current` release was built from (deploys are `git archive` of a tree into `/srv/stickman/releases/<sha>/`).
- History: `e726b45` (old GitHub main) → 5 local commits from the Windows PC (`0508fd7` dashboard-driven studio … `778230c` AP-86 S4) → `34cb68a` (the previously uncommitted deployed work: providers, credentials, Kokoro, acting/lip sync, long-form, sets).
- Developer copies: Windows PC `C:\Users\PC\Desktop\Works\stickman-video-director` (main, clean after push); Mac `~/Documents/oddly-relatable` must `git pull`. No separate repo; `oddly-relatable-studio` is not needed.
- Rule from now on: every change goes through GitHub; nothing is edited on the server or left uncommitted after a deploy.

## 2. The live app (`studio-app/` in the repo; docker compose project `oddstudio`)

- Services: proxy (Caddy, :8443), web (Next.js 16 / React 19), api + worker (Python FastAPI, SQLAlchemy, Alembic; Redis queue; one image with Node 22 render engine, ffmpeg, Piper, Kokoro, faster-whisper, Rhubarb 1.14, Codex CLI), postgres 16, redis 7.
- Deploy: `studio-app/deploy/deploy.sh <sha>` (backup, build images tagged by sha, switch `current`, up -d, health check, auto-rollback); `rollback.sh`; nightly `backup.sh` keeps 14. API runs `alembic upgrade head` on start.
- Voice: providers registered in `api/oddstudio/capabilities.py`, choices in `settings_store.VOICE_PROVIDERS`, `providers.speak()/_speak_one()` with primary/fallback, per-character voice string in `characters.voice` (e.g. `kokoro:bm_george`), real worker test `tasks_providers.provider_test`. No TTS clip cache. Rhubarb via `analysis.lipsync()`; clips placed in `tasks._voice_audio`.
- Provider status (Settings page): voice Piper + Kokoro verified; OpenAI TTS untested; ElevenLabs no key; **Fish Audio not yet a provider**. Script gen OpenAI/Anthropic verified; images gpt-image-2 verified; motion: 2D rig animator verified, fal.ai configured (budget-capped); YouTube publishing present, not connected; S3 option not configured.

## 3. Server access and backups (19 Nov)

Removed from this copy (server access details); the owner keeps the full original outside the repository.

## 4. Next task: Fish Audio voice provider (owner's choice of voice service)

Branch `feat/fish-audio-voice` off `main` 34cb68a. Follow the existing provider pattern exactly:
- Credential "Fish Audio API key" in Settings → Credentials (encrypted), env fallback `FISH_API_KEY`.
- Provider selectable as primary/fallback; model `s2-pro` default, Model field overrides (e.g. `s2.1-pro-free`).
- Per-character voice `fish:<reference_id>`; per-character speed via a new nullable `voice_speed` column (additive Alembic migration), decided 19 Nov.
- API: `POST https://api.fish.audio/v1/tts`, headers `Authorization: Bearer`, `model`; body text, reference_id, format wav, sample_rate, prosody.speed. 401/402 messages; retry 429/5xx; never log the key. Optional no-cost check `GET /wallet/self/api-credit`.
- Clip cache by hash; real worker test; output feeds Rhubarb like Piper/Kokoro. Mocked-HTTP tests.
- Not merged or deployed without owner approval.

## 5. Superseded / housekeeping

- Claude's `feat/fish-voice` branch (4e25d7a, 8067892) added Fish to the OLD local `studio/` dashboard; it is obsolete. Owner to delete it (`git push origin --delete feat/fish-voice`; Claude's proxy cannot delete branches).
- Still open: renderer licence check (`skills/directing-stickman-videos`); higher-resolution character art (close-ups 1.94–2.03× enlarged vs 1.7× limit); repo history ~500 MB; pixel-baseline test failing on Linux too.
- The 19 Nov ChatGPT repo audit reviewed the old main only; its "no voice / lip sync / publishing / storage / cost control" findings do not apply to the current code.

## Previous task (parked): youtube-automation API foundation
Branch `fix/api-foundation` (53d00b1) pushed, not merged. Details in `status-2026-11-10.md`.
