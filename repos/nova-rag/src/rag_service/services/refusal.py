# 2026-12-22
# ==========================================================================
# 模块定位：置信度判定与拒答（从 retrieval.py 拆出并强化）
# 输入 → 输出：命中片段 + 拒答配置 → 拒答决策（是否拒答/原因/置信度/话术）
# 上游依赖：无（纯 Python，可选接 faithfulness 分数）
# 下游调用：e2e_pipeline（D6）拒答分支、回答生成前置判断
#todo 典型用法：d = decide(hits, RefusalConfig(min_confidence=0.3))
# ==========================================================================
"""拒答判定：根据召回数量、最高置信度、可选忠实度决定是否拒答。

todo从 retrieval.py 的 should_refuse 拆出并强化：
- RefusalConfig 可配置多档阈值（命中数 / 置信度 / 忠实度 / 分差）
- 返回结构化决策（含原因码与置信度），而非单个 bool
- 提供标准拒答话术，便于前端一致展示
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

Hit = Dict[str, Any]


@dataclass
class RefusalConfig:
    min_confidence: float = 0.2
    min_hits: int = 1
    min_faithfulness: Optional[float] = None
    min_top_gap: float = 0.0
    no_hits_reply: str = "抱歉，知识库中暂未找到相关内容，无法回答该问题。"
    low_confidence_reply: str = "抱歉，现有资料不足以可靠回答，建议换个问法或补充资料。"


@dataclass
class RefusalDecision:
    should_refuse: bool
    reason_code: str
    confidence: float
    hit_count: int
    reply: str


def _score(hit: Any) -> float:
    """取命中的最高分：兼容 dict 与对象，覆盖语义/关键词/通用 score。"""
    if isinstance(hit, dict):
        return max(
            float(hit.get("semantic_score", 0) or 0),
            float(hit.get("keyword_score", 0) or 0),
            float(hit.get("score", 0) or 0),
        )
    return max(
        float(getattr(hit, "semantic_score", 0) or 0),
        float(getattr(hit, "keyword_score", 0) or 0),
    )


def confidence_of(hits: Sequence[Any]) -> float:
    """召回的最高置信度；无召回返回 0。"""
    return round(max((_score(h) for h in hits), default=0.0), 4)


def top_gap(hits: Sequence[Any]) -> float:
    """第一名与第二名的分差；不足两条返回 0。"""
    scores = sorted((_score(h) for h in hits), reverse=True)
    if len(scores) < 2:
        return 0.0
    return round(scores[0] - scores[1], 4)


def decide(hits: Sequence[Any], config: Optional[RefusalConfig] = None,
           faithfulness: Optional[float] = None) -> RefusalDecision:
    """综合判定是否拒答，返回结构化决策。"""
    cfg = config or RefusalConfig()
    conf = confidence_of(hits)
    n = len(hits)

    if n < cfg.min_hits:
        return RefusalDecision(True, "NO_HITS", conf, n, cfg.no_hits_reply)
    if conf < cfg.min_confidence:
        return RefusalDecision(True, "LOW_CONFIDENCE", conf, n, cfg.low_confidence_reply)
    if (cfg.min_faithfulness is not None and faithfulness is not None
            and faithfulness < cfg.min_faithfulness):
        return RefusalDecision(True, "LOW_FAITHFULNESS", conf, n, cfg.low_confidence_reply)
    if cfg.min_top_gap > 0 and top_gap(hits) < cfg.min_top_gap:
        return RefusalDecision(True, "AMBIGUOUS", conf, n, cfg.low_confidence_reply)
    return RefusalDecision(False, "OK", conf, n, "")


def should_refuse(hits: Sequence[Any], config: Optional[RefusalConfig] = None,
                  faithfulness: Optional[float] = None) -> bool:
    """decide 的布尔快捷方式。"""
    return decide(hits, config, faithfulness).should_refuse


def reason_text(decision: RefusalDecision) -> str:
    """把原因码转成可读说明，便于日志/调试。"""
    mapping = {
        "NO_HITS": "无召回命中",
        "LOW_CONFIDENCE": f"最高置信度 {decision.confidence:.3f} 低于阈值",
        "LOW_FAITHFULNESS": "答案忠实度不足",
        "AMBIGUOUS": "top 结果分差过小，无法判定",
        "OK": "证据充分，可回答",
    }
    return mapping.get(decision.reason_code, decision.reason_code)
