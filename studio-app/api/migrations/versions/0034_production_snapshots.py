"""Production snapshots (M4b of docs/production-dashboard-plan.md)

Revision ID: 0034
Revises: 0033
Additive: one new table, from_video_snapshots (shot id, created_at, who clicked, the ids of the style lock, acting bible and
rules texts, character and set versions, image and video prompt versions, the approved picture upload and clip upload, and
a frozen copy of every text with its sha256). No data is copied in: a snapshot is made only by the owner's Approve click.
Last, the immutability triggers (section 6a, checks 1 and 2): the database refuses every UPDATE and DELETE of a snapshot,
on PostgreSQL and SQLite. The downgrade drops the triggers first, then the table.
"""
from alembic import op
import sqlalchemy as sa

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

# A copy of oddstudio/immutability.py's snapshot triggers as text, so this migration never changes with the code.
SNAPSHOT = "A production snapshot never changes."

SQLITE = [
    f"""CREATE TRIGGER from_video_snapshots_no_update BEFORE UPDATE ON from_video_snapshots
        BEGIN SELECT RAISE(ABORT, '{SNAPSHOT}'); END""",
    f"""CREATE TRIGGER from_video_snapshots_no_delete BEFORE DELETE ON from_video_snapshots
        BEGIN SELECT RAISE(ABORT, '{SNAPSHOT}'); END""",
]

POSTGRES = [
    f"""CREATE OR REPLACE FUNCTION from_video_snapshots_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION '{SNAPSHOT}' USING ERRCODE = 'restrict_violation';
        END $$""",
    """CREATE TRIGGER from_video_snapshots_guard BEFORE UPDATE OR DELETE ON from_video_snapshots
        FOR EACH ROW EXECUTE FUNCTION from_video_snapshots_guard()""",
]

DROP_SQLITE = ["DROP TRIGGER IF EXISTS from_video_snapshots_no_delete", "DROP TRIGGER IF EXISTS from_video_snapshots_no_update"]
DROP_POSTGRES = ["DROP TRIGGER IF EXISTS from_video_snapshots_guard ON from_video_snapshots",
                 "DROP FUNCTION IF EXISTS from_video_snapshots_guard()"]


def upgrade() -> None:
    op.create_table(
        "from_video_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shot_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(200), nullable=False),
        sa.Column("style_lock_text_id", sa.Integer(), nullable=True),
        sa.Column("acting_bible_text_id", sa.Integer(), nullable=True),
        sa.Column("rules_text_id", sa.Integer(), nullable=True),
        sa.Column("character_version_ids", sa.JSON(), nullable=False),
        sa.Column("set_version_ids", sa.JSON(), nullable=False),
        sa.Column("image_prompt_version_id", sa.Integer(), nullable=True),
        sa.Column("video_prompt_version_id", sa.Integer(), nullable=True),
        sa.Column("picture_upload_id", sa.Integer(), nullable=False),
        sa.Column("clip_upload_id", sa.Integer(), nullable=False),
        sa.Column("frozen", sa.JSON(), nullable=False),
    )
    op.create_index("ix_from_video_snapshots_shot_id", "from_video_snapshots", ["shot_id"])
    for sql in (POSTGRES if op.get_bind().dialect.name == "postgresql" else SQLITE):
        op.execute(sql)


def downgrade() -> None:
    for sql in (DROP_POSTGRES if op.get_bind().dialect.name == "postgresql" else DROP_SQLITE):
        op.execute(sql)
    op.drop_index("ix_from_video_snapshots_shot_id", table_name="from_video_snapshots")
    op.drop_table("from_video_snapshots")
