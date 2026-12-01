"""sprint2 users auth career brain

Revision ID: 4b1e7e6732cd
Revises: f5f854cacd47
Create Date: 2026-12-01 17:08:51.295481

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = '4b1e7e6732cd'
down_revision: str | None = 'f5f854cacd47'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- users table first (FK target) ---
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column('username', sa.String(64), nullable=False, unique=True, index=True),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('full_name', sa.String(255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # --- nullable user_id on existing tables (existing rows stay valid) ---
    op.add_column('audit_logs', sa.Column('user_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_audit_logs_user_id'), 'audit_logs', ['user_id'], unique=False)
    op.create_foreign_key('fk_audit_logs_user', 'audit_logs', 'users', ['user_id'], ['id'])

    op.add_column('candidate', sa.Column('user_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_candidate_user_id'), 'candidate', ['user_id'], unique=False)
    op.create_foreign_key('fk_candidate_user', 'candidate', 'users', ['user_id'], ['id'])

    op.add_column('candidate_preferences', sa.Column('user_id', sa.Integer(), nullable=True))
    op.add_column('candidate_preferences', sa.Column('category', sa.String(64), nullable=True))
    op.create_index(op.f('ix_candidate_preferences_user_id'), 'candidate_preferences', ['user_id'], unique=False)
    op.create_index(op.f('ix_candidate_preferences_category'), 'candidate_preferences', ['category'], unique=False)
    op.create_foreign_key('fk_candidate_preferences_user', 'candidate_preferences', 'users', ['user_id'], ['id'])

    op.add_column('chat_messages', sa.Column('user_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_chat_messages_user_id'), 'chat_messages', ['user_id'], unique=False)
    op.create_foreign_key('fk_chat_messages_user', 'chat_messages', 'users', ['user_id'], ['id'])

    op.add_column('evidence', sa.Column('user_id', sa.Integer(), nullable=True))
    op.add_column('evidence', sa.Column('embedding', Vector(1024), nullable=True))
    op.create_index(op.f('ix_evidence_user_id'), 'evidence', ['user_id'], unique=False)
    op.create_foreign_key('fk_evidence_user', 'evidence', 'users', ['user_id'], ['id'])

    # --- new Career Brain tables ---
    op.create_table(
        'experience',
        sa.Column('id', sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('employer', sa.String(255), nullable=False),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('location', sa.String(255), nullable=True),
        sa.Column('start_date', sa.String(32), nullable=True),
        sa.Column('end_date', sa.String(32), nullable=True),
        sa.Column('is_current', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(op.f('ix_experience_user_id'), 'experience', ['user_id'])
    op.create_foreign_key('fk_experience_user', 'experience', 'users', ['user_id'], ['id'])

    op.create_table(
        'projects',
        sa.Column('id', sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('experience_id', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('role', sa.String(255), nullable=True),
        sa.Column('start_date', sa.String(32), nullable=True),
        sa.Column('end_date', sa.String(32), nullable=True),
        sa.Column('technologies', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(op.f('ix_projects_user_id'), 'projects', ['user_id'])
    op.create_foreign_key('fk_projects_user', 'projects', 'users', ['user_id'], ['id'])

    op.create_table(
        'skills',
        sa.Column('id', sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(128), nullable=False, index=True),
        sa.Column('category', sa.String(64), nullable=True),
        sa.Column('proficiency', sa.String(32), nullable=True),
        sa.Column('years', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(op.f('ix_skills_user_id'), 'skills', ['user_id'])
    op.create_foreign_key('fk_skills_user', 'skills', 'users', ['user_id'], ['id'])

    op.create_table(
        'certifications',
        sa.Column('id', sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('issuer', sa.String(255), nullable=True),
        sa.Column('issue_date', sa.String(32), nullable=True),
        sa.Column('credential_id', sa.String(255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(op.f('ix_certifications_user_id'), 'certifications', ['user_id'])
    op.create_foreign_key('fk_certifications_user', 'certifications', 'users', ['user_id'], ['id'])

    op.create_table(
        'education',
        sa.Column('id', sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('institution', sa.String(255), nullable=False),
        sa.Column('degree', sa.String(255), nullable=False),
        sa.Column('field', sa.String(255), nullable=True),
        sa.Column('start_year', sa.String(16), nullable=True),
        sa.Column('end_year', sa.String(16), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(op.f('ix_education_user_id'), 'education', ['user_id'])
    op.create_foreign_key('fk_education_user', 'education', 'users', ['user_id'], ['id'])

    op.create_table(
        'answer_bank',
        sa.Column('id', sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('question', sa.String(512), nullable=False, index=True),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('answer_type', sa.String(32), nullable=False, server_default='short'),
        sa.Column('source', sa.String(128), nullable=True),
        sa.Column('confidence', sa.Integer(), nullable=False, server_default='100'),
        sa.Column('verified', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(op.f('ix_answer_bank_user_id'), 'answer_bank', ['user_id'])
    op.create_foreign_key('fk_answer_bank_user', 'answer_bank', 'users', ['user_id'], ['id'])


def downgrade() -> None:
    for table in ('answer_bank', 'education', 'certifications', 'skills', 'projects', 'experience'):
        op.drop_table(table)
    op.drop_constraint('fk_evidence_user', 'evidence', type_='foreignkey')
    op.drop_index(op.f('ix_evidence_user_id'), table_name='evidence')
    op.drop_column('evidence', 'embedding')
    op.drop_column('evidence', 'user_id')
    op.drop_constraint('fk_chat_messages_user', 'chat_messages', type_='foreignkey')
    op.drop_index(op.f('ix_chat_messages_user_id'), table_name='chat_messages')
    op.drop_column('chat_messages', 'user_id')
    op.drop_constraint('fk_candidate_preferences_user', 'candidate_preferences', type_='foreignkey')
    op.drop_index(op.f('ix_candidate_preferences_category'), table_name='candidate_preferences')
    op.drop_index(op.f('ix_candidate_preferences_user_id'), table_name='candidate_preferences')
    op.drop_column('candidate_preferences', 'category')
    op.drop_column('candidate_preferences', 'user_id')
    op.drop_constraint('fk_candidate_user', 'candidate', type_='foreignkey')
    op.drop_index(op.f('ix_candidate_user_id'), table_name='candidate')
    op.drop_column('candidate', 'user_id')
    op.drop_constraint('fk_audit_logs_user', 'audit_logs', type_='foreignkey')
    op.drop_index(op.f('ix_audit_logs_user_id'), table_name='audit_logs')
    op.drop_column('audit_logs', 'user_id')
    op.drop_table('users')
