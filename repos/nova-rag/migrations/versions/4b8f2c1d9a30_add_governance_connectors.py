"""add governance, connector and asset-lineage tables

Revision ID: 4b8f2c1d9a30
Revises: 32097dc45147
Create Date: 2026-12-14 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '4b8f2c1d9a30'
down_revision = '32097dc45147'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # File-level ACL / lineage / versioning
    # ------------------------------------------------------------------
    op.add_column('rag_files', sa.Column('acl', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('rag_files', sa.Column('source_type', sa.String(length=50), nullable=True))
    op.add_column('rag_files', sa.Column('source_ref', sa.String(length=500), nullable=True))
    op.add_column('rag_files', sa.Column('version', sa.Integer(), nullable=False, server_default='1'))
    op.add_column('rag_files', sa.Column('content_hash', sa.String(length=64), nullable=True))
    op.add_column('rag_files', sa.Column('lineage', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_index('idx_rag_files_source_ref', 'rag_files', ['source_ref'])
    op.create_index('idx_rag_files_content_hash', 'rag_files', ['content_hash'])

    # ------------------------------------------------------------------
    # Audit logs
    # ------------------------------------------------------------------
    op.create_table(
        'rag_audit_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('request_id', sa.String(length=64), nullable=True),
        sa.Column('trace_id', sa.String(length=64), nullable=True),
        sa.Column('actor', sa.String(length=255), nullable=True),
        sa.Column('action', sa.String(length=100), nullable=False),
        sa.Column('method', sa.String(length=10), nullable=True),
        sa.Column('path', sa.String(length=500), nullable=True),
        sa.Column('status_code', sa.Integer(), nullable=True),
        sa.Column('duration_ms', sa.Integer(), nullable=True),
        sa.Column('client_ip', sa.String(length=64), nullable=True),
        sa.Column('request_summary', sa.Text(), nullable=True),
        sa.Column('response_summary', sa.Text(), nullable=True),
        sa.Column('hit_document_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('tokens_used', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('estimated_cost_usd', sa.Numeric(precision=12, scale=6), nullable=False, server_default='0'),
        sa.Column('extra', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
    )
    op.create_index('idx_rag_audit_logs_project_id', 'rag_audit_logs', ['project_id'])
    op.create_index('idx_rag_audit_logs_created_at', 'rag_audit_logs', ['created_at'])
    op.create_index('idx_rag_audit_logs_action', 'rag_audit_logs', ['action'])
    op.create_index('idx_rag_audit_logs_trace_id', 'rag_audit_logs', ['trace_id'])

    # ------------------------------------------------------------------
    # Token usage + quota
    # ------------------------------------------------------------------
    op.create_table(
        'rag_token_usage',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('usage_date', sa.Date(), nullable=False),
        sa.Column('tokens', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('embedding_tokens', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('llm_tokens', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('requests', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.UniqueConstraint('project_id', 'usage_date', name='uq_rag_token_usage_project_date'),
    )
    op.create_index('idx_rag_token_usage_project_id', 'rag_token_usage', ['project_id'])

    op.create_table(
        'rag_project_quotas',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False, unique=True),
        sa.Column('monthly_token_limit', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('is_enabled', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
    )
    op.create_index('idx_rag_project_quotas_project_id', 'rag_project_quotas', ['project_id'])

    # ------------------------------------------------------------------
    # Feedback
    # ------------------------------------------------------------------
    op.create_table(
        'rag_feedback',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('collection_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('query', sa.Text(), nullable=True),
        sa.Column('answer', sa.Text(), nullable=True),
        sa.Column('rating', sa.String(length=16), nullable=False),
        sa.Column('reason', sa.String(length=255), nullable=True),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.Column('user_id', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
    )
    op.create_index('idx_rag_feedback_project_id', 'rag_feedback', ['project_id'])
    op.create_index('idx_rag_feedback_rating', 'rag_feedback', ['rating'])
    op.create_index('idx_rag_feedback_created_at', 'rag_feedback', ['created_at'])

    # ------------------------------------------------------------------
    # Evaluation cases
    # ------------------------------------------------------------------
    op.create_table(
        'rag_eval_cases',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('collection_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('expected_document_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('expected_answer', sa.Text(), nullable=True),
        sa.Column('tags', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('idx_rag_eval_cases_project_id', 'rag_eval_cases', ['project_id'])
    op.create_index('idx_rag_eval_cases_collection_id', 'rag_eval_cases', ['collection_id'])

    # ------------------------------------------------------------------
    # Connectors + sync runs
    # ------------------------------------------------------------------
    op.create_table(
        'rag_connectors',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('collection_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('connector_type', sa.String(length=50), nullable=False),
        sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('sync_mode', sa.String(length=20), nullable=False, server_default='incremental'),
        sa.Column('interval_seconds', sa.Integer(), nullable=False, server_default='3600'),
        sa.Column('is_enabled', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('watermark', sa.String(length=255), nullable=True),
        sa.Column('last_synced_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_status', sa.String(length=32), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('acl', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['collection_id'], ['rag_collections.id'], ondelete='SET NULL'),
    )
    op.create_index('idx_rag_connectors_project_id', 'rag_connectors', ['project_id'])
    op.create_index('idx_rag_connectors_collection_id', 'rag_connectors', ['collection_id'])
    op.create_index('idx_rag_connectors_type', 'rag_connectors', ['connector_type'])
    op.create_index('idx_rag_connectors_enabled', 'rag_connectors', ['is_enabled'])

    op.create_table(
        'rag_connector_sync_runs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column('connector_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False, server_default='running'),
        sa.Column('mode', sa.String(length=20), nullable=False, server_default='incremental'),
        sa.Column('documents_synced', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('documents_failed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['connector_id'], ['rag_connectors.id'], ondelete='CASCADE'),
    )
    op.create_index('idx_rag_connector_runs_connector_id', 'rag_connector_sync_runs', ['connector_id'])
    op.create_index('idx_rag_connector_runs_project_id', 'rag_connector_sync_runs', ['project_id'])
    op.create_index('idx_rag_connector_runs_started_at', 'rag_connector_sync_runs', ['started_at'])

    # ------------------------------------------------------------------
    # Model gateway routes (scenario routing / fallback)
    # ------------------------------------------------------------------
    op.create_table(
        'rag_model_routes',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('scenario', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('provider', sa.String(length=50), nullable=False),
        sa.Column('model', sa.String(length=255), nullable=False),
        sa.Column('base_url', sa.Text(), nullable=True),
        sa.Column('api_key', sa.Text(), nullable=True),
        sa.Column('timeout_seconds', sa.Float(), nullable=False, server_default='30'),
        sa.Column('priority', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_enabled', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('extra_config', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('idx_rag_model_routes_project_scenario', 'rag_model_routes', ['project_id', 'scenario'])
    op.create_index('idx_rag_model_routes_priority', 'rag_model_routes', ['project_id', 'scenario', 'priority'])


def downgrade() -> None:
    op.drop_table('rag_model_routes')
    op.drop_table('rag_connectors')
    op.drop_table('rag_eval_cases')
    op.drop_table('rag_feedback')
    op.drop_table('rag_project_quotas')
    op.drop_table('rag_token_usage')
    op.drop_table('rag_audit_logs')

    op.drop_index('idx_rag_files_content_hash', table_name='rag_files')
    op.drop_index('idx_rag_files_source_ref', table_name='rag_files')
    op.drop_column('rag_files', 'lineage')
    op.drop_column('rag_files', 'content_hash')
    op.drop_column('rag_files', 'version')
    op.drop_column('rag_files', 'source_ref')
    op.drop_column('rag_files', 'source_type')
    op.drop_column('rag_files', 'acl')
