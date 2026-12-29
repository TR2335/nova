# 2026-12-18
# ==========================================================================
# 模块定位：PostgreSQL 权限感知混合检索
# 输入 → 输出：查询 + FAISS 向量召回 → PG 关键词召回 + SQL 级 ACL 过滤 + RRF 融合
# 上游依赖：fusion.py（RRF）、faiss_store.py（向量召回结果）、config.py（DSN）
# 下游调用：检索服务 / 端到端验证
# 典型用法：
#   r = PgHybridRetriever()
#   r.init_schema()
#   r.add_chunks(chunks, project_id, acl_by_file)
#   result = r.hybrid("电子回单", project_id, "user:1", vector_hits)
# ==========================================================================
"""PostgreSQL 支撑的不可替代 RAG 能力：关键词召回 + 权限前置过滤 + 幂等入库。

FAISS 只存向量和 chunk_id，无法做事务化增量入库、无法在召回阶段做权限过滤，
也不具备 tsvector / pg_trgm 关键词召回。本模块把这些职责交给 PostgreSQL，
向量部分仍由 FAISS 提供，最终用 RRF 融合两路排名。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .fusion import FusionFactory

DEFAULT_DSN = "postgresql+psycopg2://rag_user:rag_password@localhost:5432/rag_service"

_CN_RE = re.compile(r"[\u4e00-\u9fff]")


def is_chinese(query: str) -> bool:
    """查询里是否含中文字符，决定走 pg_trgm 还是 tsvector。"""
    return bool(_CN_RE.search(query or ""))


def sync_dsn(url: str) -> str:
    """把配置里的 asyncpg DSN 转成 psycopg2 DSN；同步检索用 psycopg2。"""
    if not url:
        return DEFAULT_DSN
    return url.replace("postgresql+asyncpg://", "postgresql+psycopg2://")


@dataclass
class KeywordHit:
    chunk_id: str
    content: str
    score: float
    source: str = ""
    page: Optional[int] = None
    keyword_score: float = 0.0


@dataclass
class HybridResult:
    hits: List[KeywordHit]
    keyword_hits: int
    vector_hits: int
    search_type: str = "faiss_pg_rrf"


class PgHybridRetriever:
    """用 PostgreSQL 做关键词召回与权限过滤，并与 FAISS 向量召回融合。"""

    def __init__(
        self,
        database_url: str = DEFAULT_DSN,
        table: str = "rag_chunks",
    ) -> None:
        self.database_url = sync_dsn(database_url)
        self.table = table
        self._engine: Optional[Engine] = None

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            self._engine = create_engine(
                self.database_url,
                pool_pre_ping=True,
                pool_size=5,
                max_overflow=5,
            )
        return self._engine

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def health_check(self) -> bool:
        """PG 是否可连；测试据此决定是否跳过集成用例。"""
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    def init_schema(self) -> None:
        """建扩展与表：pg_trgm 用于中文，tsvector 用于英文，GIN 建索引。"""
        with self.engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
            conn.execute(text(f"""
                CREATE TABLE IF NOT EXISTS {self.table} (
                    chunk_id TEXT PRIMARY KEY,
                    project_id UUID NOT NULL,
                    file_id UUID,
                    content TEXT NOT NULL,
                    content_tsv TSVECTOR GENERATED ALWAYS AS (
                        to_tsvector('english', content)
                    ) STORED,
                    acl JSONB DEFAULT '{{}}'::jsonb,
                    source TEXT,
                    page INTEGER,
                    created_at TIMESTAMPTZ DEFAULT now()
                )
            """))
            conn.execute(text(
                f"CREATE INDEX IF NOT EXISTS idx_{self.table}_tsv "
                f"ON {self.table} USING GIN (content_tsv)"
            ))
            conn.execute(text(
                f"CREATE INDEX IF NOT EXISTS idx_{self.table}_trgm "
                f"ON {self.table} USING GIN (content gin_trgm_ops)"
            ))
            conn.execute(text(
                f"CREATE INDEX IF NOT EXISTS idx_{self.table}_scope "
                f"ON {self.table} (project_id, file_id)"
            ))

    def add_chunks(
        self,
        chunks: Sequence[Dict[str, Any]],
        project_id: str,
        acl: Optional[Dict[str, Any]] = None,
    ) -> int:
        """幂等入库：同一 chunk_id 再写时更新正文，不产生重复行。"""
        if not chunks:
            return 0
        acl_json = acl or {}
        sql = text(f"""
            INSERT INTO {self.table}
                (chunk_id, project_id, file_id, content, acl, source, page)
            VALUES
                (:chunk_id, :project_id, :file_id, :content,
                 CAST(:acl AS jsonb), :source, :page)
            ON CONFLICT (chunk_id) DO UPDATE SET
                content = excluded.content,
                acl = excluded.acl,
                source = excluded.source,
                page = excluded.page
        """)
        with self.engine.begin() as conn:
            for chunk in chunks:
                conn.execute(sql, {
                    "chunk_id": str(chunk.get("chunk_id", "")),
                    "project_id": str(project_id),
                    "file_id": str(chunk["file_id"]) if chunk.get("file_id") else None,
                    "content": str(chunk.get("content", "")),
                    "acl": json.dumps(acl_json, ensure_ascii=False),
                    "source": chunk.get("source", ""),
                    "page": chunk.get("page"),
                })
        return len(chunks)

    def _acl_condition(self) -> str:
        """ACL 前置过滤：在 SQL WHERE 里排除无权文档，不让其进入打分。"""
        return (
            "(acl IS NULL OR acl = '{}'::jsonb "
            "OR acl->>'public' = 'true' "
            "OR jsonb_exists(acl->'principals', :principal))"
        )

    def search_keyword(
        self,
        query: str,
        project_id: str,
        principal: str = "public",
        k: int = 20,
        min_score: float = 0.0,
    ) -> List[KeywordHit]:
        """中文走 pg_trgm + ILIKE，英文走 tsvector + ts_rank_cd。"""
        if not query:
            return []
        acl_cond = self._acl_condition()
        params: Dict[str, Any] = {
            "q": query,
            "pid": str(project_id),
            "principal": principal,
            "like": f"%{query}%",
            "min_score": float(min_score),
            "k": int(k),
        }

        if is_chinese(query):
            inner = f"""
                SELECT chunk_id, content, source, page,
                       similarity(content, :q) AS score
                FROM {self.table}
                WHERE project_id = :pid
                  AND (content % :q OR content ILIKE :like)
                  AND {acl_cond}
            """
        else:
            inner = f"""
                SELECT chunk_id, content, source, page,
                       ts_rank_cd(content_tsv,
                                  websearch_to_tsquery('english', :q)) AS score
                FROM {self.table}
                WHERE project_id = :pid
                  AND content_tsv @@ websearch_to_tsquery('english', :q)
                  AND {acl_cond}
            """

        sql = text(f"""
            SELECT chunk_id, content, source, page, score FROM (
                {inner}
            ) ranked
            WHERE score >= :min_score
            ORDER BY score DESC
            LIMIT :k
        """)
        with self.engine.connect() as conn:
            rows = conn.execute(sql, params).mappings().all()

        return [
            KeywordHit(
                chunk_id=str(row["chunk_id"]),
                content=str(row["content"]),
                score=float(row["score"]),
                source=str(row["source"] or ""),
                page=row["page"],
                keyword_score=round(float(row["score"]), 4),
            )
            for row in rows
        ]

    def hybrid(
        self,
        query: str,
        project_id: str,
        principal: str = "public",
        vector_hits: Optional[Sequence[Tuple[str, float]]] = None,
        docs: Optional[Dict[str, Dict[str, Any]]] = None,
        k: int = 5,
    ) -> HybridResult:
        """PG 关键词排名 + FAISS 向量排名 → RRF 融合。"""
        keyword = self.search_keyword(
            query, project_id, principal, k=max(k * 3, 20)
        )
        rankings: List[List[str]] = []
        if vector_hits:
            rankings.append([cid for cid, _ in vector_hits])
        rankings.append([hit.chunk_id for hit in keyword])

        fused = FusionFactory.create("rrf").fuse(rankings)
        by_id = {hit.chunk_id: hit for hit in keyword}
        external = docs or {}

        hits: List[KeywordHit] = []
        for cid, score in fused[:k]:
            hit = by_id.get(cid)
            if hit is None:
                doc = external.get(cid, {})
                hit = KeywordHit(
                    chunk_id=cid,
                    content=str(doc.get("content", "")),
                    score=0.0,
                    source=str(doc.get("source", "")),
                    page=doc.get("page"),
                )
            hit.score = round(score, 6)
            hits.append(hit)

        return HybridResult(
            hits=hits,
            keyword_hits=len(keyword),
            vector_hits=len(vector_hits or []),
        )
