"""Per-project in-memory FAISS index manager (scheme B).

PostgreSQL/pgvector remains the single source of truth. Indexes are built
lazily from PG embeddings (same 1536-dim neural embedding as pgvector),
kept in memory only, and rebuilt on invalidate() or TTL expiry. Any
failure returns None so callers silently fall back to pgvector search.
No disk persistence in this phase; restart triggers lazy rebuild.
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, List, Optional, Sequence, Tuple
from uuid import UUID

from ..logging_config import get_logger

logger = get_logger(__name__)

VectorLoader = Callable[[UUID, int], Awaitable[List[Tuple[Any, Sequence[float]]]]]


@dataclass
class _ProjectIndex:
    index: Any = None
    ids: List[str] = field(default_factory=list)
    built_at: float = 0.0
    dirty: bool = True
    oversized: bool = False


class FaissIndexManager:
    """Lazy per-project FAISS IndexFlatIP registry with LRU eviction."""

    def __init__(self, settings: Any = None, loader: Optional[VectorLoader] = None):
        if settings is None:
            from ..config import get_settings

            settings = get_settings()
        self.settings = settings
        self._loader = loader or self._load_from_pg
        self._indexes: "OrderedDict[str, _ProjectIndex]" = OrderedDict()
        self._build_lock = asyncio.Lock()
        self._generations = {}

    @property
    def enabled(self) -> bool:
        return bool(getattr(self.settings, "faiss_enabled", False))

    @property
    def _max_projects(self) -> int:
        return max(1, int(getattr(self.settings, "faiss_max_projects", 16)))

    @property
    def _max_chunks(self) -> int:
        # Default cap 200k chunks/project (~1.2GB at 1536 float32 dims);
        # above this FAISS is skipped and pgvector serves the query.
        return max(1, int(getattr(self.settings, "faiss_max_chunks_per_project", 200000)))

    @property
    def _ttl(self) -> float:
        return float(getattr(self.settings, "faiss_rebuild_ttl_seconds", 300))

    def invalidate(self, project_id: Any) -> None:
        """Mark a project index dirty; rebuilt lazily on next search."""
        self._generations[str(project_id)] = self._generations.get(str(project_id), 0) + 1
        entry = self._indexes.get(str(project_id))
        if entry is not None:
            entry.dirty = True
            entry.oversized = False

    async def search(
        self, project_id: UUID, query_vec: Sequence[float], top_k: int
    ) -> Optional[List[Tuple[str, float]]]:
        """Return [(chunk_id, score)] or None when FAISS is unavailable.

        Never raises: dependency missing, build failure, dimension
        mismatch and oversized projects all return None (fallback).
        """
        if not self.enabled or top_k <= 0:
            return None
        try:
            entry = await self._ensure_index(project_id)
            if entry is None or entry.index is None or not entry.ids:
                return None
            import numpy as np

            query = np.asarray([query_vec], dtype="float32")
            if query.shape[1] != entry.index.d:
                logger.warning("FAISS query dim mismatch; falling back")
                return None
            norms = np.linalg.norm(query, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            query = query / norms
            scores, positions = entry.index.search(query, min(top_k, len(entry.ids)))
            results: List[Tuple[str, float]] = []
            for score, pos in zip(scores[0], positions[0]):
                if pos < 0:
                    continue
                results.append((entry.ids[int(pos)], float(score)))
            return results
        except Exception:
            logger.exception("FAISS search failed; falling back to pgvector")
            return None

    def _is_fresh(self, entry: _ProjectIndex) -> bool:
        return (
            not entry.dirty
            and entry.index is not None
            and (time.monotonic() - entry.built_at) < self._ttl
        )

    async def _ensure_index(self, project_id: UUID) -> Optional[_ProjectIndex]:
        key = str(project_id)
        entry = self._indexes.get(key)
        if entry is not None and self._is_fresh(entry):
            self._indexes.move_to_end(key)
            return entry
        if entry is not None and entry.oversized and not entry.dirty:
            if (time.monotonic() - entry.built_at) < self._ttl:
                return None
        async with self._build_lock:
            entry = self._indexes.get(key)
            if entry is not None and self._is_fresh(entry):
                self._indexes.move_to_end(key)
                return entry
            try:
                _generation = self._generations.get(key, 0)
                built = await self._build(project_id)
                if built is not None and self._generations.get(key, 0) != _generation:
                    built.dirty = True
            except Exception:
                logger.exception("FAISS index build failed for project %s", key)
                return None
            if built is None:
                placeholder = _ProjectIndex(
                    built_at=time.monotonic(), dirty=False, oversized=True
                )
                self._indexes[key] = placeholder
                self._evict()
                return None
            self._indexes[key] = built
            self._indexes.move_to_end(key)
            self._evict()
            return built

    def _evict(self) -> None:
        while len(self._indexes) > self._max_projects:
            evicted, _ = self._indexes.popitem(last=False)
            logger.info("Evicted FAISS index for project %s (LRU)", evicted)

    async def _build(self, project_id: UUID) -> Optional[_ProjectIndex]:
        rows = await self._loader(project_id, self._max_chunks + 1)
        if not rows:
            return None
        if len(rows) > self._max_chunks:
            logger.warning("Project %s exceeds FAISS chunk cap; using pgvector", project_id)
            return None
        import faiss
        import numpy as np

        ids = [str(row[0]) for row in rows]
        vectors = np.asarray([list(row[1]) for row in rows], dtype="float32")
        expected_dim = int(getattr(self.settings, "embedding_dimensions", 0) or 0)
        if vectors.ndim != 2 or (expected_dim and vectors.shape[1] != expected_dim):
            logger.warning("FAISS build dim mismatch for project %s", project_id)
            return None
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        vectors = vectors / norms
        index = faiss.IndexFlatIP(vectors.shape[1])
        await asyncio.to_thread(index.add, vectors)
        logger.info("Built FAISS index for project %s: %s chunks", project_id, len(ids))
        return _ProjectIndex(index=index, ids=ids, built_at=time.monotonic(), dirty=False)

    async def _load_from_pg(self, project_id: UUID, limit: int) -> List[Tuple[Any, Sequence[float]]]:
        from sqlalchemy import select

        from ..database import get_db_session
        from ..models.documents import FileDocument

        stmt = (
            select(FileDocument.id, FileDocument.embedding)
            .where(FileDocument.project_id == project_id)
            .where(FileDocument.embedding.is_not(None))
            .limit(limit)
        )
        async with get_db_session() as session:
            result = await session.execute(stmt)
            return [(row[0], [float(x) for x in str(row[1]).strip("[]").split(",") if x.strip()] if isinstance(row[1], str) else list(row[1])) for row in result.all()]


_manager: Optional[FaissIndexManager] = None


def get_faiss_index_manager() -> FaissIndexManager:
    global _manager
    if _manager is None:
        _manager = FaissIndexManager()
    return _manager
