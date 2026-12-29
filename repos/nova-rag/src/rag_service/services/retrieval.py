# 2026-12-15
"""
Lightweight retrieval + citation + refusal pipeline for the chuank build.

Same core logic as the full service (RRF fusion, BM25 rerank, citation with
highlight, confidence-based refusal), but no database / pgvector dependency so
it can be tested standalone.
"""

import html
import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import bm25
from .faithfulness import faithfulness as calc_faithfulness


@dataclass
class Hit:
    document_id: str
    content: str
    semantic_score: float = 0.0
    keyword_score: float = 0.0
    rrf_score: float = 0.0
    page_number: Optional[int] = None
    section_title: Optional[str] = None
    source: Optional[str] = None
    source_url: Optional[str] = None
    allowed: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Citation:
    document_id: str
    source: Optional[str]
    page_number: Optional[int]
    section_title: Optional[str]
    score: float
    source_url: Optional[str] = None
    highlight: Optional[str] = None


@dataclass
class SearchOutcome:
    hits: List[Hit]
    citations: List[Citation]
    should_refuse: bool
    refusal_reason: Optional[str]
    faithfulness: Optional[float]
    search_type: str


def hybrid_search(
    query: str,
    semantic_hits: Sequence[Hit],
    keyword_hits: Sequence[Hit],
    limit: int = 10,
    min_confidence: float = 0.2,
    apply_bm25: bool = True,
    k: int = 60,
) -> SearchOutcome:
    """
    Fuse semantic + keyword hits with Reciprocal Rank Fusion, optionally
    re-rank with BM25, then attach citations and decide refusal.
    """
    scores: Dict[str, float] = {}
    cache: Dict[str, Hit] = {}

    for rank, hit in enumerate(semantic_hits):
        scores[hit.document_id] = scores.get(hit.document_id, 0.0) + 1.0 / (k + rank + 1)
        cache.setdefault(hit.document_id, hit)

    for rank, hit in enumerate(keyword_hits):
        scores[hit.document_id] = scores.get(hit.document_id, 0.0) + 1.0 / (k + rank + 1)
        cache.setdefault(hit.document_id, hit)

    if apply_bm25 and keyword_hits:
        ranked = bm25.rerank_with_bm25(query, [h.content for h in keyword_hits], limit)
        if ranked:
            best = ranked[0][1] or 1.0
            for idx, score in ranked:
                h = keyword_hits[idx]
                cache[h.document_id].metadata["bm25_score"] = round(score, 4)
                cache[h.document_id].keyword_score = round(min(1.0, score / best), 4)

    ordered_ids = sorted(scores, key=lambda doc_id: scores[doc_id], reverse=True)[:limit]
    hits = []
    for doc_id in ordered_ids:
        h = cache[doc_id]
        h.rrf_score = round(scores[doc_id], 6)
        if h.allowed:
            hits.append(h)

    citations = [make_citation(h, query) for h in hits]

    best_semantic = max((h.semantic_score for h in hits), default=0.0)
    should_refuse = not hits or best_semantic < min_confidence
    reason = None
    if should_refuse:
        reason = f"Confidence {best_semantic:.3f} below threshold {min_confidence:.3f}" if hits else "No hits"

    return SearchOutcome(
        hits=hits,
        citations=citations,
        should_refuse=should_refuse,
        refusal_reason=reason,
        faithfulness=None,
        search_type="hybrid_rrf_bm25" if apply_bm25 else "hybrid_rrf",
    )


def _highlight_terms(query: str) -> List[str]:
    if not query:
        return []
    terms = re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9_-]{3,}", query)
    return sorted(set(terms), key=len, reverse=True)[:8]


def highlight_text(text: str, query: str) -> str:
    """HTML-escape then wrap matched terms in <mark> (safe for rendering)."""
    escaped = html.escape(text or "")
    for term in _highlight_terms(query):
        escaped = re.sub(
            re.escape(html.escape(term)),
            lambda m: f"<mark>{m.group(0)}</mark>",
            escaped,
            flags=re.I,
        )
    return escaped


def make_citation(hit: Hit, query: str) -> Citation:
    return Citation(
        document_id=hit.document_id,
        source=hit.source,
        page_number=hit.page_number,
        section_title=hit.section_title,
        score=round(max(hit.semantic_score, hit.keyword_score), 4),
        source_url=hit.source_url,
        highlight=highlight_text(hit.content[:200], query),
    )


def evaluate(outcome: SearchOutcome, expected_answer: str) -> float:
    """Faithfulness of the retrieved chunks against a labelled answer."""
    return calc_faithfulness(expected_answer, [h.content for h in outcome.hits])


def filter_by_acl(hits: Sequence[Hit], denied_file_ids: Sequence[str]) -> List[Hit]:
    """Pre-filter: drop hits whose file is not visible to the caller."""
    denied = set(denied_file_ids)
    return [h for h in hits if h.document_id not in denied]
