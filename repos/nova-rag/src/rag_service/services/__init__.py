"""
Service layer for RAG operations.

2026-12-25 D7 第 2 天：新增 D1–D6 回迁的 33 个自建模块导出，
原有 EmbeddingService / SearchService / VectorStoreService 保持不变。

FAISS-related modules (faiss_store / hybrid_retriever / e2e_pipeline /
faiss_index_manager) are loaded lazily via module __getattr__ so that
importing rag_service.services never crashes when faiss/scikit-learn
are missing.
"""

from .embedding import EmbeddingService
from .search import SearchService
from .vector_store import VectorStoreService

# D7 回迁模块（解析分块 13）
from . import (
    format_detector,
    encoding_detector,
    text_cleaner,
    table_parser,
    chunk_strategies,
    heading_tree,
    document_profile,
    overlap_controller,
    metadata_extractor,
    chunk_preview,
    chunk_quality,
    chunk_serializer,
    document_pipeline,
    # 检索增强 11 (faiss_store / hybrid_retriever are lazy, see __getattr__)
    fusion,
    acl_filter,
    smart_cache,
    query_rewrite,
    query_rewrite_pipeline,
    rerank_strategy,
    rerank_pipeline,
    refusal,
    citation,
    similar_recommend,
    result_cluster,
    # 评估与安全 5
    eval_suite,
    faithfulness,
    guardrails,
    audit,
    feedback,
    # 连接器与运维 4 (e2e_pipeline is lazy, see __getattr__)
    connectors,
    crawler,
    rate_limit,
    circuit_breaker,
    retrieval,
    enhancement_pipeline,
    retrieval_metrics,
    pg_hybrid,
    enhancement_adapter,
)

_LAZY_MODULES = {"faiss_store", "hybrid_retriever", "e2e_pipeline", "faiss_index_manager"}


def __getattr__(name):
    if name in _LAZY_MODULES:
        import importlib

        return importlib.import_module(f".{name}", __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "EmbeddingService",
    "SearchService",
    "VectorStoreService",
    # 解析分块
    "format_detector",
    "encoding_detector",
    "text_cleaner",
    "table_parser",
    "chunk_strategies",
    "heading_tree",
    "document_profile",
    "overlap_controller",
    "metadata_extractor",
    "chunk_preview",
    "chunk_quality",
    "chunk_serializer",
    "document_pipeline",
    # 检索增强
    "faiss_store",
    "faiss_index_manager",
    "hybrid_retriever",
    "fusion",
    "acl_filter",
    "smart_cache",
    "query_rewrite",
    "query_rewrite_pipeline",
    "rerank_strategy",
    "rerank_pipeline",
    "refusal",
    "citation",
    "similar_recommend",
    "result_cluster",
    # 评估与安全
    "eval_suite",
    "faithfulness",
    "guardrails",
    "audit",
    "feedback",
    # 连接器与运维
    "connectors",
    "crawler",
    "e2e_pipeline",
    "rate_limit",
    "circuit_breaker",
    "retrieval",
    "enhancement_pipeline",
    "retrieval_metrics",
    "pg_hybrid",
    "enhancement_adapter",
]
