# 2026-12-22
# ==========================================================================
# 模块定位：检索增强总管线（D4 升级：新增 cluster / recommend 阶段）
# 输入 → 输出：多路排名 → PipelineResult（hits + clusters + recommendations）
# 上游依赖：fusion / smart_cache / rerank_pipeline / result_cluster / similar_recommend
# 下游调用：端到端检索入口
# 典型用法：EnhancementPipeline(cluster=..., recommend=...).run(query, rankings)
# ==========================================================================
"""检索增强总管线：改写 → 融合 → ACL → 重排 → 聚类去重 → 推荐 → 缓存。

2026-12-21 升级：新增 cluster / recommend 两个可选阶段并透传结果；
原有 8 个测试的接口与行为保持不变（新阶段默认不启用）。

"""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .bm25 import rerank_with_bm25
from .fusion import FusionStrategy, ReciprocalRankFusion
from .smart_cache import EvictionPolicy, SmartCache


@dataclass
class StageTrace:
    name: str
    input_count: int
    output_count: int
    elapsed_ms: float


@dataclass
class PipelineResult:
    hits: List[Tuple[str, float]]
    query: str
    cache_hit: bool
    stages: List[StageTrace] = field(default_factory=list)
    clusters: List[Any] = field(default_factory=list)
    recommendations: List[Any] = field(default_factory=list)

    def summary(self) -> Dict[str, Any]:
        return {
            "hits": len(self.hits),
            "query": self.query,
            "cache_hit": self.cache_hit,
            "stages": [s.name for s in self.stages],
            "clusters": len(self.clusters),
            "recommendations": len(self.recommendations),
        }


class EnhancementPipeline:
    """Compose retrieval enhancement stages into one callable pipeline."""

    def __init__(
        self,
        fusion: Optional[FusionStrategy] = None,
        query_rewriter: Optional[Callable[[str], str]] = None,
        acl_filter: Optional[Callable[[str, Sequence[Tuple[str, float]]], List[Tuple[str, float]]]] = None,
        reranker: Optional[Callable[[List[Tuple[str, float]]], List[Tuple[str, float]]]] = None,
        cache: Optional[SmartCache] = None,
        top_k: int = 10,
        cluster: Optional[Callable[[List[Tuple[str, float]]], List[Tuple[str, float]]]] = None,
        recommend: Optional[Callable[[str, List[Tuple[str, float]]], List[Any]]] = None,
    ) -> None:
        self.fusion = fusion or ReciprocalRankFusion()
        self.rewriter = query_rewriter
        self.acl_filter = acl_filter
        self.reranker = reranker
        self.cache = cache
        self.top_k = top_k
        self.cluster = cluster
        self.recommend = recommend

    def run(
        self,
        query: str,
        rankings: Sequence[Sequence[str]],
        principal: str = "public",
    ) -> PipelineResult:
        import time

        stages: List[StageTrace] = []
        hit_cache = False
        final_query = self.rewriter(query) if self.rewriter else query

        cached = None
        if self.cache:
            key = f"{principal}|{final_query}"
            cached = self.cache.get(key)
            hit_cache = cached is not None

        if hit_cache:
            return PipelineResult(hits=list(cached), query=final_query, cache_hit=True)

        t0 = time.perf_counter()
        fused = self.fusion.fuse(rankings)
        stages.append(StageTrace("fusion", sum(len(r) for r in rankings), len(fused),
                                 (time.perf_counter() - t0) * 1000))

        current = fused
        if self.acl_filter:
            t0 = time.perf_counter()
            before = len(current)
            current = self.acl_filter(principal, current)
            stages.append(StageTrace("acl", before, len(current),
                                     (time.perf_counter() - t0) * 1000))

        if self.reranker:
            t0 = time.perf_counter()
            before = len(current)
            current = self.reranker(current)
            stages.append(StageTrace("rerank", before, len(current),
                                     (time.perf_counter() - t0) * 1000))

        clusters: List[Any] = []
        if self.cluster:
            t0 = time.perf_counter()
            before = len(current)
            current = self.cluster(current)
            clusters = list(current)
            stages.append(StageTrace("cluster", before, len(current),
                                     (time.perf_counter() - t0) * 1000))

        current = current[: self.top_k]

        recommendations: List[Any] = []
        if self.recommend:
            t0 = time.perf_counter()
            recommendations = list(self.recommend(final_query, current))
            stages.append(StageTrace("recommend", len(current), len(recommendations),
                                     (time.perf_counter() - t0) * 1000))

        if self.cache:
            self.cache.put(f"{principal}|{final_query}", current)

        return PipelineResult(hits=list(current), query=final_query,
                              cache_hit=False, stages=stages,
                              clusters=clusters, recommendations=recommendations)



