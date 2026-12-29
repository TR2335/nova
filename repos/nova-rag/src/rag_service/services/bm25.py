"""
A tiny, dependency-free BM25 scorer.

Used as a second-stage re-ranker on top of the SQL keyword recall (trigram /
tsvector). This gives precise term matching for product codes, regulation
numbers and rare terms without adding a new dependency.
"""

import math
import re
from collections import Counter
from typing import Dict, Iterable, List, Sequence, Tuple

from ..logging_config import get_logger

logger = get_logger(__name__)

# Chinese: use overlapping bigrams; English/digits: whole tokens
_TOKEN_RE = re.compile(r"[a-zA-Z0-9_-]+|[\u4e00-\u9fff]+")

_STOPWORDS = {
    "的", "是", "在", "和", "了", "有", "与", "为", "等", "及",
    "这", "那", "你", "我", "他", "她", "它", "们", "也", "都",
    "就", "而", "但", "请", "吗", "呢", "啊", "吧",
    "the", "a", "an", "of", "to", "and", "is", "in", "for",
}


def tokenize(text: str) -> List[str]:
    """Split text into searchable tokens (Chinese bigrams + Latin words)."""
    if not text:
        return []
    tokens: List[str] = []
    for match in _TOKEN_RE.findall(text.lower()):
        if re.match(r"^[\u4e00-\u9fff]+$", match):
            if len(match) == 1:
                if match not in _STOPWORDS:
                    tokens.append(match)
            else:
                tokens.extend(match[i:i + 2] for i in range(len(match) - 1))
                tokens.append(match)
        elif match not in _STOPWORDS and len(match) > 1:
            tokens.append(match)
    return tokens


class BM25Scorer:
    """Okapi BM25 over a small in-memory corpus of candidate chunks."""

    def __init__(self, documents: Sequence[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.doc_tokens: List[List[str]] = [tokenize(d) for d in documents]
        self.doc_lengths = [len(t) for t in self.doc_tokens]
        self.avgdl = sum(self.doc_lengths) / len(self.doc_lengths) if self.doc_lengths else 0.0
        self.doc_freqs: Dict[str, int] = Counter()
        for tokens in self.doc_tokens:
            for term in set(tokens):
                self.doc_freqs[term] += 1
        self.n = len(self.doc_tokens)

    def score(self, query: str, index: int) -> float:
        """BM25 score of document ``index`` for ``query``."""
        if index >= len(self.doc_tokens):
            return 0.0
        tf = Counter(self.doc_tokens[index])
        doc_len = self.doc_lengths[index]
        total = 0.0
        for term in set(tokenize(query)):
            df = self.doc_freqs.get(term, 0)
            if not df:
                continue
            idf = math.log(1.0 + (self.n - df + 0.5) / (df + 0.5))
            numerator = tf[term] * (self.k1 + 1)
            denominator = tf[term] + self.k1 * (1 - self.b + self.b * doc_len / (self.avgdl or 1.0))
            total += idf * numerator / denominator
        return total

    def rank(self, query: str) -> List[Tuple[int, float]]:
        """Return ``(doc_index, score)`` sorted by score descending."""
        scored = [(i, self.score(query, i)) for i in range(self.n)]
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored


def rerank_with_bm25(query: str, documents: Sequence[str], limit: int) -> List[Tuple[int, float]]:
    """
    Convenience wrapper: score ``documents`` and return the top ``limit`` indices.
    Returns an empty list when there is nothing to score.
    """
    if not documents or not query:
        return []
    try:
        scorer = BM25Scorer(documents)
        return [(idx, score) for idx, score in scorer.rank(query)[:limit] if score > 0]
    except Exception as exc:  # noqa: BLE001 - BM25 must never break search
        logger.warning(f"BM25 rerank failed, keeping original order: {exc}")
        return []
