# 2026-12-28
# ==========================================================================
# 模块定位：生产检索增强适配层（D8：回迁模块 ↔ SearchResult 形态适配）
# 输入 → 输出：List[SearchResult] + query → 去重/重排/推荐增强结果
# 上游依赖：result_cluster / rerank_pipeline / similar_recommend / schemas.search
# 下游调用：SearchService.hybrid_search（后处理）、生产实链冒烟
# 典型用法：out = await enhance_search_results(docs, query)
# ==========================================================================
"""把 chuank 回迁的同步纯内存模块适配成生产 async + SearchResult 接口。

设计约束（见项目文档-2026-12-25 第五节）：
- 不替换生产 SearchService._attach_citations / _refusal_fields / QueryProcessor
- 所有增强全程异常安全降级，失败即返回原始结果，不影响主链路
- RRF 分数只用于排序，拒答置信度仍由生产 raw semantic similarity 决定
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..schemas.search import SearchResult
from . import rerank_pipeline, result_cluster, similar_recommend


def to_hit(result: SearchResult) -> Dict[str, Any]:
    """SearchResult → 回迁模块使用的 hit dict。"""
    return {
        "chunk_id": str(result.document_id),
        "content": result.content_preview or "",
        "score": float(result.relevance_score),
        "metadata": {
            "section_title": result.document_title,
            "file_id": str(result.file_id) if result.file_id else None,
            **(result.metadata or {}),
        },
    }


def from_hits(hits: Sequence[Dict[str, Any]], original: Sequence[SearchResult]) -> List[SearchResult]:
    """按 chunk_id 把 hit dict 映射回原始 SearchResult 顺序与对象。"""
    lookup = {str(r.document_id): r for r in original}
    out: List[SearchResult] = []
    for h in hits:
        r = lookup.get(str(h.get("chunk_id")))
        if r is not None:
            out.append(r)
    return out


async def apply_cluster_dedupe(
    results: Sequence[SearchResult],
    threshold: float = 0.95,
) -> List[SearchResult]:
    """相似结果聚类去重，保留高分代表块；保守阈值避免误删。"""
    if len(results) <= 1:
        return list(results)
    hits = [to_hit(r) for r in results]
    try:
        kept = result_cluster.dedupe_hits(hits, threshold=threshold)
        mapped = from_hits(kept, results)
        return mapped or list(results)
    except Exception:
        return list(results)


async def apply_rerank(
    results: Sequence[SearchResult],
    min_score: float = 0.0,
) -> List[SearchResult]:
    """用回迁的 rerank_pipeline 对结果重排（RRF 兼容阈值，默认不过滤）。"""
    if not results:
        return []
    try:
        reranker = rerank_pipeline.as_pipeline_reranker(
            rerank_pipeline.build_reranker(min_score=min_score)
        )
        scored = reranker([(str(r.document_id), float(r.relevance_score)) for r in results])
        lookup = {str(r.document_id): r for r in results}
        out = [lookup[cid] for cid, _ in scored if cid in lookup]
        return out or list(results)
    except Exception:
        return list(results)


async def recommend_related(
    results: Sequence[SearchResult],
    candidates: Sequence[SearchResult],
    top_k: int = 3,
    min_score: float = 0.0,
) -> List[Tuple[str, float]]:
    """基于命中片段从候选池推荐相关块，排除已命中项。"""
    if not results or not candidates:
        return []
    try:
        hit_ids = {str(r.document_id) for r in results}
        pool = [to_hit(c) for c in candidates if str(c.document_id) not in hit_ids]
        recs = similar_recommend.recommend(
            [to_hit(r) for r in results], pool, top_k=top_k, min_score=min_score
        )
        return [(r.chunk_id, r.score) for r in recs]
    except Exception:
        return []


async def enhance_search_results(
    results: Sequence[SearchResult],
    query: str,
    enable_cluster: bool = True,
    enable_rerank: bool = False,
    cluster_threshold: float = 0.95,
) -> Dict[str, Any]:
    """主流程挂接入口：聚类去重 + 可选重排，返回增强结果与轨迹。"""
    current: List[SearchResult] = list(results)
    stages: List[str] = []
    if enable_cluster and current:
        current = await apply_cluster_dedupe(current, threshold=cluster_threshold)
        stages.append("cluster")
    if enable_rerank and current:
        current = await apply_rerank(current)
        stages.append("rerank")
    return {
        "results": current,
        "query": query,
        "stages": stages,
        "deduped": len(results) - len(current),
    }
