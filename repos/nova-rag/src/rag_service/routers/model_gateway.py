"""Model gateway endpoints: scenario routing, priority and fallback."""

from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..database import get_db_session_dependency
from ..models import ModelRoute
from ..services.circuit_breaker import all_breakers, get_breaker

router = APIRouter()


class RouteCreateRequest(BaseModel):
    project_id: UUID
    scenario: str = Field(default="default", min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=255)
    provider: str = Field(default="openai_compatible")
    model: str = Field(..., min_length=1)
    base_url: Optional[str] = None
    api_key: Optional[str] = Field(
        None, description="Optional; when omitted the project credential is reused"
    )
    timeout_seconds: float = Field(default=30.0, gt=0)
    priority: int = Field(default=0, description="Lower number is tried first")
    is_enabled: bool = True
    extra_config: Optional[Dict[str, Any]] = None


class RouteUpdateRequest(BaseModel):
    name: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    timeout_seconds: Optional[float] = Field(default=None, gt=0)
    priority: Optional[int] = None
    is_enabled: Optional[bool] = None
    extra_config: Optional[Dict[str, Any]] = None


def _to_dict(route: ModelRoute, mask_key: bool = True) -> Dict[str, Any]:
    return {
        "id": str(route.id),
        "project_id": str(route.project_id),
        "scenario": route.scenario,
        "name": route.name,
        "provider": route.provider,
        "model": route.model,
        "base_url": route.base_url,
        "api_key": "***" if route.api_key and mask_key else route.api_key,
        "timeout_seconds": route.timeout_seconds,
        "priority": route.priority,
        "is_enabled": route.is_enabled,
        "extra_config": route.extra_config,
    }


@router.get("/status")
async def gateway_status():
    """Model gateway feature flags and circuit breaker states."""
    settings = get_settings()
    return {
        "enabled": settings.model_gateway_enabled,
        "llm_request_timeout": settings.llm_request_timeout,
        "circuit_breakers": all_breakers(),
    }


@router.post("", status_code=201)
async def create_route(
    payload: RouteCreateRequest,
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Create a model route for a business scenario."""
    route = ModelRoute(**payload.model_dump())
    db.add(route)
    await db.commit()
    await db.refresh(route)
    return _to_dict(route)


@router.get("")
async def list_routes(
    project_id: UUID = Query(..., description="Project ID"),
    scenario: Optional[str] = Query(None, description="Filter by scenario"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """List model routes ordered by scenario / priority."""
    query = select(ModelRoute).where(
        and_(ModelRoute.project_id == project_id, ModelRoute.deleted_at.is_(None))
    )
    if scenario:
        query = query.where(ModelRoute.scenario == scenario)

    result = await db.execute(query.order_by(ModelRoute.scenario, ModelRoute.priority))
    routes = result.scalars().all()
    # The second pass resolves routes with masked credentials for display
    return {"data": [_to_dict(r) for r in routes], "total": len(routes)}


@router.patch("/{route_id}")
async def update_route(
    route_id: UUID,
    payload: RouteUpdateRequest,
    project_id: UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Update a model route."""
    result = await db.execute(
        select(ModelRoute).where(
            and_(
                ModelRoute.id == route_id,
                ModelRoute.project_id == project_id,
                ModelRoute.deleted_at.is_(None),
            )
        )
    )
    route = result.scalar_one_or_none()
    if not route:
        raise HTTPException(status_code=404, detail="Model route not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(route, field, value)

    await db.commit()
    await db.refresh(route)
    return _to_dict(route)


@router.delete("/{route_id}", status_code=204)
async def delete_route(
    route_id: UUID,
    project_id: UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Soft-delete a model route."""
    result = await db.execute(
        select(ModelRoute).where(
            and_(
                ModelRoute.id == route_id,
                ModelRoute.project_id == project_id,
                ModelRoute.deleted_at.is_(None),
            )
        )
    )
    route = result.scalar_one_or_none()
    if not route:
        raise HTTPException(status_code=404, detail="Model route not found")

    route.soft_delete()
    route.is_enabled = False
    await db.commit()


@router.post("/{route_id}/reset-breaker")
async def reset_route_breaker(
    route_id: UUID,
    project_id: UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Manually close the circuit breaker of a model route after recovery."""
    result = await db.execute(
        select(ModelRoute).where(
            and_(
                ModelRoute.id == route_id,
                ModelRoute.project_id == project_id,
                ModelRoute.deleted_at.is_(None),
            )
        )
    )
    route = result.scalar_one_or_none()
    if not route:
        raise HTTPException(status_code=404, detail="Model route not found")

    get_breaker(f"llm:{route.name}").record_success()
    return {"status": "reset", "breaker": f"llm:{route.name}"}
