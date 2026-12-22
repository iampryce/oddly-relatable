"""clip transcripts: the speech of one clip, heard, reviewed and approved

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
    op.create_table('clip_transcripts',
                    sa.Column('id', sa.Integer(), primary_key=True),
                    sa.Column('project_id', sa.Integer(), sa.ForeignKey('story_projects.id', ondelete='CASCADE'), nullable=False),
                    sa.Column('clip_id', sa.String(length=40), nullable=False),
                    sa.Column('asset_id', sa.Integer(), nullable=False),
                    sa.Column('src_start', sa.Float(), nullable=False),
                    sa.Column('src_end', sa.Float(), nullable=False),
                    sa.Column('status', sa.String(length=16), nullable=False),
                    sa.Column('provider', sa.String(length=32), nullable=False),
                    sa.Column('model', sa.String(length=64), nullable=False),
                    sa.Column('language', sa.String(length=16), nullable=False),
                    sa.Column('words', sa.JSON(), nullable=False),
                    sa.Column('unaligned', sa.JSON(), nullable=False),
                    sa.Column('cues', sa.JSON(), nullable=False),
                    sa.Column('qc', sa.JSON(), nullable=False),
                    sa.Column('settings', sa.JSON(), nullable=False),
                    sa.Column('revision', sa.Integer(), nullable=False),
                    sa.Column('job_id', sa.Integer(), nullable=True),
                    sa.Column('error', sa.Text(), nullable=False),
                    sa.Column('approved_by', sa.String(length=200), nullable=False),
                    sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_clip_transcripts_project_id', 'clip_transcripts', ['project_id'])
    op.create_index('ix_clip_transcripts_status', 'clip_transcripts', ['status'])


def downgrade() -> None:
    op.drop_index('ix_clip_transcripts_status', table_name='clip_transcripts')
    op.drop_index('ix_clip_transcripts_project_id', table_name='clip_transcripts')
    op.drop_table('clip_transcripts')
