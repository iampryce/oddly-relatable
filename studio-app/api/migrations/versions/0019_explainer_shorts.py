"""Explainer Shorts (code engine): shorts, saved characters, the music library and music usage

Revision ID: 0019
Revises: 0018
Additive: four new tables, nothing existing changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def _ts():
    return [sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)]


def upgrade() -> None:
    op.create_table(
        "explainer_shorts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False, server_default=""),
        sa.Column("idea", sa.Text(), nullable=False, server_default=""),
        sa.Column("prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("story", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="idea"),
        sa.Column("render_job_id", sa.Integer(), nullable=True),
        sa.Column("render_key", sa.String(500), nullable=False, server_default=""),
        sa.Column("render_story_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column("music_track_id", sa.Integer(), nullable=True),
        sa.Column("music_offset", sa.Float(), nullable=False, server_default="0"),
        sa.Column("final_job_id", sa.Integer(), nullable=True),
        sa.Column("final_key", sa.String(500), nullable=False, server_default=""),
        sa.Column("thumbnail_key", sa.String(500), nullable=False, server_default=""),
        sa.Column("caption", sa.Text(), nullable=False, server_default=""),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_ts())
    op.create_table(
        "saved_characters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("spec", sa.JSON(), nullable=False),
        *_ts())
    op.create_table(
        "music_tracks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("artist", sa.String(200), nullable=False, server_default=""),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("licence_url", sa.String(1000), nullable=False),
        sa.Column("platforms", sa.JSON(), nullable=False),
        sa.Column("moods", sa.JSON(), nullable=False),
        sa.Column("content_id", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("claimed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("file_name", sa.String(300), nullable=False, server_default=""),
        sa.Column("duration", sa.Float(), nullable=False, server_default="0"),
        sa.Column("loudness", sa.JSON(), nullable=False),
        sa.Column("waveform", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_ts())
    op.create_table(
        "music_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("short_id", sa.Integer(), nullable=False),
        sa.Column("offset", sa.Float(), nullable=False, server_default="0"),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("platform_ids", sa.JSON(), nullable=False))
    op.create_index("ix_music_usage_used_at", "music_usage", ["used_at"])


def downgrade() -> None:
    op.drop_index("ix_music_usage_used_at", "music_usage")
    for t in ("music_usage", "music_tracks", "saved_characters", "explainer_shorts"):
        op.drop_table(t)
