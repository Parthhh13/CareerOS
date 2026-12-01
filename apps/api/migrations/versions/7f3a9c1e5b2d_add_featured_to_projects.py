"""add featured to projects

Revision ID: 7f3a9c1e5b2d
Revises: 4b1e7e6732cd
Create Date: 2026-12-01 12:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7f3a9c1e5b2d'
down_revision: Union[str, None] = '4b1e7e6732cd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('projects', sa.Column('featured', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column('projects', 'featured')
