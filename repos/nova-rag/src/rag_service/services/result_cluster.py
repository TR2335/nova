# 2026-12-21
# ==========================================================================
# 模块定位：检索结果聚类去重
# 输入 → 输出：命中列表（chunk_id + content/vector + score） → 簇列表 + 去重后列表
# 上游依赖：无（纯 Python）
# 下游调用：enhancement_pipeline（cluster 阶段）
# 典型用法：clusters = cluster_hits(hits, threshold=0.82); clean = dedupe_hits(hits)
# ==========================================================================
"""检索结果聚类去重：把语义/字面高度相似的命中合并成一个代表块。

贪心聚类：按分数降序取代表，其余命中与已有代表算相似度，超过阈值归入该簇；
否则自己开新簇。相似度优先用 vector 余弦，没有向量时用字符 bigram Jaccard，
这样纯文本场景也能跑，不依赖 embedding 服务。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

Hit = Dict[str, Any]


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def _bigrams(text: str) -> set[str]:
    normalized = "".join(ch for ch in (text or "").lower() if not ch.isspace())
    if len(normalized) < 2:
        return {normalized} if normalized else set()
    return {normalized[i:i + 2] for i in range(len(normalized) - 1)}


def similarity(a: Hit, b: Hit, mode: str = "auto") -> float:
    """两个命中的相似度：vector 余弦优先，回退字符 bigram Jaccard。"""
    if mode in ("auto", "vector"):
        av, bv = a.get("vector"), b.get("vector")
        if av and bv:
            return _cosine(av, bv)
        if mode == "vector":
            return 0.0
    sa, sb = _bigrams(str(a.get("content", ""))), _bigrams(str(b.get("content", "")))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


@dataclass
class Cluster:
    representative: Hit
    members: List[Hit] = field(default_factory=list)
    score: float = 0.0

    @property
    def size(self) -> int:
        return 1 + len(self.members)

    @property
    def chunk_ids(self) -> List[str]:
        return [str(self.representative.get("chunk_id", ""))] + [
            str(m.get("chunk_id", "")) for m in self.members
        ]


def cluster_hits(
    hits: Sequence[Hit],
    threshold: float = 0.82,
    mode: str = "auto",
) -> List[Cluster]:
    """贪心聚类：分数高的先当代表，相似命中并入。"""
    ordered = sorted(hits, key=lambda h: float(h.get("score", 0)), reverse=True)
    clusters: List[Cluster] = []
    for hit in ordered:
        placed = False
        for cluster in clusters:
            if similarity(hit, cluster.representative, mode) >= threshold:
                cluster.members.append(hit)
                placed = True
                break
        if not placed:
            clusters.append(Cluster(representative=hit, score=float(hit.get("score", 0))))
    return clusters


def dedupe_hits(
    hits: Sequence[Hit],
    threshold: float = 0.82,
    mode: str = "auto",
    keep_top: int = 10,
) -> List[Hit]:
    """去重后只保留每簇代表块，并写入 duplicate_count / merged_ids。"""
    result: List[Hit] = []
    for cluster in cluster_hits(hits, threshold, mode)[:keep_top]:
        rep = dict(cluster.representative)
        rep["duplicate_count"] = cluster.size - 1
        rep["merged_ids"] = [str(m.get("chunk_id", "")) for m in cluster.members]
        result.append(rep)
    return result


def cluster_stats(clusters: Sequence[Cluster]) -> Dict[str, float]:
    """聚类统计：簇数、压缩率、最大簇。"""
    if not clusters:
        return {"clusters": 0, "total_hits": 0, "compression": 0.0, "max_cluster": 0}
    total = sum(c.size for c in clusters)
    return {
        "clusters": float(len(clusters)),
        "total_hits": float(total),
        "compression": round(1.0 - len(clusters) / total, 4) if total else 0.0,
        "max_cluster": float(max(c.size for c in clusters)),
    }
