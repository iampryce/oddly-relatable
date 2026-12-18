# Barnaby Blinks Studio (real-footage storytelling)

Turns a story request into a vertical Short built from real footage you are allowed to use. **Claude runs it**, on your
own Claude subscription, through the `barnaby-studio-mcp` connector; the dashboard is for review and approvals.
Setup, tool list and environment variables: [docs/CLAUDE-STUDIO.md](docs/CLAUDE-STUDIO.md).

request → search → rank → **you approve footage** → download + rights record → analyse → write → **you approve script**
→ voiceover → render → **you approve video** → **you publish**

| Part | Path | What it is |
|---|---|---|
| API | `api/oddstudio/` | FastAPI, SQLAlchemy, Alembic (PostgreSQL in deployment) |
| Claude connector | `api/oddstudio/mcp_server.py`, `oauth.py` | Remote MCP over Streamable HTTP, OAuth |
| Production services | `api/oddstudio/agents/` | Research, footage analysis, script checks, metadata; no model calls |
| Footage sources | `api/oddstudio/providers/` | One class per source |
| Rights | `api/oddstudio/rights.py` | Plain code; no model decides reuse |
| Workflow and approvals | `api/oddstudio/workflow.py` | State lives in the database |
| Video | `api/oddstudio/render.py`, `captions.py`, `voice.py` | FFmpeg, Piper or ElevenLabs |
| Dashboard | `web/` | Next.js, TypeScript, Tailwind |

## Integration status

| Integration | Needs | State |
|---|---|---|
| Wikimedia Commons, Internet Archive | nothing | working |
| Piper voice, faster-whisper | nothing | working (in the server image) |
| Claude connector (MCP) | public HTTPS, owner password | works locally with the MCP client library and Claude Code; **not yet connected from claude.ai** |
| ElevenLabs | `ELEVENLABS_API_KEY` | **awaiting credentials**, never run live |
| Pexels, Pixabay, Coverr | `PEXELS_API_KEY` (new keys paused), `PIXABAY_API_KEY`, `COVERR_API_KEY` (free) | **awaiting credentials**, never run live |
| YouTube search | `YOUTUBE_API_KEY` | **awaiting credentials**, never run live |
| YouTube upload and scheduling | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` | **awaiting credentials**, never run live |

Keys go in the dashboard (Settings, stored encrypted) or the server's `.env`.

## Run locally

    cd api && pip install -r requirements.txt            # needs ffmpeg
    export SESSION_SECRET=$(openssl rand -hex 32) OWNER_EMAIL=you@example.com AUTH_DISABLED=true COOKIE_SECURE=false
    alembic upgrade head && uvicorn oddstudio.main:app          # terminal 1
    python -m oddstudio.worker                                  # terminal 2
    python -m oddstudio.mcp_server                              # connector on http://localhost:8001/mcp
    cd ../web && npm ci && npm run dev                          # terminal 3, http://localhost:3000

## Tests

    cd api && python -m unittest discover -s tests      # includes a real FFmpeg render; no paid or network calls
    cd web && npm test && npm run typecheck && npm run build

## Adding a footage source

Subclass `providers/base.py:Provider`, return `Hit` objects, add it to `ALL` in `providers/__init__.py`, add its media
host to `net.MEDIA_HOSTS` (downloads) and `web/next.config.mjs` (previews), and teach `rights.assess` its licence.

## Money

Paid calls are logged with their cost and stop at the monthly limit in Settings (default $5). Figures are estimates from
list prices; the provider's invoice is authoritative.

## Limits worth knowing

- A licence label on Commons, the Internet Archive or YouTube is the uploader's claim. Check the source before approving.
- A copyright licence does not clear the privacy of people shown.
- YouTube and social platforms are discovery or manual-permission only; nothing is scraped or downloaded from them.
- YouTube may limit monetisation of videos built from other people's footage; original narration helps but is no guarantee.
