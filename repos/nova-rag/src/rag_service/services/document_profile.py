# 2026-12-18
"""文档画像 —— 统计文档结构特征，为"选哪种切块策略"提供数据依据。

为什么要这个模块：
    不同文档该用不同切块策略：结构化文档（多标题）适合 heading，
    长段落文档适合 paragraph，表格多的适合 table。这里量化文档特征
    （标题密度、平均段长、表格占比等），给出策略建议，避免拍脑袋配置。

Example:
    >>> profile = profile_document("# 标题\\n## 章节\\n正文段落内容...")
    >>> profile.heading_density > 0
    True
    >>> suggest_strategy(profile) in ("heading", "paragraph", "table", "sentence")
    True
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List

from .heading_tree import heading_level
from ..logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class DocumentProfile:
    """文档结构画像。

    Attributes:
        char_count: 总字符数。
        paragraph_count: 段落数（空行分隔）。
        avg_paragraph_len: 平均段落字符数。
        heading_count: 标题行数。
        heading_density: 标题数 / 总行数。
        max_heading_level: 最深标题层级。
        table_line_count: Markdown 表格行数。
        table_ratio: 表格行 / 总行数。
        sentence_count: 句子数。
        avg_sentence_len: 平均句长。
        digit_ratio: 数字字符占比（技术文档/数据文档通常更高）。
    """

    char_count: int = 0
    paragraph_count: int = 0
    avg_paragraph_len: float = 0.0
    heading_count: int = 0
    heading_density: float = 0.0
    max_heading_level: int = 0
    table_line_count: int = 0
    table_ratio: float = 0.0
    sentence_count: int = 0
    avg_sentence_len: float = 0.0
    digit_ratio: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        """转成字典，便于写日志/元数据。"""
        return {
            "char_count": self.char_count,
            "paragraph_count": self.paragraph_count,
            "avg_paragraph_len": round(self.avg_paragraph_len, 2),
            "heading_count": self.heading_count,
            "heading_density": round(self.heading_density, 4),
            "max_heading_level": self.max_heading_level,
            "table_ratio": round(self.table_ratio, 4),
            "sentence_count": self.sentence_count,
            "avg_sentence_len": round(self.avg_sentence_len, 2),
            "digit_ratio": round(self.digit_ratio, 4),
        }


def profile_document(text: str) -> DocumentProfile:
    """统计文档结构特征。

    Args:
        text: 已清洗的文档文本。

    Returns:
        DocumentProfile，含段落/标题/表格/句子等维度。
    """
    lines = text.split("\n")
    non_empty = [l for l in lines if l.strip()]
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    headings = [heading_level(l) for l in lines]
    heading_levels = [h for h in headings if h > 0]
    table_lines = [l for l in lines if l.strip().startswith("|")]
    sentences = [s for s in re.split(r"(?<=[。！？.!?])\s*", text) if s.strip()]
    digits = len(re.findall(r"\d", text))

    total_lines = max(1, len(non_empty))
    return DocumentProfile(
        char_count=len(text),
        paragraph_count=len(paragraphs),
        avg_paragraph_len=len(text) / max(1, len(paragraphs)),
        heading_count=len(heading_levels),
        heading_density=len(heading_levels) / total_lines,
        max_heading_level=max(heading_levels) if heading_levels else 0,
        table_line_count=len(table_lines),
        table_ratio=len(table_lines) / total_lines,
        sentence_count=len(sentences),
        avg_sentence_len=len(text) / max(1, len(sentences)),
        digit_ratio=digits / max(1, len(text)),
    )


def suggest_strategy(profile: DocumentProfile) -> str:
    """根据画像推荐切块策略名。

    规则（按优先级）：
        1. 表格行占比 > 30% -> table
        2. 标题密度 > 10% 且有 2 层以上 -> heading
        3. 平均段落 > 400 字符且句子数充足 -> sentence
        4. 默认 -> paragraph

    Args:
        profile: profile_document 的输出。

    Returns:
        策略名字符串（ChunkStrategyFactory.create 可接受）。
    """
    if profile.table_ratio > 0.3:
        return "table"
    if profile.heading_density > 0.1 and profile.max_heading_level >= 2:
        return "heading"
    if profile.avg_paragraph_len > 400 and profile.sentence_count >= 3:
        return "sentence"
    return "paragraph"


def profile_report(profile: DocumentProfile) -> str:
    """生成可读的画像报告（Markdown 表格）。"""
    suggested = suggest_strategy(profile)
    lines = [
        "| 指标 | 值 |",
        "| :--- | :--- |",
        f"| 字符数 | {profile.char_count} |",
        f"| 段落数 | {profile.paragraph_count}（均长 {profile.avg_paragraph_len:.0f}）|",
        f"| 标题数 | {profile.heading_count}（密度 {profile.heading_density:.2f}，最深 {profile.max_heading_level} 层）|",
        f"| 表格行占比 | {profile.table_ratio:.2f} |",
        f"| 句子数 | {profile.sentence_count}（均长 {profile.avg_sentence_len:.0f}）|",
        f"| 数字占比 | {profile.digit_ratio:.3f} |",
        f"| **推荐策略** | **{suggested}** |",
    ]
    return "\n".join(lines)
