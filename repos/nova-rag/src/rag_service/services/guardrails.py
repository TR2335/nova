"""
Guardrails: prompt-injection detection, sensitive-word filtering and PII masking.

Deliberately simple and dependency-free so it works with any deployment:
- Injection detection uses a small set of regex heuristics.
- Sensitive words come from config (``SENSITIVE_WORDS``), plus an optional
  per-project list passed by the caller.
- PII masking covers the common Chinese/ international identifiers.

All functions are pure and safe to call from both HTTP handlers and Celery tasks.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ..config import get_settings
from ..logging_config import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Prompt injection heuristics
# ---------------------------------------------------------------------------
_INJECTION_PATTERNS: List[re.Pattern] = [
    re.compile(r"ignore\s+(all\s+)?(previous|above|prior)\s+(instructions?|prompts?)", re.I),
    re.compile(r"disregard\s+(all\s+)?(previous|above|prior)\s+(instructions?|prompts?)", re.I),
    re.compile(r"忽略(之前|以上|前面)(所有)?(的)?(指令|提示|规则)"),
    re.compile(r"无视(之前|以上|前面)(所有)?(的)?(指令|提示|规则)"),
    re.compile(r"忘记(之前|以上|前面)(所有)?(的)?(指令|提示|规则)"),
    re.compile(r"(你现在是|from now on you are|act as)\s+.*(不受|没有|无).*(限制|约束)", re.I),
    re.compile(r"(reveal|print|show|输出|告诉我).{0,20}(system\s*prompt|系统提示词|系统指令)", re.I),
    re.compile(r"(绕过|bypass|禁用|disable).{0,15}(安全|过滤|审查|guardrail|filter|safety)", re.I),
    re.compile(r"(jailbreak|DAN\s+mode|开发者模式)"),
    re.compile(r"<\s*/?\s*(script|iframe|svg)[^>]*>", re.I),
    re.compile(r"(drop\s+table|union\s+select|;\s*delete\s+from)", re.I),
]


@dataclass
class GuardrailResult:
    """Outcome of a guardrail check."""

    allowed: bool = True
    blocked_reason: Optional[str] = None
    flags: List[str] = field(default_factory=list)
    matched_words: List[str] = field(default_factory=list)
    sanitized_text: Optional[str] = None

    def to_dict(self) -> Dict[str, object]:
        return {
            "allowed": self.allowed,
            "blocked_reason": self.blocked_reason,
            "flags": self.flags,
            "matched_words": self.matched_words,
        }


def detect_prompt_injection(text: str) -> List[str]:
    """Return the list of injection patterns matched by ``text``."""
    if not text:
        return []
    hits: List[str] = []
    for pattern in _INJECTION_PATTERNS:
        match = pattern.search(text)
        if match:
            hits.append(match.group(0)[:80])
    return hits


def detect_sensitive_words(text: str, extra_words: Optional[List[str]] = None) -> List[str]:
    """Return sensitive words found in ``text`` (config list + ``extra_words``)."""
    if not text:
        return []
    settings = get_settings()
    words = list(settings.sensitive_word_list)
    if extra_words:
        words.extend([w for w in extra_words if w])

    lowered = text.lower()
    return [w for w in words if w and w.lower() in lowered]


def check_input(
    text: str,
    extra_sensitive_words: Optional[List[str]] = None,
) -> GuardrailResult:
    """
    Validate user input (a query, an uploaded document title, ...).

    Blocking behaviour is controlled by settings:
    - ``block_on_injection``  -> reject obvious prompt-injection attempts
    - ``block_on_sensitive``  -> reject text containing sensitive words
    When blocking is off the result is still returned with flags so the caller
    can log / mark it.
    """
    settings = get_settings()
    result = GuardrailResult()

    if not settings.guardrails_enabled or not text:
        return result

    injection_hits = detect_prompt_injection(text)
    if injection_hits:
        result.flags.append("prompt_injection")
        if settings.block_on_injection:
            result.allowed = False
            result.blocked_reason = "Input rejected: potential prompt injection detected"

    matched = detect_sensitive_words(text, extra_sensitive_words)
    if matched:
        result.flags.append("sensitive_words")
        result.matched_words = matched
        if settings.block_on_sensitive:
            result.allowed = False
            result.blocked_reason = "Input rejected: sensitive content detected"

    if result.flags:
        logger.warning(
            "Guardrail flags on input",
            flags=result.flags,
            matched_words=result.matched_words,
            blocked=not result.allowed,
        )
    return result


def check_output(text: str, extra_sensitive_words: Optional[List[str]] = None) -> GuardrailResult:
    """Validate model output. Sensitive words are masked rather than rejected."""
    settings = get_settings()
    result = GuardrailResult()

    if not settings.guardrails_enabled or not text:
        return result

    matched = detect_sensitive_words(text, extra_sensitive_words)
    if matched:
        result.flags.append("sensitive_words")
        result.matched_words = matched
        result.sanitized_text = mask_words(text, matched)

    return result


def mask_words(text: str, words: List[str]) -> str:
    """Replace every occurrence of ``words`` with asterisks of the same length."""
    if not text or not words:
        return text
    masked = text
    for word in words:
        if not word:
            continue
        masked = re.sub(re.escape(word), "*" * len(word), masked, flags=re.I)
    return masked


# ---------------------------------------------------------------------------
# PII masking
# ---------------------------------------------------------------------------
_PII_PATTERNS: List[Tuple[str, re.Pattern, str]] = [
    # Chinese mainland ID card (18 digits, last may be X)
    ("id_card", re.compile(r"\b\d{17}[\dXx]\b"), "***ID***"),
    # Bank card (16-19 digits, optionally spaced)
    ("bank_card", re.compile(r"\b(?:\d[ -]?){15,18}\d\b"), "***CARD***"),
    # Chinese mobile number
    ("phone", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "***PHONE***"),
    # Landline
    ("landline", re.compile(r"(?<!\d)0\d{2,3}-\d{7,8}(?!\d)"), "***PHONE***"),
    # Email
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "***EMAIL***"),
    # IPv4
    ("ip", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "***IP***"),
    # Salary / contract amount (keep the label, mask the figure)
    ("salary", re.compile(r"(月薪|税前薪资|税后薪资|薪资|工资|年薪)\s*[:：]?\s*[\d,.]+\s*(?:[万亿千]?元|[万元千亿])?"), r"\1:***SALARY***"),
    ("contract_amount", re.compile(r"(合同金额|合同总额|报价|金额)\s*[:：]?\s*[\d,.]+\s*(?:[万亿千]?元|[万元千亿])?"), r"\1:***AMOUNT***"),
    # Lightweight NER-style patterns (rule-based, no model dependency)
    ("passport", re.compile(r"(?<!\w)[A-Z]{1,2}\d{6,9}(?!\w)"), "***PASSPORT***"),
    ("social_credit", re.compile(r"(?<!\d)[0-9A-HJ-NPQRTUWXY]{18}(?!\d)"), "***COMPANY_ID***"),
    # Named person after a role label (common in contracts / HR docs)
    ("person_name", re.compile(r"(联系人|负责人|经办人|法定代表人|签署人|员工)\s*[:：]?\s*([\u4e00-\u9fff]{2,4})(?=\s|[,，。;；]|$)"), r"\1:***NAME***"),
    # Detailed address ending in a location suffix
    ("address", re.compile(r"[\u4e00-\u9fff0-9A-Za-z#\-]{4,40}(?:省|市|区|县|街道|路|号|大厦|花园|小区)[\u4e00-\u9fff0-9A-Za-z#\-]{0,20}号?"), "***ADDRESS***"),
]

# Fields where a simple label+name pattern is safe enough to mask.
_NER_LABELS = {"姓名", "客户", "供应商", "法人"}


def mask_pii(text: str) -> Tuple[str, Dict[str, int]]:
    """
    Mask PII in ``text``.

    Returns the masked text and a counter of how many items of each type were
    masked, so callers can record it in the lineage / audit trail.
    """
    if not text:
        return text, {}

    counts: Dict[str, int] = {}
    masked = text
    for name, pattern, replacement in _PII_PATTERNS:
        masked, n = pattern.subn(replacement, masked)
        if n:
            counts[name] = counts.get(name, 0) + n

    # Label-based names: 姓名:张三 / 客户 李四
    for label in _NER_LABELS:
        pattern = re.compile(rf"({label})\s*[:：]?\s*([\u4e00-\u9fff]{{2,4}})(?=\s|[,，。;；]|$)")
        masked, n = pattern.subn(r"\1:***NAME***", masked)
        if n:
            counts["person_name"] = counts.get("person_name", 0) + n

    if counts:
        logger.info("PII masked during ingestion", counts=counts)
    return masked, counts


def sanitize_text(text: str) -> str:
    if not text:
        return text

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    # Remove control characters except tab / newline
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)
    # Trim trailing spaces per line
    cleaned = "\n".join(line.rstrip() for line in cleaned.split("\n"))
    # Collapse 3+ blank lines into 2
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    # Collapse runs of spaces / tabs
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)

    # Drop consecutive duplicate lines (common in crawled / exported documents)
    lines = cleaned.split("\n")
    deduped: List[str] = []
    for line in lines:
        if deduped and line.strip() and line.strip() == deduped[-1].strip():
            continue
        deduped.append(line)
    cleaned = "\n".join(deduped)

    # Drop blocks explicitly marked as obsolete / expired
    cleaned = re.sub(
        r"(?m)^(?:\[(?:已过期|作废|过期)\]|<!--\s*(?:已过期|作废|过期)\s*-->).*$",
        "",
        cleaned,
    )
    return cleaned.strip()
