# 2026-12-28
"""add pg_hybrid rag_chunks table and indexes

Revision ID: 5d8e2f9c1a40
Revises: 4b8f2c1d9a30
Create Date: 2026-12-28 01:00:00.000000

D8: 与 services/pg_hybrid.py init_schema() 保持一致，提供
中文 pg_trgm / 英文 tsvector 关键词召回、SQL 层 ACL 前置过滤和
chunk_id 幂等 upsert 所需的持久化表。
"""
from alembic import op
import sqlalchemy as sa


revision = '5d8e2f9c1a40'
down_revision = '4b8f2c1d9a30'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("""
        CREATE TABLE IF NOT EXISTS rag_chunks (
            chunk_id TEXT PRIMARY KEY,
            project_id UUID NOT NULL,
            file_id UUID,
            content TEXT NOT NULL,
            content_tsv TSVECTOR GENERATED ALWAYS AS (
                to_tsvector('english', content)
            ) STORED,
            acl JSONB DEFAULT '{}'::jsonb,
            source TEXT,
            page INTEGER,
            created_at TIMESTAMPTZ DEFAULT now()
        )
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_rag_chunks_tsv
        ON rag_chunks USING GIN (content_tsv)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_rag_chunks_trgm
        ON rag_chunks USING GIN (content gin_trgm_ops)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_rag_chunks_scope
        ON rag_chunks (project_id, file_id)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS rag_chunks")
