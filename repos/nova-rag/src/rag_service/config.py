"""
Configuration management for RAG service using Pydantic Settings v2.
"""

import os
from typing import Any, Dict, List, Optional

from pydantic import Field, PostgresDsn, RedisDsn, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with environment variable support."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application settings
    app_name: str = Field(default="NOVA RAG Service", description="Application name")
    app_version: str = Field(default="0.1.0", description="Application version")
    environment: str = Field(default="development", description="Environment name")
    debug: bool = Field(default=False, description="Debug mode")
    log_level: str = Field(default="INFO", description="Logging level")

    # Server settings
    host: str = Field(default="0.0.0.0", description="Server host")
    port: int = Field(default=8082, description="Server port")
    workers: int = Field(default=1, description="Number of worker processes")
    reload: bool = Field(default=False, description="Auto-reload on code changes")

    # Database settings
    database_url: str = Field(
        default="postgresql+asyncpg://rag_user:rag_password@localhost:5432/rag_service",
        description="PostgreSQL database URL",
    )
    database_pool_size: int = Field(default=20, description="Database connection pool size")
    database_max_overflow: int = Field(default=30, description="Database max overflow connections")
    database_pool_timeout: int = Field(default=30, description="Database pool timeout in seconds")

    # Redis settings
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis URL for caching and task queue",
    )
    redis_password: Optional[str] = Field(default=None, description="Redis password")
    redis_db: int = Field(default=0, description="Redis database number")

    # Authentication settings (API key based)
    api_key_header: str = Field(default="X-API-Key", description="API key header name")
    api_key_cache_ttl: int = Field(default=300, description="API key cache TTL in seconds")

    # CORS settings
    cors_origins: List[str] = Field(
        default=["http://localhost:3000", "http://localhost:8080"],
        description="Allowed CORS origins",
    )
    cors_allow_credentials: bool = Field(default=True, description="Allow CORS credentials")
    cors_allow_methods: List[str] = Field(
        default=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
        description="Allowed CORS methods",
    )
    cors_allow_headers: List[str] = Field(
        default=["*"], description="Allowed CORS headers"
    )

    # File upload settings
    max_file_size: int = Field(default=100 * 1024 * 1024, description="Max file size in bytes (100MB)")
    upload_dir: str = Field(default="uploads", description="Upload directory path")
    allowed_file_types: List[str] = Field(
        default=[
            "application/pdf",
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "text/plain",
            "text/markdown",
            "text/html",
            "text/csv",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/vnd.ms-excel",
        ],
        description="Allowed file MIME types",
    )

    # Document processing settings
    chunk_size: int = Field(default=1000, description="Document chunk size in tokens")
    chunk_overlap: int = Field(default=200, description="Document chunk overlap in tokens")
    batch_size: int = Field(default=50, description="Batch size for processing")
    max_concurrent_tasks: int = Field(default=10, description="Max concurrent processing tasks")
    chunking_strategy: str = Field(
        default="recursive",
        description="recursive (character boundaries) | heading (title hierarchy + semantic sections)",
    )
    chunk_dedupe: bool = Field(default=True, description="Drop duplicate / near-duplicate chunks within a file")

    # Embedding settings
    embedding_provider: str = Field(
        default="openai",
        description="Embedding provider (openai, qwen3)"
    )
    openai_api_key: Optional[str] = Field(default=None, description="OpenAI API key")
    embedding_model: str = Field(
        default="text-embedding-ada-002", description="Embedding model name"
    )
    embedding_dimensions: int = Field(default=1536, description="Embedding vector dimensions")

    # FAISS in-memory vector retrieval (scheme B; PostgreSQL remains source of truth)
    faiss_enabled: bool = Field(default=False, description="Enable FAISS vector leg (env FAISS_ENABLED)")
    faiss_overfetch: int = Field(default=4, description="FAISS overfetch multiplier before PG back-check (env FAISS_OVERFETCH)")
    faiss_max_projects: int = Field(default=16, description="Max per-project FAISS indexes in memory, LRU (env FAISS_MAX_PROJECTS)")
    faiss_rebuild_ttl_seconds: int = Field(default=300, description="FAISS index rebuild TTL seconds (env FAISS_REBUILD_TTL_SECONDS)")
    faiss_max_chunks_per_project: int = Field(default=200000, description="Max chunks per project FAISS index; above this fall back to pgvector (env FAISS_MAX_CHUNKS_PER_PROJECT)")
    embedding_batch_size: int = Field(default=10, description="Embedding batch size (max 10 for Qwen3 compatibility)")

    # OpenAI-compatible settings
    openai_compatible_base_url: Optional[str] = Field(
        default=None,
        description="OpenAI-compatible Embeddings API base URL (e.g., http://localhost:11434/v1)"
    )

    # Qwen3-Embedding settings (Alibaba Cloud DashScope)
    qwen3_api_key: Optional[str] = Field(default=None, description="Alibaba Cloud DashScope API key")
    qwen3_base_url: str = Field(
        default="https://dashscope.aliyuncs.com/compatible-mode/v1",
        description="Qwen3-Embedding API base URL"
    )
    qwen3_model: str = Field(
        default="text-embedding-v4",
        description="Qwen3-Embedding model name"
    )
    qwen3_dimensions: int = Field(default=1536, description="Qwen3-Embedding vector dimensions")

    # Search settings
    default_search_limit: int = Field(default=20, description="Default search result limit")
    max_search_limit: int = Field(default=100, description="Maximum search result limit")
    min_similarity_score: float = Field(default=0.1, description="Minimum similarity score (filter low-quality results)")
    semantic_search_weight: float = Field(default=0.7, description="Semantic search weight in hybrid search")
    keyword_search_weight: float = Field(default=0.3, description="Keyword search weight in hybrid search")
    
    # Hybrid search settings
    rrf_k: int = Field(default=60, description="RRF fusion constant k")
    candidate_multiplier: int = Field(default=5, description="Candidate pool multiplier for hybrid search")
    
    # QA generation settings
    default_is_qa_mode: bool = Field(
        default=False,
        description="Default QA mode switch for file processing when request does not provide is_qa_mode",
    )
    qa_generation_batch_size: int = Field(default=5, description="Batch size for QA pair generation")

    # Rate limiting settings
    rate_limit_enabled: bool = Field(default=True, description="Enable rate limiting")
    rate_limit_requests: int = Field(default=100, description="Rate limit requests per window")
    rate_limit_window: int = Field(default=60, description="Rate limit window in seconds")

    # Monitoring settings
    metrics_enabled: bool = Field(default=True, description="Enable metrics collection")
    tracing_enabled: bool = Field(default=False, description="Enable distributed tracing")
    health_check_interval: int = Field(default=30, description="Health check interval in seconds")

    # Celery settings
    celery_broker_url: Optional[str] = Field(default=None, description="Celery broker URL")
    celery_result_backend: Optional[str] = Field(default=None, description="Celery result backend URL")
    celery_task_serializer: str = Field(default="json", description="Celery task serializer")
    celery_result_serializer: str = Field(default="json", description="Celery result serializer")
    celery_timezone: str = Field(default="UTC", description="Celery timezone")

    # ------------------------------------------------------------------
    # Rerank (optional, generic HTTP rerank API: Cohere / Jina compatible)
    # ------------------------------------------------------------------
    rerank_enabled: bool = Field(default=False, description="Enable rerank model re-ordering of candidates")
    rerank_base_url: Optional[str] = Field(
        default=None,
        description="Rerank API base URL, e.g. https://api.jina.ai/v1 or http://localhost:8080/v1",
    )
    rerank_api_key: Optional[str] = Field(default=None, description="Rerank API key")
    rerank_model: str = Field(default="bge-reranker-base", description="Rerank model name")
    rerank_top_n: int = Field(default=20, description="How many candidates to send to the reranker")
    rerank_timeout: float = Field(default=10.0, description="Rerank request timeout in seconds")

    # ------------------------------------------------------------------
    # Guardrails: sensitive words / prompt injection / PII masking
    # ------------------------------------------------------------------
    guardrails_enabled: bool = Field(default=True, description="Enable input guardrails (injection + sensitive words)")
    # Comma separated word list, e.g. "赌博,毒品,发票"
    sensitive_words: str = Field(default="", description="Comma separated sensitive words")
    # false = only log and mark; true = reject the request with 400
    block_on_sensitive: bool = Field(default=False, description="Reject requests that hit sensitive words")
    block_on_injection: bool = Field(default=True, description="Reject requests that look like prompt injection")
    pii_masking_enabled: bool = Field(default=False, description="Mask PII (phone/id card/email/bank card) during ingestion")

    # ------------------------------------------------------------------
    # Document-level ACL (permission-aware pre-filtering)
    # ------------------------------------------------------------------
    acl_enabled: bool = Field(default=False, description="Enable document-level ACL filtering on search")
    acl_strict: bool = Field(
        default=False,
        description="When true, documents with an ACL are hidden if the caller sends no principals",
    )

    # ------------------------------------------------------------------
    # Answer confidence / refusal
    # ------------------------------------------------------------------
    answer_min_score: float = Field(
        default=0.2,
        description="If the best hit scores below this, mark the result as 'should_refuse'",
    )

    # ------------------------------------------------------------------
    # Audit / trace
    # ------------------------------------------------------------------
    audit_enabled: bool = Field(default=True, description="Write audit logs for requests")
    audit_store_body: bool = Field(default=False, description="Store truncated request/response bodies in audit logs")
    audit_body_max_length: int = Field(default=2000, description="Max characters stored per body field")
    # Rough cost estimate in USD per 1M tokens (used in audit records)
    token_price_per_million_usd: float = Field(default=0.5, description="Estimated cost per 1M tokens")

    # ------------------------------------------------------------------
    # Circuit breaker (LLM / embedding / rerank outbound calls)
    # ------------------------------------------------------------------
    circuit_breaker_enabled: bool = Field(default=True, description="Enable circuit breaker for outbound model calls")
    circuit_breaker_failure_threshold: int = Field(default=5, description="Consecutive failures before opening")
    circuit_breaker_recovery_timeout: int = Field(default=60, description="Seconds before a half-open retry")

    # ------------------------------------------------------------------
    # Token quota
    # ------------------------------------------------------------------
    quota_enabled: bool = Field(default=False, description="Enforce monthly token quota per project")
    default_monthly_token_quota: int = Field(default=0, description="Default monthly token quota (0 = unlimited)")

    # ------------------------------------------------------------------
    # Model gateway
    # ------------------------------------------------------------------
    llm_request_timeout: float = Field(default=120.0, description="Timeout for a single LLM call in seconds")
    model_gateway_enabled: bool = Field(
        default=False,
        description="When enabled, resolve scenario-specific model routes before LLM calls",
    )

    # ------------------------------------------------------------------
    # OCR fallback for scanned PDFs (needs pdf2image + pytesseract + tesseract)
    # ------------------------------------------------------------------
    ocr_enabled: bool = Field(default=False, description="Try OCR when a PDF has no extractable text")
    ocr_language: str = Field(default="chi_sim+eng", description="Tesseract language pack")

    # ------------------------------------------------------------------
    # Connectors (data middle platform)
    # ------------------------------------------------------------------
    connector_sync_interval: int = Field(
        default=300, description="Seconds between connector schedule scans (Celery Beat)"
    )
    connector_batch_limit: int = Field(default=500, description="Max records pulled per connector sync run")
    eval_interval_seconds: int = Field(
        default=86400, description="Seconds between periodic evaluation runs (default: daily)"
    )

    @property
    def sensitive_word_list(self) -> List[str]:
        """Parsed sensitive words list."""
        return [w.strip() for w in (self.sensitive_words or "").split(",") if w.strip()]

    @field_validator("celery_broker_url", mode="before")
    @classmethod
    def set_celery_broker_url(cls, v: Optional[str], info) -> str:
        """Set Celery broker URL from Redis URL if not provided."""
        if v is not None:
            return v
        # Access other field values through info.data
        redis_url = info.data.get("redis_url", "redis://localhost:6379/0")
        return redis_url

    @field_validator("celery_result_backend", mode="before")
    @classmethod
    def set_celery_result_backend(cls, v: Optional[str], info) -> str:
        """Set Celery result backend URL from Redis URL if not provided."""
        if v is not None:
            return v
        # Access other field values through info.data
        redis_url = info.data.get("redis_url", "redis://localhost:6379/0")
        return redis_url

    @field_validator("upload_dir", mode="before")
    @classmethod
    def create_upload_dir(cls, v: str) -> str:
        """Create upload directory if it doesn't exist."""
        os.makedirs(v, exist_ok=True)
        return v


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get application settings instance."""
    return settings
