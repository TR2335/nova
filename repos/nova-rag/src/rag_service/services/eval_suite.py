# 2026-12-23
# ==========================================================================
# 模块定位：评测集管理（用例 CRUD + 批量跑分）
# 输入 → 输出：评测用例集合 + 召回函数 → 汇总指标 + 逐用例分数
# 上游依赖：retrieval_metrics（IR 指标）、faithfulness（忠实度）
# todo 下游调用：feedback（反馈转用例）、D6 端到端回归
# 典型用法：suite.add_case(...); report = run_suite(suite, retrieve_fn, k=5)
# ==========================================================================
"""评测集管理：用例的增删改查 + 批量跑分 + 版本对比。

复用 retrieval_metrics 的 IR 指标（MRR/MAP/NDCG@K 等）与
faithfulness 忠实度打分，给出可回归对比的评测报告。纯内存，无 DB 依赖。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

from . import retrieval_metrics
from .faithfulness import faithfulness as calc_faithfulness

RetrieveFn = Callable[[str], Sequence[str]]


@dataclass
class EvalCase:
    case_id: str
    query: str
    relevant_docs: Set[str] = field(default_factory=set)
    expected_answer: str = ""
    tags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "case_id": self.case_id,
            "query": self.query,
            "relevant_docs": sorted(self.relevant_docs),
            "expected_answer": self.expected_answer,
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EvalCase":
        return cls(
            case_id=str(data.get("case_id", "")),
            query=str(data.get("query", "")),
            relevant_docs=set(data.get("relevant_docs") or []),
            expected_answer=str(data.get("expected_answer") or ""),
            tags=list(data.get("tags") or []),
        )


class EvalSuite:
    """评测集：用例 CRUD + 序列化。用例按 case_id 唯一。"""

    def __init__(self, name: str = "default") -> None:
        self.name = name
        self._cases: Dict[str, EvalCase] = {}

    def add_case(self, case: EvalCase) -> None:
        self._cases[case.case_id] = case

    def remove_case(self, case_id: str) -> bool:
        return self._cases.pop(case_id, None) is not None

    def get_case(self, case_id: str) -> Optional[EvalCase]:
        return self._cases.get(case_id)

    def list_cases(self, tag: Optional[str] = None) -> List[EvalCase]:
        cases = list(self._cases.values())
        if tag:
            cases = [c for c in cases if tag in c.tags]
        return cases

    def update_case(self, case_id: str, **fields: Any) -> bool:
        case = self._cases.get(case_id)
        if case is None:
            return False
        for key, value in fields.items():
            if hasattr(case, key):
                setattr(case, key, value)
        return True

    def __len__(self) -> int:
        return len(self._cases)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "cases": [c.to_dict() for c in self._cases.values()],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EvalSuite":
        suite = cls(name=str(data.get("name", "default")))
        for raw in data.get("cases") or []:
            suite.add_case(EvalCase.from_dict(raw))
        return suite


def run_suite(suite: EvalSuite, retrieve_fn: RetrieveFn, k: int = 5,
              content_fn: Optional[RetrieveFn] = None) -> Dict[str, Any]:
    """批量跑分：IR 指标（复用 Evaluator）+ 逐用例忠实度。

    retrieve_fn(query) 返回召回的 doc_id 序列，用于 IR 指标。
    content_fn(query) 返回召回片段的文本序列，用于忠实度；不传则跳过忠实度
    （不能用 doc_id 当文本算忠实度，否则分数恒为 0）。

    """
    cases = suite.list_cases()
    if not cases:
        return {}
    triples: List[tuple[str, Set[str], Sequence[str]]] = []
    per_case: List[Dict[str, Any]] = []
    for c in cases:
        retrieved = list(retrieve_fn(c.query))
        triples.append((c.query, c.relevant_docs, retrieved))
        faith = None
        if c.expected_answer and content_fn:
            faith = calc_faithfulness(c.expected_answer, list(content_fn(c.query)))
        per_case.append({
            "case_id": c.case_id,
            "faithfulness": faith,
            "recalled": len(retrieved),

        })
    report: Dict[str, Any] = retrieval_metrics.Evaluator(k=k).evaluate(triples)
    faith_values = [p["faithfulness"] for p in per_case if p["faithfulness"] is not None]
    report["avg_faithfulness"] = round(
        sum(faith_values) / len(faith_values), 4
    ) if faith_values else 0.0
    report["cases"] = len(cases)
    report["per_case"] = per_case
    return report


def compare_reports(before: Dict[str, Any], after: Dict[str, Any],
                    metrics: Sequence[str] = ("mrr", "hit_rate")) -> Dict[str, float]:
    """两版报告的关键指标差值，正数表示提升。"""
    return {
        m: round(float(after.get(m, 0.0)) - float(before.get(m, 0.0)), 4)
        for m in metrics
    }
