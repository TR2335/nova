# 2026-12-18
# ==========================================================================
# 模块定位：格式识别
# 输入 → 输出：文件名/MIME/字节 → FormatInfo
# 上游依赖：无（仅标准库）
# 下游调用：document_pipeline 第一步
# 典型用法：detect_format(filename="a.xlsx")
# ==========================================================================
"""格式自动检测器：按扩展名 + MIME + 文件头三重信号判定文档格式。

解析分块管线的第一步，决定后续用哪个解析器。纯标准库实现。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple
import os

from ..logging_config import get_logger

logger = get_logger(__name__)


class FormatType(str, Enum):
    PDF = "pdf"
    DOC = "doc"
    DOCX = "docx"
    XLS = "xls"
    XLSX = "xlsx"
    CSV = "csv"
    TSV = "tsv"
    MARKDOWN = "markdown"
    HTML = "html"
    JSON = "json"
    TEXT = "text"
    UNKNOWN = "unknown"


# 扩展名 -> (格式, MIME, 解析器)
EXT_MAP: Dict[str, Tuple[FormatType, str, str]] = {
    ".pdf": (FormatType.PDF, "application/pdf", "PDFMinerParser"),
    ".doc": (FormatType.DOC, "application/msword", "MsWordParser"),
    ".docx": (
        FormatType.DOCX,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "MsWordParser",
    ),
    ".xls": (FormatType.XLS, "application/vnd.ms-excel", "SpreadsheetLoader"),
    ".xlsx": (
        FormatType.XLSX,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "SpreadsheetLoader",
    ),
    ".csv": (FormatType.CSV, "text/csv", "SpreadsheetLoader"),
    ".tsv": (FormatType.TSV, "text/tab-separated-values", "SpreadsheetLoader"),
    ".md": (FormatType.MARKDOWN, "text/markdown", "TextParser"),
    ".markdown": (FormatType.MARKDOWN, "text/markdown", "TextParser"),
    ".html": (FormatType.HTML, "text/html", "BS4HTMLParser"),
    ".htm": (FormatType.HTML, "text/html", "BS4HTMLParser"),
    ".json": (FormatType.JSON, "application/json", "JsonParser"),
    ".txt": (FormatType.TEXT, "text/plain", "TextParser"),
}

MIME_MAP: Dict[str, FormatType] = {v[1]: v[0] for v in EXT_MAP.values()}

# 文件头魔数（zip 类需结合扩展名区分 docx/xlsx）
MAGIC_SIGNATURES: List[Tuple[bytes, FormatType]] = [
    (b"%PDF-", FormatType.PDF),
    (b"\xd0\xcf\x11\xe0", FormatType.XLS),  # OLE2: doc/xls 共用，默认 xls
    (b"PK\x03\x04", FormatType.UNKNOWN),  # zip: docx/xlsx 共用
]

TABLE_FORMATS = {FormatType.XLS, FormatType.XLSX, FormatType.CSV, FormatType.TSV}


@dataclass
class FormatInfo:
    format_type: FormatType
    mime: str
    parser: str
    is_table: bool = False
    confidence: float = 0.0
    signals: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, object]:
        return {
            "format": self.format_type.value,
            "mime": self.mime,
            "parser": self.parser,
            "is_table": self.is_table,
            "confidence": round(self.confidence, 3),
            "signals": list(self.signals),
        }


def _from_extension(filename: Optional[str]) -> Optional[FormatInfo]:
    if not filename:
        return None
    ext = os.path.splitext(filename)[1].lower()
    if ext not in EXT_MAP:
        return None
    fmt, mime, parser = EXT_MAP[ext]
    return FormatInfo(
        format_type=fmt,
        mime=mime,
        parser=parser,
        is_table=fmt in TABLE_FORMATS,
        confidence=0.5,
        signals=[f"ext:{ext}"],
    )


def _from_mime(mime: Optional[str]) -> Optional[FormatInfo]:
    if not mime:
        return None
    base = mime.split(";")[0].strip().lower()
    if base not in MIME_MAP:
        return None
    fmt = MIME_MAP[base]
    _, _, parser = EXT_MAP[next(k for k, v in EXT_MAP.items() if v[0] == fmt)]
    return FormatInfo(
        format_type=fmt,
        mime=base,
        parser=parser,
        is_table=fmt in TABLE_FORMATS,
        confidence=0.4,
        signals=[f"mime:{base}"],
    )


def _from_magic(sample: Optional[bytes]) -> Optional[FormatInfo]:
    if not sample:
        return None
    for magic, fmt in MAGIC_SIGNATURES:
        if sample.startswith(magic):
            if fmt == FormatType.UNKNOWN:
                return None  # zip 类交给扩展名判定
            return FormatInfo(
                format_type=fmt,
                mime="",
                parser="PDFMinerParser" if fmt == FormatType.PDF else "SpreadsheetLoader",
                is_table=fmt in TABLE_FORMATS,
                confidence=0.6,
                signals=["magic"],
            )
    return None


def detect_format(
    filename: Optional[str] = None,
    mime: Optional[str] = None,
    sample: Optional[bytes] = None,
) -> FormatInfo:
    """三重信号投票：magic 权重最高，其次扩展名，再次 MIME。冲突时取置信度最高者。"""
    candidates = [c for c in (_from_magic(sample), _from_extension(filename), _from_mime(mime)) if c]
    if not candidates:
        return FormatInfo(FormatType.UNKNOWN, mime or "", "TextParser", False, 0.0, ["no-signal"])

    # 合并同格式的信号，提升置信度
    merged: Dict[FormatType, FormatInfo] = {}
    for c in candidates:
        if c.format_type in merged:
            base = merged[c.format_type]
            base.signals.extend(c.signals)
            base.confidence = min(1.0, base.confidence + c.confidence)
        else:
            merged[c.format_type] = c

    best = max(merged.values(), key=lambda x: x.confidence)
    best.confidence = min(1.0, best.confidence)
    logger.debug(f"format detected: {best.as_dict()}")
    return best


def supported_extensions() -> List[str]:
    return sorted(EXT_MAP.keys())
