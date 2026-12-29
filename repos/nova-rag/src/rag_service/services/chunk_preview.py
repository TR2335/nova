# 2026-12-18
# ==========================================================================
# 模块定位：切块预览
# 输入 → 输出：List[Chunk] → 可读预览文本
# 上游依赖：chunk_strategies.Chunk
# 下游调用：入库前人工核对
# 典型用法：render_text(chunks)
# ==========================================================================
"""切块预览：把切块结果渲染成可读预览，标注边界、重叠与元数据。

用于入库前人工确认切块策略是否合理，避免切坏了才发现。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from .chunk_strategies import Chunk


@dataclass
class PreviewOptions:
    max_chars: int = 120  # 每块最多展示字符
    show_boundary: bool = True
    show_meta: bool = True
    mark_overlap: bool = False


@dataclass
class PreviewLine:
    index: int
    head: str
    tail: str
    size: int
    section: str
    meta: Dict[str, Any] = field(default_factory=dict)


def _shorten(text: str, n: int) -> tuple[str, str]:
    if len(text) <= n:
        return text, ""
    return text[:n], text[-(n // 2) :] if n // 2 else ""


def build_preview(chunks: Sequence[Chunk], options: Optional[PreviewOptions] = None) -> List[PreviewLine]:
    options = options or PreviewOptions()
    lines: List[PreviewLine] = []
    for c in chunks:
        head, tail = _shorten(c.content, options.max_chars)
        if options.show_boundary and tail:
            head = head + " …[截断]… "
        meta: Dict[str, Any] = {}
        if options.show_meta:
            meta = dict(c.meta)
            if c.page is not None:
                meta["page"] = c.page
        lines.append(
            PreviewLine(c.index, head, tail if options.mark_overlap else "", c.size, c.section, meta)
        )
    return lines


def render_text(chunks: Sequence[Chunk], options: Optional[PreviewOptions] = None) -> str:
    """渲染成纯文本预览，带分隔线与块编号。"""
    lines = build_preview(chunks, options)
    out: List[str] = ["=" * 60, "切块预览", "=" * 60]
    for line in lines:
        out.append(f"\n[块 {line.index:>3}] 字符数={line.size}" + (f"  章节={line.section}" if line.section else ""))
        if line.meta:
            out.append(f"  元数据: {line.meta}")
        out.append(f"  {line.head}")
        if line.tail:
            out.append(f"  …重叠尾: {line.tail}")
    out.append("\n" + "=" * 60)
    out.append(f"共 {len(chunks)} 块")
    return "\n".join(out)


def render_markdown(chunks: Sequence[Chunk], options: Optional[PreviewOptions] = None) -> str:
    lines = build_preview(chunks, options)
    out = ["| 块 | 字符数 | 章节 | 预览 |", "| --: | --: | :--- | :--- |"]
    for line in lines:
        head = line.head.replace("|", "\\|").replace("\n", " ")
        out.append(f"| {line.index} | {line.size} | {line.section or '-'} | {head} |")
    return "\n".join(out)


def overlap_between(a: Chunk, b: Chunk) -> int:
    """估算相邻两块的重叠字符数（尾部与头部的最长公共后缀/前缀）。"""
    max_len = min(len(a.content), len(b.content))
    for n in range(max_len, 0, -1):
        if a.content[-n:] == b.content[:n]:
            return n
    return 0
