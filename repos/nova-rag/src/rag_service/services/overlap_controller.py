# 2026-12-18
"""重叠控制器 —— 在切块边界补充上下文，避免语义被硬切断。

为什么要这个模块：
    固定/段落切块会在句子中间断开，导致"答案在下一块"的检索失败。
    这里提供三种重叠策略：字符级（尾部 N 字符补到下一块）、
    句子级（尾部 N 句补到下一块）、按标题边界对齐（不跨章节重叠）。

Example:
    >>> chunks = [Chunk("第一句。第二句。", 0), Chunk("第三句。第四句。", 1)]
    >>> out = add_sentence_overlap(chunks, n=1)
    >>> "第二句" in out[1].content
    True
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

from .chunk_strategies import Chunk

_SENT_SPLIT = re.compile(r"(?<=[。！？.!?])\s*")


@dataclass(frozen=True)
class OverlapConfig:
    """重叠配置。

    Attributes:
        mode: "char" / "sentence" / "none"。
        size: 字符模式下是字符数，句子模式下是句子数。
        respect_section: 跨章节时不重叠（避免把不同章节内容混在一起）。
    """

    mode: str = "sentence"
    size: int = 1
    respect_section: bool = True


def _split_sentences(text: str) -> List[str]:
    """按中英文句末标点切句，保留标点。"""
    return [s for s in _SENT_SPLIT.split(text) if s.strip()]


def add_char_overlap(chunks: Sequence[Chunk], n: int = 40, respect_section: bool = True) -> List[Chunk]:
    """把上一块尾部 n 个字符补到下一块头部。

    Args:
        chunks: 原始切块列表。
        n: 重叠字符数。
        respect_section: 相邻块 section 不同则不重叠。

    Returns:
        新的 Chunk 列表（不修改入参）。
    """
    if n <= 0:
        return [Chunk(c.content, c.index, c.section, c.page, dict(c.meta)) for c in chunks]
    out: List[Chunk] = []
    prev: Optional[Chunk] = None
    for c in chunks:
        content = c.content
        if prev and (not respect_section or prev.section == c.section):
            tail = prev.content[-n:]
            if tail and tail not in content[:n]:
                content = tail + content
        new = Chunk(content, c.index, c.section, c.page, dict(c.meta))
        out.append(new)
        prev = c  # 用原块做下一轮 tail，避免重叠累积
    return out


def add_sentence_overlap(chunks: Sequence[Chunk], n: int = 1, respect_section: bool = True) -> List[Chunk]:
    """把上一块尾部 n 个句子补到下一块头部。

    Args:
        chunks: 原始切块列表。
        n: 重叠句子数。
        respect_section: 相邻块 section 不同则不重叠。
    """
    out: List[Chunk] = []
    prev: Optional[Chunk] = None
    for c in chunks:
        content = c.content
        if prev and n > 0 and (not respect_section or prev.section == c.section):
            tail_sents = _split_sentences(prev.content)[-n:]
            tail = "".join(tail_sents)
            if tail and tail not in content:
                content = tail + content
        out.append(Chunk(content, c.index, c.section, c.page, dict(c.meta)))
        prev = c
    return out


def apply_overlap(chunks: Sequence[Chunk], config: Optional[OverlapConfig] = None) -> List[Chunk]:
    """按配置统一应用重叠策略（工厂入口）。

    Args:
        chunks: 原始切块。
        config: 重叠配置，默认句子级 1 句。

    Returns:
        应用重叠后的新列表。
    """
    config = config or OverlapConfig()
    if config.mode == "char":
        return add_char_overlap(chunks, config.size, config.respect_section)
    if config.mode == "sentence":
        return add_sentence_overlap(chunks, config.size, config.respect_section)
    return [Chunk(c.content, c.index, c.section, c.page, dict(c.meta)) for c in chunks]


def merge_small_chunks(chunks: Sequence[Chunk], min_size: int = 20) -> List[Chunk]:
    """合并过小的相邻块（孤立块），避免检索出"半句话"。

    Args:
        chunks: 原始切块。
        min_size: 小于该字符数的块视为小块。

    Returns:
        合并后的列表，index 重新编号。
    """
    if not chunks:
        return []
    merged: List[Chunk] = []
    buf = chunks[0]
    for c in chunks[1:]:
        if len(buf.content) < min_size and (buf.section == c.section):
            buf = Chunk(
                buf.content + "\n" + c.content,
                buf.index,
                buf.section,
                buf.page,
                {**buf.meta, **c.meta},
            )
        else:
            merged.append(buf)
            buf = c
    merged.append(buf)
    for i, c in enumerate(merged):
        c.index = i
    return merged
