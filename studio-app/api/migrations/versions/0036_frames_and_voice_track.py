"""Frames and the project voice track (M4d of docs/production-dashboard-plan.md)

Revision ID: 0036
Revises: 0035
Additive: one new table, from_video_frames (project id, number, name, status draft or locked, prompt version id, picture,
files_history, created_at, locked_at, locked_by, archived_at), and new columns: from_video_shots.frame_id,
from_video_uploads.frame_id, from_video_projects.voice_track and voice_track_history. The database refuses UPDATE and
DELETE of a locked frame (triggers by dialect; the same SQL as oddstudio/immutability.py, kept here as its own copy).
Data: each shot that has a picture gets its own DRAFT frame ("Shot NN picture", the same stored file: the bytes are not
copied) and is linked to it; the picture upload rows of that file record the frame. Nothing is approved or locked. The
shot's own picture column is kept unchanged, so a downgrade loses nothing: it drops the triggers first, then the columns,
then the table.
"""
import json
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

LOCKED_FRAME = "An approved frame never changes. Pick another frame or make a new one."

SQLITE = [
    f"""CREATE TRIGGER from_video_frames_no_update_locked BEFORE UPDATE ON from_video_frames
        WHEN OLD.status = 'locked' BEGIN SELECT RAISE(ABORT, '{LOCKED_FRAME}'); END""",
    f"""CREATE TRIGGER from_video_frames_no_delete_locked BEFORE DELETE ON from_video_frames
        WHEN OLD.status = 'locked' BEGIN SELECT RAISE(ABORT, '{LOCKED_FRAME}'); END""",
]
POSTGRES = [
    f"""CREATE OR REPLACE FUNCTION from_video_frames_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF OLD.status = 'locked' THEN
            RAISE EXCEPTION '{LOCKED_FRAME}' USING ERRCODE = 'restrict_violation';
          END IF;
          IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
          RETURN NEW;
        END $$""",
    """CREATE TRIGGER from_video_frames_guard BEFORE UPDATE OR DELETE ON from_video_frames
        FOR EACH ROW EXECUTE FUNCTION from_video_frames_guard()""",
]
DROP_SQLITE = ["DROP TRIGGER IF EXISTS from_video_frames_no_delete_locked", "DROP TRIGGER IF EXISTS from_video_frames_no_update_locked"]
DROP_POSTGRES = ["DROP TRIGGER IF EXISTS from_video_frames_guard ON from_video_frames", "DROP FUNCTION IF EXISTS from_video_frames_guard()"]


def _json(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return None
    return v


def upgrade() -> None:
    op.create_table(
        "from_video_frames",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("prompt_version_id", sa.Integer(), nullable=True),
        sa.Column("picture", sa.JSON(), nullable=True),
        sa.Column("files_history", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(200), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("project_id", "number", name="uq_from_video_frame_number"),
    )
    op.create_index("ix_from_video_frames_project_id", "from_video_frames", ["project_id"])
    with op.batch_alter_table("from_video_shots") as b:
        b.add_column(sa.Column("frame_id", sa.Integer(), nullable=True))
    op.create_index("ix_from_video_shots_frame_id", "from_video_shots", ["frame_id"])
    with op.batch_alter_table("from_video_uploads") as b:
        b.add_column(sa.Column("frame_id", sa.Integer(), nullable=True))
    with op.batch_alter_table("from_video_projects") as b:
        b.add_column(sa.Column("voice_track", sa.JSON(), nullable=True))
        b.add_column(sa.Column("voice_track_history", sa.JSON(), nullable=True))
    bind = op.get_bind()
    for sql in (POSTGRES if bind.dialect.name == "postgresql" else SQLITE):
        op.execute(sql)

    # Data: each shot with a picture -> its own draft frame (same file), linked. Nothing approved, nothing guessed.
    md = sa.MetaData()
    shots = sa.Table("from_video_shots", md, autoload_with=bind)
    frames = sa.Table("from_video_frames", md, autoload_with=bind)
    versions = sa.Table("from_video_prompt_versions", md, autoload_with=bind)
    uploads = sa.Table("from_video_uploads", md, autoload_with=bind)
    at = datetime.now(timezone.utc)
    rows = bind.execute(sa.select(shots.c.id, shots.c.project_id, shots.c.number, shots.c.image)
                        .order_by(shots.c.project_id, shots.c.number)).all()
    numbers: dict[int, int] = {}
    for sid, pid, n, image in rows:
        image = _json(image)
        if not image or not image.get("key"):
            continue
        numbers[pid] = numbers.get(pid, 0) + 1
        pv = bind.execute(sa.select(versions.c.id).where(versions.c.shot_id == sid, versions.c.kind == "image")
                          .order_by(versions.c.number.desc()).limit(1)).scalar()
        fid = bind.execute(frames.insert().values(project_id=pid, number=numbers[pid], name=f"Shot {n:02d} picture", status="draft",
                                                  prompt_version_id=pv, picture=image, files_history=[], created_at=at,
                                                  locked_by="").returning(frames.c.id)).scalar()
        bind.execute(shots.update().where(shots.c.id == sid).values(frame_id=fid))
        for uid, f in bind.execute(sa.select(uploads.c.id, uploads.c.file).where(uploads.c.shot_id == sid,
                                                                                 uploads.c.kind == "picture")).all():
            if (_json(f) or {}).get("key") == image["key"]:
                bind.execute(uploads.update().where(uploads.c.id == uid).values(frame_id=fid))


def downgrade() -> None:
    bind = op.get_bind()
    for sql in (DROP_POSTGRES if bind.dialect.name == "postgresql" else DROP_SQLITE):
        op.execute(sql)
    with op.batch_alter_table("from_video_projects") as b:
        b.drop_column("voice_track_history")
        b.drop_column("voice_track")
    with op.batch_alter_table("from_video_uploads") as b:
        b.drop_column("frame_id")
    op.drop_index("ix_from_video_shots_frame_id", table_name="from_video_shots")
    with op.batch_alter_table("from_video_shots") as b:
        b.drop_column("frame_id")
    op.drop_index("ix_from_video_frames_project_id", table_name="from_video_frames")
    op.drop_table("from_video_frames")
