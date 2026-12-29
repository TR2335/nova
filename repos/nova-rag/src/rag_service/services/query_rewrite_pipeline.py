# 2026-12-21
# ==========================================================================
# 模块定位：查询改写接线
# 输入 → 输出：改写配置 → EnhancementPipeline 可直接用的 query_rewriter 回调
# 上游依赖：query_rewrite.py（Normalizer / StopwordRemover / SynonymExpander / SpellCorrector）
# 下游调用：EnhancementPipeline(query_rewriter=...)
# 典型用法：pipe = EnhancementPipeline(query_rewriter=build_rewriter(synonyms={"车": ["汽车"]}))
# ==========================================================================
"""把 query_rewrite 的组件接成管线可用的回调。

query_rewrite.py 此前是孤儿模块——能力齐全（归一化/停用词/同义词/拼写纠错），
但 EnhancementPipeline 的 query_rewriter 默认不启用。本模块提供工厂，
按配置组合步骤，返回 Callable[[str], str]，直接传给管线即可生效。
"""
from __future__ import annotations

from typing import Callable, Dict, Iterable, List, Optional

from .query_rewrite import (
    Normalizer,
    QueryRewriter,
    SpellCorrector,
    StopwordRemover,
    SynonymExpander,
)


def build_rewriter(
    synonyms: Optional[Dict[str, List[str]]] = None,
    stopwords: Optional[Iterable[str]] = None,
    spell_vocab: Optional[Iterable[str]] = None,
    enable_spell: bool = False,
    max_expansions: int = 4,
) -> Callable[[str], str]:
    """按配置组合改写步骤，返回可直接传给管线的回调。

    默认只做归一化（全角→半角、小写、压缩空白），不改变词序和语义；
    停用词/同义词/拼写纠错按需开启，避免默认改写误伤查询。
    """
    steps: List[Callable[[str], str]] = [Normalizer()]

    if stopwords is not None:
        steps.append(StopwordRemover(stopwords))

    if synonyms:
        steps.append(SynonymExpander(synonyms, max_expansions=max_expansions))

    if enable_spell and spell_vocab:
        steps.append(SpellCorrector(spell_vocab))

    return QueryRewriter(steps).rewrite


def build_default_rewriter() -> Callable[[str], str]:
    """默认改写器：仅归一化，适合大多数场景的安全选择。"""
    return build_rewriter()
