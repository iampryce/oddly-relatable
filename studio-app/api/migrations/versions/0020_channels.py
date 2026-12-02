"""Channels: a profile per studio (name, handles, end-card text, caption style) and the channel a short belongs to

Revision ID: 0020
Revises: 0019
Additive: one new table and one new nullable column.
"""
from alembic import op
import sqlalchemy as sa

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "channels",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("studio_id", sa.String(40), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("youtube", sa.String(300), nullable=False, server_default=""),
        sa.Column("tiktok", sa.String(300), nullable=False, server_default=""),
        sa.Column("facebook", sa.String(300), nullable=False, server_default=""),
        sa.Column("end_card_text", sa.String(200), nullable=False, server_default=""),
        sa.Column("caption_style", sa.String(20), nullable=False, server_default="plain"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_channels_studio_id", "channels", ["studio_id"])
    op.add_column("explainer_shorts", sa.Column("channel_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("explainer_shorts", "channel_id")
    op.drop_index("ix_channels_studio_id", "channels")
    op.drop_table("channels")
