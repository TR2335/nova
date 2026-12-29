# 2026-12-18
"""切块序列化 —— 把 Chunk 对象导出成入库/交接所需的标准格式。

为什么要这个模块：
    切块模块内部用 Chunk 数据类，但入库要 dict、批量导入要 JSONL、
    人工核对要 CSV、向量库要 Document。这个模块统一负责格式转换，
    避免每个下游都写一遍字段映射（容易漏字段、字段名不一致）。

Example:
    >>> c = Chunk("内容", 0, "第一章")
    >>> serialize_jsonl([c]).strip().split("\\n")[0].startswith('{"index"')
    True
"""
from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from .chunk_strategies import Chunk


@dataclass
class SerializedChunk:
    """入库标准结构，字段名与 rag_files / chunk 表对齐。

    Attributes:
        chunk_id: 稳定块 ID（file_id + index 组成）。
        index: 块序号。
        content: 正文。
        section: 所属章节。
        page: 页码（估算或真实）。
        char_count: 字符数。
        metadata: 附加元数据（标题、关键词、血缘等）。
    """

    chunk_id: str
    index: int
    content: str
    section: str
    page: Optional[int]
    char_count: int
    metadata: Dict[str, Any] = field(default_factory=dict)


def to_serialized(chunks: Sequence[Chunk], file_id: str = "doc") -> List[SerializedChunk]:
    """把 Chunk 转成入库标准结构。

    Args:
        chunks: 切块列表。
        file_id: 文件标识，用于生成稳定 chunk_id。

    Returns:
        SerializedChunk 列表。
    """
    return [
        SerializedChunk(
            chunk_id=f"{file_id}_chunk_{c.index}",
            index=c.index,
            content=c.content,
            section=c.section,
            page=c.page,
            char_count=len(c.content),
            metadata=dict(c.meta),
        )
        for c in chunks
    ]


def serialize_json(chunks: Sequence[Chunk], file_id: str = "doc", indent: int = 2) -> str:
    """导出成 JSON 数组，便于人工核对或 API 传输。

    Args:
        chunks: 切块列表。
        file_id: 文件标识。
        indent: JSON 缩进空格数，0 表示紧凑。

    Returns:
        JSON 字符串（ensure_ascii=False 保留中文）。
    """
    data = [asdict(s) for s in to_serialized(chunks, file_id)]
    return json.dumps(data, ensure_ascii=False, indent=indent)


def serialize_jsonl(chunks: Sequence[Chunk], file_id: str = "doc") -> str:
    """导出成 JSONL（每行一个块），适合批量入库管道。

    Args:
        chunks: 切块列表。
        file_id: 文件标识。

    Returns:
        每行一个 JSON 对象的字符串。
    """
    return "\n".join(
        json.dumps(asdict(s), ensure_ascii=False) for s in to_serialized(chunks, file_id)
    )


def serialize_csv(chunks: Sequence[Chunk], file_id: str = "doc") -> str:
    """导出成 CSV，便于在 Excel 里人工检视切块。

    Args:
        chunks: 切块列表。
        file_id: 文件标识。

    Returns:
        CSV 文本（含表头）。
    """
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["chunk_id", "index", "section", "page", "char_count", "content"])
    for s in to_serialized(chunks, file_id):
        writer.writerow([s.chunk_id, s.index, s.section, s.page or "", s.char_count, s.content])
    return buf.getvalue()


def to_vector_docs(chunks: Sequence[Chunk], file_id: str = "doc") -> List[Dict[str, Any]]:
    """转成向量库入库所需的 (page_content, metadata) 结构。

    Args:
        chunks: 切块列表。
        file_id: 文件标识。

    Returns:
        [{"page_content": ..., "metadata": {...}}, ...]
    """
    out: List[Dict[str, Any]] = []
    for s in to_serialized(chunks, file_id):
        metadata: Dict[str, Any] = {
            "chunk_id": s.chunk_id,
            "chunk_index": s.index,
            "file_id": file_id,
            "section": s.section,
            **s.metadata,
        }
        if s.page is not None:
            metadata["page"] = s.page
        out.append({"page_content": s.content, "metadata": metadata})
    return out


def stats(chunks: Sequence[Chunk]) -> Dict[str, Any]:
    """导出前的汇总统计，便于核对"切了多少、总共多少字"。"""
    return {
        "total_chunks": len(chunks),
        "total_chars": sum(len(c.content) for c in chunks),
        "sections": sorted({c.section for c in chunks if c.section}),
        "with_page": sum(1 for c in chunks if c.page is not None),
    }
