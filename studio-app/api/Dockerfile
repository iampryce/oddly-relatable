# API and worker image. Build context: the repository root.
#   docker build -f studio-app/api/Dockerfile -t oddstudio-api .
FROM python:3.13-slim-trixie

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core fonts-noto-color-emoji ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 studio
WORKDIR /app/studio-app/api
COPY studio-app/api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Free local tools: Piper (voice) and faster-whisper (transcripts; its model downloads once into the data volume).
RUN pip install --no-cache-dir piper-tts==1.8.0 faster-whisper==1.2.1 av==15.1.0 && mkdir -p /app/voices && cd /app/voices \
    && for v in en_GB/alan/medium/en_GB-alan-medium en_US/ryan/medium/en_US-ryan-medium en_US/amy/medium/en_US-amy-medium; do \
         n=$(basename $v); \
         curl -fsSL -o $n.onnx https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/$v.onnx \
         && curl -fsSL -o $n.onnx.json https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/$v.onnx.json; \
       done
COPY studio-app/api/ .
ENV PYTHONUNBUFFERED=1 ODD_WORK_DIR=/data/work PIPER_VOICES_DIR=/app/voices WHISPER_CACHE=/data/models HF_HUB_DISABLE_TELEMETRY=1
RUN mkdir -p /data/work /data/models && chown -R studio /data
USER studio
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn oddstudio.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
