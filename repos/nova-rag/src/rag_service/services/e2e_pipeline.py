# 2026-12-23
# ==========================================================================
# 模块定位：端到端 RAG 主链路（D6：把 D4/D5 孤儿模块全部接进主流程）
# 输入 → 输出：文档集 + 查询 → E2EResult（入库/检索/溯源/拒答/评测/反馈）
# 上游依赖：query_rewrite_pipeline / faiss_store / bm25 / enhancement_pipeline /
#           rerank_pipeline / result_cluster / similar_recommend / acl_filter /
#           citation / refusal / eval_suite / feedback
# 下游调用：端到端集成测试、客服工作台检索入口
# 典型用法：E2EPipeline().run(documents, "电子回单", suite=my_suite)
# ==========================================================================
"""端到端 RAG 主线：入库 → 双路召回 → 增强 → 溯源/拒答 → 评测 → 反馈闭环。

chuank 精简版：向量落 FAISS、正文落内存 dict、ACL/评测/反馈全在内存完成，
不依赖 PostgreSQL / Celery / 外部 LLM；与生产 nova-rag 的链路一一对应。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


from . import bm25
from .acl_filter import ACLFilter, ACLRule, ACLRuleSet, RoleResolver
from .citation import Citation, build_citations, format_markdown
from .enhancement_pipeline import EnhancementPipeline, PipelineResult
from .eval_suite import EvalSuite, run_suite
from .faiss_store import FaissVectorStore, TfidfEmbedder, build_from_chunks
from .feedback import Feedback, feedback_to_suite
from .query_rewrite_pipeline import build_rewriter
from .refusal import RefusalConfig, RefusalDecision, decide
from .rerank_pipeline import as_pipeline_reranker, build_reranker
from .result_cluster import dedupe_hits
from .similar_recommend import recommend
from .smart_cache import SmartCache


@dataclass
class E2EConfig:
    chunk_size: int = 160
    chunk_overlap: int = 20
    top_k: int = 5
    cluster_threshold: float = 0.8
    min_score: float = 0.0          # RRF 分数约 1/(60+rank)，默认不过滤
    refusal: RefusalConfig = field(default_factory=RefusalConfig)
    synonyms: Dict[str, List[str]] = field(default_factory=dict)


@dataclass
class E2EResult:
    query: str
    rewritten_query: str
    ingest_stats: Dict[str, Any]
    pipeline: PipelineResult
    hits: List[Dict[str, Any]]
    citations: List[Citation]
    markdown: str
    refusal: RefusalDecision
    eval_report: Dict[str, Any] = field(default_factory=dict)
    recommendations: List[Any] = field(default_factory=list)

    def summary(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "rewritten_query": self.rewritten_query,
            "chunks": self.ingest_stats.get("chunks", 0),
            "stages": [s.name for s in self.pipeline.stages],
            "hits": len(self.hits),
            "clusters": len(self.pipeline.clusters),
            "recommendations": len(self.recommendations),
            "citations": len(self.citations),
            "refusal": self.refusal.reason_code,
            "confidence": self.refusal.confidence,
            "eval_queries": self.eval_report.get("cases", 0),
        }


class _WildcardRoleResolver(RoleResolver):
    """让 public 规则（principal='*'）对任意访问者生效，同时保留精确 ACL。"""

    def expand(self, principal: str) -> set:
        return super().expand(principal) | {"*"}


def _split_text(text: str, chunk_size: int, overlap: int) -> List[str]:
    """段落优先、超长段落按字符滑窗切分，带重叠控制。"""
    chunks: List[str] = []
    for para in text.split("\n"):
        para = para.strip()
        if not para:
            continue
        if len(para) <= chunk_size:
            chunks.append(para)
            continue
        start = 0
        step = max(1, chunk_size - overlap)
        while start < len(para):
            chunks.append(para[start:start + chunk_size])
            if start + chunk_size >= len(para):
                break
            start += step
    return chunks



class E2EPipeline:
    """端到端 RAG 管线：串起 D1–D5 全部自建能力。"""

    def __init__(self, config: Optional[E2EConfig] = None,
                cache: Optional[SmartCache] = None) -> None:
        self.config = config or E2EConfig()
        self.rewriter = build_rewriter(synonyms=self.config.synonyms or None)
        self.cache = cache
        self.corpus: Dict[str, Dict[str, Any]] = {}
        self.store: Optional[FaissVectorStore] = None
        self.embedder: Optional[TfidfEmbedder] = None
        self.acl: Optional[ACLFilter] = None
        self.ingest_stats: Dict[str, Any] = {}
        self.enhancement: Optional[EnhancementPipeline] = None

    # ---------- 阶段一：入库 ----------
    def ingest(self, documents: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        """文档 → 切块 → 正文字典 + FAISS 向量 + ACL 规则。"""
        self.corpus.clear()
        rules: List[ACLRule] = []
        total_chars = 0
        for doc in documents:
            doc_id = str(doc.get("doc_id") or doc.get("id") or f"doc_{len(self.corpus)}")
            content = str(doc.get("content", ""))
            source = doc.get("source")
            page = doc.get("page_number")
            section = (doc.get("metadata") or {}).get("section_title")
            acl = doc.get("acl")
            for idx, piece in enumerate(_split_text(
                content, self.config.chunk_size, self.config.chunk_overlap
            )):
                cid = f"{doc_id}#c{idx}"
                self.corpus[cid] = {
                    "chunk_id": cid,
                    "document_id": doc_id,
                    "content": piece,
                    "source": source,
                    "page_number": page,
                    "section_title": section,
                    "metadata": dict(doc.get("metadata") or {}),
                    "acl": acl,
                }
                total_chars += len(piece)
                if acl is None or acl.get("public"):
                    rules.append(ACLRule(principal="*", resource=cid, allow=True))
                else:
                    for p in acl.get("principals") or []:
                        rules.append(ACLRule(principal=str(p), resource=cid, allow=True))

        self.acl = ACLFilter(ACLRuleSet(
            rules=rules, role_resolver=_WildcardRoleResolver(), default_allow=False
        ))
        if self.corpus:
            self.store, self.embedder = build_from_chunks(list(self.corpus.values()))
        else:
            self.store, self.embedder = None, None
        self.ingest_stats = {
            "documents": len(documents),
            "chunks": len(self.corpus),
            "total_chars": total_chars,
            "avg_chunk_chars": round(total_chars / len(self.corpus), 1) if self.corpus else 0,
        }
        self._build_enhancement()
        return dict(self.ingest_stats)

    # ---------- 阶段二：增强管线接线 ----------
    def _build_enhancement(self) -> None:
        cfg = self.config
        corpus = self.corpus

        def acl_cb(principal: str, scored: Sequence[Tuple[str, float]]) -> List[Tuple[str, float]]:
            return self.acl.filter(principal, scored) if self.acl else list(scored)

        def cluster_cb(scored: Sequence[Tuple[str, float]]) -> List[Tuple[str, float]]:
            items = [
                {**corpus[cid], "score": score}
                for cid, score in scored if cid in corpus
            ]
            kept = dedupe_hits(items, threshold=cfg.cluster_threshold)
            return [(h["chunk_id"], float(h["score"])) for h in kept]

        def recommend_cb(query: str, scored: Sequence[Tuple[str, float]]) -> List[Any]:
            hit_items = [
                {**corpus[cid], "score": score}
                for cid, score in scored if cid in corpus
            ]
            pool = [v for k, v in corpus.items() if k not in dict(scored)]
            return recommend(hit_items, pool, top_k=3, min_score=0.0)

        self.enhancement = EnhancementPipeline(
            query_rewriter=self.rewriter,
            acl_filter=acl_cb,
            reranker=as_pipeline_reranker(build_reranker(min_score=cfg.min_score)),
            cluster=cluster_cb,
            recommend=recommend_cb,
            cache=self.cache,
            top_k=cfg.top_k,
        )

    def _rankings(self, query: str) -> Tuple[List[str], List[str]]:
        """FAISS 向量召回 + BM25 关键词召回，返回两路 chunk_id 排名。"""
        if not self.corpus or self.store is None or self.embedder is None:
            return [], []
        limit = max(self.config.top_k * 2, 10)
        qvec = self.embedder.embed([query])
        vec_rank = [cid for cid, _ in self.store.search(qvec, top_k=limit)]
        ids = list(self.corpus.keys())
        contents = [self.corpus[cid]["content"] for cid in ids]
        kw_idx = bm25.rerank_with_bm25(query, contents, limit)
        kw_rank = [ids[i] for i, _ in kw_idx]
        return vec_rank, kw_rank

    def _vector_score_map(self, query: str) -> Dict[str, float]:
        """FAISS 绝对余弦分（0~1），作为拒答置信度的绝对依据。"""
        if not self.corpus or self.store is None or self.embedder is None:
            return {}
        qvec = self.embedder.embed([query])
        return {cid: float(score) for cid, score in
                self.store.search(qvec, top_k=max(self.config.top_k * 2, 10))}

    # ---------- 阶段三：检索 + 溯源 + 拒答 + 评测 ----------
    def search(self, query: str, principal: str = "public",
               suite: Optional[EvalSuite] = None) -> E2EResult:
        rewritten = self.rewriter(query)
        vec_rank, kw_rank = self._rankings(rewritten)
        if self.enhancement is None:
            self._build_enhancement()
        pr = self.enhancement.run(rewritten, [vec_rank, kw_rank], principal=principal)
        # RRF 分数约 1/(60+rank) 只用于排序；拒答置信度用 FAISS 绝对余弦分，
        # 避免 min-max 归一化把"全都无关"的召回误判成满分
        vec_scores = self._vector_score_map(rewritten)
        hits = [
            {**self.corpus[cid], "score": score,
             "semantic_score": round(vec_scores.get(cid, 0.0), 4)}
            for cid, score in pr.hits if cid in self.corpus
        ]
        decision = decide(hits, self.config.refusal)
        citations = build_citations(hits, query, limit=self.config.top_k) if not decision.should_refuse else []
        markdown = format_markdown(citations) if not decision.should_refuse else decision.reply

        report: Dict[str, Any] = {}
        if suite is not None:
            def retrieve_fn(q: str) -> List[str]:
                rw = self.rewriter(q)
                v, k = self._rankings(rw)
                pr = self.enhancement.run(rw, [v, k], principal=principal)
                return [self.corpus[cid]["document_id"] for cid, _ in pr.hits if cid in self.corpus]

            def content_fn(q: str) -> List[str]:
                rw = self.rewriter(q)
                v, k = self._rankings(rw)
                pr = self.enhancement.run(rw, [v, k], principal=principal)
                return [self.corpus[cid]["content"] for cid, _ in pr.hits if cid in self.corpus]

            report = run_suite(suite, retrieve_fn, k=self.config.top_k, content_fn=content_fn)

        return E2EResult(
            query=query,
            rewritten_query=rewritten,
            ingest_stats=dict(self.ingest_stats),
            pipeline=pr,
            hits=hits,
            citations=citations,
            markdown=markdown,
            refusal=decision,
            eval_report=report,
            recommendations=list(pr.recommendations),
        )

    def feedback_loop(self, feedbacks: Sequence[Feedback], name: str = "feedback") -> EvalSuite:
        """点赞/点踩 → 评测用例集，可直接传给 search(suite=...)。"""
        return feedback_to_suite(feedbacks, name=name)

    def run(self, documents: Sequence[Dict[str, Any]], query: str,
            principal: str = "public", suite: Optional[EvalSuite] = None,
            feedbacks: Optional[Sequence[Feedback]] = None) -> E2EResult:
        """一次调用走完：入库 → 检索 → 增强 → 溯源/拒答 → 评测/反馈。"""
        self.ingest(documents)
        if feedbacks and suite is None:
            suite = self.feedback_loop(feedbacks)
        return self.search(query, principal=principal, suite=suite)



