"""
Search-related Pydantic schemas.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

class SearchResult(BaseModel):
    """Schema for individual search results."""

    document_id: UUID = Field(
        ...,
        description="Document unique identifier"
    )
    file_id: Optional[UUID] = Field(
        None,
        description="Associated file ID (None for QA pairs)"
    )
    collection_id: Optional[UUID] = Field(
        None,
        description="Associated collection ID"
    )
    relevance_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Relevance score (0-1, higher is more relevant)"
    )
    content_preview: str = Field(
        ...,
        description="Preview of the document content"
    )
    document_title: Optional[str] = Field(
        None,
        description="Document title or heading"
    )
    content_type: str = Field(
        ...,
        description="Type of content",
        examples=["paragraph", "heading", "table", "list", "code", "image", "metadata"]
    )
    chunk_index: Optional[int] = Field(
        None,
        description="Index of this chunk within the document"
    )
    page_number: Optional[int] = Field(
        None,
        description="Page number in original document"
    )
    section_title: Optional[str] = Field(
        None,
        description="Section or chapter title"
    )
    tags: Optional[Dict[str, Any]] = Field(
        None,
        description="Document tags and metadata"
    )
    metadata: Optional[Dict[str, Any]] = Field(
        None,
        description="Additional metadata including source info"
    )
    created_at: datetime = Field(
        ...,
        description="Document creation timestamp"
    )
    citation: Optional["Citation"] = Field(
        None,
        description="Source attribution for this hit (traceability)"
    )
    rerank_score: Optional[float] = Field(
        None,
        description="Raw score returned by the rerank model, when rerank ran"
    )


class Citation(BaseModel):
    """Source attribution for a retrieved chunk."""

    document_id: UUID = Field(..., description="Chunk ID")
    file_id: Optional[UUID] = Field(None, description="Source file ID")
    source: Optional[str] = Field(None, description="Source file name / URL")
    page_number: Optional[int] = Field(None, description="Page number in the source")
    section_title: Optional[str] = Field(None, description="Section title")
    chunk_index: Optional[int] = Field(None, description="Chunk index inside the file")
    score: float = Field(..., description="Relevance score used for ranking")
    source_url: Optional[str] = Field(None, description="Link back to the original document")
    highlight: Optional[str] = Field(None, description="Content preview with matched terms marked")


class SearchMetadata(BaseModel):
    """Schema for search metadata."""
    
    query: str = Field(
        ...,
        description="Original search query"
    )
    total_results: int = Field(
        ...,
        ge=0,
        description="Total number of results found"
    )
    returned_results: int = Field(
        ...,
        ge=0,
        description="Number of results returned in this response"
    )
    search_time_ms: int = Field(
        ...,
        ge=0,
        description="Search execution time in milliseconds"
    )
    filters_applied: Optional[Dict[str, Any]] = Field(
        None,
        description="Filters that were applied to the search"
    )
    search_type: str = Field(
        default="semantic",
        description="Type of search performed",
        examples=["semantic", "keyword", "hybrid"]
    )
    rerank_applied: bool = Field(
        default=False,
        description="Whether a rerank model re-ordered the results"
    )
    should_refuse: bool = Field(
        default=False,
        description="True when the best hit is too weak to answer from (caller should refuse)"
    )
    refusal_reason: Optional[str] = Field(
        None,
        description="Why the result should be refused"
    )
    guardrail_flags: Optional[List[str]] = Field(
        None,
        description="Guardrail flags raised for this query"
    )
    trace_id: Optional[str] = Field(
        None,
        description="Trace ID for correlating this search with audit logs"
    )


class SearchResponse(BaseModel):
    """Schema for search responses."""
    
    results: List[SearchResult] = Field(
        ...,
        description="List of search results"
    )
    search_metadata: SearchMetadata = Field(
        ...,
        description="Search execution metadata"
    )


# Resolve the forward reference used by SearchResult.citation
SearchResult.model_rebuild()
