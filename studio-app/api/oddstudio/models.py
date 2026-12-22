"""The studio's data model. Every long-running state lives here, never in a model's memory.

Tables of the retired animation studio stay in the database untouched (their data is preserved); only `settings`,
which holds the encrypted credentials, is shared.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


def _created():
    return mapped_column(DateTime(timezone=True), default=now)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Project(Base):
    __tablename__ = "story_projects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    prompt: Mapped[str] = mapped_column(Text, default="")
    content_format: Mapped[str] = mapped_column(String(32), default="documentary", server_default="documentary")
    channel: Mapped[str] = mapped_column(String(80), default="", server_default="")      # where it is going
    target_seconds: Mapped[int | None] = mapped_column(Integer)
    aspect: Mapped[str] = mapped_column(String(8), default="9:16", server_default="9:16")
    status: Mapped[str] = mapped_column(String(32), default="created")   # workflow.refresh_status derives it
    # the story's branding: {kit_id, kit_name, kit_version, snapshot, overrides}; empty means no kit (see branding.py)
    branding: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    error: Mapped[str] = mapped_column(Text, default="")
    research: Mapped[dict] = mapped_column(JSON, default=dict)     # queries used, provider notes
    # Editing: {"scenes": [{asset_id, start, end, narration, fit, focus, transition, sfx_asset_id}], options...}
    script: Mapped[dict] = mapped_column(JSON, default=dict)
    script_version: Mapped[int] = mapped_column(Integer, default=0)
    script_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    edit: Mapped[dict] = mapped_column(JSON, default=dict)          # voice, speed, music, captions, intro/outro
    voiceover: Mapped[dict] = mapped_column(JSON, default=dict)     # per-scene audio keys and word timings
    youtube: Mapped[dict] = mapped_column(JSON, default=dict)       # title, description, hashtags, thumbnail key
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Candidate(Base):
    """One search result. It is only a pointer to a source until the owner approves it."""
    __tablename__ = "footage_candidates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("story_projects.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(300))
    title: Mapped[str] = mapped_column(String(500), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    creator: Mapped[str] = mapped_column(String(300), default="")
    source_url: Mapped[str] = mapped_column(String(1000))
    download_url: Mapped[str] = mapped_column(String(1000), default="")
    thumbnail_url: Mapped[str] = mapped_column(String(1000), default="")
    preview_url: Mapped[str] = mapped_column(String(1000), default="")
    duration: Mapped[float | None] = mapped_column(Float)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    license_name: Mapped[str] = mapped_column(String(200), default="")
    license_url: Mapped[str] = mapped_column(String(500), default="")
    rights: Mapped[dict] = mapped_column(JSON, default=dict)        # rights.assess()
    score: Mapped[float] = mapped_column(Float, default=0.0)
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="found")   # found | rejected | approved
    # A written permission recorded for this video: {granted_by, evidence, recorded_by, confirmed_by}
    permission: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = _created()


class Asset(Base):
    """A media file the studio holds: footage, music or a sound effect. Each one has a rights record."""
    __tablename__ = "media_assets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), default="footage")     # footage | music | sfx
    title: Mapped[str] = mapped_column(String(500), default="")
    storage_key: Mapped[str] = mapped_column(String(500), default="")
    thumbnail_key: Mapped[str] = mapped_column(String(500), default="")
    sha256: Mapped[str] = mapped_column(String(64), default="")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    duration: Mapped[float | None] = mapped_column(Float)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    has_audio: Mapped[bool] = mapped_column(Boolean, default=False)
    source_metadata: Mapped[dict] = mapped_column(JSON, default=dict)   # exactly what the source said
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)          # cuts, transcript, vision findings
    created_at: Mapped[datetime] = _created()


class ProjectAsset(Base):
    __tablename__ = "project_assets"
    project_id: Mapped[int] = mapped_column(ForeignKey("story_projects.id", ondelete="CASCADE"), primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("media_assets.id", ondelete="CASCADE"), primary_key=True)


class RightsRecord(Base):
    """Append-only audit trail: the newest row for an asset is its current standing."""
    __tablename__ = "rights_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("media_assets.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(32))          # licensed | permission | own | commentary | unrecorded | revoked
    provider: Mapped[str] = mapped_column(String(32), default="")
    source_url: Mapped[str] = mapped_column(String(1000), default="")
    creator: Mapped[str] = mapped_column(String(300), default="")
    license_name: Mapped[str] = mapped_column(String(200), default="")
    license_url: Mapped[str] = mapped_column(String(500), default="")
    commercial_use: Mapped[bool] = mapped_column(Boolean, default=False)
    modification: Mapped[bool] = mapped_column(Boolean, default=False)
    share_alike: Mapped[bool] = mapped_column(Boolean, default=False)
    attribution: Mapped[str] = mapped_column(Text, default="")     # the credit line, empty when none is required
    restrictions: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[str] = mapped_column(Text, default="")        # permission: who, how, when
    confirmed_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _created()


class Render(Base):
    __tablename__ = "renders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("story_projects.id", ondelete="CASCADE"), index=True)
    script_version: Mapped[int] = mapped_column(Integer)
    video_key: Mapped[str] = mapped_column(String(500))
    thumbnail_key: Mapped[str] = mapped_column(String(500), default="")
    duration: Mapped[float] = mapped_column(Float)
    credits: Mapped[str] = mapped_column(Text, default="")
    timeline_revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")    # 0: straight from the script
    branding: Mapped[str] = mapped_column(String(64), default="", server_default="")        # which branding it was made with
    share_alike: Mapped[bool] = mapped_column(Boolean, default=False)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()


class Timeline(Base):
    """The video editor's state for a story (see timeline.py)."""
    __tablename__ = "story_timelines"
    project_id: Mapped[int] = mapped_column(ForeignKey("story_projects.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_by: Mapped[str] = mapped_column(String(200), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TimelineRevision(Base):
    """Every saved timeline, kept."""
    __tablename__ = "story_timeline_revisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("story_projects.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    saved_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = _created()


class ClipTranscript(Base):
    """The speech of one clip, heard from that clip's own sound and kept until the owner approves it (see speech/).
    Every time is in seconds of the source file, so trimming a clip never moves a word."""
    __tablename__ = "clip_transcripts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("story_projects.id", ondelete="CASCADE"), index=True)
    clip_id: Mapped[str] = mapped_column(String(40))
    asset_id: Mapped[int] = mapped_column(Integer)
    src_start: Mapped[float] = mapped_column(Float)          # the part of the file that was transcribed
    src_end: Mapped[float] = mapped_column(Float)
    # queued | running | failed | cancelled | review (heard, waiting for the owner) | approved
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    provider: Mapped[str] = mapped_column(String(32), default="")
    model: Mapped[str] = mapped_column(String(64), default="")
    language: Mapped[str] = mapped_column(String(16), default="")
    words: Mapped[list] = mapped_column(JSON, default=list)       # {id, text, start, end, confidence, speaker, edited}
    unaligned: Mapped[list] = mapped_column(JSON, default=list)   # text heard without word times: {start, end, text}
    cues: Mapped[list] = mapped_column(JSON, default=list)
    qc: Mapped[dict] = mapped_column(JSON, default=dict)
    settings: Mapped[dict] = mapped_column(JSON, default=dict)    # how cues are cut
    revision: Mapped[int] = mapped_column(Integer, default=1)     # changes with every edit: a stale save is refused
    job_id: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str] = mapped_column(Text, default="")
    approved_by: Mapped[str] = mapped_column(String(200), default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class BrandingKit(Base):
    """A reusable look: logo, colours, text styles, watermark, intro/outro, per video shape (see branding.py)."""
    __tablename__ = "branding_kits"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(400), default="")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)       # grows with every saved change
    archived: Mapped[bool] = mapped_column(Boolean, default=False)       # deleted while stories still use it
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ChannelKit(Base):
    """The kit suggested for new stories of a channel."""
    __tablename__ = "channel_kits"
    channel: Mapped[str] = mapped_column(String(80), primary_key=True)
    kit_id: Mapped[int] = mapped_column(ForeignKey("branding_kits.id", ondelete="CASCADE"))


class Publication(Base):
    __tablename__ = "publications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("story_projects.id", ondelete="CASCADE"), index=True)
    render_id: Mapped[int] = mapped_column(ForeignKey("renders.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16), default="queued")   # queued | uploading | scheduled | published | failed
    privacy: Mapped[str] = mapped_column(String(16), default="private")
    publish_at: Mapped[str] = mapped_column(String(40), default="")
    video_id: Mapped[str] = mapped_column(String(64), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    approved_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _created()


class Job(Base):
    __tablename__ = "studio_jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("story_projects.id", ondelete="CASCADE"), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    # queued | running | done | failed | cancelling | cancelled
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    log: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _created()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Event(Base):
    __tablename__ = "studio_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int | None] = mapped_column(Integer, index=True)
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class ApiUsage(Base):
    __tablename__ = "api_usage"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    service: Mapped[str] = mapped_column(String(32))
    purpose: Mapped[str] = mapped_column(String(64))
    project_id: Mapped[int | None] = mapped_column(Integer)
    input_units: Mapped[int] = mapped_column(Integer, default=0)
    output_units: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = _created()


class ResearchSession(Base):
    __tablename__ = "research_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("story_projects.id", ondelete="CASCADE"), index=True)
    queries: Mapped[list] = mapped_column(JSON, default=list)
    providers: Mapped[list] = mapped_column(JSON, default=list)
    errors: Mapped[dict] = mapped_column(JSON, default=dict)
    added: Mapped[int] = mapped_column(Integer, default=0)
    initiated_by: Mapped[str] = mapped_column(String(16), default="dashboard")    # dashboard | claude
    created_at: Mapped[datetime] = _created()


class ScriptRevision(Base):
    """Every saved script, kept: the current one also sits on the project."""
    __tablename__ = "story_scripts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("story_projects.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    script: Mapped[dict] = mapped_column(JSON)
    saved_by: Mapped[str] = mapped_column(String(200), default="")
    approved_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = _created()


class McpOperation(Base):
    """Every tool call Claude made: what, on which story, and how it went."""
    __tablename__ = "mcp_operations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tool: Mapped[str] = mapped_column(String(64))
    arguments: Mapped[dict] = mapped_column(JSON, default=dict)
    project_id: Mapped[int | None] = mapped_column(Integer, index=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str] = mapped_column(Text, default="")
    milliseconds: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _created()


class OAuthRecord(Base):
    """OAuth clients, pending sign-ins, codes and tokens. Codes and tokens are stored only as hashes."""
    __tablename__ = "oauth_records"
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)    # client | pending | code | access | refresh
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    expires_at: Mapped[int | None] = mapped_column(Integer)
