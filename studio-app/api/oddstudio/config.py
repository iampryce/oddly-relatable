"""Runtime configuration, read once from environment variables.

Secrets (API keys, OAuth tokens, the session secret, the owner's password hash) come ONLY from the environment and are
never returned by any API route: routes report whether each one is configured, never its value. Non-secret choices
that the owner edits in the dashboard (provider names, models, voices, production options) live in the database
(see settings_store.py) and override the defaults here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    env: str = field(default_factory=lambda: _env("ODD_ENV", "development"))          # development | production | test
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "sqlite:///./studio-dev.db"))
    redis_url: str = field(default_factory=lambda: _env("REDIS_URL", ""))              # empty: no queue (jobs stay "queued")
    session_secret: str = field(default_factory=lambda: _env("SESSION_SECRET"))
    owner_email: str = field(default_factory=lambda: _env("OWNER_EMAIL").lower())
    owner_password_hash: str = field(default_factory=lambda: _env("OWNER_PASSWORD_HASH"))
    # Owner's temporary choice (2026-11-17): AUTH_DISABLED=true serves every route without sign-in (anyone with the URL
    # acts as the owner). Set it back to false and restart to require sign-in again.
    auth_disabled: bool = field(default_factory=lambda: _env("AUTH_DISABLED", "false").lower() == "true")
    session_hours: int = field(default_factory=lambda: int(_env("SESSION_HOURS", "720")))
    cookie_secure: bool = field(default_factory=lambda: _env("COOKIE_SECURE", "true").lower() != "false")
    # Where the worker keeps working files (engine projects, renders, generated art) before upload to storage.
    work_dir: Path = field(default_factory=lambda: Path(_env("ODD_WORK_DIR", str(API_ROOT / "studio-data"))))
    # Storage: "local" (files under work_dir/storage, served through HMAC-signed URLs) or "s3" (presigned URLs).
    storage_backend: str = field(default_factory=lambda: _env("STORAGE_BACKEND", "local"))
    s3_bucket: str = field(default_factory=lambda: _env("S3_BUCKET"))
    s3_region: str = field(default_factory=lambda: _env("AWS_REGION", _env("AWS_DEFAULT_REGION")))
    # An S3-compatible service that is not AWS (Contabo, Wasabi, MinIO…): its address, e.g. https://eu2.contabostorage.com.
    # Such services take the bucket in the path (path style) and do not know AWS's server-side-encryption header.
    s3_endpoint: str = field(default_factory=lambda: _env("S3_ENDPOINT_URL").rstrip("/"))
    s3_path_style: bool = field(default_factory=lambda: _env("S3_PATH_STYLE", "true").lower() != "false")
    s3_prefix: str = field(default_factory=lambda: _env("S3_PREFIX", "oddly-relatable/"))
    # S3 only: how much of the films the worker has fetched stays on its disk, so a render or analysis does not download the
    # same film again. 0 turns it off.
    source_cache_bytes: int = field(default_factory=lambda: int(_env("SOURCE_CACHE_MB", "6144")) * 1024 * 1024)
    presign_seconds: int = field(default_factory=lambda: int(_env("PRESIGN_SECONDS", "3600")))
    ffmpeg: str = field(default_factory=lambda: _env("FFMPEG", "ffmpeg"))
    ffprobe: str = field(default_factory=lambda: _env("FFPROBE", "ffprobe"))
    piper_bin: str = field(default_factory=lambda: _env("PIPER_BIN", "piper"))
    piper_voices_dir: str = field(default_factory=lambda: _env("PIPER_VOICES_DIR"))
    whisper_cache: str = field(default_factory=lambda: _env("WHISPER_CACHE"))
    # speech engine for clip subtitles (see docs/SPEECH.md): the provider, its model, and where it runs
    speech_provider: str = field(default_factory=lambda: _env("SPEECH_PROVIDER", "faster-whisper"))
    speech_model: str = field(default_factory=lambda: _env("SPEECH_MODEL", "small"))
    speech_device: str = field(default_factory=lambda: _env("SPEECH_DEVICE", "cpu"))          # cpu | cuda
    speech_compute: str = field(default_factory=lambda: _env("SPEECH_COMPUTE_TYPE", ""))      # "" = int8 on cpu, float16 on cuda
    speech_vad: bool = field(default_factory=lambda: _env("SPEECH_VAD", "true").lower() != "false")
    # Listen again, without the speech filter, to every stretch the first pass left silent: the filter drops lines shouted
    # over crowd noise or music. Only confidently heard words are kept from that pass.
    speech_noisy_pass: bool = field(default_factory=lambda: _env("SPEECH_NOISY_PASS", "true").lower() != "false")
    speech_timeout: int = field(default_factory=lambda: int(_env("SPEECH_TIMEOUT_SECONDS", "1800")))
    speech_retries: int = field(default_factory=lambda: int(_env("SPEECH_RETRIES", "2")))
    max_upload_bytes: int = field(default_factory=lambda: int(_env("MAX_UPLOAD_MB", "1024")) * 1024 * 1024)
    public_url: str = field(default_factory=lambda: _env("PUBLIC_URL"))
    mcp_public_url: str = field(default_factory=lambda: _env("MCP_PUBLIC_URL", "http://localhost:8001").rstrip("/"))
    job_timeout_seconds: int = field(default_factory=lambda: int(_env("JOB_TIMEOUT_SECONDS", "1800")))
    max_job_attempts: int = field(default_factory=lambda: int(_env("MAX_JOB_ATTEMPTS", "3")))

    def check(self) -> list[str]:
        """Configuration problems that must stop the API from serving (production only)."""
        problems = []
        if len(self.session_secret) < 32:
            problems.append("SESSION_SECRET must be set (at least 32 characters)")
        if not self.owner_email or not self.owner_password_hash:
            problems.append("OWNER_EMAIL and OWNER_PASSWORD_HASH must be set (see README: make a hash with `python -m oddstudio.auth hash`)")
        if self.storage_backend == "s3" and not self.s3_bucket:
            problems.append("STORAGE_BACKEND=s3 needs S3_BUCKET")
        return problems


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings() -> None:
    """Tests change environment variables and call this to re-read them."""
    global _settings
    _settings = None
