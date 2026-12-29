"""
Audit logging and token-usage accounting.

Both are best-effort: a failure to write an audit row or a usage row must never
break the request that triggered it.
"""

import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..config import get_settings
from ..database import get_db_session
from ..logging_config import get_logger
from ..models import AuditLog, ProjectQuota, TokenUsage

logger = get_logger(__name__)


def _truncate(value: Any, max_length: int) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        try:
            value = json.dumps(value, ensure_ascii=False, default=str)
        except Exception:  # noqa: BLE001
            value = str(value)
    return value[:max_length]


async def write_audit_log(
    *,
    action: str,
    project_id: Optional[UUID] = None,
    request_id: Optional[str] = None,
    trace_id: Optional[str] = None,
    actor: Optional[str] = None,
    method: Optional[str] = None,
    path: Optional[str] = None,
    status_code: Optional[int] = None,
    duration_ms: Optional[int] = None,
    client_ip: Optional[str] = None,
    request_summary: Any = None,
    response_summary: Any = None,
    hit_document_ids: Optional[List[str]] = None,
    tokens_used: int = 0,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """Persist one audit record. Never raises."""
    settings = get_settings()
    if not settings.audit_enabled:
        return

    max_len = settings.audit_body_max_length
    try:
        async with get_db_session() as db:
            db.add(
                AuditLog(
                    project_id=project_id,
                    request_id=request_id,
                    trace_id=trace_id,
                    actor=actor,
                    action=action,
                    method=method,
                    path=path,
                    status_code=status_code,
                    duration_ms=duration_ms,
                    client_ip=client_ip,
                    request_summary=_truncate(request_summary, max_len) if settings.audit_store_body else None,
                    response_summary=_truncate(response_summary, max_len) if settings.audit_store_body else None,
                    hit_document_ids=hit_document_ids,
                    tokens_used=tokens_used or 0,
                    estimated_cost_usd=round(
                        (tokens_used or 0) / 1_000_000 * settings.token_price_per_million_usd, 6
                    ),
                    extra=extra,
                )
            )
            await db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Failed to write audit log: {exc}")


# ---------------------------------------------------------------------------
# Token usage / quota
# ---------------------------------------------------------------------------
async def record_token_usage(
    project_id: UUID,
    tokens: int,
    *,
    embedding_tokens: int = 0,
    llm_tokens: int = 0,
    requests: int = 1,
) -> None:
    """Upsert today's usage bucket for ``project_id``. Never raises."""
    if not project_id or tokens <= 0 and embedding_tokens <= 0 and llm_tokens <= 0:
        return

    today = datetime.now(timezone.utc).date()
    try:
        async with get_db_session() as db:
            stmt = (
                pg_insert(TokenUsage)
                .values(
                    project_id=project_id,
                    usage_date=today,
                    tokens=tokens,
                    embedding_tokens=embedding_tokens,
                    llm_tokens=llm_tokens,
                    requests=requests,
                )
                .on_conflict_do_update(
                    index_elements=[TokenUsage.project_id, TokenUsage.usage_date],
                    set_={
                        "tokens": TokenUsage.tokens + tokens,
                        "embedding_tokens": TokenUsage.embedding_tokens + embedding_tokens,
                        "llm_tokens": TokenUsage.llm_tokens + llm_tokens,
                        "requests": TokenUsage.requests + requests,
                    },
                )
            )
            await db.execute(stmt)
            await db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Failed to record token usage: {exc}")


async def get_monthly_usage(project_id: UUID, year: int, month: int) -> int:
    """Total tokens consumed by ``project_id`` in the given month."""
    start = date(year, month, 1)
    end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    try:
        async with get_db_session() as db:
            result = await db.execute(
                select(TokenUsage).where(
                    TokenUsage.project_id == project_id,
                    TokenUsage.usage_date >= start,
                    TokenUsage.usage_date < end,
                )
            )
            return sum(row.tokens for row in result.scalars().all())
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Failed to read monthly usage: {exc}")
        return 0


async def check_quota(project_id: UUID) -> Dict[str, Any]:
    """
    Check whether ``project_id`` is still within its monthly token quota.

    Returns ``{"allowed": bool, "limit": int, "used": int, "reason": str|None}``.
    When quota enforcement is disabled or the limit is 0, everything is allowed.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)

    if not settings.quota_enabled:
        return {"allowed": True, "limit": 0, "used": 0, "reason": None, "enforced": False}

    limit = settings.default_monthly_token_quota
    try:
        async with get_db_session() as db:
            result = await db.execute(select(ProjectQuota).where(ProjectQuota.project_id == project_id))
            quota = result.scalar_one_or_none()
            if quota is not None:
                if not quota.is_enabled:
                    return {"allowed": True, "limit": 0, "used": 0, "reason": None, "enforced": False}
                limit = quota.monthly_token_limit
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Failed to read project quota: {exc}")

    used = await get_monthly_usage(project_id, now.year, now.month)

    if limit <= 0:
        return {"allowed": True, "limit": 0, "used": used, "reason": None, "enforced": False}

    if used >= limit:
        return {
            "allowed": False,
            "limit": limit,
            "used": used,
            "reason": f"Monthly token quota exceeded ({used}/{limit})",
            "enforced": True,
        }
    return {"allowed": True, "limit": limit, "used": used, "reason": None, "enforced": True}
