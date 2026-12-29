# 2026-12-18
# ==========================================================================
# 模块定位：编排管线
# 输入 → 输出：文档 → PipelineResult
# 上游依赖：上述全部7模块
# 下游调用：端到端验证入口
# 典型用法：DocumentPipeline().run(text, filename)
# ==========================================================================
"""解析分块编排管线：检测格式 -> 清洗 -> 解析 -> 切块 -> 元数据 -> 预览 -> 质量评估。

把 D3 的六个模块串成一条链，带阶段追踪，便于调试与端到端验证。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence

from .chunk_strategies import Chunk, ChunkStrategy, ChunkStrategyFactory
from .chunk_quality import QualityReport, evaluate_chunks
from .format_detector import FormatInfo, FormatType, detect_format
from .metadata_extractor import DocumentMetadata, attach_metadata, extract_metadata
from .text_cleaner import clean_text


@dataclass
class StageTrace:
    name: str
    input_count: int
    output_count: int


@dataclass
class PipelineResult:
    chunks: List[Chunk]
    format_info: FormatInfo
    metadata: DocumentMetadata
    quality: QualityReport
    stages: List[StageTrace] = field(default_factory=list)
    preview: str = ""


class DocumentPipeline:
    def __init__(
        self,
        strategy: str = "paragraph",
        max_size: int = 500,
        overlap: int = 50,
        strategy_instance: Optional[ChunkStrategy] = None,
    ) -> None:
        self.strategy_name = strategy
        self.strategy = strategy_instance or ChunkStrategyFactory.create(
            strategy, max_size=max_size, overlap=overlap
        )

    def run(
        self,
        text: str,
        filename: Optional[str] = None,
        mime: Optional[str] = None,
        table_text: Optional[str] = None,
        with_preview: bool = True,
    ) -> PipelineResult:
        traces: List[StageTrace] = []

        # 1. 格式检测
        sample = text.encode("utf-8")[:16] if text else None
        fmt = detect_format(filename=filename, mime=mime, sample=sample)
        traces.append(StageTrace("detect", 1, 1))

        # 2. 清洗
        cleaned, _ = clean_text(text)
        traces.append(StageTrace("clean", len(text), len(cleaned)))

        # 3. 解析：表格走 table 策略，否则用配置策略
        source = table_text if table_text else cleaned
        effective_strategy = self.strategy
        if table_text or fmt.is_table:
            effective_strategy = ChunkStrategyFactory.create("table", max_size=self.strategy.max_size)
        traces.append(StageTrace("parse", 1, 1))

        # 4. 切块
        chunks = effective_strategy.split(source)
        traces.append(StageTrace("chunk", 1, len(chunks)))

        # 5. 元数据
        meta = extract_metadata(cleaned)
        chunks = attach_metadata(chunks, meta)
        traces.append(StageTrace("metadata", len(chunks), len(chunks)))

        # 6. 质量评估
        quality = evaluate_chunks(chunks, cleaned)
        traces.append(StageTrace("quality", len(chunks), len(chunks)))

        # 7. 预览
        preview = ""
        if with_preview:
            from .chunk_preview import render_text

            preview = render_text(chunks)

        return PipelineResult(chunks, fmt, meta, quality, traces, preview)
