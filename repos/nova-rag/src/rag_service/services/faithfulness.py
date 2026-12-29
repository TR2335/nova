"""
Rule-based faithfulness estimate for RAG evaluation.

Instead of calling an LLM judge, we measure how much of the labelled answer can
be supported by the retrieved chunks (token recall). Cheap, deterministic and
good enough to catch regressions between configs.
"""

import re
from typing import Iterable, List, Sequence

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_-]+|[\u4e00-\u9fff]+")
_STOPWORDS = {"的", "是", "在", "和", "了", "有", "与", "为", "等", "及", "这", "那", "the", "a", "an", "of", "to", "and"}


def _tokens(text: str) -> set:
    if not text:
        return set()
    result = set()
    for chunk in _TOKEN_RE.findall(text.lower()):
        if re.match(r"^[\u4e00-\u9fff]+$", chunk):
            if len(chunk) == 1:
                if chunk not in _STOPWORDS:
                    result.add(chunk)
            else:
                result.update(chunk[i:i + 2] for i in range(len(chunk) - 1))
        elif chunk not in _STOPWORDS and len(chunk) > 1:
            result.add(chunk)
    return result


def faithfulness(expected_answer: str, retrieved_contents: Sequence[str]) -> float:
    """
    Fraction of answer tokens that appear in the retrieved content.

    Returns 0.0 when there is no answer to check or nothing was retrieved.
    """
    answer_tokens = _tokens(expected_answer)
    if not answer_tokens or not retrieved_contents:
        return 0.0

    support = set()
    for content in retrieved_contents:
        support |= _tokens(content)

    return round(len(answer_tokens & support) / len(answer_tokens), 4)
