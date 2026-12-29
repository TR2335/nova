# 2026-12-22
# ==========================================================================
# 模块定位：来源溯源与引用生成（从 retrieval.py 拆出并强化）
# 输入 → 输出：命中片段（chunk dict / Hit） + 查询 → 引用列表 + Markdown 引用块
# 上游依赖：无（highlight 逻辑自包含，XSS 安全）
# todo 下游调用：e2e_pipeline（D6）回答溯源、前端引用渲染
# 典型用法：cites = build_citations(hits, query); md = format_markdown(cites)
# ==========================================================================
"""来源溯源：为每个命中片段生成可展示的引用（来源/页码/章节/关键词高亮）。

从 retrieval.py 的 make_citation / highlight_text 拆出并强化：
- 同时兼容 dict 命中与 retrieval.Hit 对象
- 关键词高亮先做 HTML 转义再包 <mark>，渲染安全
- 支持按来源分组、按文档去重、生成 Markdown 引用块
纯内存，无 DB / 前端依赖。
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

Hit = Dict[str, Any]


@dataclass
class Citation:
    document_id: str
    source: Optional[str] = None
    source_url: Optional[str] = None
    page_number: Optional[int] = None
    section_title: Optional[str] = None
    score: float = 0.0
    highlight: str = ""
    snippet: str = ""


def _get(hit: Any, key: str, default: Any = None) -> Any:
    """兼容 dict 命中与带属性的 Hit 对象。"""
    if isinstance(hit, dict):
        return hit.get(key, default)
    return getattr(hit, key, default)


def highlight_terms(query: str, max_terms: int = 8) -> List[str]:
    """从查询抽取高亮词：中文 2+ 字 / 英文数字 3+ 字符，长词优先。"""
    if not query:
        return []
    terms = re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9_-]{3,}", query)
    return sorted(set(terms), key=len, reverse=True)[:max_terms]


def highlight_text(text: str, query: str, max_terms: int = 8) -> str:
    """HTML 转义后用 <mark> 包裹命中词，避免 XSS。"""
    escaped = html.escape(text or "")
    for term in highlight_terms(query, max_terms):
        escaped = re.sub(
            re.escape(html.escape(term)),
            lambda m: f"<mark>{m.group(0)}</mark>",
            escaped,
            flags=re.I,
        )
    return escaped


def make_citation(hit: Any, query: str, snippet_chars: int = 200) -> Citation:
    """从单个命中生成引用（含来源/页码/章节/高亮片段）。"""
    content = str(_get(hit, "content", "") or "")
    score = max(
        float(_get(hit, "semantic_score", 0.0) or 0.0),
        float(_get(hit, "keyword_score", 0.0) or 0.0),
        float(_get(hit, "score", 0.0) or 0.0),
    )
    page = _get(hit, "page_number")
    return Citation(
        document_id=str(_get(hit, "document_id") or _get(hit, "chunk_id") or ""),
        source=_get(hit, "source"),
        source_url=_get(hit, "source_url"),
        page_number=int(page) if page is not None else None,
        section_title=_get(hit, "section_title"),
        score=round(score, 4),
        highlight=highlight_text(content[:snippet_chars], query),
        snippet=content[:snippet_chars],
    )


def build_citations(hits: Sequence[Any], query: str, limit: int = 10,
                    snippet_chars: int = 200) -> List[Citation]:
    """批量生成引用，按分数降序，最多 limit 条。"""
    cites = [make_citation(h, query, snippet_chars) for h in hits]
    cites.sort(key=lambda c: c.score, reverse=True)
    return cites[:limit]


def dedupe_by_document(citations: Sequence[Citation]) -> List[Citation]:
    """同一 document_id 只保留分数最高的一条。"""
    best: Dict[str, Citation] = {}
    for c in citations:
        prev = best.get(c.document_id)
        if prev is None or c.score > prev.score:
            best[c.document_id] = c
    return sorted(best.values(), key=lambda c: c.score, reverse=True)


def group_by_source(citations: Sequence[Citation]) -> Dict[str, List[Citation]]:
    """按来源文件分组，便于展示"引用来自哪些文档"。"""
    groups: Dict[str, List[Citation]] = {}
    for c in citations:
        groups.setdefault(c.source or "未知来源", []).append(c)
    return groups


def _cite_label(c: Citation) -> str:
    """来源标签：来源 + 章节 + 页码（不含编号，编号由格式化函数统一生成）。"""
    parts: List[str] = []
    if c.source:
        parts.append(c.source)
    if c.section_title:
        parts.append(c.section_title)
    if c.page_number is not None:
        parts.append(f"P{c.page_number}")
    return " ".join(parts) if parts else c.document_id


def format_markdown(citations: Sequence[Citation]) -> str:
    """生成 Markdown 引用块：编号 + 来源 + 页码 + 链接 + 高亮片段。"""
    if not citations:
        return ""
    lines: List[str] = []
    for idx, c in enumerate(citations, start=1):
        label = _cite_label(c)
        head = f"[{idx}] [{label}]({c.source_url})" if c.source_url else f"[{idx}] {label}"
        lines.append(f"{head} — {c.highlight}")
    return "\n".join(lines)
