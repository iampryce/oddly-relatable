"""search results remember when they were published and how popular their source says they are

Revision ID: 0042
Revises: 0041
"""
from alembic import op
import sqlalchemy as sa


revision = '0042'
down_revision = '0041'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('footage_candidates', sa.Column('published_at', sa.String(length=20), nullable=False, server_default=''))
    op.add_column('footage_candidates', sa.Column('original_date', sa.String(length=20), nullable=False, server_default=''))
    op.add_column('footage_candidates', sa.Column('popularity', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    op.drop_column('footage_candidates', 'popularity')
    op.drop_column('footage_candidates', 'original_date')
    op.drop_column('footage_candidates', 'published_at')
