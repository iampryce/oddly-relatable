"""Voiced Skit "From video" characters (docs/dashboard-flow-style-plan.md milestone 3): what identifies a character, its
lock and its voice

Revision ID: 0028
Revises: 0027
Additive: four columns on from_video_refs. Nothing existing changes; existing references start unlocked with no voice.
"""
from alembic import op
import sqlalchemy as sa

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("from_video_refs") as b:
        b.add_column(sa.Column("description", sa.Text(), nullable=False, server_default=""))
        b.add_column(sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column("voice", sa.JSON(), nullable=True))
        b.add_column(sa.Column("voice_history", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("from_video_refs") as b:
        b.drop_column("voice_history")
        b.drop_column("voice")
        b.drop_column("locked_at")
        b.drop_column("description")
