# 2026-12-18
# ==========================================================================
# 模块定位：元数据提取
# 输入 → 输出：文档文本+块 → 元数据下沉到块
# 上游依赖：chunk_strategies.HeadingChunker
# 下游调用：切块后的溯源信息
# 典型用法：attach_metadata(chunks, extract_metadata(text))
# ==========================================================================
"""元数据提取：从文档文本抽取标题层级、页码、章节路径、关键词、链接。

切块时把这些元数据挂到块上，便于溯源与过滤。纯规则实现。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from collections import Counter

from .chunk_strategies import Chunk, HeadingChunker


@dataclass
class DocumentMetadata:
    title: str = ""
    sections: List[str] = field(default_factory=list)
    page_marks: List[int] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    links: List[str] = field(default_factory=list)
    char_count: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "sections": list(self.sections),
            "page_marks": list(self.page_marks),
            "keywords": list(self.keywords),
            "links": list(self.links),
            "char_count": self.char_count,
        }


STOPWORDS = {"的", "了", "和", "是", "在", "有", "与", "及", "for", "the", "and", "of", "to", "a"}


def extract_title(text: str) -> str:
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            continue
        m = re.match(r"^#\s+(.+)$", s)
        if m:
            return m.group(1).strip()
        if len(s) <= 60 and not s.endswith(("。", ".", "！", "?")):
            return s
    return ""


def extract_sections(text: str) -> List[str]:
    hc = HeadingChunker()
    return [line.strip() for line in text.split("\n") if hc._is_heading(line) and line.strip()]


def extract_page_marks(text: str) -> List[int]:
    pages: List[int] = []
    for m in re.finditer(r"(?:第\s*)?(\d+)\s*(?:页|page)", text, re.I):
        n = int(m.group(1))
        if 0 < n < 100000:
            pages.append(n)
    return sorted(set(pages))


def extract_links(text: str) -> List[str]:
    return re.findall(r"https?://[^\s)\]】>]+", text)


def extract_keywords(text: str, top_k: int = 10, min_len: int = 2) -> List[str]:
    tokens = re.findall(r"[\u4e00-\u9fa5]{2,8}|[a-zA-Z]{3,}", text)
    counter = Counter(t for t in tokens if t.lower() not in STOPWORDS and len(t) >= min_len)
    return [w for w, _ in counter.most_common(top_k)]


def extract_metadata(text: str) -> DocumentMetadata:
    return DocumentMetadata(
        title=extract_title(text),
        sections=extract_sections(text),
        page_marks=extract_page_marks(text),
        keywords=extract_keywords(text),
        links=extract_links(text),
        char_count=len(text),
    )


def attach_metadata(chunks: List[Chunk], meta: DocumentMetadata) -> List[Chunk]:
    """把文档级元数据下沉到块级：章节用块所在 section，页码取最近的页码标记。"""
    pages = meta.page_marks
    for c in chunks:
        c.meta["title"] = meta.title
        c.meta["keywords"] = meta.keywords[:5]
        if c.section:
            c.meta["section_path"] = c.section
        if pages:
            # 粗略映射：按块在文档中的位置比例估算页码
            ratio = (c.index + 1) / max(1, len(chunks))
            c.meta["page_estimate"] = pages[min(len(pages) - 1, int(ratio * len(pages)))]
    return chunks
