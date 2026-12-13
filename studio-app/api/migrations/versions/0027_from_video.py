"""Voiced Skit "From video": projects, shots, references and pastes (docs/voiced-from-video-plan-v2.md)

Revision ID: 0027
Revises: 0022
Additive: four new tables. Nothing existing changes.
Chains on 0022 (owner decision 2026-12-13, Gate 0 option B). The numbers 0023-0026 are left free on purpose: the
unmerged branch feat/ai-shots-dashboard uses them. If that branch ever merges, its migrations must be renumbered after the
newest migration at that time (tests/test_migrations.py fails on two heads); this file does not change.
"""
from alembic import op
import sqlalchemy as sa

revision = "0027"
down_revision = "0022"
branch_labels = None
depends_on = None


def _times():
    return (sa.Column("created_at", sa.DateTime(timezone=True), nullable=True), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))


def upgrade() -> None:
    op.create_table(
        "from_video_projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("step", sa.String(20), nullable=False, server_default="setup"),
        sa.Column("channel_id", sa.Integer(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        *_times())
    op.create_table(
        "from_video_shots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("start_s", sa.Float(), nullable=True),
        sa.Column("end_s", sa.Float(), nullable=True),
        sa.Column("seconds", sa.Float(), nullable=True),
        sa.Column("speaker", sa.Text(), nullable=False, server_default=""),
        sa.Column("line", sa.Text(), nullable=False, server_default=""),
        sa.Column("image_prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("video_prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("refs", sa.JSON(), nullable=False),
        sa.Column("extra", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="todo"),
        sa.Column("image", sa.JSON(), nullable=True),
        sa.Column("clip", sa.JSON(), nullable=True),
        sa.Column("files_history", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("paste_id", sa.Integer(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.String(200), nullable=False, server_default=""),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        *_times(),
        sa.UniqueConstraint("project_id", "number", name="uq_from_video_shot_number"))
    op.create_index("ix_from_video_shots_project_id", "from_video_shots", ["project_id"])
    op.create_table(
        "from_video_refs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False, server_default="character"),
        sa.Column("picture", sa.JSON(), nullable=True),
        sa.Column("files_history", sa.JSON(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        *_times())
    op.create_index("ix_from_video_refs_project_id", "from_video_refs", ["project_id"])
    op.create_table(
        "from_video_pastes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        sa.Column("sha256", sa.String(64), nullable=False, server_default=""),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_from_video_pastes_project_id", "from_video_pastes", ["project_id"])


def downgrade() -> None:
    op.drop_table("from_video_pastes")
    op.drop_table("from_video_refs")
    op.drop_table("from_video_shots")
    op.drop_table("from_video_projects")
