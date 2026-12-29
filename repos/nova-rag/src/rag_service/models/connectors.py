"""
Connector models for the data middle platform.

A connector describes an external data source (database, HTTP API, filesystem)
that is synced into a collection on a schedule. Sync runs are recorded for
observability and incremental sync bookkeeping.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, SoftDeleteMixin, TimestampMixin, UUIDMixin


class Connector(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    """An external data source that can be synced into a collection."""

    __tablename__ = "rag_connectors"

    project_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    collection_id: Mapped[Optional[UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rag_collections.id", ondelete="SET NULL"),
        nullable=True,
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False, doc="Display name")
    connector_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="database | http | filesystem",
    )
    config: Mapped[Dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        doc="Type-specific configuration (dsn/query, url/headers, path/glob ...)",
    )

    sync_mode: Mapped[str] = mapped_column(
        String(20), nullable=False, default="incremental", doc="full | incremental"
    )
    interval_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3600, doc="Sync interval; 0 disables scheduling"
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Incremental sync watermark (e.g. max updated_at seen)
    watermark: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, doc="success | failed | running")
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ACL applied to every document produced by this connector
    acl: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB, nullable=True, doc="ACL applied to synced documents, e.g. {'principals': ['role:support']}"
    )

    __table_args__ = (
        Index("idx_rag_connectors_project_id", "project_id"),
        Index("idx_rag_connectors_collection_id", "collection_id"),
        Index("idx_rag_connectors_type", "connector_type"),
        Index("idx_rag_connectors_enabled", "is_enabled"),
    )


class ConnectorSyncRun(Base, UUIDMixin):
    """One execution of a connector sync."""

    __tablename__ = "rag_connector_sync_runs"

    connector_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rag_connectors.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="incremental")
    documents_synced: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    documents_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    details: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("idx_rag_connector_runs_connector_id", "connector_id"),
        Index("idx_rag_connector_runs_project_id", "project_id"),
        Index("idx_rag_connector_runs_started_at", "started_at"),
    )
