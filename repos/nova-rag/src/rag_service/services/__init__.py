"""
Service layer for RAG operations.

2026-12-25 D7 第 2 天：新增 D1–D6 回迁的 33 个自建模块导出，
原有 EmbeddingService / SearchService / VectorStoreService 保持不变。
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
    # 检索增强 11
    faiss_store,
    hybrid_retriever,
    fusion,
    acl_filter,
    smart_cache,
    query_rewrite,
    query_rewrite_pipeline,
    rerank_strategy,
    rerank_pipeline,
    result_cluster,
    similar_recommend,
    # 检索入口 1
    retrieval,
    # 端到端与评测 3
    enhancement_pipeline,
    e2e_pipeline,
    retrieval_metrics,
    # 溯源拒答闭环 4
    citation,
    refusal,
    eval_suite,
    feedback,
    # PostgreSQL 必需能力 1
    pg_hybrid,
    # D8 生产适配层
    enhancement_adapter,
)

__all__ = [
    "EmbeddingService",
    "SearchService",
    "VectorStoreService",
    # 解析分块 13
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
    # 检索增强 11
    "faiss_store",
    "hybrid_retriever",
    "fusion",
    "acl_filter",
    "smart_cache",
    "query_rewrite",
    "query_rewrite_pipeline",
    "rerank_strategy",
    "rerank_pipeline",
    "result_cluster",
    "similar_recommend",
    # 检索入口 1
    "retrieval",
    # 端到端与评测 3
    "enhancement_pipeline",
    "e2e_pipeline",
    "retrieval_metrics",
    # 溯源拒答闭环 4
    "citation",
    "refusal",
    "eval_suite",
    "feedback",
    # PostgreSQL 必需能力 1
    "pg_hybrid",
    # D8 生产适配层
    "enhancement_adapter",
]
