"""sprint3 jobs discovery

Revision ID: 61f106c65b5d
Revises: 7f3a9c1e5b2d
Create Date: 2026-12-01 12:20:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = '61f106c65b5d'
down_revision: str | None = '7f3a9c1e5b2d'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'companies',
        sa.Column('id', sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column('name', sa.String(255), nullable=False, unique=True, index=True),
        sa.Column('normalized_name', sa.String(255), nullable=False, index=True),
        sa.Column('aliases', postgresql.JSON(), nullable=False, server_default='[]'),
        sa.Column('tier', sa.String(32), nullable=False, server_default='startup'),
        sa.Column('ats', sa.String(32), nullable=True),
        sa.Column('ats_board_id', sa.String(255), nullable=True),
        sa.Column('accessible', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('last_probed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        'jobs',
        sa.Column('id', sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column('company_id', sa.Integer(), nullable=True),
        sa.Column('company_name', sa.String(255), nullable=False, index=True),
        sa.Column('company_normalized', sa.String(255), nullable=False, index=True),
        sa.Column('title', sa.String(512), nullable=False),
        sa.Column('title_normalized', sa.String(512), nullable=False, index=True),
        sa.Column('location', sa.String(255), nullable=True),
        sa.Column('location_normalized', sa.String(255), nullable=True, index=True),
        sa.Column('is_remote', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('salary_min', sa.Float(), nullable=True),
        sa.Column('salary_max', sa.Float(), nullable=True),
        sa.Column('salary_currency', sa.String(8), nullable=True),
        sa.Column('salary_raw', sa.String(255), nullable=True),
        sa.Column('employment', sa.String(64), nullable=True),
        sa.Column('experience_required', sa.String(64), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('skills', postgresql.JSON(), nullable=False, server_default='[]'),
        sa.Column('application_url', sa.String(1024), nullable=True),
        sa.Column('posted_at', sa.DateTime(timezone=True), nullable=True, index=True),
        sa.Column('applicants_count', sa.Integer(), nullable=True),
        sa.Column('deadline', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status', sa.String(32), nullable=False, server_default='NEW', index=True),
        sa.Column('fingerprint', sa.String(64), nullable=False, index=True),
        sa.Column('embedding', Vector(1024), nullable=True),
        sa.Column('first_discovered_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_jobs_fingerprint_company', 'jobs', ['fingerprint', 'company_normalized'])
    op.create_foreign_key('fk_jobs_company', 'jobs', 'companies', ['company_id'], ['id'])

    op.create_table(
        'job_sources',
        sa.Column('id', sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column('job_id', sa.Integer(), nullable=False, index=True),
        sa.Column('source', sa.String(64), nullable=False),
        sa.Column('source_job_id', sa.String(255), nullable=True),
        sa.Column('url', sa.String(1024), nullable=True),
        sa.Column('first_seen_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_foreign_key('fk_job_sources_job', 'job_sources', 'jobs', ['job_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint('fk_job_sources_job', 'job_sources', type_='foreignkey')
    op.drop_table('job_sources')
    op.drop_constraint('fk_jobs_company', 'jobs', type_='foreignkey')
    op.drop_index('ix_jobs_fingerprint_company', table_name='jobs')
    op.drop_table('jobs')
    op.drop_table('companies')
