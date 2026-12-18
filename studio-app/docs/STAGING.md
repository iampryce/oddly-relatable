# Staging: the new studio beside the live one

Status: a plan. Nothing here has been run on a server yet.

## Decision: a separate server

Run staging on its own virtual server, with its own domain name. **Do not put it on the live studio's server.**
On one host the two would collide, and `deploy.sh` run there would take over the live studio, because:

| Shared thing | What goes wrong on one host |
|---|---|
| Compose project `oddstudio` (fixed in `deploy.sh`) | Staging replaces the live containers |
| Volumes `oddstudio_postgres_data`, `oddstudio_work_data` | Staging migrates the live database and writes into live media |
| `127.0.0.1:3000` (fixed in `docker-compose.yml`) | Port already in use |
| Port 80, and Caddy for certificates | Only one proxy can hold it |
| `/srv/stickman` | Staging switches the live `current` release |

A separate server needs no change to the live one and can be deleted afterwards.

## Architecture

    claude.ai ──HTTPS 443──┐
    Your browser ─HTTPS 8443─┤   staging server (only ports 22, 80, 443, 8443 open)
                           ▼
                    Caddy (certificates from Let's Encrypt)
                      443  → mcp    : /mcp and sign-in only, OAuth 2.1 + PKCE
                      8443 → web    : dashboard, owner sign-in
                             web → api ─┬─ PostgreSQL   (volume postgres_data)
                             mcp ───────┤─ Redis        (volume redis_data)
                             worker ────┴─ media files  (volume work_data)
                    certificates: volume caddy_data

Postgres, Redis, the API, the worker and the connector have no published ports of their own. Data lives in named volumes,
which survive restarts and new releases. `deploy.sh` backs them up before every release.

## Kept apart from production

| Item | Staging value |
|---|---|
| Server, database, media | New and empty. Do not copy the live database or media. |
| `POSTGRES_PASSWORD`, `SESSION_SECRET`, owner password | New values, not the live ones |
| `AUTH_DISABLED` | `false` |
| `STORAGE_BACKEND` | `local`. If S3 is tested, a separate bucket. |
| YouTube upload credentials | Leave empty. Add them only to test uploading, with a test channel. |
| GitHub deploy secrets | Unchanged. Staging is deployed by hand; CI only ever deploys `main` to production. |

## What you need

- A server: Ubuntu 24.04, **at least 4 vCPU** (the worker is allowed 3 CPUs and Docker refuses to start it on fewer
  than 3), 8 GB RAM, 40 GB disk, a public IPv4 address. It is a paid resource.
- A domain name such as `studio-staging.<your domain>` with an `A` record to that address. claude.ai connects over IPv4.
- Docker with the Compose plugin, `curl` and `ss` on the server.
- Firewall: 22 (your address only), 80, 443, 8443.

## Deploy

1. Owner password hash, made on your computer (it asks for the password twice and prints only the hash):

       docker build -f studio-app/api/Dockerfile -t studio-hash .
       docker run --rm -it studio-hash python -m oddstudio.auth hash

2. On the server:

       mkdir -p /srv/stickman/{releases,shared,backups} && chmod 700 /srv/stickman/shared /srv/stickman/backups

3. On the server, create `/srv/stickman/shared/.env` (mode 600) from `studio-app/deploy/.env.example` with a text editor,
   so no secret lands in shell history. Set:

       POSTGRES_PASSWORD=<new random value>
       SESSION_SECRET=<new random value, 32 characters or more>
       OWNER_EMAIL=<your sign-in email>
       OWNER_PASSWORD_HASH='<the hash, in single quotes: it contains $ signs>'
       PUBLIC_HOST=studio-staging.<your domain>
       COOKIE_SECURE=true

4. From your computer, in a clean checkout of the branch (no server credentials for GitHub are needed):

       sha=$(git rev-parse --short=12 HEAD)
       git archive "$sha" | ssh <admin>@<staging> "mkdir /srv/stickman/releases/$sha && tar -x -C /srv/stickman/releases/$sha"
       ssh <admin>@<staging> "/srv/stickman/releases/$sha/studio-app/deploy/deploy.sh $sha"

   Check `<staging>` twice: this command on the live server would replace the live studio.

## Verify

1. From your computer (asks for the owner email and password, prints no secrets, revokes its own tokens):

       python3 studio-app/deploy/check-connector.py https://studio-staging.<your domain>

2. Sign in to the dashboard at `https://studio-staging.<your domain>:8443`.
3. Connect Claude: see [CLAUDE-STUDIO.md](CLAUDE-STUDIO.md#connect-claude-after-deployment).
4. Run its test prompts through to a rendered video.
5. Restart test: `docker restart $(docker ps -q --filter label=com.docker.compose.project=oddstudio)`, then check the
   project, its media and the Claude connection are all still there.
6. Backup and restore once with `backup.sh` and `restore.sh`.

## Remove staging

Delete the connector in Claude, then delete the server and its DNS record.

## Before production (not part of staging)

- Merging to `main` deploys automatically over the live studio. Do it only when you decide to replace it.
- Check, read-only, that nothing on the live server holds port 443: `ss -ltnp 'sport = :443'`.
- Production needs a DNS name in `PUBLIC_HOST` that the connector can use on port 443.
