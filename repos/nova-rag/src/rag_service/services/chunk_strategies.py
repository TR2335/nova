# 2026-12-18
# ==========================================================================
# 模块定位：切块策略
# 输入 → 输出：文本 → List[Chunk]
# 上游依赖：langchain_core Document
# 下游调用：所有下游（预览/元数据/质检）
# 典型用法：ChunkStrategyFactory.create("heading").split(text)
# ==========================================================================
"""切块策略族：fixed / paragraph / sentence / heading / semantic / table。

统一返回 Chunk 列表；策略可用工厂按名字创建，便于配置化。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence
import re

from ..logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class Chunk:
    content: str
    index: int = 0
    section: str = ""
    page: Optional[int] = None
    meta: Dict[str, Any] = field(default_factory=dict)

    @property
    def size(self) -> int:
        return len(self.content)


class ChunkStrategy(ABC):
    name = "base"

    def __init__(self, max_size: int = 500, overlap: int = 50) -> None:
        self.max_size = max(1, max_size)
        self.overlap = max(0, min(overlap, max_size - 1))

    @abstractmethod
    def split(self, text: str, **kwargs: Any) -> List[Chunk]:
        raise NotImplementedError

    def _wrap(self, parts: Sequence[str], section: str = "") -> List[Chunk]:
        return [Chunk(p, i, section) for i, p in enumerate(parts) if p.strip()]


class FixedChunker(ChunkStrategy):
    name = "fixed"

    def split(self, text: str, **kwargs: Any) -> List[Chunk]:
        parts = []
        step = self.max_size - self.overlap
        for i in range(0, len(text), step):
            parts.append(text[i : i + self.max_size])
        return self._wrap(parts)


class ParagraphChunker(ChunkStrategy):
    name = "paragraph"

    def split(self, text: str, **kwargs: Any) -> List[Chunk]:
        paras = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
        parts: List[str] = []
        buf = ""
        for p in paras:
            if len(buf) + len(p) + 2 <= self.max_size:
                buf = f"{buf}\n\n{p}" if buf else p
            else:
                if buf:
                    parts.append(buf)
                if len(p) <= self.max_size:
                    buf = p
                else:
                    parts.extend(self._window(p))
                    buf = ""
        if buf:
            parts.append(buf)
        return self._wrap(parts)

    def _window(self, text: str) -> List[str]:
        step = self.max_size - self.overlap
        return [text[i : i + self.max_size] for i in range(0, len(text), step)]


class SentenceChunker(ChunkStrategy):
    name = "sentence"

    def split(self, text: str, **kwargs: Any) -> List[Chunk]:
        sents = re.split(r"(?<=[。！？.!?])\s*", text)
        parts: List[str] = []
        buf = ""
        for s in sents:
            if not s.strip():
                continue
            if len(buf) + len(s) <= self.max_size:
                buf += s
            else:
                if buf:
                    parts.append(buf.strip())
                buf = s if len(s) <= self.max_size else s[: self.max_size]
        if buf.strip():
            parts.append(buf.strip())
        return self._wrap(parts)


class HeadingChunker(ChunkStrategy):
    name = "heading"
    PATTERNS = [
        re.compile(r"^(#{1,6})\s+(.+)$"),
        re.compile(r"^第[一二三四五六七八九十百零\d]+[章节篇部]\s*(.*)$"),
        re.compile(r"^\d+(?:\.\d+)*\s+\D.{0,60}$"),
    ]

    def split(self, text: str, **kwargs: Any) -> List[Chunk]:
        sections: List[tuple[str, str]] = []
        current = ""
        buf: List[str] = []
        for line in text.split("\n"):
            if self._is_heading(line):
                if buf:
                    sections.append((current, "\n".join(buf).strip()))
                    buf = []
                current = line.strip()
            buf.append(line)
        if buf:
            sections.append((current, "\n".join(buf).strip()))

        chunks: List[Chunk] = []
        for title, body in sections:
            sub = ParagraphChunker(self.max_size, self.overlap).split(body, **kwargs)
            for c in sub:
                c.section = title
            chunks.extend(sub)
        for i, c in enumerate(chunks):
            c.index = i
        return chunks

    def _is_heading(self, line: str) -> bool:
        s = line.strip()
        if not s or len(s) > 120:
            return False
        return any(p.match(s) for p in self.PATTERNS)


class SemanticChunker(ChunkStrategy):
    """相邻句字符重合度作为语义相似度近似，超过阈值处切分（无需 embedding 模型）。"""

    name = "semantic"

    def split(self, text: str, threshold: float = 0.25, **kwargs: Any) -> List[Chunk]:
        sents = [s.strip() for s in re.split(r"(?<=[。！？.!?])\s*", text) if s.strip()]
        if not sents:
            return []
        groups: List[List[str]] = [[sents[0]]]
        for prev, cur in zip(sents, sents[1:]):
            sim = self._similarity(prev, cur)
            if sim < threshold or len("".join(groups[-1])) + len(cur) > self.max_size:
                groups.append([cur])
            else:
                groups[-1].append(cur)
        return self._wrap(["".join(g) for g in groups])

    @staticmethod
    def _similarity(a: str, b: str) -> float:
        sa, sb = set(a), set(b)
        if not sa or not sb:
            return 0.0
        return len(sa & sb) / len(sa | sb)


class TableChunker(ChunkStrategy):
    name = "table"

    def __init__(self, max_size: int = 500, overlap: int = 50, rows_per_chunk: int = 20) -> None:
        super().__init__(max_size, overlap)
        self.rows_per_chunk = rows_per_chunk

    def split(self, text: str, rows_per_chunk: Optional[int] = None, **kwargs: Any) -> List[Chunk]:
        rows_per_chunk = rows_per_chunk or self.rows_per_chunk
        lines = [l for l in text.split("\n") if l.strip()]
        if not lines:
            return []
        header = lines[0]
        sep = lines[1] if len(lines) > 1 and set(lines[1]) <= set("|-: ") else ""
        body = lines[2:] if sep else lines[1:]
        parts: List[str] = []
        for i in range(0, len(body), rows_per_chunk):
            block = [header] + ([sep] if sep else []) + body[i : i + rows_per_chunk]
            parts.append("\n".join(block))
        c = self._wrap(parts)
        for chunk in c:
            chunk.meta["content_type"] = "table"
        return c


class ChunkStrategyFactory:
    REGISTRY = {
        FixedChunker.name: FixedChunker,
        ParagraphChunker.name: ParagraphChunker,
        SentenceChunker.name: SentenceChunker,
        HeadingChunker.name: HeadingChunker,
        SemanticChunker.name: SemanticChunker,
        TableChunker.name: TableChunker,
    }

    @classmethod
    def create(cls, name: str, **kwargs: Any) -> ChunkStrategy:
        key = (name or "recursive").lower()
        if key == "recursive":
            key = "paragraph"
        if key not in cls.REGISTRY:
            raise ValueError(f"unknown chunk strategy: {name}")
        return cls.REGISTRY[key](**kwargs)

    @classmethod
    def available(cls) -> List[str]:
        return sorted(cls.REGISTRY.keys()) + ["recursive"]
