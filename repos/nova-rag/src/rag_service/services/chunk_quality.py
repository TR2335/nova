# 2026-12-18
# ==========================================================================
# 模块定位：质量评估
# 输入 → 输出：List[Chunk]+原文 → QualityReport
# 上游依赖：chunk_preview.overlap_between
# 下游调用：策略对比/入库前把关
# 典型用法：evaluate_chunks(chunks, text)
# ==========================================================================
"""切块质量评估：块大小分布、重叠率、覆盖率、孤立块检测。

切块后跑一遍，量化"切得好不好"，便于对比不同策略。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean, pstdev
from typing import Any, Dict, List, Sequence

from .chunk_strategies import Chunk
from .chunk_preview import overlap_between


@dataclass
class QualityReport:
    total_chunks: int
    size_min: int
    size_max: int
    size_mean: float
    size_std: float
    coverage: float  # 切块总字符 / 原文字符
    avg_overlap: float
    orphan_chunks: int  # 过短块数量
    oversized_chunks: int  # 超长块数量
    score: float
    details: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "total_chunks": self.total_chunks,
            "size_min": self.size_min,
            "size_max": self.size_max,
            "size_mean": round(self.size_mean, 2),
            "size_std": round(self.size_std, 2),
            "coverage": round(self.coverage, 4),
            "avg_overlap": round(self.avg_overlap, 2),
            "orphan_chunks": self.orphan_chunks,
            "oversized_chunks": self.oversized_chunks,
            "score": round(self.score, 4),
        }


def evaluate_chunks(
    chunks: Sequence[Chunk],
    original_text: str = "",
    min_size: int = 30,
    max_size: int = 800,
) -> QualityReport:
    if not chunks:
        return QualityReport(0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0, 0, 0.0)

    sizes = [c.size for c in chunks]
    overlaps = [overlap_between(a, b) for a, b in zip(chunks, chunks[1:])]
    avg_overlap = mean(overlaps) if overlaps else 0.0

    chunk_chars = sum(sizes)
    original_len = len(original_text) if original_text else chunk_chars
    coverage = min(1.0, chunk_chars / original_len) if original_len else 0.0

    orphans = sum(1 for s in sizes if s < min_size)
    oversized = sum(1 for s in sizes if s > max_size)

    # 评分：覆盖率 40% + 大小均匀度 30% + 无孤立块 15% + 无超长块 15%
    uniformity = 1.0 / (1.0 + pstdev(sizes) / max(1, mean(sizes)))
    score = (
        0.4 * coverage
        + 0.3 * uniformity
        + 0.15 * (1 - orphans / len(chunks))
        + 0.15 * (1 - oversized / len(chunks))
    )

    return QualityReport(
        total_chunks=len(chunks),
        size_min=min(sizes),
        size_max=max(sizes),
        size_mean=mean(sizes),
        size_std=pstdev(sizes) if len(sizes) > 1 else 0.0,
        coverage=coverage,
        avg_overlap=avg_overlap,
        orphan_chunks=orphans,
        oversized_chunks=oversized,
        score=score,
        details={"min_size": min_size, "max_size": max_size},
    )


def compare_strategies(reports: Dict[str, QualityReport]) -> str:
    """按 score 降序输出策略对比表。"""
    lines = ["| 策略 | 块数 | 覆盖率 | 大小均值 | 得分 |", "| :--- | --: | --: | --: | --: |"]
    for name, r in sorted(reports.items(), key=lambda x: -x[1].score):
        lines.append(
            f"| {name} | {r.total_chunks} | {r.coverage:.2f} | {r.size_mean:.0f} | {r.score:.3f} |"
        )
    return "\n".join(lines)
