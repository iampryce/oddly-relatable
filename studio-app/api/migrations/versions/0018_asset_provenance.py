"""provenance and parent link on character assets (imported local generations); no pose dimension

Revision ID: 0018
Revises: 0017
Additive: two nullable columns on character_assets. provenance: NULL = made by the studio itself; an imported image
keeps its manifest here (generator, prompt, references with sha256, original file, import date). parent_asset_id: a
plain id (no foreign key, so the column drops cleanly on SQLite), e.g. a mask belongs to its pose. Renumbered from the
unmerged 0016 of backup/asset-import-pr1, without its four pose-dimension columns (owner, 2026-11-29).
"""
from alembic import op
import sqlalchemy as sa

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("character_assets", sa.Column("provenance", sa.JSON(), nullable=True))
    op.add_column("character_assets", sa.Column("parent_asset_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    for col in ("parent_asset_id", "provenance"):
        op.drop_column("character_assets", col)
