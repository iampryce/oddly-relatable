"""Kit studio: projects, their numbered story versions and their renders

Revision ID: 0021
Revises: 0020
Additive: three new tables.
"""
from alembic import op
import sqlalchemy as sa

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def _times():
    return (sa.Column("created_at", sa.DateTime(timezone=True), nullable=True), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))


def upgrade() -> None:
    op.create_table(
        "kit_projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False, server_default=""),
        sa.Column("idea", sa.Text(), nullable=False, server_default=""),
        sa.Column("channel_id", sa.Integer(), nullable=True),
        sa.Column("set_name", sa.String(60), nullable=False, server_default="plain"),
        sa.Column("formats", sa.JSON(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_times())
    op.create_table(
        "kit_story_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("n", sa.Integer(), nullable=False),
        sa.Column("story", sa.JSON(), nullable=False),
        sa.Column("author", sa.String(10), nullable=False, server_default="user"),
        sa.Column("note", sa.String(400), nullable=False, server_default=""),
        *_times(),
        sa.UniqueConstraint("project_id", "n", name="uq_kit_story_version"))
    op.create_index("ix_kit_story_versions_project_id", "kit_story_versions", ["project_id"])
    op.create_table(
        "kit_render_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("story_version", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("format", sa.String(20), nullable=False),
        sa.Column("scope", sa.JSON(), nullable=True),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("artifact_key", sa.String(500), nullable=False, server_default=""),
        sa.Column("build_seconds", sa.Float(), nullable=True),
        *_times())
    op.create_index("ix_kit_render_jobs_project_id", "kit_render_jobs", ["project_id"])


def downgrade() -> None:
    op.drop_table("kit_render_jobs")
    op.drop_table("kit_story_versions")
    op.drop_table("kit_projects")
