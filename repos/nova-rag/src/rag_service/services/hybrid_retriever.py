# 2026-12-18
"""把两路召回 + RRF 融合封装成一个统一检索器。

存储分层（延续 faiss_store 的拆解）：
  * FAISS 只存向量 + chunk_id
  * 业务库（此处 dict 模拟 PG）存正文/元数据
  * 融合后通过 chunk_id 回连正文返回

重建说明：2026-12-18 整理目录时原文件被兼容层覆盖，依据 pyc 反汇编的
接口签名与测试期望重建，功能等价。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from ..logging_config import get_logger
from . import bm25
from .faiss_store import FaissVectorStore, TfidfEmbedder

logger = get_logger(__name__)


@dataclass
class RetrievalHit:
    chunk_id: str
    content: str
    score: float
    vector_score: float = 0.0
    bm25_score: float = 0.0
    source: str = ""
    page: Optional[int] = None
    rank: int = 0


@dataclass
class RetrievalResult:
    hits: List[RetrievalHit] = field(default_factory=list)
    search_type: str = "faiss_bm25_rrf"
    vector_hits: int = 0
    keyword_hits: int = 0


class HybridRetriever:
    """把两路召回 + RRF 融合封装成一个统一检索器。

    RRF（Reciprocal Rank Fusion）按"排名"融合，不依赖两路分数的尺度，
    正好适合 FAISS 余弦分与 BM25 分不可比的场景。
    """

    def __init__(
        self,
        store: FaissVectorStore,
        embedder: TfidfEmbedder,
        docs: Dict[str, Dict[str, object]],
        k: int = 60,
    ) -> None:
        self.store = store
        self.embedder = embedder
        self._docs = docs  # chunk_id -> {content, source, page, ...}
        self.k = k

    def search(self, query: str, mode: str = "hybrid", limit: int = 5) -> RetrievalResult:
        # 向量召回
        qvec = self.embedder.embed([query])
        vec_hits = self.store.search(qvec, top_k=limit)
        # 关键词召回
        contents = [str(self._docs.get(cid, {}).get("content", "")) for cid in self._docs]
        ids = list(self._docs.keys())
        kw_idx = bm25.rerank_with_bm25(query, contents, limit)
        kw_hits = [(ids[i], s) for i, s in kw_idx]

        if mode == "vector":
            hits = self._build_hits(vec_hits, kw_hits, only="vector")
            return RetrievalResult(hits, "vector", len(vec_hits), 0)
        if mode == "keyword":
            hits = self._build_hits(vec_hits, kw_hits, only="keyword")
            return RetrievalResult(hits, "keyword", 0, len(kw_hits))

        hits = self._build_hits(vec_hits, kw_hits, only="both")
        return RetrievalResult(hits, "faiss_bm25_rrf", len(vec_hits), len(kw_hits))

    def _rrf(self, rankings: Sequence[Sequence[str]]) -> Dict[str, float]:
        """标准 RRF：score(d) = sum(1 / (k + rank))。"""
        scores: Dict[str, float] = {}
        for ranking in rankings:
            for rank, cid in enumerate(ranking, start=1):
                scores[cid] = scores.get(cid, 0.0) + 1.0 / (self.k + rank)
        return scores

    def _build_hits(
        self,
        vec_hits: Sequence[tuple[str, float]],
        kw_hits: Sequence[tuple[str, float]],
        only: str = "both",
    ) -> List[RetrievalHit]:
        vec_ids = [cid for cid, _ in vec_hits]
        kw_ids = [cid for cid, _ in kw_hits]
        vec_scores = dict(vec_hits)
        kw_scores = dict(kw_hits)

        if only == "vector":
            rankings = [vec_ids]
        elif only == "keyword":
            rankings = [kw_ids]
        else:
            rankings = [vec_ids, kw_ids]

        fused = self._rrf(rankings)
        ordered = sorted(fused.items(), key=lambda x: x[1], reverse=True)

        hits: List[RetrievalHit] = []
        for rank, (cid, score) in enumerate(ordered, start=1):
            doc = self._docs.get(cid, {})
            hits.append(
                RetrievalHit(
                    chunk_id=cid,
                    content=str(doc.get("content", "")),
                    score=float(score),
                    vector_score=float(vec_scores.get(cid, 0.0)),
                    bm25_score=float(kw_scores.get(cid, 0.0)),
                    source=str(doc.get("source", "")),
                    page=doc.get("page") if isinstance(doc.get("page"), int) else None,
                    rank=rank,
                )
            )
        return hits
