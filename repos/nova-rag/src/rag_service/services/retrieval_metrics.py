# 2026-12-17
"""
Information-retrieval metrics: MRR, Recall@K, Precision@K, MAP, NDCG@K,
Hit Rate and a batch evaluator. Pure Python.
"""

import math
from typing import Dict, Iterable, List, Sequence, Set


def reciprocal_rank(relevant: Set[str], retrieved: Sequence[str]) -> float:
    for rank, doc_id in enumerate(retrieved, start=1):
        if doc_id in relevant:
            return 1.0 / rank
    return 0.0


def mrr(queries: Sequence[tuple[str, Set[str], Sequence[str]]]) -> float:
    if not queries:
        return 0.0
    return sum(reciprocal_rank(rel, got) for _, rel, got in queries) / len(queries)


def precision_at_k(relevant: Set[str], retrieved: Sequence[str], k: int) -> float:
    if k <= 0:
        return 0.0
    top = retrieved[:k]
    return sum(1 for d in top if d in relevant) / k


def recall_at_k(relevant: Set[str], retrieved: Sequence[str], k: int) -> float:
    if not relevant:
        return 0.0
    top = retrieved[:k]
    return sum(1 for d in top if d in relevant) / len(relevant)


def average_precision(relevant: Set[str], retrieved: Sequence[str]) -> float:
    if not relevant:
        return 0.0
    hits = 0
    total = 0.0
    for rank, doc_id in enumerate(retrieved, start=1):
        if doc_id in relevant:
            hits += 1
            total += hits / rank
    return total / len(relevant)


def map_score(queries: Sequence[tuple[str, Set[str], Sequence[str]]]) -> float:
    if not queries:
        return 0.0
    return sum(average_precision(rel, got) for _, rel, got in queries) / len(queries)


def dcg(gains: Sequence[float]) -> float:
    return sum(g / math.log2(i + 2) for i, g in enumerate(gains))


def ndcg_at_k(relevant: Set[str], retrieved: Sequence[str], k: int) -> float:
    gains = [1.0 if d in relevant else 0.0 for d in retrieved[:k]]
    ideal = sorted([1.0] * min(len(relevant), k), reverse=True)
    idcg = dcg(ideal)
    return dcg(gains) / idcg if idcg else 0.0


def hit_rate(relevant: Set[str], retrieved: Sequence[str]) -> float:
    return 1.0 if any(d in relevant for d in retrieved) else 0.0


class Evaluator:
    """Batch evaluation across queries, returning aggregated metrics."""

    def __init__(self, k: int = 5) -> None:
        self.k = k

    def evaluate(
        self, queries: Sequence[tuple[str, Set[str], Sequence[str]]]
    ) -> Dict[str, float]:
        if not queries:
            return {}
        mrr_v = mrr(queries)
        map_v = map_score(queries)
        precisions = [precision_at_k(rel, got, self.k) for _, rel, got in queries]
        recalls = [recall_at_k(rel, got, self.k) for _, rel, got in queries]
        ndcgs = [ndcg_at_k(rel, got, self.k) for _, rel, got in queries]
        hits = [hit_rate(rel, got) for _, rel, got in queries]
        return {
            "queries": float(len(queries)),
            "mrr": round(mrr_v, 4),
            "map": round(map_v, 4),
            f"precision@{self.k}": round(sum(precisions) / len(precisions), 4),
            f"recall@{self.k}": round(sum(recalls) / len(recalls), 4),
            f"ndcg@{self.k}": round(sum(ndcgs) / len(ndcgs), 4),
            "hit_rate": round(sum(hits) / len(hits), 4),
        }
