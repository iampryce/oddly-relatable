"""Shared acting bible pinned per project, and the two locked prompt prefixes (M4a of docs/production-dashboard-plan.md)

Revision ID: 0031
Revises: 0030
Additive: from_video_texts.approved_at (set only by the owner's click), from_video_projects.acting_bible_text_id (the
pinned version). Data: the owner's two prompt prefixes (2026-12-13) are stored as version 1 of the studio-wide texts
image_prefix and video_prefix, word for word. Existing per-project acting-bible rows are not touched (read-only history).
"""
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

# The owner's exact sentences (decision 6, 2026-12-13). Kept here as text so this migration never changes with the code.
PREFIXES = {
    "image_prefix": "One single still frame, one picture only, no panels, no borders, no storyboard.",
    "video_prefix": "Animate the supplied start frame exactly as drawn, keeping every character's design, face, colours and the room unchanged.",
}


def upgrade() -> None:
    with op.batch_alter_table("from_video_texts") as b:
        b.add_column(sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("from_video_projects") as b:
        b.add_column(sa.Column("acting_bible_text_id", sa.Integer(), nullable=True))
    texts = sa.Table("from_video_texts", sa.MetaData(), autoload_with=op.get_bind())
    stamp = datetime.now(timezone.utc)
    for kind, text in PREFIXES.items():
        op.get_bind().execute(texts.insert().values(project_id=None, kind=kind, text=text, source="owner 2026-12-13",
                                                    created_at=stamp))


def downgrade() -> None:
    texts = sa.Table("from_video_texts", sa.MetaData(), autoload_with=op.get_bind())
    op.get_bind().execute(texts.delete().where(texts.c.kind.in_(tuple(PREFIXES))))
    with op.batch_alter_table("from_video_projects") as b:
        b.drop_column("acting_bible_text_id")
    with op.batch_alter_table("from_video_texts") as b:
        b.drop_column("approved_at")
