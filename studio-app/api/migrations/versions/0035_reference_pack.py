"""Reference pack (M4c of docs/production-dashboard-plan.md)

Revision ID: 0035
Revises: 0034
Additive: two new tables, created in this order: from_video_reference (one per project: the private reference video, its
read-out, extracted audio, waveform peaks, the automatic shot-cut list, the pasted transcript and its history), then
from_video_contact_sheets (reference id, number, start and end time, file, archived), which points to it. No data is
copied in. The downgrade drops the contact sheets first, then the reference table. Reference files are TEST ONLY and
private: stored under private/, never a production asset.
"""
from alembic import op
import sqlalchemy as sa

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "from_video_reference",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("video", sa.JSON(), nullable=True),
        sa.Column("audio", sa.JSON(), nullable=True),
        sa.Column("duration_s", sa.Float(), nullable=True),
        sa.Column("fps", sa.Float(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("peaks", sa.JSON(), nullable=True),
        sa.Column("cuts", sa.JSON(), nullable=True),
        sa.Column("transcript", sa.Text(), nullable=False),
        sa.Column("transcript_source", sa.String(30), nullable=False),
        sa.Column("transcript_history", sa.JSON(), nullable=False),
        sa.Column("files_history", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", name="uq_from_video_reference_project"),
    )
    op.create_table(
        "from_video_contact_sheets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("start_s", sa.Float(), nullable=False),
        sa.Column("end_s", sa.Float(), nullable=False),
        sa.Column("file", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_from_video_contact_sheets_reference_id", "from_video_contact_sheets", ["reference_id"])


def downgrade() -> None:
    op.drop_index("ix_from_video_contact_sheets_reference_id", table_name="from_video_contact_sheets")
    op.drop_table("from_video_contact_sheets")
    op.drop_table("from_video_reference")
