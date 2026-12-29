# 2026-12-17
"""
Re-ranking strategies: MMR diversity, threshold filter, field weighting,
time decay and a composable pipeline. Pure Python.
"""

from datetime import datetime, timezone
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

Hit = Dict[str, object]


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


class ThresholdFilter:
    """Drop hits whose score is below a minimum."""

    def __init__(self, min_score: float = 0.0) -> None:
        self.min_score = min_score

    def apply(self, hits: Sequence[Hit]) -> List[Hit]:
        return [h for h in hits if float(h.get("score", 0)) >= self.min_score]


class FieldWeighter:
    """Combine a base score with weighted metadata fields."""

    def __init__(self, weights: Optional[Dict[str, float]] = None) -> None:
        self.weights = weights or {}

    def apply(self, hits: Sequence[Hit]) -> List[Hit]:
        out = []
        for h in hits:
            meta = h.get("metadata") or {}
            bonus = 0.0
            for field, w in self.weights.items():
                value = meta.get(field, 0)
                try:
                    bonus += float(value) * w
                except (TypeError, ValueError):
                    continue
            new = dict(h)
            new["score"] = float(h.get("score", 0)) + bonus
            new["field_bonus"] = round(bonus, 4)
            out.append(new)
        return sorted(out, key=lambda x: float(x["score"]), reverse=True)


class TimeDecay:
    """Decay scores by age using a half-life in days."""

    def __init__(self, half_life_days: float = 30.0, field: str = "updated_at") -> None:
        self.half_life = half_life_days
        self.field = field

    def apply(self, hits: Sequence[Hit]) -> List[Hit]:
        now = datetime.now(timezone.utc)
        out = []
        for h in hits:
            raw = h.get(self.field)
            factor = 1.0
            if isinstance(raw, str):
                try:
                    age_days = (now - datetime.fromisoformat(raw)).days
                    factor = 0.5 ** (max(0, age_days) / self.half_life)
                except ValueError:
                    pass
            new = dict(h)
            new["score"] = float(h.get("score", 0)) * factor
            new["decay_factor"] = round(factor, 4)
            out.append(new)
        return sorted(out, key=lambda x: float(x["score"]), reverse=True)


class MMRDiversity:
    """Maximal Marginal Relevance: balance relevance and diversity."""

    def __init__(self, lambda_: float = 0.7, vector_field: str = "vector") -> None:
        self.lambda_ = lambda_
        self.vector_field = vector_field

    def apply(self, hits: Sequence[Hit]) -> List[Hit]:
        if not hits:
            return []
        selected: List[Hit] = [hits[0]]
        remaining = list(hits[1:])

        while remaining:
            best = None
            best_score = float("-inf")
            for cand in remaining:
                rel = float(cand.get("score", 0))
                sim = max(
                    (_cosine(cand.get(self.vector_field) or (), s.get(self.vector_field) or ())
                     for s in selected),
                    default=0.0,
                )
                mmr = self.lambda_ * rel - (1 - self.lambda_) * sim
                if mmr > best_score:
                    best_score = mmr
                    best = cand
            if best is None:
                break
            selected.append(best)
            remaining.remove(best)
        return selected


class RerankPipeline:
    """Compose multiple rerank steps in order."""

    def __init__(self, steps: Optional[Iterable] = None) -> None:
        self.steps = list(steps or [])

    def add(self, step) -> "RerankPipeline":
        self.steps.append(step)
        return self

    def apply(self, hits: Sequence[Hit]) -> List[Hit]:
        current = list(hits)
        for step in self.steps:
            if hasattr(step, "apply"):
                current = step.apply(current)
            else:
                current = step(current)
        return current
