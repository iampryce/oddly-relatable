"""story timelines: the video editor's saved state

Revision ID: 0041
Revises: 0040
"""
from alembic import op
import sqlalchemy as sa


revision = '0041'
down_revision = '0040'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('story_timelines',
                    sa.Column('project_id', sa.Integer(), sa.ForeignKey('story_projects.id', ondelete='CASCADE'), primary_key=True),
                    sa.Column('revision', sa.Integer(), nullable=False),
                    sa.Column('data', sa.JSON(), nullable=False),
                    sa.Column('updated_by', sa.String(length=200), nullable=False),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('story_timeline_revisions',
                    sa.Column('id', sa.Integer(), primary_key=True),
                    sa.Column('project_id', sa.Integer(), sa.ForeignKey('story_projects.id', ondelete='CASCADE'), nullable=False),
                    sa.Column('revision', sa.Integer(), nullable=False),
                    sa.Column('data', sa.JSON(), nullable=False),
                    sa.Column('saved_by', sa.String(length=200), nullable=False),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_story_timeline_revisions_project_id', 'story_timeline_revisions', ['project_id'])
    op.add_column('renders', sa.Column('timeline_revision', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    op.drop_column('renders', 'timeline_revision')
    op.drop_index('ix_story_timeline_revisions_project_id', table_name='story_timeline_revisions')
    op.drop_table('story_timeline_revisions')
    op.drop_table('story_timelines')
