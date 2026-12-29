"""
Optional rerank service.

Talks to any HTTP rerank API that follows the widely used
``POST {base_url}/rerank`` shape (Cohere / Jina / local TEI / vLLM):

    request  -> {"model": ..., "query": ..., "documents": [...], "top_n": n}
    response -> {"results": [{"index": 0, "relevance_score": 0.91}, ...]}

If rerank is disabled, misconfigured, times out or the circuit breaker is open,
the caller keeps the original ordering — rerank is a pure quality boost and must
never break retrieval.
"""

import asyncio
from typing import Any, Dict, List, Optional, Tuple

import httpx

from ..config import get_settings
from ..logging_config import get_logger
from .circuit_breaker import get_breaker

logger = get_logger(__name__)


class RerankService:
    """Thin async client around a generic rerank HTTP endpoint."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def enabled(self) -> bool:
        s = self.settings
        return bool(s.rerank_enabled and s.rerank_base_url)

    async def rerank(
        self,
        query: str,
        documents: List[str],
        top_n: Optional[int] = None,
    ) -> Optional[List[Tuple[int, float]]]:
        """
        Re-score ``documents`` against ``query``.

        Returns a list of ``(original_index, score)`` sorted by score descending,
        or ``None`` when rerank is unavailable — the caller should then keep its
        own ranking.
        """
        if not self.enabled or not documents:
            return None

        settings = self.settings
        breaker = get_breaker("rerank")
        if not breaker.allow():
            logger.warning("Rerank skipped: circuit breaker open")
            return None

        url = f"{settings.rerank_base_url.rstrip('/')}/rerank"
        payload: Dict[str, Any] = {
            "model": settings.rerank_model,
            "query": query,
            "documents": documents,
            "top_n": top_n or min(len(documents), settings.rerank_top_n),
        }
        headers = {"Content-Type": "application/json"}
        if settings.rerank_api_key:
            headers["Authorization"] = f"Bearer {settings.rerank_api_key}"

        try:
            async with httpx.AsyncClient(timeout=settings.rerank_timeout) as client:
                response = await client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:  # noqa: BLE001 - rerank must never break search
            breaker.record_failure()
            logger.warning(f"Rerank request failed, keeping original order: {exc}")
            return None

        breaker.record_success()

        results = data.get("results") or data.get("data") or []
        scored: List[Tuple[int, float]] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            idx = item.get("index")
            score = item.get("relevance_score", item.get("score"))
            if idx is None or score is None:
                continue
            try:
                scored.append((int(idx), float(score)))
            except (TypeError, ValueError):
                continue

        if not scored:
            logger.warning("Rerank response contained no usable results")
            return None

        scored.sort(key=lambda x: x[1], reverse=True)
        return scored


_rerank_service: Optional[RerankService] = None


def get_rerank_service() -> RerankService:
    global _rerank_service
    if _rerank_service is None:
        _rerank_service = RerankService()
    return _rerank_service
