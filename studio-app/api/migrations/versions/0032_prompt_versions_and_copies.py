"""Prompt versions and Copy presses (M4b of docs/production-dashboard-plan.md)

Revision ID: 0032
Revises: 0031
Additive: two new tables. from_video_prompt_versions (shot id, kind image or video, number, text, sha256, paste id) and
from_video_copies (shot id, prompt version id, copied_at: one row per Copy press). Data: every shot's prompts are COPIED in
as versions, oldest first, from the shot's history (the text before each change) and its current text. The paste that
brought a version is recorded only where the history says it; otherwise it is left empty (nothing is guessed). The shots
are not changed, so a downgrade (which drops the two tables) loses nothing that existed before.
"""
import hashlib
import json
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

FIELDS = (("image", "image_prompt"), ("video", "video_prompt"))


def _json(v, empty):
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return empty
    return v if v is not None else empty


def versions_from(current: str, history: list, paste_id, field: str) -> list[tuple[str, int | None]]:
    """(text, paste id) for each version of one prompt, oldest first, read from the shot's history."""
    changes = [h for h in history if isinstance(h, dict) and field in (h.get("old") or {})]
    if not changes:
        return [(current or "", paste_id if not history else None)]
    seq = [(changes[0]["old"][field] or "", None)]
    for i in range(1, len(changes)):
        seq.append((changes[i]["old"][field] or "", changes[i - 1].get("paste_id")))
    seq.append((current or "", changes[-1].get("paste_id")))
    return seq


def upgrade() -> None:
    op.create_table(
        "from_video_prompt_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shot_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("paste_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_from_video_prompt_versions_shot_id", "from_video_prompt_versions", ["shot_id"])
    op.create_table(
        "from_video_copies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shot_id", sa.Integer(), nullable=False),
        sa.Column("prompt_version_id", sa.Integer(), nullable=False),
        sa.Column("copied_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_from_video_copies_shot_id", "from_video_copies", ["shot_id"])
    bind = op.get_bind()
    shots = sa.Table("from_video_shots", sa.MetaData(), autoload_with=bind)
    pv = sa.Table("from_video_prompt_versions", sa.MetaData(), autoload_with=bind)
    stamp = datetime.now(timezone.utc)
    rows = bind.execute(sa.select(shots.c.id, shots.c.image_prompt, shots.c.video_prompt, shots.c.history, shots.c.paste_id)
                        .order_by(shots.c.id)).all()
    for sid, image_prompt, video_prompt, history, paste_id in rows:
        history = _json(history, [])
        for kind, field in FIELDS:
            current = image_prompt if field == "image_prompt" else video_prompt
            n, last = 0, None
            for text, pid in versions_from(current, history, paste_id, field):
                if not text or text == last:
                    continue
                n, last = n + 1, text
                bind.execute(pv.insert().values(shot_id=sid, kind=kind, number=n, text=text, paste_id=pid, created_at=stamp,
                                                sha256=hashlib.sha256(text.encode("utf-8")).hexdigest()))


def downgrade() -> None:
    op.drop_index("ix_from_video_copies_shot_id", table_name="from_video_copies")
    op.drop_table("from_video_copies")
    op.drop_index("ix_from_video_prompt_versions_shot_id", table_name="from_video_prompt_versions")
    op.drop_table("from_video_prompt_versions")
