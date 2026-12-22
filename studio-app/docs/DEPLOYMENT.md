# Deploying Oddly Relatable Studio

**This release replaces the animation studio.** See [REBUILD.md](REBUILD.md) before deploying: it changes what is on the live server. To try it first, see [STAGING.md](STAGING.md).

## 1. What runs where

| Component | Container | Exposed |
|---|---|---|
| PostgreSQL 16 | `oddstudio-postgres-1` | no host port |
| Redis 7 (job dispatch only, AOF) | `oddstudio-redis-1` | no host port |
| API (FastAPI; runs migrations on start) | `oddstudio-api-1` | no host port (dashboard → API on the private network) |
| Worker (FFmpeg, Whisper, providers) | `oddstudio-worker-1` | none; limited to 3 CPUs / 4 GB |
| Dashboard (Next.js) | `oddstudio-web-1` | `127.0.0.1:3000` only |
| Claude connector (`barnaby-studio-mcp`) | `oddstudio-mcp-1` | only through the proxy, port 443 (`/mcp` and its sign-in) |

**Isolation from the Kids project:**
- Compose project `oddstudio`, so container, network and volume names are all prefixed `oddstudio_`.
- Files live only under `/srv/stickman`.
- Nothing reads or writes `/root/youtube-automation` or any other project.
- No other project's port is used.

**Server facts (read-only audit, 2026-11-16):**
- Ubuntu 24.04, 4 vCPU, 7.8 GB RAM, 92 GB free disk, no GPU.
- Docker 29.9 is installed.
- Only SSH is listening.

## 2. One-time server preparation (owner-approved actions only)

1. **Directories:** `mkdir -p /srv/stickman/{releases,shared,backups} && chmod 700 /srv/stickman/shared /srv/stickman/backups`.
2. **Secrets:** create `/srv/stickman/shared/.env` from `studio-app/deploy/.env.example` (mode 600).
   - `POSTGRES_PASSWORD` and `SESSION_SECRET`: random strings.
   - `OWNER_EMAIL`, and `OWNER_PASSWORD_HASH` from `python -m oddstudio.auth hash`, in single quotes (it contains `$`).
   - Leave `COOKIE_SECURE=false` while access is by SSH tunnel over plain HTTP.
   - Optional provider keys (see `VOICE-AND-CASTING.md`).
3. **Scheduled jobs:** install `deploy/cron.d-oddstudio` as `/etc/cron.d/oddstudio` (weekly housekeeping). There is no nightly backup since 2026-11-23: backups are made before every deploy. MAINTENANCE.md says how to add a nightly one back.
4. **Recommended but separate (not done by this deployment):** the SSH hardening listed in `docs/VPS_PRODUCTION_READINESS.md`. That covers a named admin account, key-only login and no root password login.

## 3. Deploy a release

On the workstation, from a clean checkout of the reviewed commit:

```bash
sha=$(git rev-parse --short=12 HEAD)
git archive --format=tar.gz -o "/tmp/oddstudio-$sha.tar.gz" HEAD
scp "/tmp/oddstudio-$sha.tar.gz" <admin>@<server>:/srv/stickman/releases/
ssh <admin>@<server> "cd /srv/stickman/releases && mkdir $sha && tar -xzf oddstudio-$sha.tar.gz -C $sha && rm oddstudio-$sha.tar.gz \
  && $sha/studio-app/deploy/deploy.sh $sha"
```

`deploy.sh` does the following:
1. Backs up the running release, if there is one.
2. Builds images tagged `oddstudio-api:<sha>` and `oddstudio-web:<sha>`.
3. Switches `/srv/stickman/current`.
4. Starts the containers. The API applies database migrations on start.
5. Waits for `/api/health`. If the release does not become healthy, it switches back to the previous release automatically.

**First use:** open the tunnel with `ssh -L 3000:127.0.0.1:3000 <admin>@<server>`, then browse to http://127.0.0.1:3000 and sign in.

The first build downloads base images and packages: Debian, Node and Python packages, and Postgres and Redis images (already present). Expect about 3 GB of disk for images and roughly 10 minutes.

### Automatic deploy on merge to `main`

A push to `main` runs CI; when CI passes, the `Deploy` workflow connects with a key that can only run
`/srv/stickman/ci-deploy.sh <commit>`. That script refuses commits that are not on `main`, skips a commit whose
`studio-app/` is already live, and otherwise runs `deploy.sh` (backup, build, health check, rollback).

- The script on the server is an installed copy of `deploy/ci-deploy.sh`: copy it again after changing it.
- To pause automatic deploys, disable the `Deploy` workflow on GitHub (Actions tab).

## 4. Backups

`deploy/backup.sh`, run before every deploy (and before a restore), writes `/srv/stickman/backups/<UTC stamp>-<kind>/` (kind `nightly` or `deploy`, kept separately: see MAINTENANCE.md) with:
- `db.dump`: `pg_dump -Fc` of all workflow state;
- `media.tar.gz`: the `work_data` volume, which holds local media storage;
- `SHA256SUMS`.

**Retention:** the newest 3 deploy-time backups (complete backups only; see MAINTENANCE.md). Nightly backups are removed; any left from before are kept up to 7. A deploy changes its count with `DEPLOY_KEEP_BACKUPS`.
- **Free space first:** every backup checks that the disk has room for it (plus 2G left free, and 5G for a deploy's image build) and otherwise stops with a clear message before writing anything; a backup that fails part-way removes its own incomplete folder.
- Redis is not backed up: it only carries job IDs, and queued jobs are re-announced from PostgreSQL when a worker starts.
- When S3 storage is used, media are in S3; enable bucket versioning and lifecycle rules there.

**Off-box copy:** set `OFFSITE_S3=s3://<bucket>/<prefix>` where `backup.sh` runs. It needs the AWS CLI and credentials limited to that prefix.
- The VPS readiness review requires an off-box target. Until one is configured, backups live only on the server's disk, and the owner can fetch them over SSH (`scp`).

**Test a restore** at least once after the first deploy, on a copy if possible:

```bash
/srv/stickman/current/studio-app/deploy/restore.sh /srv/stickman/backups/<stamp>[-nightly|-deploy] --media
# database only, from the 30-day dump folder:
/srv/stickman/current/studio-app/deploy/restore.sh /srv/stickman/db-dumps/<stamp>-nightly.dump
```

`restore.sh` verifies the checksums and first backs up the current state. It then stops the app, restores the database (and the media with `--media`) and starts the app again.

## 5. Rollback

If the newer release added a database version, `deploy.sh` (automatic rollback) and `rollback.sh` step the database
back with the newer code first, because an older API cannot start on a version it does not know. Columns that release
added are dropped, with anything written in them.

- **Code only** (normal case): `rollback.sh <previous sha>`. The previous images are still on the host, so this is a restart, not a rebuild.
- **Code and data:** `rollback.sh <previous sha> /srv/stickman/backups/<stamp before the bad deploy>`.
- **Migrations:**
  - Every schema change is an Alembic migration.
  - The current migrations are additive: `0001` is the initial schema; `0002` adds two character columns with defaults. Older code keeps working on the newer schema.
  - A future migration that removes or renames something must say so in its docstring. Rolling back past it then needs the pre-deploy backup, which `deploy.sh` always takes.
- **Old releases:** keep the last 3 release folders and images. `docker image prune` only removes untagged images.


## S3 storage and direct uploads

With `STORAGE_BACKEND=s3` new files are kept in a bucket and played from it through short-lived links; files already on the
server's disk keep working. Uploads then go **from the browser straight to the bucket**, in 16 MB parts, four at a time:
the studio only hands out the links, then joins the parts, checks the file, makes the thumbnail and moves it to its final
name inside the bucket (a copy made by S3 itself: the film is not uploaded twice). The worker keeps the films it has fetched
on its disk (`SOURCE_CACHE_MB`, default 6144; `0` turns it off), so a render or an analysis does not download the same film
again. If the browser cannot reach the bucket, the dashboard sends the file through the studio instead.

**Setting it up**

1. Create the bucket in **the same AWS region as the server** (fetches by the worker are then quick and free). Keep "Block all
   public access" on: nothing is public, every link is signed. Set the region in the studio (`AWS_REGION`, or in Settings ->
   Storage) to the bucket's: a link signed for another region is redirected by S3 and the browser refuses to follow it.
2. Give the studio a key (or the server a role) that may only do this to that bucket:

   ```json
   {"Version": "2012-10-17", "Statement": [
     {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload"],
      "Resource": "arn:aws:s3:::BUCKET/oddly-relatable/*"},
     {"Effect": "Allow", "Action": ["s3:ListBucket", "s3:ListBucketMultipartUploads"], "Resource": "arn:aws:s3:::BUCKET"}]}
   ```
3. Let the dashboard's address send files to the bucket (bucket -> Permissions -> CORS). `ETag` must be exposed: the browser
   reads it from every part to prove it arrived.

   ```json
   [{"AllowedOrigins": ["https://YOUR-DASHBOARD-ADDRESS"], "AllowedMethods": ["PUT", "GET", "HEAD"],
     "AllowedHeaders": ["*"], "ExposeHeaders": ["ETag"], "MaxAgeSeconds": 3000}]
   ```
4. Add a lifecycle rule (bucket -> Management): *abort incomplete multipart uploads after 1 day*. A browser that is closed
   mid-upload leaves its parts behind, and S3 charges for them until they are aborted. (The studio aborts what it can; this
   catches the rest.) Optionally expire objects under `oddly-relatable/rf/incoming/` after 1 day.
5. Set `STORAGE_BACKEND=s3`, `S3_BUCKET`, `S3_PREFIX` and `AWS_REGION` in the server's `.env` (and `AWS_ACCESS_KEY_ID`,
   `AWS_SECRET_ACCESS_KEY`, which the studio reads from the environment, or from the encrypted secrets saved with
   `PUT /api/secrets`). Restart the `api` and `worker` containers. New uploads use the bucket straight away; nothing existing is
   moved until you run step 7 below.
6. Check it: `docker compose exec api python -m oddstudio.storage_check` writes, reads back and deletes one small object, starts
   and aborts one multipart upload, and reads the CORS rule, and says which of those the service supports.
7. Move the existing files (optional, owner's decision): `docker compose exec api python -m oddstudio.storage_migrate` lists what
   it would do. Add `--apply` to copy; add `--delete-local` as well to remove each file from the server's disk after its copy
   in the bucket has been checked by size. It can be stopped and run again, and a failed file is never deleted. Run it when no
   render is running. Files are served from the disk while a copy still exists there, so nothing breaks while it runs.

### Settings -> Storage (no server file editing)

Instead of steps 5 and 6, open **Settings -> Storage** in the dashboard. Paste the endpoint (the address from the provider's panel; if it
ends with the bucket name, the bucket is picked out of it), the bucket, and the access key and secret key. The keys are saved encrypted
and never shown again. **Test connection** runs the same checks as `storage_check` with the keys you typed. **Use this bucket for new
files** only unlocks after a passing test, and only changes where *new* files go: nothing is moved or deleted (step 7 does that).
Going back to the server's disk is one click. No restart is needed.

### S3-compatible services other than AWS (Contabo and similar)

Set `S3_ENDPOINT_URL` to the service's address (Contabo: `https://eu2.contabostorage.com`, `https://usc1.contabostorage.com` or
`https://sin1.contabostorage.com`, as shown in its panel). Path-style addresses (the bucket in the path) are used by default; set
`S3_PATH_STYLE=false` for a service that wants the bucket in the host name. With an endpoint set the studio also leaves out the
AWS-only server-side-encryption header and the newer checksum headers many other services refuse. `AWS_REGION` may be left
empty or set to what the service shows. The key pair is the service's own access key and secret.

Not every service supports everything direct uploads need. Run `storage_check`: if the CORS step fails, set the CORS rule in the
service's panel (allow origin = your dashboard address, methods `PUT, GET, HEAD`, expose header `ETag`), or accept that uploads go
through the studio's ordinary route (slower, but they work). The content-security policy already allows `*.contabostorage.com`;
another service's address must be added to `STORAGE` in `web/next.config.mjs` and the web image rebuilt.

**Limits.** The dashboard's content-security policy allows `https://*.amazonaws.com` and `https://*.contabostorage.com`. Files larger than `MAX_UPLOAD_MB` (1024) are refused
before anything is sent. The finished upload is fetched once by the studio to be checked (a few seconds for a film, inside the
region); that is the "storing and checking" step the progress bar shows after the last byte.
