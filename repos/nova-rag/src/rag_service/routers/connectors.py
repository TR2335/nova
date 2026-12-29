"""
Connector endpoints (data middle platform): CRUD + manual sync trigger.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db_session_dependency
from ..logging_config import get_logger
from ..models import Connector, ConnectorSyncRun
from ..services.connectors import SUPPORTED_CONNECTOR_TYPES

router = APIRouter()
logger = get_logger(__name__)


class ConnectorCreateRequest(BaseModel):
    project_id: UUID
    collection_id: Optional[UUID] = None
    name: str = Field(..., min_length=1, max_length=255)
    connector_type: str = Field(..., description=f"One of {SUPPORTED_CONNECTOR_TYPES}")
    config: Dict[str, Any] = Field(default_factory=dict)
    sync_mode: str = Field(default="incremental", pattern="^(full|incremental)$")
    interval_seconds: int = Field(default=3600, ge=0, description="0 disables scheduling")
    is_enabled: bool = True
    acl: Optional[Dict[str, Any]] = None


class ConnectorUpdateRequest(BaseModel):
    name: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    sync_mode: Optional[str] = Field(default=None, pattern="^(full|incremental)$")
    interval_seconds: Optional[int] = Field(default=None, ge=0)
    is_enabled: Optional[bool] = None
    acl: Optional[Dict[str, Any]] = None


def _to_dict(connector: Connector) -> Dict[str, Any]:
    return {
        "id": str(connector.id),
        "project_id": str(connector.project_id),
        "collection_id": str(connector.collection_id) if connector.collection_id else None,
        "name": connector.name,
        "connector_type": connector.connector_type,
        "config": connector.config,
        "sync_mode": connector.sync_mode,
        "interval_seconds": connector.interval_seconds,
        "is_enabled": connector.is_enabled,
        "acl": connector.acl,
        "watermark": connector.watermark,
        "last_synced_at": connector.last_synced_at.isoformat() if connector.last_synced_at else None,
        "last_status": connector.last_status,
        "last_error": connector.last_error,
        "created_at": connector.created_at.isoformat() if connector.created_at else None,
        "updated_at": connector.updated_at.isoformat() if connector.updated_at else None,
    }


@router.get("/types")
async def list_connector_types():
    """Supported connector types and the config keys each one expects."""
    return {
        "types": [
            {
                "type": "database",
                "required": ["dsn", "query"],
                "optional": ["id_field", "title_field", "content_fields", "updated_field", "params", "incremental"],
                "example": {
                    "dsn": "mysql+pymysql://user:pass@host:3306/db",
                    "query": "SELECT id, title, body, updated_at FROM articles",
                    "id_field": "id",
                    "title_field": "title",
                    "content_fields": ["title", "body"],
                    "updated_field": "updated_at",
                },
            },
            {
                "type": "http",
                "required": ["url"],
                "optional": ["headers", "params", "items_key", "paginate", "page_param", "page_size_param", "page_size"],
                "example": {
                    "url": "https://api.example.com/articles",
                    "headers": {"Authorization": "Bearer xxx"},
                    "items_key": "items",
                    "paginate": True,
                    "page_param": "page",
                    "page_size_param": "page_size",
                    "page_size": 100,
                },
            },
            {
                "type": "filesystem",
                "required": ["path"],
                "optional": ["extensions", "recursive"],
                "example": {"path": "/mnt/netdisk/wiki", "extensions": [".md", ".txt"], "recursive": True},
            },
        ]
    }


@router.post("", status_code=201)
async def create_connector(
    payload: ConnectorCreateRequest,
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Create a connector."""
    if payload.connector_type not in SUPPORTED_CONNECTOR_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported connector_type '{payload.connector_type}'. Supported: {SUPPORTED_CONNECTOR_TYPES}",
        )

    connector = Connector(
        project_id=payload.project_id,
        collection_id=payload.collection_id,
        name=payload.name,
        connector_type=payload.connector_type,
        config=payload.config,
        sync_mode=payload.sync_mode,
        interval_seconds=payload.interval_seconds,
        is_enabled=payload.is_enabled,
        acl=payload.acl,
    )
    db.add(connector)
    await db.commit()
    await db.refresh(connector)
    return _to_dict(connector)


@router.get("")
async def list_connectors(
    project_id: UUID = Query(..., description="Project ID"),
    collection_id: Optional[UUID] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """List connectors of a project."""
    query = select(Connector).where(
        and_(Connector.project_id == project_id, Connector.deleted_at.is_(None))
    )
    if collection_id:
        query = query.where(Connector.collection_id == collection_id)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(query.order_by(Connector.created_at.desc()).offset(offset).limit(limit))
    return {"data": [_to_dict(c) for c in result.scalars().all()], "total": total}


@router.get("/{connector_id}")
async def get_connector(
    connector_id: UUID,
    project_id: UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Get one connector."""
    result = await db.execute(
        select(Connector).where(
            and_(
                Connector.id == connector_id,
                Connector.project_id == project_id,
                Connector.deleted_at.is_(None),
            )
        )
    )
    connector = result.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")
    return _to_dict(connector)


@router.patch("/{connector_id}")
async def update_connector(
    connector_id: UUID,
    payload: ConnectorUpdateRequest,
    project_id: UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Update a connector."""
    result = await db.execute(
        select(Connector).where(
            and_(
                Connector.id == connector_id,
                Connector.project_id == project_id,
                Connector.deleted_at.is_(None),
            )
        )
    )
    connector = result.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(connector, field, value)

    await db.commit()
    await db.refresh(connector)
    return _to_dict(connector)


@router.delete("/{connector_id}", status_code=204)
async def delete_connector(
    connector_id: UUID,
    project_id: UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Soft-delete a connector."""
    result = await db.execute(
        select(Connector).where(
            and_(
                Connector.id == connector_id,
                Connector.project_id == project_id,
                Connector.deleted_at.is_(None),
            )
        )
    )
    connector = result.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")

    connector.soft_delete()
    connector.is_enabled = False
    await db.commit()


@router.post("/{connector_id}/sync")
async def trigger_sync(
    connector_id: UUID,
    project_id: UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Queue a sync run for this connector."""
    result = await db.execute(
        select(Connector).where(
            and_(
                Connector.id == connector_id,
                Connector.project_id == project_id,
                Connector.deleted_at.is_(None),
            )
        )
    )
    connector = result.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")

    from ..tasks.connector_sync import sync_connector_task

    task = sync_connector_task.delay(str(connector_id))
    return {"status": "queued", "connector_id": str(connector_id), "task_id": task.id}


@router.get("/{connector_id}/runs")
async def list_sync_runs(
    connector_id: UUID,
    project_id: UUID = Query(..., description="Project ID"),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Sync run history for a connector."""
    result = await db.execute(
        select(ConnectorSyncRun)
        .where(
            and_(
                ConnectorSyncRun.connector_id == connector_id,
                ConnectorSyncRun.project_id == project_id,
            )
        )
        .order_by(ConnectorSyncRun.started_at.desc())
        .limit(limit)
    )
    runs = result.scalars().all()
    return {
        "data": [
            {
                "id": str(r.id),
                "status": r.status,
                "mode": r.mode,
                "documents_synced": r.documents_synced,
                "documents_failed": r.documents_failed,
                "error": r.error,
                "details": r.details,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            }
            for r in runs
        ]
    }
