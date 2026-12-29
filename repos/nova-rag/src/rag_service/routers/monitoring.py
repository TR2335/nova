"""
Monitoring and metrics endpoints.
"""

import time
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest

from ..config import get_settings
from ..schemas.common import MetricsResponse

router = APIRouter()


@router.get("/metrics")
async def prometheus_metrics():
    """
    Prometheus metrics endpoint.
    
    Returns metrics in Prometheus format for monitoring and alerting.
    """
    settings = get_settings()
    
    if not settings.metrics_enabled:
        return {"message": "Metrics collection is disabled"}
    
    # Generate Prometheus metrics
    metrics_data = generate_latest(REGISTRY)
    
    from fastapi import Response
    return Response(
        content=metrics_data,
        media_type=CONTENT_TYPE_LATEST
    )


@router.get("/metrics/json", response_model=MetricsResponse)
async def json_metrics():
    """
    JSON metrics endpoint for custom monitoring dashboards.
    
    Returns application metrics in JSON format.
    """
    settings = get_settings()
    
    if not settings.metrics_enabled:
        return {"message": "Metrics collection is disabled"}
    
    # TODO: Implement actual metrics collection
    # This is a placeholder implementation
    metrics = {
        "requests_total": 1234,
        "requests_per_second": 12.5,
        "response_time_p95": 150.0,
        "active_connections": 25,
        "documents_processed": 5678,
        "embeddings_generated": 9012,
        "database_connections": 15,
        "redis_connections": 5,
        "vector_db_operations": 345,
        "file_uploads_total": 123,
        "search_queries_total": 456,
        "errors_total": 12,
        "uptime_seconds": time.time() - 1000,  # Placeholder
    }
    
    return MetricsResponse(
        metrics=metrics,
        timestamp=datetime.utcnow().isoformat()
    )


@router.get("/dashboard")
async def dashboard(project_id: Optional[str] = None):
    """
    Global monitoring dashboard.

    Aggregates the numbers a RAG operations team actually needs:
    indexing queue, document/vector counts, search latency, connector sync
    health, token usage, feedback and circuit breaker state.
    """
    from sqlalchemy import func, select

    from ..database import get_db_session
    from ..models import Connector, Feedback, File as FileModel, FileDocument, TokenUsage
    from ..services.circuit_breaker import all_breakers

    settings = get_settings()
    data: dict = {
        "timestamp": datetime.utcnow().isoformat(),
        "config": {
            "rerank_enabled": settings.rerank_enabled,
            "acl_enabled": settings.acl_enabled,
            "guardrails_enabled": settings.guardrails_enabled,
            "pii_masking_enabled": settings.pii_masking_enabled,
            "audit_enabled": settings.audit_enabled,
            "quota_enabled": settings.quota_enabled,
        },
        "circuit_breakers": all_breakers(),
    }

    try:
        async with get_db_session() as db:
            # Indexing queue: files by status
            status_rows = await db.execute(
                select(FileModel.status, func.count()).group_by(FileModel.status)
            )
            data["files_by_status"] = {status: count for status, count in status_rows.all()}

            # Vector index size
            doc_count = await db.execute(select(func.count()).select_from(FileDocument))
            embedded_count = await db.execute(
                select(func.count()).select_from(FileDocument).where(FileDocument.embedding.isnot(None))
            )
            data["index"] = {
                "chunks": doc_count.scalar() or 0,
                "chunks_with_embedding": embedded_count.scalar() or 0,
            }

            # Connector sync health
            connector_rows = await db.execute(
                select(Connector.last_status, func.count())
                .where(Connector.deleted_at.is_(None))
                .group_by(Connector.last_status)
            )
            data["connectors"] = {status or "never_run": count for status, count in connector_rows.all()}

            # Token usage (last 30 days)
            from datetime import timedelta

            since = datetime.utcnow().date() - timedelta(days=30)
            usage_rows = await db.execute(
                select(func.coalesce(func.sum(TokenUsage.tokens), 0), func.coalesce(func.sum(TokenUsage.requests), 0))
                .where(TokenUsage.usage_date >= since)
            )
            tokens, requests = usage_rows.one()
            data["usage_30d"] = {"tokens": int(tokens or 0), "requests": int(requests or 0)}

            # Feedback
            feedback_rows = await db.execute(select(Feedback.rating, func.count()).group_by(Feedback.rating))
            counts = {rating: count for rating, count in feedback_rows.all()}
            up, down = counts.get("up", 0), counts.get("down", 0)
            data["feedback"] = {
                "up": up,
                "down": down,
                "satisfaction_rate": round(up / (up + down), 4) if (up + down) else None,
            }

            # Search latency from audit logs
            from ..models import AuditLog

            latency_rows = await db.execute(
                select(
                    func.count(),
                    func.coalesce(func.avg(AuditLog.duration_ms), 0),
                    func.coalesce(func.max(AuditLog.duration_ms), 0),
                ).where(AuditLog.action == "search")
            )
            count, avg_ms, max_ms = latency_rows.one()
            data["search"] = {
                "calls": int(count or 0),
                "avg_latency_ms": round(float(avg_ms or 0), 2),
                "max_latency_ms": int(max_ms or 0),
            }

            # API success rate (all audited actions)
            from sqlalchemy import Integer as SAInteger, case as sacase

            api_rows = await db.execute(
                select(
                    func.count(),
                    func.sum(func.cast(sacase((AuditLog.status_code >= 200, 1), else_=0), SAInteger)),
                )
            )
            total_calls, success_calls = api_rows.one()
            total_calls = int(total_calls or 0)
            success_calls = int(success_calls or 0)
            data["api"] = {
                "calls": total_calls,
                "success": success_calls,
                "failed": total_calls - success_calls,
                "success_rate": round(success_calls / total_calls, 4) if total_calls else None,
            }
    except Exception as exc:  # noqa: BLE001 - dashboard must never 500
        data["error"] = str(exc)

    # Alerts derived from the metrics above
    alerts: List[dict] = []
    files_by_status = data.get("files_by_status", {})
    failed_files = files_by_status.get("failed", 0)
    if failed_files:
        alerts.append({"level": "warning", "message": f"{failed_files} files failed to process"})
    index_info = data.get("index", {})
    if index_info.get("chunks", 0) > index_info.get("chunks_with_embedding", 0):
        alerts.append({
            "level": "warning",
            "message": f"{index_info['chunks'] - index_info['chunks_with_embedding']} chunks have no embedding",
        })
    connectors = data.get("connectors", {})
    if connectors.get("failed"):
        alerts.append({"level": "warning", "message": f"{connectors['failed']} connectors in failed state"})
    search = data.get("search", {})
    if search.get("max_latency_ms", 0) > 5000:
        alerts.append({"level": "warning", "message": f"Search max latency {search['max_latency_ms']}ms exceeds 5s"})
    api = data.get("api", {})
    if api.get("success_rate") is not None and api["success_rate"] < 0.95:
        alerts.append({"level": "critical", "message": f"API success rate {api['success_rate']:.1%} below 95%"})
    for name, breaker in data.get("circuit_breakers", {}).items():
        if breaker.get("state") == "open":
            alerts.append({"level": "critical", "message": f"Circuit breaker '{name}' is open"})

    data["alerts"] = alerts
    return data
