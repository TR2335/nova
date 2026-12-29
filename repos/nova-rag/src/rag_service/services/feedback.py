# 2026-12-22
# ==========================================================================
# 模块定位：用户反馈转评测用例
# 输入 → 输出：点赞/点踩记录 → 评测用例 / 评测集
# 上游依赖：eval_suite（EvalCase / EvalSuite）
# todo 下游调用：eval_suite 批量跑分、D6 反馈闭环
# 典型用法：cases = feedback_to_cases(fbs); suite = feedback_to_suite(fbs)
# ==========================================================================
"""反馈闭环：把点赞/点踩转成可回归的评测用例。

- 点赞（up）：命中的 doc 作为相关文档 → 正例用例
- 点踩（down）：命中的 doc 作为不相关文档 → 负例用例（relevant_docs 不含它）
- 支持按 doc 聚合赞踩，识别"差评集中"的文档供知识库清理
未知 vote 一律按负例处理（保守，避免错误强化）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from .eval_suite import EvalCase, EvalSuite

UP = "up"
DOWN = "down"


@dataclass
class Feedback:
    feedback_id: str
    query: str
    doc_id: str
    vote: str
    comment: str = ""
    tags: List[str] = field(default_factory=list)


def _normalize_vote(vote: str) -> str:
    v = str(vote).strip().lower()
    if v in (UP, "like", "positive", "1", "赞", "👍"):
        return UP
    if v in (DOWN, "dislike", "negative", "0", "踩", "👎"):
        return DOWN
    return DOWN


def feedback_to_case(fb: Feedback) -> EvalCase:
    """单条反馈转用例：点赞 doc 进 relevant_docs，点踩记录进 tags。"""
    vote = _normalize_vote(fb.vote)
    tags = list(fb.tags) + [f"feedback:{vote}"]
    relevant = {fb.doc_id} if vote == UP else set()
    return EvalCase(
        case_id=f"fb-{fb.feedback_id}",
        query=fb.query,
        relevant_docs=relevant,
        tags=tags,
    )


def feedback_to_cases(feedbacks: Sequence[Feedback]) -> List[EvalCase]:
    """批量转换，feedback_id 去重（后出现的覆盖先出现的）。"""
    cases: Dict[str, EvalCase] = {}
    for fb in feedbacks:
        case = feedback_to_case(fb)
        cases[case.case_id] = case
    return list(cases.values())


def feedback_to_suite(feedbacks: Sequence[Feedback], name: str = "feedback") -> EvalSuite:
    """反馈 → 评测集。"""
    suite = EvalSuite(name=name)
    for case in feedback_to_cases(feedbacks):
        suite.add_case(case)
    return suite


def aggregate_votes(feedbacks: Sequence[Feedback]) -> Dict[str, Dict[str, int]]:
    """按 doc_id 聚合赞/踩数。"""
    agg: Dict[str, Dict[str, int]] = {}
    for fb in feedbacks:
        slot = agg.setdefault(fb.doc_id, {UP: 0, DOWN: 0})
        slot[_normalize_vote(fb.vote)] += 1
    return agg


def low_rated_docs(feedbacks: Sequence[Feedback], min_down: int = 2,
                   ratio: Optional[float] = None) -> List[str]:
    """找出差评集中的文档：踩数 >= min_down，或踩/总 >= ratio。"""
    agg = aggregate_votes(feedbacks)
    flagged: List[tuple[str, int]] = []
    for doc, counts in agg.items():
        down, total = counts[DOWN], counts[UP] + counts[DOWN]
        if down >= min_down or (ratio is not None and total and down / total >= ratio):
            flagged.append((doc, down))
    return [doc for doc, _ in sorted(flagged, key=lambda x: x[1], reverse=True)]
