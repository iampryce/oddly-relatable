"""content formats: what kind of video each project is

Revision ID: 0040
Revises: 0039
"""
from alembic import op
import sqlalchemy as sa


revision = '0040'
down_revision = '0039'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing projects were all made from real footage, so they become documentaries.
    op.add_column('story_projects', sa.Column('content_format', sa.String(length=32), nullable=False, server_default='documentary'))
    op.add_column('story_projects', sa.Column('channel', sa.String(length=80), nullable=False, server_default=''))
    op.add_column('story_projects', sa.Column('target_seconds', sa.Integer(), nullable=True))
    op.add_column('story_projects', sa.Column('aspect', sa.String(length=8), nullable=False, server_default='9:16'))


def downgrade() -> None:
    for name in ('aspect', 'target_seconds', 'channel', 'content_format'):
        op.drop_column('story_projects', name)
