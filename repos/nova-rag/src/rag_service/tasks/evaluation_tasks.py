"""
Celery tasks for the governance plane: periodic evaluation runs.

Runs every configured interval (``EVAL_INTERVAL_SECONDS``), evaluates all
projects that have labelled evaluation cases, and writes a summary audit log.
"""

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List
from uuid import UUID

from sqlalchemy import select

from .celery_app import celery_app
from ..config import get_settings
from ..database import get_db_session, reset_db_state
from ..logging_config import get_logger
from ..models import EvalCase, ProjectQuota
from ..services.search import get_search_service

logger = get_logger(__name__)
settings = get_settings()


async def evaluate_project_async(project_id: UUID, limit: int = 10) -> Dict[str, Any]:
    """Evaluate all cases of one project and return aggregate metrics."""
    from ..services.faithfulness import faithfulness as calc_faithfulness
    async with get_db_session() as db:
        result = await db.execute(
            select(EvalCase).where(
                EvalCase.project_id == project_id,
                EvalCase.deleted_at.is_(None),
            )
        )
        cases = result.scalars().all()

    if not cases:
        return {"project_id": str(project_id), "skipped": True}

    search_service = get_search_service()
    hits = 0
    recall_sum = 0.0
    reciprocal_sum = 0.0
    refusals = 0
    faithfulness_sum = 0.0
    faithfulness_cases = 0

    for case in cases:
        expected = set(case.expected_document_ids or [])
        response = await search_service.hybrid_search(
            query=case.question,
            project_id=project_id,
            collection_id=case.collection_id,
            limit=limit,
        )
        retrieved = [str(r.document_id) for r in response.results]
        if response.search_metadata.should_refuse:
            refusals += 1

        if expected:
            matched = expected & set(retrieved)
            hits += 1 if matched else 0
            recall_sum += len(matched) / len(expected)
            rank = next((i + 1 for i, doc in enumerate(retrieved) if doc in expected), None)
            reciprocal_sum += 1.0 / rank if rank else 0.0

        if case.expected_answer:
            faithfulness_sum += calc_faithfulness(
                case.expected_answer,
                [r.content_preview for r in response.results],
            )
            faithfulness_cases += 1

    total = len(cases)
    return {
        "project_id": str(project_id),
        "cases": total,
        "hit_rate": round(hits / total, 4),
        "recall_at_k": round(recall_sum / total, 4),
        "mrr": round(reciprocal_sum / total, 4),
        "refusal_rate": round(refusals / total, 4),
        "faithfulness": round(faithfulness_sum / faithfulness_cases, 4) if faithfulness_cases else None,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }


async def _run_periodic_evaluation_async() -> Dict[str, Any]:
    """Evaluate all projects that have evaluation cases."""
    from ..services.audit import write_audit_log

    async with get_db_session() as db:
        result = await db.execute(
            select(EvalCase.project_id).where(EvalCase.deleted_at.is_(None)).distinct()
        )
        project_ids = [row for row in result.scalars().all()]

    summaries = []
    for project_id in project_ids:
        try:
            summary = await evaluate_project_async(project_id)
            if not summary.get("skipped"):
                summaries.append(summary)
                await write_audit_log(
                    action="evaluation_run",
                    project_id=project_id,
                    actor="celery-beat",
                    status_code=200,
                    extra=summary,
                )
        except Exception as exc:  # noqa: BLE001 - one project must not stop others
            logger.warning(f"Periodic evaluation failed for project {project_id}: {exc}")

    return {"projects_evaluated": len(summaries), "summaries": summaries}


@celery_app.task(name="run_periodic_evaluation_task")
def run_periodic_evaluation_task() -> Dict[str, Any]:
    """Celery entry point for scheduled evaluation."""
    try:
        reset_db_state()
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(_run_periodic_evaluation_async())
        finally:
            reset_db_state()
            loop.close()
    except Exception as exc:  # noqa: BLE001
        logger.error(f"run_periodic_evaluation_task failed: {exc}")
        return {"error": str(exc), "projects_evaluated": 0}


@celery_app.task(name="evaluate_project_task")
def evaluate_project_task(project_id: str) -> Dict[str, Any]:
    """Evaluate one project on demand."""
    try:
        reset_db_state()
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(evaluate_project_async(UUID(project_id)))
        finally:
            reset_db_state()
            loop.close()
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc), "project_id": project_id}
