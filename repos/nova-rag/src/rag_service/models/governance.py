"""
Governance models: audit logs, token usage/quota, user feedback, evaluation cases.

These tables power the "control plane" capabilities:
- Full-chain audit trace
- Token budget / quota accounting
- Feedback loop (thumbs up / down)
- Offline evaluation sets
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, SoftDeleteMixin, TimestampMixin, UUIDMixin


class AuditLog(Base, UUIDMixin):
    """One row per audited request (full-chain trace record)."""

    __tablename__ = "rag_audit_logs"

    project_id: Mapped[Optional[UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True, doc="Project ID (null when unknown)"
    )
    request_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, doc="Request ID")
    trace_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, doc="Cross-service trace ID")

    actor: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, doc="Caller identity (user id / api key prefix)")
    action: Mapped[str] = mapped_column(String(100), nullable=False, doc="Logical action, e.g. search / upload / answer")
    method: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    client_ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    request_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True, doc="Truncated request payload")
    response_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True, doc="Truncated response payload")

    hit_document_ids: Mapped[Optional[List[str]]] = mapped_column(
        JSONB, nullable=True, doc="IDs of retrieved chunks (for retrieval audit)"
    )
    tokens_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0, doc="Tokens consumed by this call")
    estimated_cost_usd: Mapped[float] = mapped_column(
        Numeric(12, 6), nullable=False, default=0.0, doc="Estimated cost in USD"
    )
    extra: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True, doc="Any extra audit fields")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        Index("idx_rag_audit_logs_project_id", "project_id"),
        Index("idx_rag_audit_logs_created_at", "created_at"),
        Index("idx_rag_audit_logs_action", "action"),
        Index("idx_rag_audit_logs_trace_id", "trace_id"),
    )


class TokenUsage(Base, UUIDMixin, TimestampMixin):
    """Daily aggregated token usage per project."""

    __tablename__ = "rag_token_usage"

    project_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False, doc="UTC date bucket")

    tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, doc="Total tokens consumed")
    embedding_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    llm_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    requests: Mapped[int] = mapped_column(Integer, nullable=False, default=0, doc="Number of billed calls")

    __table_args__ = (
        UniqueConstraint("project_id", "usage_date", name="uq_rag_token_usage_project_date"),
        Index("idx_rag_token_usage_project_id", "project_id"),
    )


class ProjectQuota(Base, UUIDMixin, TimestampMixin):
    """Monthly token quota per project."""

    __tablename__ = "rag_project_quotas"

    project_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False, unique=True)
    monthly_token_limit: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, doc="0 means unlimited"
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (Index("idx_rag_project_quotas_project_id", "project_id"),)


class Feedback(Base, UUIDMixin):
    """User feedback on an answer / retrieved chunk."""

    __tablename__ = "rag_feedback"

    project_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    collection_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    document_id: Mapped[Optional[UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True, doc="Chunk the feedback refers to (optional)"
    )

    query: Mapped[Optional[str]] = mapped_column(Text, nullable=True, doc="User question")
    answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True, doc="Answer that was rated")
    rating: Mapped[str] = mapped_column(String(16), nullable=False, doc="up / down")
    reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, doc="Why (irrelevant / wrong / ...)")
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )

    __table_args__ = (
        Index("idx_rag_feedback_project_id", "project_id"),
        Index("idx_rag_feedback_rating", "rating"),
        Index("idx_rag_feedback_created_at", "created_at"),
    )


class EvalCase(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    """A single labelled evaluation question."""

    __tablename__ = "rag_eval_cases"

    project_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    collection_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)

    question: Mapped[str] = mapped_column(Text, nullable=False)
    expected_document_ids: Mapped[Optional[List[str]]] = mapped_column(
        JSONB, nullable=True, doc="Chunk IDs that should be retrieved"
    )
    expected_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tags: Mapped[Optional[List[str]]] = mapped_column(JSONB, nullable=True)

    __table_args__ = (
        Index("idx_rag_eval_cases_project_id", "project_id"),
        Index("idx_rag_eval_cases_collection_id", "collection_id"),
    )
