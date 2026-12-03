# API and worker image. Build context: the repository root (the worker runs the existing Node production engine).
#   docker build -f studio-app/api/Dockerfile --target app -t oddstudio-api .
# Two images from this file: `app` (api and worker) and `blender` (the app plus Blender as a Python module, for the kit video pipeline).
# Blender (bpy, GPL) and what the kit needs, installed apart so that a code change never downloads them again. bpy 5.2 LTS has a
# wheel for this image's Python 3.13; the shared libraries it needs are already in the app image. Inter is the kit's font (SIL OFL).
FROM node:22-trixie-slim AS blender-pkgs
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv fonts-inter && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /tmp/v && /tmp/v/bin/pip install --no-cache-dir --target /opt/blender-pkgs bpy==5.2.5 scipy==1.18.1 opencv-python-headless==5.1.0.95 numpy==2.5.1

FROM node:22-trixie-slim AS app
# xvfb + Mesa (libgl1, libglx-mesa0, libgl1-mesa-dri, libxi6): the Studio 3D rig animator's headless-gl draws in software
# on a virtual display (no GPU, nothing shown). openssh-client: talking shots read the actor's pose points with MediaPipe
# on the rented GPU over SSH (pose_remote.py; MediaPipe 0.10.14 has no wheel for this image's Python 3.13).
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv ffmpeg fonts-dejavu-core ca-certificates curl \
    xvfb xauth libgl1 libglx-mesa0 libgl1-mesa-dri libxi6 openssh-client python3-cairo \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 studio
WORKDIR /app
# Renderer runtime (its own pinned dependencies, installed for Linux).
COPY skills/directing-stickman-videos/package.json skills/directing-stickman-videos/package-lock.json skills/directing-stickman-videos/
RUN cd skills/directing-stickman-videos && npm ci --omit=dev && npm cache clean --force
COPY skills/directing-stickman-videos/ skills/directing-stickman-videos/
# Production engine, registries and the approved artwork they reference (read-only in the container).
COPY production/ production/
COPY bible/concepts/lookdev-richenv/ bible/concepts/lookdev-richenv/
# Python API and worker.
COPY studio-app/api/requirements.txt studio-app/api/requirements.txt
RUN python3 -m venv /venv && /venv/bin/pip install --no-cache-dir -r studio-app/api/requirements.txt
# Code engine (Explainer Shorts, code_engine/): pycairo from Debian (python3-cairo above, about 0.5 MB; the cairo library
# is already pulled in by ffmpeg), linked into the venv (same Python 3.13). Checked at build time.
RUN ln -s /usr/lib/python3/dist-packages/cairo "$(/venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')/cairo" \
    && /venv/bin/python -c "import cairo; print('pycairo', cairo.version, 'cairo', cairo.cairo_version_string())"
# Piper (free local voices) and the house voice models, found by file name (PIPER_VOICES_DIR).
RUN /venv/bin/pip install --no-cache-dir piper-tts==1.8.0 && mkdir -p /app/voices && cd /app/voices \
    && for v in en_US/ryan/medium/en_US-ryan-medium en_US/joe/medium/en_US-joe-medium en_US/amy/medium/en_US-amy-medium \
                en_US/lessac/medium/en_US-lessac-medium en_GB/alan/medium/en_GB-alan-medium; do \
         n=$(basename $v); \
         curl -fsSL -o $n.onnx https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/$v.onnx \
         && curl -fsSL -o $n.onnx.json https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/$v.onnx.json; \
       done && ls /app/voices | grep -c onnx.json
# Rhubarb Lip Sync (free, MIT): audio-driven mouth shapes. Local transcription: faster-whisper (CPU, int8); its model
# is downloaded on first use into the data volume (WHISPER_CACHE).
RUN curl -fsSL -o /tmp/rhubarb.zip https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v1.14.0/Rhubarb-Lip-Sync-1.14.0-Linux.zip     && /venv/bin/python -m zipfile -e /tmp/rhubarb.zip /opt/ && mv /opt/Rhubarb-Lip-Sync-1.14.0-Linux /opt/rhubarb     && chmod +x /opt/rhubarb/rhubarb && rm /tmp/rhubarb.zip     && /venv/bin/pip install --no-cache-dir faster-whisper==1.2.1 kokoro-onnx==0.4.7
# Character descriptions on this server (free, private; local_describe.py): SmolVLM-256M-Instruct (Apache-2.0) with
# transformers (Apache-2.0) on the CPU build of torch (BSD-3), both with wheels for this image's Python 3.13. Kept out of
# requirements.txt so the test image does not pull torch. The model weights are downloaded once on first use into the
# data volume (LOCAL_VLM_DIR).
RUN /venv/bin/pip install --no-cache-dir torch==2.15.0+cpu --index-url https://download.pytorch.org/whl/cpu \
    && /venv/bin/pip install --no-cache-dir transformers==5.23.0
# Codex CLI (ChatGPT subscription): sign in once on the server, the login is kept in the data volume (CODEX_HOME).
RUN npm install -g @openai/codex@0.167.0 && npm cache clean --force
# Code engine label font: Poppins Bold (SIL OFL 1.1, from github.com/google/fonts; licence next to it). The build fails
# if cairo does not pick it up (its text width must differ from the fallback font's).
COPY studio-app/api/oddstudio/code_engine/fonts/ /usr/local/share/fonts/poppins/
RUN /venv/bin/python -c "import cairo; s=cairo.ImageSurface(cairo.FORMAT_RGB24,10,10); c=cairo.Context(s); \
w=lambda f:(c.select_font_face(f,0,1),c.set_font_size(46),c.text_extents('PERFECTIONIST').width)[2]; \
a,b=w('Poppins'),w('NoSuchFontXyz'); print('Poppins', a, 'fallback', b); assert abs(a-b)>1"
COPY studio-app/api/ studio-app/api/
# The kit video pipeline (code, character art, story); its jobs run on the blender image below.
COPY studio-app/kit/ studio-app/kit/
ENV PATH=/venv/bin:$PATH PYTHONUNBUFFERED=1 ODD_REPO_ROOT=/app ODD_WORK_DIR=/data/work FFMPEG=/usr/bin/ffmpeg FFPROBE=/usr/bin/ffprobe \
    PIPER_BIN=/venv/bin/piper PIPER_VOICES_DIR=/app/voices CODEX_HOME=/data/codex \
    RHUBARB_BIN=/opt/rhubarb/rhubarb WHISPER_CACHE=/data/models KOKORO_DIR=/data/models/kokoro LOCAL_VLM_DIR=/data/models/vlm \
    HF_HUB_DISABLE_TELEMETRY=1
RUN mkdir -p /data/work /data/codex /data/models && chown -R studio /data
USER studio
WORKDIR /app/studio-app/api
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn oddstudio.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]

FROM app AS blender
COPY --from=blender-pkgs /opt/blender-pkgs /opt/blender-pkgs
COPY --from=blender-pkgs /usr/share/fonts/opentype/inter /usr/share/fonts/opentype/inter
# A .pth file, not PYTHONPATH: the kit runs its scripts with `python -I`, which ignores PYTHONPATH.
USER root
RUN echo /opt/blender-pkgs > "$(/venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')/blender-pkgs.pth"
USER studio
RUN python -I -c "import bpy, cv2, scipy; print('bpy', bpy.app.version_string)"
CMD ["python", "-m", "oddstudio.worker", "--queue", "blender"]
