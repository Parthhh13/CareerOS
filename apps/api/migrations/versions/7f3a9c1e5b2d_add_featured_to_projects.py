"""add featured to projects

Revision ID: 7f3a9c1e5b2d
Revises: 4b1e7e6732cd
Create Date: 2026-12-01 12:10:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '7f3a9c1e5b2d'
down_revision: str | None = '4b1e7e6732cd'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('projects', sa.Column('featured', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column('projects', 'featured')
