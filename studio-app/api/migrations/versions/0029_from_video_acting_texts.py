"""Voiced Skit "From video": the acting breakdown per shot, Step 1 character texts, and the project texts with history

Revision ID: 0029
Revises: 0028
Additive: six text columns on from_video_shots, six columns on from_video_refs, and a new table from_video_texts (every
save of the style lock, acting bible, rules, speakers table or opening template is a new row: the history). Nothing
existing changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

ACTING = ("audio_moment", "acting_table", "start_expression", "primary_action", "secondary_action", "listener_reaction")
STEP1 = ("role", "headwear", "accessories", "torso_colour", "sheet_prompt")


def upgrade() -> None:
    with op.batch_alter_table("from_video_shots") as b:
        for c in ACTING:
            b.add_column(sa.Column(c, sa.Text(), nullable=False, server_default=""))
    with op.batch_alter_table("from_video_refs") as b:
        for c in STEP1:
            b.add_column(sa.Column(c, sa.Text(), nullable=False, server_default=""))
        b.add_column(sa.Column("text_history", sa.JSON(), nullable=True))
    op.create_table(
        "from_video_texts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), nullable=True),       # NULL: the studio-wide text (the opening template)
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        sa.Column("source", sa.String(30), nullable=False, server_default="typed"),   # typed | step1 paste
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_from_video_texts_project_kind", "from_video_texts", ["project_id", "kind"])


def downgrade() -> None:
    op.drop_index("ix_from_video_texts_project_kind", table_name="from_video_texts")
    op.drop_table("from_video_texts")
    with op.batch_alter_table("from_video_refs") as b:
        b.drop_column("text_history")
        for c in reversed(STEP1):
            b.drop_column(c)
    with op.batch_alter_table("from_video_shots") as b:
        for c in reversed(ACTING):
            b.drop_column(c)
