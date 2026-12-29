"""
Governance endpoints: audit logs, token usage & quota, feedback, evaluation.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..database import get_db_session_dependency
from ..logging_config import get_logger
from ..models import AuditLog, EvalCase, Feedback, ProjectQuota, TokenUsage
from ..services.audit import get_monthly_usage
from ..services.search import get_search_service

router = APIRouter()
logger = get_logger(__name__)
settings = get_settings()


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class FeedbackCreateRequest(BaseModel):
    project_id: UUID
    collection_id: Optional[UUID] = None
    document_id: Optional[UUID] = None
    query: Optional[str] = None
    answer: Optional[str] = None
    rating: str = Field(..., pattern="^(up|down)$", description="up / down")
    reason: Optional[str] = None
    comment: Optional[str] = None
    user_id: Optional[str] = None


class FeedbackResponse(BaseModel):
    id: UUID
    rating: str
    created_at: datetime

    class Config:
        from_attributes = True


class QuotaUpdateRequest(BaseModel):
    project_id: UUID
    monthly_token_limit: int = Field(..., ge=0, description="0 = unlimited")
    is_enabled: bool = True


class EvalCaseCreateRequest(BaseModel):
    project_id: UUID
    collection_id: Optional[UUID] = None
    question: str = Field(..., min_length=1)
    expected_document_ids: Optional[List[str]] = None
    expected_answer: Optional[str] = None
    tags: Optional[List[str]] = None


class EvalCaseResponse(BaseModel):
    id: UUID
    question: str
    expected_document_ids: Optional[List[str]] = None
    expected_answer: Optional[str] = None

    class Config:
        from_attributes = True


class EvalRunRequest(BaseModel):
    project_id: UUID
    collection_id: Optional[UUID] = None
    limit: int = Field(default=10, ge=1, le=100)
    search_mode: str = Field(default="hybrid")
    case_ids: Optional[List[UUID]] = None


# ---------------------------------------------------------------------------
# Audit logs
# ---------------------------------------------------------------------------
@router.get("/audit-logs")
async def list_audit_logs(
    project_id: UUID = Query(..., description="Project ID"),
    action: Optional[str] = Query(None, description="Filter by action"),
    trace_id: Optional[str] = Query(None, description="Filter by trace ID"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Return audit records for a project (newest first)."""
    query = select(AuditLog).where(AuditLog.project_id == project_id)
    if action:
        query = query.where(AuditLog.action == action)
    if trace_id:
        query = query.where(AuditLog.trace_id == trace_id)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(
        query.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)
    )
    rows = result.scalars().all()

    return {
        "data": [
            {
                "id": str(r.id),
                "action": r.action,
                "actor": r.actor,
                "method": r.method,
                "path": r.path,
                "status_code": r.status_code,
                "duration_ms": r.duration_ms,
                "client_ip": r.client_ip,
                "request_id": r.request_id,
                "trace_id": r.trace_id,
                "hit_document_ids": r.hit_document_ids,
                "tokens_used": r.tokens_used,
                "estimated_cost_usd": float(r.estimated_cost_usd or 0),
                "request_summary": r.request_summary,
                "response_summary": r.response_summary,
                "extra": r.extra,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


# ---------------------------------------------------------------------------
# Token usage & quota
# ---------------------------------------------------------------------------
@router.get("/usage")
async def get_usage(
    project_id: UUID = Query(..., description="Project ID"),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Monthly token usage plus the configured quota."""
    now = datetime.now(timezone.utc)
    year = year or now.year
    month = month or now.month

    used = await get_monthly_usage(project_id, year, month)

    quota_result = await db.execute(select(ProjectQuota).where(ProjectQuota.project_id == project_id))
    quota = quota_result.scalar_one_or_none()

    return {
        "project_id": str(project_id),
        "year": year,
        "month": month,
        "tokens_used": used,
        "quota_enabled": settings.quota_enabled,
        "monthly_token_limit": quota.monthly_token_limit if quota else settings.default_monthly_token_quota,
        "quota_active": quota.is_enabled if quota else True,
    }


@router.put("/quota")
async def upsert_quota(
    payload: QuotaUpdateRequest,
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Create or update the monthly token quota of a project."""
    result = await db.execute(select(ProjectQuota).where(ProjectQuota.project_id == payload.project_id))
    quota = result.scalar_one_or_none()

    if quota is None:
        quota = ProjectQuota(
            project_id=payload.project_id,
            monthly_token_limit=payload.monthly_token_limit,
            is_enabled=payload.is_enabled,
        )
        db.add(quota)
    else:
        quota.monthly_token_limit = payload.monthly_token_limit
        quota.is_enabled = payload.is_enabled

    await db.commit()
    return {
        "project_id": str(payload.project_id),
        "monthly_token_limit": quota.monthly_token_limit,
        "is_enabled": quota.is_enabled,
    }


# ---------------------------------------------------------------------------
# Feedback
# ---------------------------------------------------------------------------
@router.post("/feedback", response_model=FeedbackResponse, status_code=201)
async def create_feedback(
    payload: FeedbackCreateRequest,
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Record a thumbs up / down on an answer or a retrieved chunk."""
    feedback = Feedback(**payload.model_dump())
    db.add(feedback)
    await db.commit()
    await db.refresh(feedback)
    return feedback


@router.post("/feedback/{feedback_id}/to-eval-case", response_model=EvalCaseResponse, status_code=201)
async def feedback_to_eval_case(
    feedback_id: UUID,
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """
    Promote a negative feedback item into an evaluation case.

    This is the feedback loop: a bad answer becomes a labelled question so the
    next evaluation run measures whether the fix actually worked.
    """
    result = await db.execute(select(Feedback).where(Feedback.id == feedback_id))
    feedback = result.scalar_one_or_none()
    if not feedback:
        raise HTTPException(status_code=404, detail="Feedback not found")
    if not feedback.query:
        raise HTTPException(status_code=400, detail="Feedback has no query to evaluate")

    case = EvalCase(
        project_id=feedback.project_id,
        collection_id=feedback.collection_id,
        question=feedback.query,
        expected_document_ids=[str(feedback.document_id)] if feedback.document_id else None,
        expected_answer=feedback.answer,
        tags=["from_feedback", feedback.reason or "down"],
    )
    db.add(case)
    await db.commit()
    await db.refresh(case)
    return case


@router.get("/feedback/stats")
async def feedback_stats(
    project_id: UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Aggregated feedback counts and the most common complaint reasons."""
    result = await db.execute(
        select(Feedback.rating, func.count()).where(Feedback.project_id == project_id).group_by(Feedback.rating)
    )
    counts = {rating: count for rating, count in result.all()}

    reason_result = await db.execute(
        select(Feedback.reason, func.count())
        .where(and_(Feedback.project_id == project_id, Feedback.rating == "down", Feedback.reason.isnot(None)))
        .group_by(Feedback.reason)
        .order_by(func.count().desc())
        .limit(10)
    )
    reasons = [{"reason": reason, "count": count} for reason, count in reason_result.all()]

    up = counts.get("up", 0)
    down = counts.get("down", 0)
    return {
        "project_id": str(project_id),
        "up": up,
        "down": down,
        "total": up + down,
        "satisfaction_rate": round(up / (up + down), 4) if (up + down) else None,
        "top_negative_reasons": reasons,
    }


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
@router.post("/eval/cases", response_model=EvalCaseResponse, status_code=201)
async def create_eval_case(
    payload: EvalCaseCreateRequest,
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """Add one labelled question to the evaluation set."""
    case = EvalCase(**payload.model_dump())
    db.add(case)
    await db.commit()
    await db.refresh(case)
    return case


@router.get("/eval/cases")
async def list_eval_cases(
    project_id: UUID = Query(..., description="Project ID"),
    collection_id: Optional[UUID] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """List evaluation cases."""
    query = select(EvalCase).where(
        and_(EvalCase.project_id == project_id, EvalCase.deleted_at.is_(None))
    )
    if collection_id:
        query = query.where(EvalCase.collection_id == collection_id)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(query.order_by(EvalCase.created_at.desc()).offset(offset).limit(limit))
    cases = result.scalars().all()

    return {
        "data": [
            {
                "id": str(c.id),
                "question": c.question,
                "expected_document_ids": c.expected_document_ids,
                "expected_answer": c.expected_answer,
                "tags": c.tags,
                "collection_id": str(c.collection_id) if c.collection_id else None,
            }
            for c in cases
        ],
        "total": total,
    }


@router.post("/eval/run")
async def run_evaluation(
    payload: EvalRunRequest,
    db: AsyncSession = Depends(get_db_session_dependency),
):
    """
    Run the evaluation set against the live search pipeline.

    Reports hit rate, recall@k, MRR and the refusal rate — enough to tell
    whether a config change (chunk size, rerank, threshold ...) helped.
    """
    query = select(EvalCase).where(
        and_(EvalCase.project_id == payload.project_id, EvalCase.deleted_at.is_(None))
    )
    if payload.collection_id:
        query = query.where(EvalCase.collection_id == payload.collection_id)
    if payload.case_ids:
        query = query.where(EvalCase.id.in_(payload.case_ids))

    result = await db.execute(query)
    cases = result.scalars().all()
    if not cases:
        raise HTTPException(status_code=404, detail="No evaluation cases found")

    search_service = get_search_service()
    per_case: List[Dict[str, Any]] = []
    hits = 0
    reciprocal_sum = 0.0
    recall_sum = 0.0
    refusals = 0
    faithfulness_sum = 0.0
    faithfulness_cases = 0

    for case in cases:
        expected = set(case.expected_document_ids or [])
        if payload.search_mode == "embedding":
            response = await search_service.semantic_search(
                query=case.question,
                project_id=payload.project_id,
                collection_id=case.collection_id or payload.collection_id,
                limit=payload.limit,
            )
        elif payload.search_mode == "fulltext":
            response = await search_service.keyword_search(
                query=case.question,
                project_id=payload.project_id,
                collection_id=case.collection_id or payload.collection_id,
                limit=payload.limit,
            )
        else:
            response = await search_service.hybrid_search(
                query=case.question,
                project_id=payload.project_id,
                collection_id=case.collection_id or payload.collection_id,
                limit=payload.limit,
            )

        retrieved = [str(r.document_id) for r in response.results]
        if response.search_metadata.should_refuse:
            refusals += 1

        if expected:
            matched = expected & set(retrieved)
            hit = bool(matched)
            recall = len(matched) / len(expected)
            first_rank = next((i + 1 for i, doc_id in enumerate(retrieved) if doc_id in expected), None)
            reciprocal = 1.0 / first_rank if first_rank else 0.0
        else:
            # No labels: only report whether anything came back
            hit = bool(retrieved)
            recall = 1.0 if retrieved else 0.0
            reciprocal = 1.0 if retrieved else 0.0

        hits += 1 if hit else 0
        recall_sum += recall
        reciprocal_sum += reciprocal

        # Faithfulness: how much of the expected answer is supported by hits
        case_faithfulness = None
        if case.expected_answer:
            from ..services.faithfulness import faithfulness as calc_faithfulness

            case_faithfulness = calc_faithfulness(
                case.expected_answer,
                [r.content_preview for r in response.results],
            )
            faithfulness_sum += case_faithfulness
            faithfulness_cases += 1

        per_case.append(
            {
                "case_id": str(case.id),
                "question": case.question,
                "hit": hit,
                "recall": round(recall, 4),
                "reciprocal_rank": round(reciprocal, 4),
                "retrieved": retrieved[:5],
                "should_refuse": response.search_metadata.should_refuse,
                "faithfulness": case_faithfulness,
            }
        )

    total = len(cases)
    return {
        "total_cases": total,
        "hit_rate": round(hits / total, 4),
        "recall_at_k": round(recall_sum / total, 4),
        "mrr": round(reciprocal_sum / total, 4),
        "refusal_rate": round(refusals / total, 4),
        "faithfulness": round(faithfulness_sum / faithfulness_cases, 4) if faithfulness_cases else None,
        "faithfulness_cases": faithfulness_cases,
        "k": payload.limit,
        "search_mode": payload.search_mode,
        "cases": per_case,
    }
