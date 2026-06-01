"""add_email_sent_at_to_participants

Revision ID: a1b2c3d4e5f6
Revises: 1060878feeb5
Create Date: 2026-06-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'a1b2c3d4e5f6'
down_revision = '1060878feeb5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('participants', sa.Column('email_sent_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('participants', 'email_sent_at')
