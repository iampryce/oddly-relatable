"""branding kits: reusable looks, channel defaults, and a branding snapshot on each story and render

Revision ID: 0043
Revises: 0042
"""
from alembic import op
import sqlalchemy as sa


revision = '0043'
down_revision = '0042'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('branding_kits',
                    sa.Column('id', sa.Integer(), primary_key=True),
                    sa.Column('name', sa.String(length=80), nullable=False),
                    sa.Column('description', sa.String(length=400), nullable=False),
                    sa.Column('config', sa.JSON(), nullable=False),
                    sa.Column('version', sa.Integer(), nullable=False),
                    sa.Column('archived', sa.Boolean(), nullable=False),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('channel_kits',
                    sa.Column('channel', sa.String(length=80), primary_key=True),
                    sa.Column('kit_id', sa.Integer(), sa.ForeignKey('branding_kits.id', ondelete='CASCADE'), nullable=False))
    op.add_column('story_projects', sa.Column('branding', sa.JSON(), nullable=False, server_default='{}'))
    op.add_column('renders', sa.Column('branding', sa.String(length=64), nullable=False, server_default=''))


def downgrade() -> None:
    op.drop_column('renders', 'branding')
    op.drop_column('story_projects', 'branding')
    op.drop_table('channel_kits')
    op.drop_table('branding_kits')
