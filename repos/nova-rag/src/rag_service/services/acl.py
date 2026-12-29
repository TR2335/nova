"""
Document-level ACL helpers (permission-aware pre-filtering).

Rule, kept intentionally simple:

* A file with **no ACL** (NULL / empty) is visible to the whole project.
* A file with ``{"public": true}`` is visible to the whole project.
* Otherwise the file lists ``principals`` (e.g. ``["user:42", "role:vip"]``)
  and is only visible to callers whose principals intersect that list.

``get_denied_file_ids`` returns the set of file IDs the caller must NOT see, so
search can filter candidates *before* ranking (keyword search pushes it into
SQL, vector search drops candidates right after recall).
"""

from typing import Any, Dict, Iterable, List, Optional, Set
from uuid import UUID

from sqlalchemy import select

from ..config import get_settings
from ..database import get_db_session
from ..logging_config import get_logger
from ..models import File as FileModel

logger = get_logger(__name__)


def _normalize_principals(principals: Optional[Iterable[str]]) -> Set[str]:
    if not principals:
        return set()
    return {str(p).strip() for p in principals if str(p).strip()}


def is_visible(acl: Optional[Dict[str, Any]], principals: Set[str], strict: bool) -> bool:
    """Pure visibility check for one ACL value."""
    if not acl:
        return True
    if acl.get("public") is True:
        return True

    allowed = _normalize_principals(acl.get("principals"))
    if not allowed:
        # ACL present but no principals listed -> treat as project-visible
        return True

    if not principals:
        # Caller sent no identity: permissive by default, strict if configured
        return not strict

    return bool(allowed & principals)


async def get_denied_file_ids(
    project_id: UUID,
    principals: Optional[Iterable[str]] = None,
    collection_id: Optional[UUID] = None,
) -> Set[UUID]:
    """
    Return the IDs of files in ``project_id`` the caller is not allowed to see.

    An empty set means "no filtering needed".
    """
    settings = get_settings()
    if not settings.acl_enabled:
        return set()

    normalized = _normalize_principals(principals)

    try:
        async with get_db_session() as db:
            query = select(FileModel.id, FileModel.acl).where(
                FileModel.project_id == project_id,
                FileModel.deleted_at.is_(None),
                FileModel.acl.isnot(None),
            )
            if collection_id:
                query = query.where(FileModel.collection_id == collection_id)

            result = await db.execute(query)
            rows = result.all()
    except Exception as exc:  # noqa: BLE001 - ACL must never break search
        logger.warning(f"Failed to load ACLs, skipping ACL filtering: {exc}")
        return set()

    denied: Set[UUID] = set()
    for file_id, acl in rows:
        if not is_visible(acl, normalized, settings.acl_strict):
            denied.add(file_id)

    if denied:
        logger.debug(f"ACL filtering hides {len(denied)} files for project {project_id}")
    return denied


def filter_results_by_file_ids(results: List[Any], denied: Set[UUID]) -> List[Any]:
    """Drop search results whose ``file_id`` is denied."""
    if not denied:
        return results
    return [r for r in results if getattr(r, "file_id", None) not in denied]
