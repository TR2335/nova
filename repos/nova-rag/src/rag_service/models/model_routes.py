"""Model route model for scenario-based routing with fallback."""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, SoftDeleteMixin, UUIDMixin


class ModelRoute(Base, UUIDMixin, SoftDeleteMixin):
    """A model configuration selected by business scenario."""

    __tablename__ = "rag_model_routes"

    project_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    scenario: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        doc="Business scenario: default | qa_generation | answer | summary | classify",
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    provider: Mapped[str] = mapped_column(String(50), nullable=False, doc="openai | qwen3 | openai_compatible")
    model: Mapped[str] = mapped_column(String(255), nullable=False)
    base_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Reuse the project's credential if api_key is null (never duplicate secrets)
    api_key: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    timeout_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=30.0)
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, doc="Lower value tried first; higher values are fallbacks"
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    extra_config: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    __table_args__ = (
        Index("idx_rag_model_routes_project_scenario", "project_id", "scenario"),
        Index("idx_rag_model_routes_priority", "project_id", "scenario", "priority"),
    )
