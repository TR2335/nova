# 2026-12-22
# ==========================================================================
# 模块定位：相似推荐
# 输入 → 输出：命中片段 + 候选片段池 → 相关推荐列表（带推荐理由）
# 上游依赖：result_cluster.similarity（复用字符 bigram 相似度）
#todo 下游调用：enhancement_pipeline（recommend 阶段）
# 典型用法：recs = recommend(hits, corpus, top_k=3)
# ==========================================================================
"""基于命中片段的相关推荐：同章节 / 同主题优先，内容相似兜底。

不调用 embedding 服务——用现有 result_cluster 的字符 bigram 相似度，
加上 metadata 里的 section_title / tags 做加权，纯内存可测。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from .result_cluster import similarity

Hit = Dict[str, Any]


@dataclass
class Recommendation:
    chunk_id: str
    score: float
    reason: str
    content: str = ""


def _meta(hit: Hit) -> Dict[str, Any]:
    meta = hit.get("metadata") or {}
    return meta if isinstance(meta, dict) else {}


def _section(hit: Hit) -> str:
    return str(_meta(hit).get("section_title") or hit.get("section_title") or "")


def _tags(hit: Hit) -> set[str]:
    raw = _meta(hit).get("tags") or hit.get("tags") or []
    if isinstance(raw, str):
        raw = [raw]
    return {str(t) for t in raw}


def score_candidate(candidate: Hit, hits: Sequence[Hit], section_bonus: float = 0.25,
                    tag_bonus: float = 0.15) -> tuple[float, str]:
    """给候选打分：内容相似 + 同章节 + 同标签，返回 (分数, 理由)。"""
    base = max((similarity(candidate, h) for h in hits), default=0.0)
    reasons = ["内容相似"]

    c_section = _section(candidate)
    if c_section and any(_section(h) == c_section for h in hits):
        base += section_bonus
        reasons.append("同章节")

    c_tags = _tags(candidate)
    if c_tags and any(c_tags & _tags(h) for h in hits):
        base += tag_bonus
        reasons.append("同标签")

    return round(base, 4), " + ".join(reasons)


def recommend(
    hits: Sequence[Hit],
    corpus: Sequence[Hit],
    top_k: int = 3,
    min_score: float = 0.05,
    exclude_hits: bool = True,
) -> List[Recommendation]:
    """从候选池里挑与命中片段最相关的推荐，排除已命中的块。"""
    if not hits or not corpus:
        return []
    seen = {str(h.get("chunk_id", "")) for h in hits} if exclude_hits else set()
    scored: List[Recommendation] = []
    for candidate in corpus:
        cid = str(candidate.get("chunk_id", ""))
        if cid in seen:
            continue
        score, reason = score_candidate(candidate, hits)
        if score >= min_score:
            scored.append(Recommendation(
                chunk_id=cid,
                score=score,
                reason=reason,
                content=str(candidate.get("content", "")),

            ))
    scored.sort(key=lambda r: r.score, reverse=True)
    return scored[:top_k]


def recommend_by_section(hits: Sequence[Hit], corpus: Sequence[Hit],
                         top_k: int = 3) -> List[Recommendation]:
    """只按同章节推荐，推荐理由固定。"""
    sections = {_section(h) for h in hits if _section(h)}
    out: List[Recommendation] = []
    for candidate in corpus:
        cid = str(candidate.get("chunk_id", ""))
        if cid in {str(h.get("chunk_id", "")) for h in hits}:
            continue
        if _section(candidate) in sections:
            out.append(Recommendation(
                chunk_id=cid, score=1.0, reason="同章节",
                content=str(candidate.get("content", "")),
            ))
    return out[:top_k]








