# 2026-12-18
# ==========================================================================
# 模块定位：文本清洗
# 输入 → 输出：原始文本 → 干净文本+CleanReport
# 上游依赖：无（标准库）
# 下游调用：document_pipeline 第二步
# 典型用法：clean_text(raw)
# ==========================================================================
"""文本清洗：全角归一、空白压缩、页眉页脚剔除、脏字符过滤。

切块前跑一遍，避免噪声字符进入向量。纯规则，无外部依赖。
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class CleanReport:
    original_chars: int
    cleaned_chars: int
    operations: Dict[str, int] = field(default_factory=dict)

    @property
    def removed(self) -> int:
        return self.original_chars - self.cleaned_chars


def normalize_width(text: str) -> str:
    """全角字母数字 -> 半角，保留中文标点。"""
    out = []
    for ch in text:
        code = ord(ch)
        if 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        elif ch == "\u3000":
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def strip_control_chars(text: str) -> str:
    """去掉不可见控制字符，保留换行与制表。"""
    return "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch) != "Cc")


def collapse_blank_lines(text: str, max_blank: int = 2) -> str:
    return re.sub(r"\n{3,}", "\n" * max_blank, text)


def trim_line_spaces(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.split("\n"))


def remove_header_footer(text: str, patterns: Optional[List[str]] = None) -> str:
    """剔除重复出现的页眉页脚行（如"第 X 页 共 Y 页"）。"""
    patterns = patterns or [
        r"^\s*第\s*\d+\s*页\s*共\s*\d+\s*页\s*$",
        r"^\s*page\s*\d+\s*(of|/)\s*\d+\s*$",
    ]
    lines = text.split("\n")
    keep = [line for line in lines if not any(re.match(p, line, re.I) for p in patterns)]
    return "\n".join(keep)


def clean_text(text: str, remove_hf: bool = True) -> tuple[str, CleanReport]:
    """完整清洗链：控制字符 -> 全角归一 -> 页眉页脚 -> 空白 -> 行尾空格。"""
    original = len(text)
    ops: Dict[str, int] = {}

    step = strip_control_chars(text)
    ops["control"] = original - len(step)

    normalized = normalize_width(step)
    ops["width"] = sum(1 for a, b in zip(step, normalized) if a != b)

    if remove_hf:
        no_hf = remove_header_footer(normalized)
        ops["header_footer"] = len(normalized.split("\n")) - len(no_hf.split("\n"))
    else:
        no_hf = normalized

    collapsed = collapse_blank_lines(no_hf)
    ops["blank"] = len(no_hf) - len(collapsed)

    final = trim_line_spaces(collapsed).strip()
    return final, CleanReport(original, len(final), ops)
