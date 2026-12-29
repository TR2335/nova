# 2026-12-17
"""
Fusion algorithms for multi-path retrieval.

Implements five ranking fusion methods beyond plain RRF, with score
normalization helpers. Pure Python, no external dependencies.
"""

from abc import ABC, abstractmethod
from collections import defaultdict
from typing import Dict, List, Sequence, Tuple


Ranking = Sequence[str]           # ordered chunk ids
Scored = Sequence[Tuple[str, float]]


def min_max_normalize(scores: Sequence[float]) -> List[float]:
    if not scores:
        return []
    lo, hi = min(scores), max(scores)
    if hi == lo:
        return [1.0] * len(scores)
    return [(s - lo) / (hi - lo) for s in scores]


def zscore_normalize(scores: Sequence[float]) -> List[float]:
    if not scores:
        return []
    n = len(scores)
    mean = sum(scores) / n
    var = sum((s - mean) ** 2 for s in scores) / n
    if var == 0:
        return [0.0] * n
    std = var ** 0.5
    return [(s - mean) / std for s in scores]


class FusionStrategy(ABC):
    @abstractmethod
    def fuse(self, rankings: Sequence[Ranking]) -> List[Tuple[str, float]]:
        """Fuse multiple ordered rankings into a scored list."""


class ReciprocalRankFusion(FusionStrategy):
    """Classic RRF: score = sum(1 / (k + rank))."""

    def __init__(self, k: int = 60) -> None:
        self.k = k

    def fuse(self, rankings: Sequence[Ranking]) -> List[Tuple[str, float]]:
        scores: Dict[str, float] = defaultdict(float)
        for ranking in rankings:
            for rank, cid in enumerate(ranking, start=1):
                scores[cid] += 1.0 / (self.k + rank)
        return sorted(scores.items(), key=lambda x: x[1], reverse=True)


class WeightedRRF(FusionStrategy):
    """RRF with a weight per source ranking."""

    def __init__(self, k: int = 60, weights: Sequence[float] | None = None) -> None:
        self.k = k
        self.weights = list(weights) if weights else []

    def fuse(self, rankings: Sequence[Ranking]) -> List[Tuple[str, float]]:
        scores: Dict[str, float] = defaultdict(float)
        for i, ranking in enumerate(rankings):
            w = self.weights[i] if i < len(self.weights) else 1.0
            for rank, cid in enumerate(ranking, start=1):
                scores[cid] += w / (self.k + rank)
        return sorted(scores.items(), key=lambda x: x[1], reverse=True)


class CombSUM(FusionStrategy):
    """Sum of min-max normalized scores across result lists."""

    def fuse(self, rankings: Sequence[Ranking]) -> List[Tuple[str, float]]:
        # Treat rank as inverse score so pure id lists still work
        scored_lists: List[List[Tuple[str, float]]] = []
        for ranking in rankings:
            scored_lists.append([(cid, 1.0 / (i + 1)) for i, cid in enumerate(ranking)])
        return _combine(scored_lists, multiply_by_hits=False)


class CombMNZ(FusionStrategy):
    """CombSUM multiplied by the number of lists a document appears in."""

    def fuse(self, rankings: Sequence[Ranking]) -> List[Tuple[str, float]]:
        scored_lists: List[List[Tuple[str, float]]] = []
        for ranking in rankings:
            scored_lists.append([(cid, 1.0 / (i + 1)) for i, cid in enumerate(ranking)])
        return _combine(scored_lists, multiply_by_hits=True)


class BordaCount(FusionStrategy):
    """Borda count: points decrease with rank, summed across lists."""

    def fuse(self, rankings: Sequence[Ranking]) -> List[Tuple[str, float]]:
        scores: Dict[str, float] = defaultdict(float)
        for ranking in rankings:
            n = len(ranking)
            for rank, cid in enumerate(ranking):
                scores[cid] += float(n - rank)
        return sorted(scores.items(), key=lambda x: x[1], reverse=True)


def _combine(
    scored_lists: Sequence[Scored],
    multiply_by_hits: bool,
) -> List[Tuple[str, float]]:
    totals: Dict[str, float] = defaultdict(float)
    hits: Dict[str, int] = defaultdict(int)
    for scored in scored_lists:
        if not scored:
            continue
        values = [v for _, v in scored]
        norm = min_max_normalize(values)
        for (cid, _), nv in zip(scored, norm):
            totals[cid] += nv
            hits[cid] += 1
    if multiply_by_hits:
        for cid in totals:
            totals[cid] *= hits[cid]
    return sorted(totals.items(), key=lambda x: x[1], reverse=True)


class FusionFactory:
    """Create a fusion strategy by name."""

    _REGISTRY = {
        "rrf": ReciprocalRankFusion,
        "weighted_rrf": WeightedRRF,
        "comb_sum": CombSUM,
        "comb_mnz": CombMNZ,
        "borda": BordaCount,
    }

    @classmethod
    def create(cls, name: str, **kwargs) -> FusionStrategy:
        strategy = cls._REGISTRY.get(name.lower())
        if strategy is None:
            raise ValueError(f"Unknown fusion strategy: {name}")
        return strategy(**kwargs)

    @classmethod
    def available(cls) -> List[str]:
        return sorted(cls._REGISTRY)
