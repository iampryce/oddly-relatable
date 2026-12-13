"""Uploads with what each was made from (M4b of docs/production-dashboard-plan.md)

Revision ID: 0033
Revises: 0032
Additive: one new table, from_video_uploads (shot id, kind picture or clip, attempt number, file, added_at, archived, and
what it was made from: prompt version id, the picture upload id for clips, character version ids, set version ids, style
lock text id, prefix text id; plus `recorded` and a note). Data: every picture and clip already on a shot (the current one
and the replaced ones kept in files_history) is COPIED in as an attempt with recorded = false and the note "made from: not
recorded (uploaded before 2026-12-13)". Nothing is guessed. The shots are not changed; a downgrade drops the table only.
"""
import json
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

NOT_RECORDED = "made from: not recorded (uploaded before 2026-12-13)"


def _json(v, empty):
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return empty
    return v if v is not None else empty


def _when(f: dict, fallback: datetime) -> datetime:
    try:
        d = datetime.fromisoformat(str(f.get("added_at")))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return fallback


def _kind(f: dict, default: str) -> str:
    was = f.get("was") or default
    if was not in ("image", "clip"):
        was = "clip" if str(f.get("type", "")).startswith("video/") else "image"
    return "picture" if was == "image" else "clip"


def upgrade() -> None:
    op.create_table(
        "from_video_uploads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shot_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("file", sa.JSON(), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recorded", sa.Boolean(), nullable=False),
        sa.Column("prompt_version_id", sa.Integer(), nullable=True),
        sa.Column("picture_upload_id", sa.Integer(), nullable=True),
        sa.Column("character_version_ids", sa.JSON(), nullable=False),
        sa.Column("set_version_ids", sa.JSON(), nullable=False),
        sa.Column("style_lock_text_id", sa.Integer(), nullable=True),
        sa.Column("prefix_text_id", sa.Integer(), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
    )
    op.create_index("ix_from_video_uploads_shot_id", "from_video_uploads", ["shot_id"])
    bind = op.get_bind()
    shots = sa.Table("from_video_shots", sa.MetaData(), autoload_with=bind)
    up = sa.Table("from_video_uploads", sa.MetaData(), autoload_with=bind)
    stamp = datetime.now(timezone.utc)
    for sid, image, clip, files_history in bind.execute(
            sa.select(shots.c.id, shots.c.image, shots.c.clip, shots.c.files_history).order_by(shots.c.id)).all():
        files = [(_kind(f, ""), f) for f in _json(files_history, []) if isinstance(f, dict) and f.get("key")]
        for what, cur in (("image", image), ("clip", clip)):
            cur = _json(cur, None)
            if isinstance(cur, dict) and cur.get("key"):
                files.append((_kind({"was": what}, what), cur))
        for kind in ("picture", "clip"):
            mine = sorted((f for k, f in files if k == kind), key=lambda f: _when(f, stamp))
            for attempt, f in enumerate(mine, 1):
                keep = {k: v for k, v in f.items() if k in ("key", "name", "size", "sha256", "type", "added_at")}
                bind.execute(up.insert().values(shot_id=sid, kind=kind, attempt=attempt, file=keep, added_at=_when(f, stamp),
                                                recorded=False, character_version_ids=[], set_version_ids=[],
                                                note=NOT_RECORDED))


def downgrade() -> None:
    op.drop_index("ix_from_video_uploads_shot_id", table_name="from_video_uploads")
    op.drop_table("from_video_uploads")
