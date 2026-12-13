# Blender as the director: deployment proposal

Status: PROPOSAL for the owner's approval (2026-12-02). The code, the queue routing, the job and the tests are in the repo and run without `bpy`;
nothing below is deployed and no container was added to `studio-app/deploy/`.

## What runs where
| Part | Needs bpy | Runs in |
|---|---|---|
| Story compiler (`engine.py`, `director.build`) | no | api container, default worker, CI (this is what the tests run) |
| Render loop + rig (`rig.py`, `director.py` main) | yes | the **blender worker** only |
| Encoding the frames (ffmpeg) | no | the blender worker (needs ffmpeg) |
| Wan repaint, kit drawing | n/a | later steps; Wan is paid and needs the owner's go |

## Proposal: its own container and its own queue
* **Why separate:** `bpy` is a ~300-400 MB wheel (plus system GL/X libraries), a 30 s render takes about 5 minutes per actor, and it should never block or crash the
  api or the default worker (a missing library cannot fail other jobs). The default worker image stays small.
* **Queue:** the `blender_director` job kind has its own Redis list (`oddstudio:jobs:blender`; `queue.QUEUES`). The default worker never pops it. Without a blender worker
  the job simply waits in `queued` (nothing fails, nothing is lost); starting the worker re-announces queued jobs (`recover`).
* **Image** (`studio-app/blender-worker/Dockerfile`, to be written on approval): `python:3.11-slim`, `pip install bpy==<pinned 4.x>`, `ffmpeg`, the libraries bpy
  imports headless (`libgl1 libxi6 libxrender1 libxxf86vm1 libsm6 libxfixes3 libegl1`), then the same `studio-app/api` code as the api image (so `oddstudio.worker`, the
  database and storage layers are identical). Rendering uses Blender's Workbench engine (no GPU, no OpenGL window).
* **Compose service** (to be added to `studio-app/deploy/docker-compose.yml` on approval):
  ```
  blender-worker:
    image: oddstudio-blender:${RELEASE:-dev}
    command: ["python", "-m", "oddstudio.worker", "--queue", "blender"]
    environment: *app-env
    volumes: [work_data:/data]
    mem_limit: 3g
    cpus: 2
    depends_on: {postgres: {condition: service_healthy}, redis: {condition: service_healthy}}
  ```
  One job at a time (one process); no published port; the same database, Redis and `work_data` volume as the other workers.
* **Isolation per actor:** each actor renders in a fresh subprocess (`python -I director.py ...`), because `bpy` keeps global scene state.
* **Cost and time:** $0 in provider spend; about 5 minutes of 2 CPUs per actor per 30 s panel (so Video 1's two panels are about 10 minutes). The server has no GPU need.
* **Build and deploy:** the Deploy workflow builds the api image on the server already; the blender image is a second `docker compose build` of about 1.5 GB (cached after the first).
  CI never builds it and never installs bpy (the tests need none).
* **Risks to check first:** the exact `bpy` wheel for the server's Python and CPU (a manual `pip install bpy` + one planned render of the sample story, free), the image
  size on the 50 GB disk, and that Workbench renders identically to the Mac preview the owner approved (compare one frame).
* **Alternative (not recommended):** render on the owner's Mac and upload the driving video. Simple, but not reproducible and not part of the pipeline.

## Pipeline (what exists now)
Story JSON -> `blender_director` job -> per actor per panel: `driving.mp4`, `track.json`, `plan.json` stored with the job -> (later, with approval) Wan 2.2 Animate repaint as the
master character -> the kit draws props from `plan.json` events and `track.json`, then faces, captions, SFX, music, end card and logo.

## Needs the owner's approval
1. The blender-worker image and compose service above (adds ~1.5 GB of image and one container).
2. The first real render on the server (free) to compare with the Mac preview.
3. Any Wan run (paid; price shown first, cap per character, retries counted).
