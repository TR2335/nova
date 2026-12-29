# 2026-12-21
# ==========================================================================
# 模块定位：重排策略接线
# 输入 → 输出：EnhancementPipeline 的 (chunk_id, score) 列表 + 外部 rerank 回调
#               → 接好 rerank_strategy 的可调用 reranker
# 上游依赖：rerank_strategy（MMR/阈值/字段加权/时间衰减）、rerank（外部服务，可选）
# 下游调用：enhancement_pipeline（rerank 阶段）
# 典型用法：reranker = build_reranker(); pipe = EnhancementPipeline(reranker=reranker)
# ==========================================================================
"""把孤儿模块 rerank_strategy 接进增强管线。

EnhancementPipeline 的 reranker 签名是 Callable[[List[Tuple[str,float]]], List[...]]，
rerank_strategy 的 step 签名是 Callable[[List[Hit]], List[Hit]]，这里做一层适配：
把 (chunk_id, score) 转成 dict hit，跑完 MMR/阈值/加权/时间衰减后再转回去。
外部 rerank 服务不可用时自动降级（沿用 rerank.py 的熔断逻辑）。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from .rerank_strategy import (
    FieldWeighter,
    MMRDiversity,
    RerankPipeline,
    ThresholdFilter,
    TimeDecay,
)

Scored = List[Tuple[str, float]]


def _to_hits(scored: Sequence[Tuple[str, float]]) -> List[Dict[str, Any]]:
    return [{"chunk_id": cid, "score": float(score)} for cid, score in scored]


def _from_hits(hits: Sequence[Dict[str, Any]]) -> Scored:
    return [(str(h.get("chunk_id", "")), float(h.get("score", 0))) for h in hits]


def build_reranker(
    min_score: float = 0.0,
    weighted_fields: Optional[Dict[str, float]] = None,
    half_life_days: float = 30.0,
    mmr_lambda: float = 0.7,
) -> RerankPipeline:
    """按配置组装重排步骤：阈值 → 字段加权 → 时间衰减 → MMR 去冗余。"""
    return RerankPipeline([
        ThresholdFilter(min_score=min_score),
        FieldWeighter(weighted_fields or {}),
        TimeDecay(half_life_days=half_life_days),
        MMRDiversity(lambda_=mmr_lambda),
    ])


def as_pipeline_reranker(steps: Optional[Sequence[Any]] = None):
    """把 rerank_strategy 的步骤适配成 EnhancementPipeline 的 reranker 回调。"""
    if isinstance(steps, RerankPipeline):
        pipeline = steps
    elif steps is None:
        pipeline = RerankPipeline([])
    elif hasattr(steps, "apply"):
        pipeline = RerankPipeline([steps])
    else:
        pipeline = RerankPipeline(list(steps))
    def reranker(scored: Sequence[Tuple[str, float]]) -> Scored:
        return _from_hits(pipeline.apply(_to_hits(scored)))
    return reranker


def with_external_rerank(
    query: str,
    scored: Sequence[Tuple[str, float]],
    documents: Sequence[str],
    top_n: Optional[int] = None,
) -> Scored:
    """外部 rerank 服务可用时按相关性重排，不可用则原样返回（降级）。"""
    from .rerank import get_rerank_service

    service = get_rerank_service()
    if not service.enabled or not documents:
        return list(scored)
    import asyncio

    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("event loop closed")
        ranked = loop.run_until_complete(
            service.rerank(query, list(documents), top_n or len(documents))
        )
    except Exception:
        ranked = None
    if not ranked:
        return list(scored)
    ordered = [scored[idx][0] for idx, _ in ranked if 0 <= idx < len(scored)]
    score_map = {cid: s for cid, s in scored}
    return [(cid, score_map[cid]) for cid in ordered]


def compose_reranker(
    min_score: float = 0.0,
    weighted_fields: Optional[Dict[str, float]] = None,
    mmr_lambda: float = 0.7,
    query: str = "",
    documents: Optional[Sequence[str]] = None,
):
    """组合本地步骤 + 可选外部 rerank，返回 EnhancementPipeline 可用的回调。"""
    local = build_reranker(min_score, weighted_fields, mmr_lambda=mmr_lambda)

    def reranker(scored: Sequence[Tuple[str, float]]) -> Scored:
        result = as_pipeline_reranker(local)(scored)
        if query and documents:
            result = with_external_rerank(query, result, documents)
        return result
    return reranker
