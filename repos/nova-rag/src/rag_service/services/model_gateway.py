"""
Model gateway: scenario-based model routing with fallback and timeout.

A route maps a business scenario (e.g. ``qa_generation``, ``answer``) to a
model configuration. Routes are stored in the DB so operators can change them
without redeploying. The resolver:

1. picks the highest-priority enabled route for (project_id, scenario)
2. checks the circuit breaker for that route (open -> skip to the next)
3. falls back through by priority when a model is unavailable

Timeout/degradation is enforced by the caller (LLMService/GatewayClient).
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from sqlalchemy import select

from ..config import get_settings
from ..database import get_db_session
from ..logging_config import get_logger
from .circuit_breaker import get_breaker

logger = get_logger(__name__)


@dataclass
class RouteConfig:
    """Resolved model route."""

    project_id: str
    scenario: str
    name: str
    provider: str
    model: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    timeout: float = 30.0
    priority: int = 0
    is_fallback: bool = False
    extra: Optional[dict] = None

    def to_dict(self) -> dict:
        return {
            "project_id": self.project_id,
            "scenario": self.scenario,
            "name": self.name,
            "provider": self.provider,
            "model": self.model,
            "base_url": self.base_url,
            "timeout": self.timeout,
            "priority": self.priority,
            "is_fallback": self.is_fallback,
        }


class ModelGateway:
    """Resolve the best model route for a business scenario."""

    def __init__(self) -> None:
        self.settings = get_settings()

    async def resolve(
        self,
        project_id,
        scenario: str = "default",
        include_fallbacks: bool = True,
    ) -> List[RouteConfig]:
        """
        Return candidate routes ordered by priority.

        The caller tries them in order; circuit-breaker-open routes are skipped.
        An empty list means "no route configured" and the caller should use its
        existing project-level configuration.
        """
        from ..models.gateway import ModelRoute

        try:
            async with get_db_session() as db:
                result = await db.execute(
                    select(ModelRoute).where(
                        ModelRoute.project_id == project_id,
                        ModelRoute.scenario == scenario,
                        ModelRoute.is_enabled.is_(True),
                        ModelRoute.deleted_at.is_(None),
                    ).order_by(ModelRoute.priority.asc())
                )
                rows = result.scalars().all()
        except Exception as exc:  # noqa: BLE001 - gateway must degrade gracefully
            logger.warning(f"Failed to read model routes: {exc}")
            return []

        candidates: List[RouteConfig] = []
        for row in rows:
            breaker = get_breaker(f"model:{row.id}")
            if not breaker.allow():
                logger.warning(f"Skipping model route {row.name}: circuit breaker open")
                continue
            candidates.append(
                RouteConfig(
                    project_id=str(row.project_id),
                    scenario=row.scenario,
                    name=row.name,
                    provider=row.provider,
                    model=row.model,
                    base_url=row.base_url,
                    api_key=row.api_key,
                    timeout=float(row.timeout_seconds or 30),
                    extra=dict(row.extra_config or {}),
                )
            )

        return candidates if include_fallback else candidates[:1]


_gateway: Optional[ModelGateway] = None


def get_model_gateway() -> ModelGateway:
    global _gateway
    if _gateway is None:
        _gateway = ModelGateway()
    return _gateway
