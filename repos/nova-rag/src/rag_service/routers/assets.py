"""
Asset catalog endpoints: metadata, lineage and version history.

Gives the data middle platform its "what do we have, where did it come from,
what changed" view without introducing a separate asset store — ``rag_files``
plus its lineage JSON is the catalog.
"""

from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db_session_dependency
from ..logging_config import get_logger
from ..models import File as FileModel
from ..models import FileDocument

router = APIRouter()
logger = get_logger(__name__)


@router.get("")
async def list_assets(
    project_id: UUID = Query(..., description="Project ID"),
    collection_id: Optional[UUID] = Query(None),
    source_type: Optional[str] = Query(None, description="upload | website | connector | qa"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """List knowledge assets with their metadata, version and lineage."""
    query = select(FileModel).where(
        and_(FileModel.project_id == project_id, FileModel.deleted_at.is_(None))
    )
    if collection_id:
        query = query.where(FileModel.collection_id == collection_id)
    if source_type:
        query = query.where(FileModel.source_type == source_type)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(query.order_by(FileModel.created_at.desc()).offset(offset).limit(limit))
    files = result.scalars().all()

    return {
        "data": [
            {
                "id": str(f.id),
                "filename": f.original_filename,
                "collection_id": str(f.collection_id) if f.collection_id else None,
                "status": f.status,
                "source_type": f.source_type or "upload",
                "source_ref": f.source_ref,
                "version": f.version,
                "content_hash": f.content_hash,
                "document_count": f.document_count,
                "total_tokens": f.total_tokens,
                "language": f.language,
                "tags": f.tags,
                "acl": f.acl,
                "lineage": f.lineage,
                "created_at": f.created_at.isoformat() if f.created_at else None,
                "updated_at": f.updated_at.isoformat() if f.updated_at else None,
            }
            for f in files
        ],
        "total": total,
    }


@router.get("/{file_id}/lineage")
async def get_asset_lineage(
    file_id: UUID,
    project_id: UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Full lineage of one asset: source, transformations, version, chunk count."""
    result = await db.execute(
        select(FileModel).where(
            and_(
                FileModel.id == file_id,
                FileModel.project_id == project_id,
                FileModel.deleted_at.is_(None),
            )
        )
    )
    file_record = result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status_code=404, detail="Asset not found")

    chunk_result = await db.execute(
        select(func.count(), func.coalesce(func.sum(FileDocument.token_count), 0)).where(
            FileDocument.file_id == file_id
        )
    )
    chunk_count, token_sum = chunk_result.one()

    return {
        "id": str(file_record.id),
        "filename": file_record.original_filename,
        "version": file_record.version,
        "content_hash": file_record.content_hash,
        "source": {
            "type": file_record.source_type or "upload",
            "ref": file_record.source_ref,
        },
        "transformations": file_record.lineage or {},
        "acl": file_record.acl,
        "chunks": {"count": chunk_count, "total_tokens": int(token_sum or 0)},
        "status": file_record.status,
        "created_at": file_record.created_at.isoformat() if file_record.created_at else None,
        "updated_at": file_record.updated_at.isoformat() if file_record.updated_at else None,
    }


@router.patch("/{file_id}/acl")
async def update_asset_acl(
    file_id: UUID,
    acl: Dict[str, Any],
    project_id: UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """
    Set the document-level ACL of an asset.

    Examples: ``{"public": true}`` or ``{"principals": ["user:42", "role:vip"]}``.
    Pass ``{}`` or ``null`` to make the asset visible to the whole project.
    """
    result = await db.execute(
        select(FileModel).where(
            and_(
                FileModel.id == file_id,
                FileModel.project_id == project_id,
                FileModel.deleted_at.is_(None),
            )
        )
    )
    file_record = result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status_code=404, detail="Asset not found")

    file_record.acl = acl or None
    await db.commit()
    return {"id": str(file_id), "acl": file_record.acl}
