"""AI shots: runs (a shot list, its estimate and approval, the outputs) and their paid steps (keyframes and clips)

Revision ID: 0022
Revises: 0021
Additive: two new tables. Nothing existing changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def _times():
    return (sa.Column("created_at", sa.DateTime(timezone=True), nullable=True), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))


def upgrade() -> None:
    op.create_table(
        "ai_shot_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False, server_default=""),
        sa.Column("shot_list", sa.JSON(), nullable=False),
        sa.Column("list_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column("flags", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("error", sa.Text(), nullable=False, server_default=""),
        sa.Column("estimate", sa.JSON(), nullable=False),
        sa.Column("estimate_usd", sa.Float(), nullable=True),
        sa.Column("approved_usd", sa.Float(), nullable=True),
        sa.Column("approved_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("continued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("preview_key", sa.String(500), nullable=False, server_default=""),
        sa.Column("final_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("export_job_id", sa.Integer(), nullable=True),
        sa.Column("final_key", sa.String(500), nullable=False, server_default=""),
        sa.Column("thumbnail_key", sa.String(500), nullable=False, server_default=""),
        sa.Column("caption", sa.Text(), nullable=False, server_default=""),
        sa.Column("music_track_id", sa.Integer(), nullable=True),
        sa.Column("music_offset", sa.Float(), nullable=False, server_default="0"),
        sa.Column("channel_id", sa.Integer(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_times())
    op.create_table(
        "ai_shot_steps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("shot_id", sa.String(60), nullable=False),
        sa.Column("panel", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("engine", sa.String(60), nullable=False, server_default=""),
        sa.Column("prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("request", sa.JSON(), nullable=False),
        sa.Column("estimated_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("prediction_id", sa.String(100), nullable=False, server_default=""),
        sa.Column("result_url", sa.String(1000), nullable=False, server_default=""),
        sa.Column("storage_key", sa.String(500), nullable=False, server_default=""),
        sa.Column("record_id", sa.String(64), nullable=False, server_default=""),
        sa.Column("error", sa.Text(), nullable=False, server_default=""),
        sa.Column("retry_approved_usd", sa.Float(), nullable=True),
        sa.Column("history", sa.JSON(), nullable=False),
        *_times())
    op.create_index("ix_ai_shot_steps_run_id", "ai_shot_steps", ["run_id"])


def downgrade() -> None:
    op.drop_table("ai_shot_steps")
    op.drop_table("ai_shot_runs")
