# 2026-12-17
"""
Query rewriting: normalization, synonym expansion, stopword removal,
spelling correction (edit distance) and a composable rewrite pipeline.
"""

import re
import unicodedata
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set


DEFAULT_STOPWORDS = {"的", "了", "和", "是", "the", "a", "an", "of", "to"}


class Normalizer:
    """Full-width to half-width, lowercase, trim, collapse whitespace."""

    def apply(self, query: str) -> str:
        normalized = unicodedata.normalize("NFKC", query)
        return re.sub(r"\s+", " ", normalized.strip().lower())


class StopwordRemover:
    def __init__(self, words: Optional[Iterable[str]] = None) -> None:
        self.words: Set[str] = set(words or DEFAULT_STOPWORDS)

    def apply(self, query: str) -> str:
        parts = query.split()
        return " ".join(p for p in parts if p not in self.words)


class SynonymExpander:
    """Expand terms by a synonym dictionary, bounded to avoid query blowup."""

    def __init__(self, synonyms: Dict[str, List[str]], max_expansions: int = 4) -> None:
        self.synonyms = synonyms
        self.max_expansions = max_expansions

    def apply(self, query: str) -> str:
        parts = query.split()
        extra: List[str] = []
        for p in parts:
            for syn in self.synonyms.get(p, [])[: self.max_expansions]:
                if syn not in parts and syn not in extra:
                    extra.append(syn)
        return " ".join(parts + extra)


def edit_distance(a: str, b: str) -> int:
    """Levenshtein distance."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        cur = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


class SpellCorrector:
    """Correct tokens against a vocabulary within a max distance."""

    def __init__(self, vocabulary: Iterable[str], max_distance: int = 2) -> None:
        self.vocab = list(vocabulary)
        self.max_distance = max_distance

    def apply(self, query: str) -> str:
        out: List[str] = []
        for token in query.split():
            if token in self.vocab:
                out.append(token)
                continue
            best, best_d = token, self.max_distance + 1
            for word in self.vocab:
                d = edit_distance(token, word)
                if d < best_d:
                    best, best_d = word, d
            out.append(best if best_d <= self.max_distance else token)
        return " ".join(out)


class QueryRewriter:
    """Chain rewrite steps in order."""

    def __init__(self, steps: Sequence[Callable[[str], str]] | None = None) -> None:
        self.steps = list(steps or [])

    def add(self, step: Callable[[str], str]) -> "QueryRewriter":
        self.steps.append(step)
        return self

    def rewrite(self, query: str) -> str:
        result = query
        for step in self.steps:
            if hasattr(step, "apply"):
                result = step.apply(result)
            else:
                result = step(result)
        return result
