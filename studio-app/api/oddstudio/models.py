"""Persistent workflow state. Everything the dashboard shows is read from these tables, so the owner can leave and come
back without losing progress. Approvals and revision requests are append-only (`reviews`), never overwritten."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Idea(Timestamps, Base):
    __tablename__ = "ideas"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    premise: Mapped[str] = mapped_column(Text)                       # the owner's idea, in their words
    notes: Mapped[str] = mapped_column(Text, default="")            # extra direction: twist, tone, references
    characters: Mapped[list] = mapped_column(JSON, default=list)    # character keys the owner wants in it (optional)
    target_seconds: Mapped[int] = mapped_column(Integer, default=45)
    interactive: Mapped[str] = mapped_column(String(40), default="none")  # none | viewer-choice | poll
    format: Mapped[str] = mapped_column(String(10), default="short")       # short | long (5–7 min, D-L3)
    continues_episode_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # D-L5: optional continuation of a Short
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft | submitted | in_production | archived
    episode_id: Mapped[int | None] = mapped_column(ForeignKey("episodes.id", ondelete="SET NULL"), nullable=True)


class Episode(Timestamps, Base):
    __tablename__ = "episodes"
    id: Mapped[int] = mapped_column(primary_key=True)
    idea_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    stage: Mapped[str] = mapped_column(String(40), default="script_pending")   # see workflow.STAGES
    revision: Mapped[int] = mapped_column(Integer, default=1)                    # bumps on each revision request
    script_version: Mapped[int | None] = mapped_column(Integer, nullable=True)   # current ScriptVersion.version
    approved_script_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    storyboard_version: Mapped[int] = mapped_column(Integer, default=0)
    approved_storyboard_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    video_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    format: Mapped[str] = mapped_column(String(10), default="short")       # short | long
    continues_episode_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    outline_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approved_outline_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Audio-first episodes (audio_first.py): the owner's uploaded audio is the voice track. The rights confirmation is
    # required before any upload; the transcript holds the timed lines and their speakers.
    source: Mapped[str] = mapped_column(String(10), default="script")             # script | audio
    audio_rights_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    audio_rights_source: Mapped[str] = mapped_column(String(20), default="")     # own_recording | licensed | voice_actor | other
    audio_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    audio_transcript: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # What the viewer sees of the dialogue: bubbles | none | captions (new episodes: Settings > Production default)
    dialogue_display: Mapped[str] = mapped_column(String(10), default="bubbles")
    # the "POV" hook banner (migration 0014): None = the default for the episode's kind (on for script-first, off for
    # audio); hook_text: the owner's own banner text (None: the script's hook)
    hook_banner: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=None)
    hook_text: Mapped[str | None] = mapped_column(String(120), nullable=True, default=None)
    # the frame layout (migration 0015): None/"full" = the whole 9:16 frame; "band" = a 16:9 picture band in the middle;
    # "landscape" = a 16:9 frame (1920x1080) for YouTube long episodes
    # of the 9:16 frame, black above and below, captions under it
    layout: Mapped[str | None] = mapped_column(String(10), nullable=True, default=None)
    # The episode's own set (background), chosen explicitly by the owner (migration 0008; no silent default)
    set_id: Mapped[str | None] = mapped_column(String(80), nullable=True, default=None)
    # extra approved sets the scenes may change to (feat/scene-sets, migration 0011)
    scene_set_ids: Mapped[list | None] = mapped_column(JSON, nullable=True, default=None)
    # The proposed set description (migration 0009): {text, source: video notes | writer | edited, updated}
    set_proposal: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)
    # The episode's drawing style (migration 0016, cast_from_video.STYLES): every character master of the episode is
    # drawn in it so the cast matches. None = not chosen yet (treated as the house stick-man style downstream).
    style: Mapped[str | None] = mapped_column(String(20), nullable=True, default=None)
    # The episode type (migration 0017): None = the classic episode (acted sketch from a video, audio or script);
    # "narrated_short" = a narrated stick-man short made with the New short wizard (narrated_short.py).
    kind: Mapped[str | None] = mapped_column(String(20), nullable=True, default=None)

    scenes: Mapped[list["StoryboardScene"]] = relationship(back_populates="episode", order_by="StoryboardScene.position", cascade="all, delete-orphan")


class ScriptVersion(Base):
    __tablename__ = "script_versions"
    __table_args__ = (UniqueConstraint("episode_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[dict] = mapped_column(JSON)                      # validated by script_schema.validate_script
    source: Mapped[str] = mapped_column(String(40))                  # generated | edited | section-regenerated
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class OutlineVersion(Base):
    """Long-form three-act outline (owner-approved before any scene is written)."""
    __tablename__ = "outline_versions"
    __table_args__ = (UniqueConstraint("episode_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[dict] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(40))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Segment(Base):
    """A long-form render segment (at most 58 s): scene parts, its input fingerprint and its rendered video."""
    __tablename__ = "segments"
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"))
    revision: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)
    parts: Mapped[list] = mapped_column(JSON)                         # [{"scene": scene_key, "lines": [a, b], "duration": s}]
    seconds: Mapped[float] = mapped_column(default=0.0)
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | rendering | done | failed
    reused_from: Mapped[int | None] = mapped_column(Integer, nullable=True)   # segment id whose render is reused
    video_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    audio_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    render_seconds: Mapped[float | None] = mapped_column(nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Character(Timestamps, Base):
    __tablename__ = "characters"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60), unique=True)        # used in scripts ("speaker": key)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")       # who they are, personality, comic role
    visual_description: Mapped[str] = mapped_column(Text, default="")  # how they look (fed to image generation)
    bubble_style: Mapped[str] = mapped_column(String(20), default="neutral")  # him | her | neutral (engine styles)
    scope: Mapped[str] = mapped_column(String(20), default="recurring")       # recurring | episode
    episode_id: Mapped[int | None] = mapped_column(Integer, nullable=True)    # set when scope == episode
    # Link to the production engine: a pose registry (repo-relative for approved repo art, or absolute in the work dir
    # for generated art) and which pose to use for each expression a script may ask for.
    engine_character: Mapped[str | None] = mapped_column(String(80), nullable=True)
    registry_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    expressions: Mapped[dict] = mapped_column(JSON, default=dict)    # {"neutral": "01", "shocked": "03", ...}
    default_expression: Mapped[str] = mapped_column(String(40), default="neutral")
    locked: Mapped[bool] = mapped_column(default=False)              # approved repo artwork: not editable here
    art_status: Mapped[str] = mapped_column(String(20), default="none")  # none | generating | review | approved
    # Voice: the voice id for the configured voice provider, and how this character speaks (fed to the voice model).
    voice: Mapped[str] = mapped_column(String(120), default="")
    voice_style: Mapped[str] = mapped_column(Text, default="")
    # Optional speaking speed (0.5-2.0; empty = the provider's normal speed). Used by Fish Audio (prosody.speed).
    voice_speed: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    # House style v2: heads are flat white unless the character has its own flat skin tone (e.g. "warm medium brown").
    skin_tone: Mapped[str] = mapped_column(String(40), default="")


class CharacterAsset(Base):
    __tablename__ = "character_assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    character_id: Mapped[int] = mapped_column(ForeignKey("characters.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))                    # reference | pose | sheet | voice-sample
    expression: Mapped[str] = mapped_column(String(40), default="")
    storage_key: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64), default="")
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    feet: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    figure_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="review")  # review | approved | rejected
    style_version: Mapped[str] = mapped_column(String(4), default="v1")   # house style the pose was drawn in (v1 | v2)
    # where an imported image came from (migration 0018; manifest: generator, prompt, references with sha256, original
    # file, import date); NULL = made by the studio itself
    provenance: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)
    # the asset this one belongs to (a mask to its pose, a crop to its sheet); a plain id, no foreign key
    parent_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class StoryboardScene(Base):
    __tablename__ = "storyboard_scenes"
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    scene_key: Mapped[str] = mapped_column(String(60))               # id of the script scene it came from
    heading: Mapped[str] = mapped_column(String(200), default="")
    location: Mapped[str] = mapped_column(String(80), default="")    # engine environment id
    description: Mapped[str] = mapped_column(Text, default="")
    action: Mapped[str] = mapped_column(Text, default="")
    camera: Mapped[str] = mapped_column(Text, default="")
    characters: Mapped[list] = mapped_column(JSON, default=list)
    lines: Mapped[list] = mapped_column(JSON, default=list)
    # how the scene starts (feat/seating): {character key: "seated" | "standing"}, in seat order; None = everyone stands
    staging: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)
    # the scene's shot list (migration 0015, reaction_sheet.py): [{start, end, type, camera, on_screen, over_shoulder_of?}]
    shots: Mapped[list | None] = mapped_column(JSON, nullable=True, default=None)
    # the scene's own set (one of the episode's sets); None = the episode's set
    set_id: Mapped[str | None] = mapped_column(String(80), nullable=True, default=None)
    # timed actions from the video's beats (feat/action-beats): [{t, character, type, target?, gesture?}]
    actions: Mapped[list | None] = mapped_column(JSON, nullable=True, default=None)          # [{speaker, text, expression, shot, duration}]
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft | needs_revision | ready
    production_status: Mapped[str] = mapped_column(String(30), default="pending")  # pending | running | done | failed
    reference_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    revision_note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    episode: Mapped[Episode] = relationship(back_populates="scenes")


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))                    # see tasks.TASKS
    episode_id: Mapped[int | None] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), nullable=True)
    scene_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    character_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued | running | succeeded | failed | cancelled
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    progress: Mapped[dict] = mapped_column(JSON, default=dict)       # e.g. engine stages from production-run.json
    error: Mapped[str] = mapped_column(Text, default="")
    log: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # a failed job the owner cleared from Production (hidden from the job lists; never deleted)
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)


def fit_text(value, limit: int) -> str:
    """A text cut to its column's length (with an ellipsis), so a long label can never fail an insert (job 352: a
    keyed copy's label longer than assets.label failed the whole keying job)."""
    v = "" if value is None else str(value)
    return v if len(v) <= limit else v[: limit - 1].rstrip() + "…"


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int | None] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), nullable=True)
    scene_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    kind: Mapped[str] = mapped_column(String(40))                    # video | storyboard-sheet | scene-reference | audio | report | manifest | thumbnail
    label: Mapped[str] = mapped_column(String(200), default="")
    storage_key: Mapped[str] = mapped_column(String(500))

    @validates("label")
    def _fit_label(self, _key, value):
        return fit_text(value, 200)
    content_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Review(Base):
    """Append-only audit of every human decision: approvals, rejections and revision requests."""
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"))
    gate: Mapped[str] = mapped_column(String(30))                    # script | storyboard | video | publish
    decision: Mapped[str] = mapped_column(String(30))                # approved | rejected | revision_requested
    revision: Mapped[int] = mapped_column(Integer)
    target: Mapped[dict] = mapped_column(JSON, default=dict)         # what a revision request covers
    comment: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kind: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PublishRecord(Timestamps, Base):
    __tablename__ = "publish_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), unique=True)
    title: Mapped[str] = mapped_column(String(100), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    category_id: Mapped[str] = mapped_column(String(10), default="23")    # YouTube "Comedy"
    privacy: Mapped[str] = mapped_column(String(20), default="private")   # private | unlisted | public
    made_for_kids: Mapped[bool] = mapped_column(default=False)
    thumbnail_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")      # draft | approved | uploading | published | failed
    approved_by: Mapped[str] = mapped_column(String(200), default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approved_video_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    youtube_video_id: Mapped[str] = mapped_column(String(40), default="")
    youtube_url: Mapped[str] = mapped_column(String(200), default="")
    error: Mapped[str] = mapped_column(Text, default="")


class Setting(Base):
    """Non-secret, owner-editable configuration (providers, models, voices, production options)."""
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class BinItem(Base):
    """The Bin (soft delete): an item hidden everywhere and restorable for 30 days; purged with its files after."""
    __tablename__ = "bin_items"
    __table_args__ = (UniqueConstraint("kind", "ref", name="uq_bin_kind_ref"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))                    # character | pose | set | episode | clip
    ref: Mapped[str] = mapped_column(String(80))                     # the item's id (a set's id is a string)
    label: Mapped[str] = mapped_column(String(300), default="")
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)

    @validates("label")
    def _fit_label(self, _key, value):
        return fit_text(value, 300)
    deleted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    deleted_by: Mapped[str] = mapped_column(String(120), default="")
    files: Mapped[list | None] = mapped_column(JSON, nullable=True, default=None)    # storage keys removed for good
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)    # what restore needs


# ------------------------------------------------------------------ Explainer Shorts (code engine, 2026-11-29)
class Channel(Timestamps, Base):
    """A channel profile (one per studio to start: Stick Man Studio posts to Mister Archibald). Its handles are the ONLY handles a video of this
    channel may show (end card, caption) and the only accounts it may ever post to."""
    __tablename__ = "channels"
    id: Mapped[int] = mapped_column(primary_key=True)
    studio_id: Mapped[str] = mapped_column(String(40), index=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    youtube: Mapped[str] = mapped_column(String(300), default="")
    tiktok: Mapped[str] = mapped_column(String(300), default="")
    facebook: Mapped[str] = mapped_column(String(300), default="")
    end_card_text: Mapped[str] = mapped_column(String(200), default="")
    caption_style: Mapped[str] = mapped_column(String(20), default="plain")      # plain | hashtags


class ExplainerShort(Timestamps, Base):
    """One Explainer Short, from the owner's idea to the export: idea -> ChatGPT prompt -> story JSON (story, beats,
    character specs, style) -> review -> preview -> render -> music -> approve -> export (code_engine/explainer.py)."""
    __tablename__ = "explainer_shorts"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    idea: Mapped[str] = mapped_column(Text, default="")
    prompt: Mapped[str] = mapped_column(Text, default="")             # the ChatGPT prompt built from the idea
    story: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # the story JSON (as pasted, then edited)
    status: Mapped[str] = mapped_column(String(30), default="idea")   # idea | story | rendering | rendered | approved | exported
    render_job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    render_key: Mapped[str] = mapped_column(String(500), default="")  # the silent render (storage key)
    render_story_hash: Mapped[str] = mapped_column(String(64), default="")
    music_track_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    music_offset: Mapped[float] = mapped_column(Float, default=0.0)
    final_job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    final_key: Mapped[str] = mapped_column(String(500), default="")   # render + music (the export)
    thumbnail_key: Mapped[str] = mapped_column(String(500), default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    channel_id: Mapped[int | None] = mapped_column(Integer, nullable=True)       # set at creation; changes only by the explicit, confirmed move
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SavedCharacter(Timestamps, Base):
    """A character spec the owner chose to keep for reuse. Optional: stories never need one."""
    __tablename__ = "saved_characters"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict] = mapped_column(JSON)


class MusicTrack(Timestamps, Base):
    """A licensed background-music track (manual upload). platforms: where the licence allows it (youtube, tiktok,
    facebook); risk: low (YouTube Audio Library, owned) or medium (Pixabay); claimed: excluded from auto-pick for good."""
    __tablename__ = "music_tracks"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    artist: Mapped[str] = mapped_column(String(200), default="")
    source: Mapped[str] = mapped_column(String(40))                   # youtube_audio_library | pixabay | owned
    licence_url: Mapped[str] = mapped_column(String(1000))
    platforms: Mapped[list] = mapped_column(JSON, default=list)
    moods: Mapped[list] = mapped_column(JSON, default=list)
    content_id: Mapped[bool] = mapped_column(Boolean, default=False)  # Pixabay shield: registered with Content ID
    claimed: Mapped[bool] = mapped_column(Boolean, default=False)
    storage_key: Mapped[str] = mapped_column(String(500))
    file_name: Mapped[str] = mapped_column(String(300), default="")
    duration: Mapped[float] = mapped_column(Float, default=0.0)
    loudness: Mapped[dict] = mapped_column(JSON, default=dict)        # integrated LUFS + per-second short-term loudness
    waveform: Mapped[list] = mapped_column(JSON, default=list)        # peaks for the waveform drawing
    notes: Mapped[str] = mapped_column(Text, default="")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MusicUsage(Base):
    """A track used on a short's final export (the no-repeat-in-last-5 rule and the licence record read this);
    platform video ids are filled in by publishing (Phase 6)."""
    __tablename__ = "music_usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[int] = mapped_column(Integer)
    short_id: Mapped[int] = mapped_column(Integer)
    offset: Mapped[float] = mapped_column(Float, default=0.0)
    used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    platform_ids: Mapped[dict] = mapped_column(JSON, default=dict)


class KitProject(Timestamps, Base):
    """One Kit studio video (docs/kit-dashboard-integration-spec.md): numbered story versions and their renders."""
    __tablename__ = "kit_projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    idea: Mapped[str] = mapped_column(Text, default="")
    channel_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    set_name: Mapped[str] = mapped_column(String(60), default="plain")
    formats: Mapped[list] = mapped_column(JSON, default=list)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class KitStoryVersion(Timestamps, Base):
    """A story as it was: never edited, a change is a new number."""
    __tablename__ = "kit_story_versions"
    __table_args__ = (UniqueConstraint("project_id", "n", name="uq_kit_story_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    n: Mapped[int] = mapped_column(Integer)
    story: Mapped[dict] = mapped_column(JSON)
    author: Mapped[str] = mapped_column(String(10), default="user")     # user | ai
    note: Mapped[str] = mapped_column(String(400), default="")


class KitRenderJob(Timestamps, Base):
    """One preview or final of one story version in one format. Its state and log are those of the queue job `job_id`."""
    __tablename__ = "kit_render_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    story_version: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10))                       # preview | final
    format: Mapped[str] = mapped_column(String(20))
    scope: Mapped[list | None] = mapped_column(JSON, nullable=True)     # beats (None: the whole video)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    artifact_key: Mapped[str] = mapped_column(String(500), default="")
    build_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)


class AiShotRun(Timestamps, Base):
    """One AI shots run (ai_shots.py): a shot list -> keyframes (pause for the owner) -> clips -> assembled preview ->
    final approval -> export. The money gate: approved_usd must equal the shown estimate for THIS list (list_hash)."""
    __tablename__ = "ai_shot_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    shot_list: Mapped[dict] = mapped_column(JSON, default=dict)
    list_hash: Mapped[str] = mapped_column(String(64), default="")
    flags: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="draft")
    error: Mapped[str] = mapped_column(Text, default="")
    estimate: Mapped[dict] = mapped_column(JSON, default=dict)
    estimate_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    approved_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    approved_hash: Mapped[str] = mapped_column(String(64), default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    continued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # the owner's Continue after the pictures
    preview_key: Mapped[str] = mapped_column(String(500), default="")
    final_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    export_job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    final_key: Mapped[str] = mapped_column(String(500), default="")
    thumbnail_key: Mapped[str] = mapped_column(String(500), default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    music_track_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    music_offset: Mapped[float] = mapped_column(Float, default=0.0)
    channel_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AiShotStep(Timestamps, Base):
    """One paid step of a run: a keyframe or a clip of one shot (panel 0/1, or -1 for a stacked keyframe). The WaveSpeed
    task id is stored the moment WaveSpeed accepts it, so a restart polls it and never submits again."""
    __tablename__ = "ai_shot_steps"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer, index=True)
    shot_id: Mapped[str] = mapped_column(String(60))
    panel: Mapped[int] = mapped_column(Integer, default=0)
    kind: Mapped[str] = mapped_column(String(20))                    # keyframe | clip
    engine: Mapped[str] = mapped_column(String(60), default="")
    prompt: Mapped[str] = mapped_column(Text, default="")
    request: Mapped[dict] = mapped_column(JSON, default=dict)        # urls, seconds, resolution, aspect, seed, ...
    estimated_usd: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | reused | submitted | done | failed
    prediction_id: Mapped[str] = mapped_column(String(100), default="")
    result_url: Mapped[str] = mapped_column(String(1000), default="")
    storage_key: Mapped[str] = mapped_column(String(500), default="")
    record_id: Mapped[str] = mapped_column(String(64), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    retry_approved_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    history: Mapped[list] = mapped_column(JSON, default=list)        # earlier attempts (task id, status, error), kept


class FromVideoProject(Timestamps, Base):
    """Voiced Skit "From video" (docs/voiced-from-video-plan-v2.md): the owner pastes ChatGPT's shot table for a reference
    video; the dashboard keeps the shots, the references and every paste. Nothing is deleted: archive only."""
    __tablename__ = "from_video_projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    notes: Mapped[str] = mapped_column(Text, default="")              # the owner's reference notes
    step: Mapped[str] = mapped_column(String(20), default="setup")    # setup | paste | shots
    channel_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Migration 0031: the shared acting bible version this project uses (changed only by the owner's click).
    acting_bible_text_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Migration 0036 (M4d): the project's one optional voice track ({key, name, size, sha256, type, added_at, seconds}); used
    # only by Build full video (M10a), never as a generation reference. A new upload keeps the old one in the history.
    voice_track: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    voice_track_history: Mapped[list | None] = mapped_column(JSON, default=list)


class FromVideoShot(Timestamps, Base):
    """One shot. The prompt texts are ChatGPT's, stored exactly as pasted; a later paste replaces them and the old text
    goes to `history`. `status` becomes "approved" ONLY through the owner's Approve click (M4b), which also stores a snapshot."""
    __tablename__ = "from_video_shots"
    __table_args__ = (UniqueConstraint("project_id", "number", name="uq_from_video_shot_number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    number: Mapped[int] = mapped_column(Integer)
    start_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    speaker: Mapped[str] = mapped_column(Text, default="")
    line: Mapped[str] = mapped_column(Text, default="")
    image_prompt: Mapped[str] = mapped_column(Text, default="")
    video_prompt: Mapped[str] = mapped_column(Text, default="")
    refs: Mapped[list] = mapped_column(JSON, default=list)            # reference names, in order
    extra: Mapped[dict] = mapped_column(JSON, default=dict)           # other labelled details from ChatGPT, verbatim
    status: Mapped[str] = mapped_column(String(20), default="todo")   # todo | image_ready | clip_ready | approved | redo
    image: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # {key, name, size, sha256, type, added_at}
    clip: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    files_history: Mapped[list] = mapped_column(JSON, default=list)   # replaced files (still stored)
    notes: Mapped[str] = mapped_column(Text, default="")              # the owner's own notes
    history: Mapped[list] = mapped_column(JSON, default=list)         # [{paste_id, at, old: {field: text}}]
    paste_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str] = mapped_column(String(200), default="")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The acting breakdown (migration 0029): ChatGPT's text, verbatim, optional; replaced text goes to `history` like the prompts.
    audio_moment: Mapped[str] = mapped_column(Text, default="")
    acting_table: Mapped[str] = mapped_column(Text, default="")
    start_expression: Mapped[str] = mapped_column(Text, default="")
    primary_action: Mapped[str] = mapped_column(Text, default="")
    secondary_action: Mapped[str] = mapped_column(Text, default="")
    listener_reaction: Mapped[str] = mapped_column(Text, default="")
    # Migration 0036 (M4d): the frame this shot starts from (its start picture). `image` above is the pre-0036 copy, kept
    # unchanged and no longer written once the shot has a frame.
    frame_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)


class FromVideoRef(Timestamps, Base):
    """A character or set picture the shots refer to by name (the project's own file, never a frame of someone's video)."""
    __tablename__ = "from_video_refs"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20), default="character")  # character | set
    picture: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    files_history: Mapped[list] = mapped_column(JSON, default=list)
    position: Mapped[int] = mapped_column(Integer, default=0)            # upload order
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Characters (migration 0028): what identifies a character (headwear, torso colour, accessories), its lock (changing a
    # locked character needs "Unlock to change"), and its voice: {"source": "upload", ...file} or {"source": "library", id,
    # label, gender, description}. Replaced voices stay in voice_history.
    description: Mapped[str] = mapped_column(Text, default="")
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voice: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    voice_history: Mapped[list | None] = mapped_column(JSON, default=list)
    # From ChatGPT's Step 1 answer (migration 0029), verbatim: role, headwear, accessories, torso colour and the
    # character-sheet (or master-room) prompt. A later Step 1 paste updates them; the old texts go to text_history.
    role: Mapped[str] = mapped_column(Text, default="")
    headwear: Mapped[str] = mapped_column(Text, default="")
    accessories: Mapped[str] = mapped_column(Text, default="")
    torso_colour: Mapped[str] = mapped_column(Text, default="")
    sheet_prompt: Mapped[str] = mapped_column(Text, default="")
    text_history: Mapped[list | None] = mapped_column(JSON, default=list)
    # The shared library (migration 0030): this project's reference points to ONE library version, which holds the
    # picture, identity texts and voice. The identity columns above are the pre-0030 copy, kept unchanged and no longer
    # written; `role` and `name` stay here because they belong to this project.
    library_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)


class LibraryItem(Base):
    """A character or set in the shared library (migration 0030): one global identity used by any number of projects."""
    __tablename__ = "library_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    gid: Mapped[str] = mapped_column(String(20), unique=True)            # e.g. chr_7f3a91c2 / set_0b12aa4e
    kind: Mapped[str] = mapped_column(String(20), default="character")   # character | set
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LibraryVersion(Base):
    """One version of a library character or set. A locked version never changes (no route writes to it); a change
    makes a new draft. Texts are stored exactly as given."""
    __tablename__ = "library_versions"
    __table_args__ = (UniqueConstraint("item_id", "number", name="uq_library_version_number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(Integer, index=True)
    number: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(10), default="draft")     # draft | locked
    description: Mapped[str] = mapped_column(Text, default="")
    headwear: Mapped[str] = mapped_column(Text, default="")
    accessories: Mapped[str] = mapped_column(Text, default="")
    torso_colour: Mapped[str] = mapped_column(Text, default="")
    sheet_prompt: Mapped[str] = mapped_column(Text, default="")
    set_notes: Mapped[str] = mapped_column(Text, default="")             # sets: furniture, layout, lighting, continuity
    picture: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    files_history: Mapped[list | None] = mapped_column(JSON, default=list)
    voice: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    voice_history: Mapped[list | None] = mapped_column(JSON, default=list)
    text_history: Mapped[list | None] = mapped_column(JSON, default=list)  # edits made while it was a draft
    source: Mapped[str] = mapped_column(String(40), default="typed")     # typed | step1 paste | copied from version N | moved from project
    source_paste_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LibraryAngle(Base):
    """An angle picture (front, three-quarter, side, back…) of one library version; frozen with it when it is locked."""
    __tablename__ = "library_angles"
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(Integer, index=True)
    label: Mapped[str] = mapped_column(String(60), default="")
    picture: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# Locked library versions and their angle pictures are refused by the database itself (section 6a of the plan).
from . import immutability as _immutability  # noqa: E402
_immutability.attach(LibraryVersion.__table__, LibraryAngle.__table__)


class FromVideoText(Base):
    """A project text (style lock, acting bible, rules, speakers table) or the studio-wide opening template
    (project_id NULL). Every save is a new row; the newest row is the current text, the older ones are its history.
    Stored exactly as given: the studio never edits or paraphrases these texts."""
    __tablename__ = "from_video_texts"
    __table_args__ = (Index("ix_from_video_texts_project_kind", "project_id", "kind"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kind: Mapped[str] = mapped_column(String(30))
    text: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(30), default="typed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    # Migration 0031: set only by the owner's "Approve this version" click (the shared acting bible).
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FromVideoPaste(Base):
    """Every paste, verbatim and never edited."""
    __tablename__ = "from_video_pastes"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    text: Mapped[str] = mapped_column(Text, default="")
    sha256: Mapped[str] = mapped_column(String(64), default="")
    result: Mapped[dict] = mapped_column(JSON, default=dict)          # {added, updated, unchanged, flags}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


# ---------------------------------------------------------------- M4b: traceability and the production snapshot
class FromVideoPromptVersion(Base):
    """Migration 0032. Every text a shot's image or video prompt has had, numbered per shot and kind (1, 2, …), exactly as
    pasted, with its sha256 and the paste it came from (NULL when that is not known, e.g. version 1 before a later change)."""
    __tablename__ = "from_video_prompt_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    shot_id: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(10))                       # image | video
    number: Mapped[int] = mapped_column(Integer, default=1)
    text: Mapped[str] = mapped_column(Text, default="")
    sha256: Mapped[str] = mapped_column(String(64), default="")
    paste_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class FromVideoCopy(Base):
    """Migration 0032. One row per Copy press of a prompt: which version was copied, and when."""
    __tablename__ = "from_video_copies"
    id: Mapped[int] = mapped_column(primary_key=True)
    shot_id: Mapped[int] = mapped_column(Integer, index=True)
    prompt_version_id: Mapped[int] = mapped_column(Integer)
    copied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class FromVideoUpload(Base):
    """Migration 0033. Each picture or clip added to a shot (an attempt), and what it was made from at upload time: the
    newest copied prompt version, the picture a clip was animated from, the character and set versions the shot pointed to,
    the style lock and prefix versions. Files uploaded before M4b are copied in with recorded = False ("not recorded")."""
    __tablename__ = "from_video_uploads"
    id: Mapped[int] = mapped_column(primary_key=True)
    shot_id: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(10))                       # picture | clip
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    file: Mapped[dict] = mapped_column(JSON, default=dict)              # {key, name, size, sha256, type, added_at}
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recorded: Mapped[bool] = mapped_column(Boolean, default=True)
    prompt_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    picture_upload_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    character_version_ids: Mapped[list] = mapped_column(JSON, default=list)
    set_version_ids: Mapped[list] = mapped_column(JSON, default=list)
    style_lock_text_id: Mapped[int | None] = mapped_column(Integer, nullable=True)   # NULL: the studio style lock setting
    prefix_text_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    frame_id: Mapped[int | None] = mapped_column(Integer, nullable=True)   # 0036: the frame a picture went into / a clip started from


class FromVideoSnapshot(Base):
    """Migration 0034. The production snapshot, made only by the owner's Approve click when the shot has a picture and a
    clip. It never changes: there is no route to change it, and the database refuses UPDATE and DELETE (immutability.py).
    `frozen` keeps a copy of every text with its sha256: [{what, label, name, version, field, text, sha256}]."""
    __tablename__ = "from_video_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    shot_id: Mapped[int] = mapped_column(Integer, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_by: Mapped[str] = mapped_column(String(200), default="")
    style_lock_text_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    acting_bible_text_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rules_text_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    character_version_ids: Mapped[list] = mapped_column(JSON, default=list)
    set_version_ids: Mapped[list] = mapped_column(JSON, default=list)
    image_prompt_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    video_prompt_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    picture_upload_id: Mapped[int] = mapped_column(Integer)
    clip_upload_id: Mapped[int] = mapped_column(Integer)
    frozen: Mapped[list] = mapped_column(JSON, default=list)


_immutability.attach_snapshots(FromVideoSnapshot.__table__)


# ---------------------------------------------------------------- M4c: the reference pack (TEST ONLY, private)
class FromVideoReference(Base):
    """Migration 0035. One per project: the private reference video (stored under private/, test only), its read-out, the
    extracted audio and its waveform peaks (computed once, locally), the pasted transcript (word for word, with history), and
    the automatic shot-cut list (ffmpeg scene detection; analysis only). Never a production asset (from_video_reference.py)."""
    __tablename__ = "from_video_reference"
    __table_args__ = (UniqueConstraint("project_id", name="uq_from_video_reference_project"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer)
    video: Mapped[dict | None] = mapped_column(JSON, nullable=True)       # {key, name, size, sha256, type, added_at}
    audio: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    duration_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    peaks: Mapped[dict | None] = mapped_column(JSON, nullable=True)       # {per_second, values: [0..100]}
    cuts: Mapped[dict | None] = mapped_column(JSON, nullable=True)        # {threshold, times: [s], made_at}
    transcript: Mapped[str] = mapped_column(Text, default="")
    transcript_source: Mapped[str] = mapped_column(String(30), default="")
    transcript_history: Mapped[list] = mapped_column(JSON, default=list)  # earlier transcripts [{text, source, at}]
    files_history: Mapped[list] = mapped_column(JSON, default=list)       # replaced videos and audio (still stored)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class FromVideoContactSheet(Base):
    """Migration 0035. A numbered contact sheet of the reference video (one frame per second, left to right, top to bottom),
    with its time range. Analysis only: for ChatGPT, never for Flow, WaveSpeed or Grok. Made again = the old ones archived."""
    __tablename__ = "from_video_contact_sheets"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference_id: Mapped[int] = mapped_column(Integer, index=True)
    number: Mapped[int] = mapped_column(Integer, default=1)
    start_s: Mapped[float] = mapped_column(Float, default=0.0)
    end_s: Mapped[float] = mapped_column(Float, default=0.0)
    file: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------- M4d: frames (named master pictures)
class FromVideoFrame(Base):
    """Migration 0036. A named master picture ("FRAME_01 Wide office") that shots link to as their start picture. A draft
    can be renamed and its picture replaced; the owner's "Approve this frame" click locks it, and a locked frame never
    changes: no route writes to it and the database refuses UPDATE and DELETE of it (immutability.py)."""
    __tablename__ = "from_video_frames"
    __table_args__ = (UniqueConstraint("project_id", "number", name="uq_from_video_frame_number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    number: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(10), default="draft")       # draft | locked
    prompt_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    picture: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    files_history: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[str] = mapped_column(String(200), default="")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


_immutability.attach_frames(FromVideoFrame.__table__)


# ---------------------------------------------------------------- M10a: Build full video (assemblies)
class FromVideoAssembly(Base):
    """Migration 0037. One "Build full video" run: the job, its status, the new file (a new key every time, never
    overwritten) and its provenance: each piece in shot order (shot number, snapshot id, clip upload id, clip sha256, the
    length used and the clip's own length) and the voice track used (file, name, sha256, length) or none."""
    __tablename__ = "from_video_assemblies"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, index=True)
    number: Mapped[int] = mapped_column(Integer, default=1)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")      # queued | building | done | failed
    error: Mapped[str] = mapped_column(Text, default="")
    file: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    duration_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    pieces: Mapped[list] = mapped_column(JSON, default=list)
    audio: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
