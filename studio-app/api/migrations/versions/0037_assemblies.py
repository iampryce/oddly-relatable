"""Build full video (M10a of docs/production-dashboard-plan.md)

Revision ID: 0037
Revises: 0036
Additive: one new table, from_video_assemblies (project id, number, job id, status, error, file, duration, the pieces in
shot order with their provenance, the voice track used or none, created_by, created_at, finished_at). No data is copied
in. The downgrade drops the table only (the built files stay in storage).
"""
from alembic import op
import sqlalchemy as sa

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "from_video_assemblies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error", sa.Text(), nullable=False),
        sa.Column("file", sa.JSON(), nullable=True),
        sa.Column("duration_s", sa.Float(), nullable=True),
        sa.Column("pieces", sa.JSON(), nullable=False),
        sa.Column("audio", sa.JSON(), nullable=True),
        sa.Column("created_by", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_from_video_assemblies_project_id", "from_video_assemblies", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_from_video_assemblies_project_id", table_name="from_video_assemblies")
    op.drop_table("from_video_assemblies")
