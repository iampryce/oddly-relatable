"""Publishing packs: a finished project's videos, and per platform its text, cover and approval

Revision ID: 0022
Revises: 0021
Additive: two new tables.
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
        "publish_packs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False, server_default=""),
        sa.Column("source", sa.String(10), nullable=False, server_default="import"),
        sa.Column("videos", sa.JSON(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_times())
    op.create_table(
        "publish_posts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pack_id", sa.Integer(), nullable=False),
        sa.Column("platform", sa.String(30), nullable=False),
        sa.Column("fields", sa.JSON(), nullable=False),
        sa.Column("cover_key", sa.String(500), nullable=False, server_default=""),
        sa.Column("cover_at", sa.Float(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        *_times(),
        sa.UniqueConstraint("pack_id", "platform", name="uq_publish_post"))
    op.create_index("ix_publish_posts_pack_id", "publish_posts", ["pack_id"])


def downgrade() -> None:
    op.drop_table("publish_posts")
    op.drop_table("publish_packs")
