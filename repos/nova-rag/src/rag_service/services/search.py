"""
Search service implementing hybrid search with vector similarity and keyword matching.
"""

import asyncio
import re
import time
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
from uuid import UUID

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..database import get_db_session
from ..logging_config import get_logger
from ..models import FileDocument
from ..schemas.search import Citation, SearchMetadata, SearchResult, SearchResponse
from .acl import filter_results_by_file_ids, get_denied_file_ids
from .vector_store import get_vector_store_service
from .embedding import get_embedding_service_for_project
from .query_processor import get_query_processor
from .rerank import get_rerank_service

logger = get_logger(__name__)


class SearchService:
    """Service for performing hybrid search operations."""
    
    def __init__(self):
        """Initialize the search service."""
        self.settings = get_settings()
        self.vector_store_service = get_vector_store_service()
    
    async def semantic_search(
        self,
        query: str,
        project_id: UUID,
        collection_id: Optional[UUID] = None,
        limit: int = 20,
        min_score: float = 0.0,
        filters: Optional[Dict[str, Any]] = None,
        principals: Optional[Iterable[str]] = None,
    ) -> SearchResponse:
        """
        Perform semantic search using vector similarity.

        Args:
            query: Search query text
            project_id: Project ID for multi-tenant isolation
            collection_id: Optional collection to search within
            limit: Maximum number of results
            min_score: Minimum similarity score threshold
            filters: Additional filters to apply
            principals: Caller identity used for document-level ACL filtering

        Returns:
            SearchResponse with results and metadata
        """
        start_time = time.time()

        try:
            # Build metadata filters for vector store with project isolation
            vector_filters = {"project_id": str(project_id)}
            if collection_id:
                vector_filters["collection_id"] = str(collection_id)
            
            if filters:
                # Add additional filters
                if "content_type" in filters:
                    vector_filters["content_type"] = filters["content_type"]
                if "language" in filters:
                    vector_filters["language"] = filters["language"]

            # Permission-aware pre-filtering: resolve files this caller must not see
            denied_file_ids = await get_denied_file_ids(project_id, principals, collection_id)

            # Resolve project-scoped embedding service and perform per-project similarity search
            embedding_service = await get_embedding_service_for_project(project_id)
            # FAISS vector leg (scheme B): same neural embedding, PG back-check.
            # Any failure falls through to the pgvector path below.
            if getattr(self.settings, "faiss_enabled", False) and not filters:
                _hits = None
                try:
                    from .faiss_index_manager import get_faiss_index_manager

                    _query_vec = await embedding_service.embeddings_client.aembed_query(query)
                    _overfetch = max(1, int(getattr(self.settings, "faiss_overfetch", 4)))
                    _hits = await get_faiss_index_manager().search(project_id, _query_vec, limit * _overfetch)
                except Exception:
                    logger.exception("FAISS vector leg failed; falling back to pgvector")
                if _hits:
                    _results = []
                    for _chunk_id, _score in _hits:
                        if _score < min_score:
                            continue
                        try:
                            _doc_uuid = UUID(str(_chunk_id))
                        except Exception:
                            continue
                        _info = await self._get_document_info(_doc_uuid, project_id)
                        if not _info:
                            continue
                        if collection_id and _info.get("collection_id") != collection_id:
                            continue
                        if _info.get("file_id") in denied_file_ids:
                            continue
                        _meta = dict(_info.get("metadata", {}) or {})
                        _meta["faiss"] = True
                        _results.append(SearchResult(document_id=_doc_uuid, file_id=_info["file_id"], collection_id=_info.get("collection_id"), relevance_score=max(0.0, min(1.0, float(_score))), content_preview=self._create_content_preview(_info.get("content")), document_title=_info.get("document_title", "Unknown Document"), metadata=_meta, content_type=_info.get("content_type") or "paragraph", chunk_index=_info.get("chunk_index"), page_number=_info.get("page_number"), section_title=_info.get("section_title"), tags=_info.get("tags") if isinstance(_info.get("tags"), dict) else None, created_at=_info["created_at"]))
                        if len(_results) >= limit:
                            break
                    _results = filter_results_by_file_ids(_results, denied_file_ids)
                    if _results:
                        self._attach_citations(_results, query)
                        return SearchResponse(results=_results, search_metadata=SearchMetadata(query=query, total_results=len(_results), returned_results=len(_results), search_time_ms=int((time.time() - start_time) * 1000), filters_applied=filters, search_type="faiss_semantic", **self._refusal_fields(_results)))
            vector_results = await self.vector_store_service.similarity_search_for_project(
                query=query,
                project_key=str(project_id),
                embeddings_client=embedding_service.embeddings_client,
                k=limit,
                filter_dict=vector_filters if vector_filters else None,
                score_threshold=min_score,
                # True pre-filtering: restricted file_ids never enter pgvector search
                excluded_file_ids=[str(fid) for fid in denied_file_ids],
            )

            # Convert vector results to search results
            search_results = []
            for doc, score in vector_results:
                document_id = doc.id
                if document_id:
                    # Get full document info from database with project filtering
                    document_info = await self._get_document_info(UUID(document_id), project_id)
                    if document_info:
                        search_result = SearchResult(
                            document_id=UUID(document_id),
                            file_id=document_info["file_id"],
                            collection_id=document_info.get("collection_id"),
                            relevance_score=score,
                            content_preview=self._create_content_preview(doc.page_content),
                            document_title=document_info.get("document_title"),
                            content_type=document_info.get("content_type", "paragraph"),
                            chunk_index=document_info.get("chunk_index"),
                            page_number=document_info.get("page_number"),
                            section_title=document_info.get("section_title"),
                            tags=document_info.get("tags"),
                            metadata=document_info.get("metadata", {}),
                            created_at=document_info["created_at"],
                        )
                        search_results.append(search_result)

            # Apply ACL filtering (drops hits the caller is not allowed to see)
            search_results = filter_results_by_file_ids(search_results, denied_file_ids)
            self._attach_citations(search_results, query)

            # Create search metadata
            search_time_ms = int((time.time() - start_time) * 1000)
            search_metadata = SearchMetadata(
                query=query,
                total_results=len(search_results),
                returned_results=len(search_results),
                search_time_ms=search_time_ms,
                filters_applied=filters,
                search_type="semantic",
                **self._refusal_fields(search_results),
            )
            
            return SearchResponse(
                results=search_results,
                search_metadata=search_metadata
            )
            
        except Exception as e:
            logger.error(f"Semantic search failed: {str(e)}")
            raise
    
    async def keyword_search(
        self,
        query: str,
        project_id: UUID,
        collection_id: Optional[UUID] = None,
        limit: int = 20,
        min_score: float = 0.0,
        filters: Optional[Dict[str, Any]] = None,
        principals: Optional[Iterable[str]] = None,
    ) -> SearchResponse:
        """
        Perform keyword search using PostgreSQL full-text search.

        Args:
            query: Search query text
            project_id: Project ID for multi-tenant isolation
            collection_id: Optional collection to search within
            limit: Maximum number of results
            min_score: Minimum relevance score threshold
            filters: Additional filters to apply
            principals: Caller identity used for document-level ACL filtering

        Returns:
            SearchResponse with results and metadata
        """
        start_time = time.time()

        try:
            from ..models import File as FileModel
            denied_file_ids = await get_denied_file_ids(project_id, principals, collection_id)
            async with get_db_session() as db:
                # Detect if query has Chinese characters
                has_chinese = any('\u4e00' <= char <= '\u9fff' for char in query)
                
                # Build query using trigram similarity for Chinese and TSV for English
                if has_chinese:
                    # Trigram similarity matching for Chinese (requires pg_trgm)
                    # We also combine with ILIKE for exact substring matching
                    base_query = select(
                        FileDocument,
                        FileModel,
                        func.similarity(FileDocument.content, query).label('rank')
                    ).outerjoin(
                        FileModel, FileDocument.file_id == FileModel.id
                    ).where(
                        and_(
                            or_(
                                FileDocument.content.op('%')(query),
                                FileDocument.content.ilike(f"%{query}%")
                            ),
                            FileDocument.project_id == project_id
                        )
                    )
                else:
                    # Standard TSV for English/other languages
                    base_query = select(
                        FileDocument,
                        FileModel,
                        func.ts_rank_cd(
                            FileDocument.content_tsv,
                            func.websearch_to_tsquery('english', query) # Use english for non-chinese
                        ).label('rank')
                    ).outerjoin(
                        FileModel, FileDocument.file_id == FileModel.id
                    ).where(
                        and_(
                            FileDocument.content_tsv.op('@@')(
                                func.websearch_to_tsquery('english', query)
                            ),
                            FileDocument.project_id == project_id
                        )
                    )

                # Permission-aware pre-filtering pushed into SQL
                if denied_file_ids:
                    base_query = base_query.where(
                        or_(
                            FileDocument.file_id.is_(None),
                            FileDocument.file_id.notin_(list(denied_file_ids)),
                        )
                    )

                # Apply content_type filter
                if filters and "content_type" in filters:
                    content_types = filters["content_type"]
                    if isinstance(content_types, list):
                        base_query = base_query.where(FileDocument.content_type.in_(content_types))
                    else:
                        base_query = base_query.where(FileDocument.content_type == content_types)

                # Apply score threshold and ordering
                if min_score > 0 and not has_chinese:
                    base_query = base_query.where(text(f"ts_rank_cd(content_tsv, websearch_to_tsquery('english', :query)) >= {min_score}"))
                elif min_score > 0 and has_chinese:
                    base_query = base_query.where(func.similarity(FileDocument.content, query) >= min_score)
                
                # Recall a wider pool than requested, then re-rank with BM25.
                recall_limit = max(limit * 3, 30)
                base_query = base_query.order_by(text("rank DESC")).limit(recall_limit)
                
                # Execute query
                result = await db.execute(base_query, {"query": query})
                rows = result.all()
                
                # Convert to search results
                search_results = []
                for document, file, rank in rows:
                    source_name = file.original_filename if file else "Unknown"
                    # ts_rank_cd / trigram can exceed 1.0; keep the API contract (0-1)
                    normalized_rank = max(0.0, min(1.0, float(rank)))
                    search_result = SearchResult(
                        document_id=document.id,
                        file_id=document.file_id,
                        collection_id=document.collection_id,
                        relevance_score=normalized_rank,
                        content_preview=self._create_content_preview(document.content),
                        document_title=document.document_title,
                        content_type=document.content_type,
                        chunk_index=document.chunk_index,
                        page_number=document.page_number,
                        section_title=document.section_title,
                        tags=document.tags,
                        metadata={
                            "source": source_name,
                            "filename": source_name,
                            "file_size": file.file_size if file else 0
                        },
                        created_at=document.created_at,
                    )
                    search_results.append(search_result)

                # BM25 second-stage ranking: keeps exact-term hits (product codes,
                # regulation numbers) ahead of loose trigram matches.
                bm25_applied = False
                if len(search_results) > limit:
                    from .bm25 import rerank_with_bm25

                    bm25_hits = rerank_with_bm25(
                        query, [r.content_preview for r in search_results], limit
                    )
                    if bm25_hits:
                        best_bm25 = bm25_hits[0][1] or 1.0
                        ordered = []
                        for idx, score in bm25_hits:
                            doc = search_results[idx]
                            doc.relevance_score = round(min(1.0, score / best_bm25), 4)
                            doc.metadata = doc.metadata or {}
                            doc.metadata["bm25_score"] = round(score, 4)
                            ordered.append(doc)
                        # Append any candidates BM25 dropped, preserving recall
                        seen_ids = {d.document_id for d in ordered}
                        ordered.extend(d for d in search_results if d.document_id not in seen_ids)
                        search_results = ordered[:limit]
                        bm25_applied = True

                self._attach_citations(search_results, query)

                logger.debug(f"[KeywordSearch] Found {len(search_results)} results for query '{query}'")
                
                # Create search metadata
                search_time_ms = int((time.time() - start_time) * 1000)
                search_metadata = SearchMetadata(
                    query=query,
                    total_results=len(search_results),
                    returned_results=len(search_results),
                    search_time_ms=search_time_ms,
                    filters_applied=filters,
                    search_type="keyword_bm25" if bm25_applied else "keyword",
                    **self._refusal_fields(search_results),
                )
                
                return SearchResponse(
                    results=search_results,
                    search_metadata=search_metadata
                )
                
        except Exception as e:
            logger.error(f"Keyword search failed: {str(e)}")
            raise
    
    async def hybrid_search(
        self,
        query: str,
        project_id: UUID,
        collection_id: Optional[UUID] = None,
        limit: int = 20,
        min_score: float = 0.0,
        filters: Optional[Dict[str, Any]] = None,
        principals: Optional[Iterable[str]] = None,
    ) -> SearchResponse:
        """
        Perform hybrid search with RRF fusion, optional reranking, and traceability metadata.
        """
        start_time = time.time()
        try:
            # 0. Query preprocessing - expand query for better recall
            processor = get_query_processor()
            query_variants = await processor.expand_query(query)
            
            # 1. Candidate Retrieval (Semantic + Keyword)
            # Use configurable candidate multiplier for better reranking quality
            candidate_limit = limit * self.settings.candidate_multiplier
            
            # Multi-query retrieval for better recall
            # We accumulate RRF scores for each unique document across all query variants and search types
            k = self.settings.rrf_k
            scores: Dict[UUID, float] = {}
            docs_cache: Dict[UUID, SearchResult] = {}
            rank_info: Dict[UUID, Dict[str, List[int]]] = {}
            # Raw semantic similarity per document — RRF scores are normalised, so
            # they cannot be used to decide whether to refuse an answer.
            semantic_scores: Dict[UUID, float] = {}
            
            for q_idx, q in enumerate(query_variants):
                semantic_task = self.semantic_search(
                    query=q,
                    project_id=project_id,
                    collection_id=collection_id,
                    limit=candidate_limit,
                    min_score=min_score,
                    filters=filters,
                    principals=principals,
                )
                
                keyword_task = self.keyword_search(
                    query=q,
                    project_id=project_id,
                    collection_id=collection_id,
                    limit=candidate_limit,
                    min_score=min_score,
                    filters=filters,
                    principals=principals,
                )
                
                semantic_res, keyword_res = await asyncio.gather(semantic_task, keyword_task)
                
                # Accumulate semantic results for this variant
                for rank, result in enumerate(semantic_res.results):
                    doc_id = result.document_id
                    score = 1.0 / (k + rank + 1)
                    scores[doc_id] = scores.get(doc_id, 0.0) + score
                    semantic_scores[doc_id] = max(
                        semantic_scores.get(doc_id, 0.0), float(result.relevance_score)
                    )
                    
                    if doc_id not in docs_cache:
                        docs_cache[doc_id] = result
                    
                    if doc_id not in rank_info:
                        rank_info[doc_id] = {"semantic": [], "keyword": []}
                    rank_info[doc_id]["semantic"].append(rank + 1)
                
                # Accumulate keyword results for this variant
                for rank, result in enumerate(keyword_res.results):
                    doc_id = result.document_id
                    score = 1.0 / (k + rank + 1)
                    scores[doc_id] = scores.get(doc_id, 0.0) + score
                    
                    if doc_id not in docs_cache:
                        docs_cache[doc_id] = result
                        
                    if doc_id not in rank_info:
                        rank_info[doc_id] = {"semantic": [], "keyword": []}
                    rank_info[doc_id]["keyword"].append(rank + 1)
            
            # Sort by accumulated RRF score
            sorted_docs = sorted(scores.items(), key=lambda x: x[1], reverse=True)
            
            # 3. Take top results with normalized scores and traceability metadata
            final_docs = []
            if sorted_docs:
                # Normalize scores to 0-1 range (top result = 1.0 if we had a range)
                # But RRF scores are summations, so we normalize relative to the max found
                max_rrf = sorted_docs[0][1]
                min_rrf = sorted_docs[-1][1] if len(sorted_docs) > 1 else 0
                rrf_range = max_rrf - min_rrf if max_rrf != min_rrf else 1.0
                
                for doc_id, rrf_score in sorted_docs[:limit]:
                    doc = docs_cache[doc_id]
                    # Normalize score: 0-1 range
                    normalized_score = (rrf_score - min_rrf) / rrf_range if rrf_range > 0 else 1.0
                    
                    # Inject traceability metadata
                    doc.metadata = doc.metadata or {}
                    info = rank_info[doc_id]
                    doc.metadata.update({
                        "rrf_score_raw": round(rrf_score, 6),
                        "semantic_ranks": info["semantic"],
                        "keyword_ranks": info["keyword"],
                        "query_variants_count": len(query_variants)
                    })
                    # For compatibility, set best ranks
                    doc.metadata["semantic_rank"] = min(info["semantic"]) if info["semantic"] else None
                    doc.metadata["keyword_rank"] = min(info["keyword"]) if info["keyword"] else None
                    if doc_id in semantic_scores:
                        doc.metadata["semantic_score"] = round(semantic_scores[doc_id], 4)
                    
                    doc.relevance_score = round(normalized_score, 4)
                    final_docs.append(doc)

            # 4. Optional rerank: re-order the fused candidates with a cross-encoder
            rerank_applied = False
            if final_docs:
                final_docs, rerank_applied = await self._apply_rerank(query, final_docs, limit)

            # 4.5 D8: cluster dedupe via回迁适配层（异常安全降级，不改拒答置信度口径）
            try:
                from .enhancement_adapter import enhance_search_results
                _enhanced = await enhance_search_results(
                    final_docs, query, enable_cluster=True, enable_rerank=False
                )
                final_docs = _enhanced["results"]
            except Exception:
                pass

            self._attach_citations(final_docs, query)

            # Refusal decision uses the raw semantic similarity when available
            best_semantic = max(semantic_scores.values(), default=None)
            if rerank_applied and final_docs and final_docs[0].rerank_score is not None:
                confidence = self._normalize_confidence(float(final_docs[0].rerank_score))
            else:
                confidence = best_semantic

            # Create search metadata
            search_time_ms = int((time.time() - start_time) * 1000)
            search_metadata = SearchMetadata(
                query=query,
                total_results=len(scores),
                returned_results=len(final_docs),
                search_time_ms=search_time_ms,
                filters_applied=filters,
                search_type="faiss_hybrid_rrf" if any((d.metadata or {}).get("faiss") for d in final_docs) else "hybrid_rrf",
                rerank_applied=rerank_applied,
                **self._refusal_fields(final_docs, confidence),
            )

            return SearchResponse(
                results=final_docs,
                search_metadata=search_metadata
            )
            
        except Exception as e:
            logger.error(f"Hybrid search failed: {str(e)}")
            raise
    

    async def _apply_rerank(
        self,
        query: str,
        docs: List[SearchResult],
        limit: int,
    ) -> Tuple[List[SearchResult], bool]:
        """
        Re-order ``docs`` with the configured rerank model.

        Returns ``(ordered_docs, applied)``. When rerank is disabled or fails the
        original ordering is preserved and ``applied`` is False.
        """
        rerank_service = get_rerank_service()
        if not rerank_service.enabled or not docs:
            return docs, False

        candidates = docs[: max(limit, self.settings.rerank_top_n)]
        texts = [d.content_preview or "" for d in candidates]

        scored = await rerank_service.rerank(query=query, documents=texts, top_n=limit)
        if not scored:
            return docs, False

        reordered: List[SearchResult] = []
        seen: Set[UUID] = set()
        max_score = max((s for _, s in scored), default=1.0) or 1.0
        for idx, score in scored:
            if idx >= len(candidates):
                continue
            doc = candidates[idx]
            if doc.document_id in seen:
                continue
            seen.add(doc.document_id)
            doc.rerank_score = round(float(score), 6)
            # Keep relevance_score inside 0-1 for API compatibility
            doc.relevance_score = round(max(0.0, min(1.0, float(score) / max_score)), 4)
            doc.metadata = doc.metadata or {}
            doc.metadata["rerank_score"] = doc.rerank_score
            reordered.append(doc)

        # Append anything the reranker did not return, preserving original order
        for doc in docs:
            if doc.document_id not in seen:
                reordered.append(doc)

        return reordered[:limit], True

    @staticmethod
    def _normalize_confidence(score: float) -> float:
        """
        Map a rerank score to 0-1.

        Cross-encoders usually return logits (any real number) while some APIs
        already return a probability. Values outside 0-1 are squashed with a
        sigmoid so the confidence threshold stays meaningful.
        """
        if 0.0 <= score <= 1.0:
            return score
        import math

        return 1.0 / (1.0 + math.exp(-score))

    def _attach_citations(self, results: List[SearchResult], query: Optional[str] = None) -> None:
        """Attach a source attribution object (with link + highlight) to every hit."""
        terms = self._highlight_terms(query) if query else []

        for doc in results:
            meta = doc.metadata or {}
            file_meta = meta.get("file") or {}
            source_url = meta.get("source_url") or file_meta.get("source_url")

            doc.citation = Citation(
                document_id=doc.document_id,
                file_id=doc.file_id,
                source=meta.get("source") or meta.get("filename"),
                page_number=doc.page_number,
                section_title=doc.section_title,
                chunk_index=doc.chunk_index,
                score=doc.relevance_score,
                source_url=source_url,
                highlight=self._highlight(doc.content_preview, terms) if terms else None,
            )

    @staticmethod
    def _highlight_terms(query: Optional[str]) -> List[str]:
        """Extract useful highlight terms (Chinese runs / words) from the query."""
        if not query:
            return []
        import re

        terms = re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9_-]{3,}", query)
        # Longest first so overlapping terms do not interfere
        return sorted(set(terms), key=len, reverse=True)[:8]

    @staticmethod
    def _highlight(text: str, terms: List[str]) -> str:
        """Wrap matched terms in <mark> tags (safe: text is escaped first)."""
        import html

        escaped = html.escape(text or "")
        for term in terms:
            try:
                escaped = re.sub(
                    re.escape(html.escape(term)),
                    lambda m: f"<mark>{m.group(0)}</mark>",
                    escaped,
                    flags=re.I,
                )
            except re.error:
                continue
        return escaped

    def _refusal_fields(
        self,
        results: List[SearchResult],
        confidence: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Decide whether the caller should refuse to answer from these hits.

        ``confidence`` overrides the score used for the decision — hybrid search
        passes the raw semantic similarity because RRF scores are normalised
        (the top hit is always 1.0 and would never trigger a refusal).
        """
        threshold = self.settings.answer_min_score
        if not results:
            return {
                "should_refuse": True,
                "refusal_reason": "No relevant content found in the knowledge base",
            }

        best = confidence if confidence is not None else max(r.relevance_score for r in results)
        if best < threshold:
            return {
                "should_refuse": True,
                "refusal_reason": (
                    f"Confidence {best:.3f} is below the threshold {threshold:.3f}"
                ),
            }
        return {"should_refuse": False, "refusal_reason": None}


    async def _get_document_info(self, document_id: UUID, project_id: UUID) -> Optional[Dict[str, Any]]:
        """
        Get document information from database with project filtering.

        Args:
            document_id: Document UUID
            project_id: Project ID for multi-tenant isolation

        Returns:
            Document information dictionary or None if not found
        """
        from ..models import File  # Import locally to avoid circular imports if any
        
        async with get_db_session() as db:
            query = select(FileDocument, File).outerjoin(
                File, FileDocument.file_id == File.id
            ).where(
                and_(
                    FileDocument.id == document_id,
                    FileDocument.project_id == project_id
                )
            )
            result = await db.execute(query)
            row = result.first()
            
            if row:
                document, file = row
                return {
                    "file_id": document.file_id,
                    "content": document.content,
                    "collection_id": document.collection_id,
                    "document_title": document.document_title,
                    "content_type": document.content_type,
                    "chunk_index": document.chunk_index,
                    "page_number": document.page_number,
                    "section_title": document.section_title,
                    "tags": document.tags,
                    "created_at": document.created_at,
                    "metadata": {
                        "source": file.original_filename if file else "Unknown",
                        "filename": file.original_filename if file else None,
                        "file_size": file.file_size if file else None,
                    }
                }
            
            return None

    def _create_content_preview(self, content: Optional[str], length: int = 200) -> str:
        """
        Create a preview of the content for display.

        Args:
            content: Full content string
            length: Maximum length of preview

        Returns:
            Truncated content string
        """
        if not content:
            return ""
        
        if len(content) <= length:
            return content
            
        return content[:length] + "..."


# Global search service instance
_search_service: Optional[SearchService] = None


def get_search_service() -> SearchService:
    """
    Get the global search service instance.
    
    Returns:
        SearchService instance
    """
    global _search_service
    if _search_service is None:
        _search_service = SearchService()
    return _search_service
