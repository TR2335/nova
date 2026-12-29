# 2026-12-18
# ==========================================================================
# 模块定位：表格解析
# 输入 → 输出：CSV/TSV文本或Excel路径 → TableData
# 上游依赖：openpyxl（Excel时）
# 下游调用：chunk_table 按行切块
# 典型用法：parse_delimited(csv_text).to_markdown()
# ==========================================================================
"""表格解析：CSV/TSV/Excel 统一转成保留表头与行列结构的 TableData。

切块时按行分块，避免把表格摊平成一段丢失列关系。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence
import csv
import io

from ..logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class TableData:
    headers: List[str]
    rows: List[List[str]]
    sheet: str = "default"
    source: str = ""

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @property
    def col_count(self) -> int:
        return len(self.headers)

    def to_markdown(self) -> str:
        """渲染成 Markdown 表格，保留表头与分隔行。"""
        if not self.headers:
            return ""
        width = max([len(self.headers)] + [len(r) for r in self.rows]) if self.rows else len(self.headers)
        head = self.headers + [""] * (width - len(self.headers))
        lines = ["| " + " | ".join(head) + " |", "| " + " | ".join(["---"] * width) + " |"]
        for row in self.rows:
            padded = list(row) + [""] * (width - len(row))
            lines.append("| " + " | ".join(padded[:width]) + " |")
        return "\n".join(lines)

    def to_records(self) -> List[Dict[str, str]]:
        """每行转 dict，便于结构化检索。"""
        out = []
        for row in self.rows:
            rec = {}
            for i, h in enumerate(self.headers):
                rec[h] = row[i] if i < len(row) else ""
            out.append(rec)
        return out

    def row_as_text(self, index: int) -> str:
        if index < 0 or index >= len(self.rows):
            return ""
        return " ".join(
            f"{h}为{v}" for h, v in zip(self.headers, self.rows[index]) if v.strip()
        )


def parse_delimited(
    text: str,
    delimiter: str = ",",
    sheet: str = "csv",
    source: str = "",
    max_rows: int = 10000,
) -> TableData:
    """解析 CSV/TSV 文本。首行作为表头。"""
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    all_rows = list(reader)[: max_rows + 1]
    if not all_rows:
        return TableData([], [], sheet, source)
    headers = [c.strip() for c in all_rows[0]]
    rows = [[c.strip() for c in row] for row in all_rows[1:] if any(c.strip() for c in row)]
    return TableData(headers, rows, sheet, source)


def parse_excel(path: str, max_rows: int = 10000) -> List[TableData]:
    """用 openpyxl 解析 Excel，每个 sheet 一个 TableData。缺依赖时抛 ImportError 由调用方兜底。"""
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    tables: List[TableData] = []
    try:
        for sheet in wb.worksheets:
            rows: List[List[str]] = []
            for row in sheet.iter_rows(values_only=True):
                vals = ["" if v is None else str(v).strip() for v in row]
                if any(vals):
                    rows.append(vals)
                if len(rows) > max_rows:
                    break
            if not rows:
                continue
            headers = rows[0]
            tables.append(TableData(headers, rows[1:], sheet.title, path))
    finally:
        wb.close()
    return tables


def detect_delimiter(text: str) -> str:
    """按首行出现的制表符/逗号/分号数量推断分隔符。"""
    first = text.split("\n", 1)[0] if text else ""
    counts = {d: first.count(d) for d in [",", "\t", ";", "|"]}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def chunk_table(table: TableData, rows_per_chunk: int = 20, repeat_header: bool = True) -> List[str]:
    """按行切表格，每块可重复表头，保证单独检索时列含义清晰。"""
    if rows_per_chunk <= 0:
        rows_per_chunk = 20
    chunks: List[str] = []
    for i in range(0, len(table.rows), rows_per_chunk):
        batch = table.rows[i : i + rows_per_chunk]
        sub = TableData(list(table.headers), batch, table.sheet, table.source)
        chunks.append(sub.to_markdown())
    return chunks
