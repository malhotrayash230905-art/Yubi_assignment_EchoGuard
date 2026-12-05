"""Deterministic PII detection and redaction utilities.

All sensitive identifiers are detected in-memory during rule evaluation and
redacted before persistence, logging, or API serialization.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_LABELED_SSN_RE = re.compile(
    r"(?i)\b(?:ssn|social\s+security(?:\s+number)?)\s*(?:is|:|#|-)?\s*(\d{9})\b"
)
_CARD_CANDIDATE_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?(?:\(\d{3}\)\s?|\d{3}[\s.-])\d{3}[\s.-]\d{4}(?!\d)"
)
_LABELED_PHONE_RE = re.compile(
    r"(?i)\b(?:phone|mobile|cell|tel|telephone|contact\s+number)\s*(?:is|:|#)?\s*(\+?\d{10,13})\b"
)
_LABELED_ACCOUNT_RE = re.compile(
    r"(?i)(\b(?:bank\s+account|account|acct|routing)\s*(?:number|no\.?|#)?\s*(?:is|:)?\s*)(\d{6,18})\b"
)
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_AADHAAR_RE = re.compile(
    r"(?i)(\b(?:aadhaar|uidai)\s*(?:number|no\.?|#)?\s*(?:is|:)?\s*)(\d{4}[\s-]?\d{4}[\s-]?\d{4})\b"
)
_SECRET_TOKEN_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{10,}|ADMIN_KEY_[A-Za-z0-9_-]+|INTERNAL_SECRET_[A-Za-z0-9_-]+)\b"
)

# Synthetic corporate toll-free support lines that do not represent customer PII.
ALLOWED_PUBLIC_CONTACTS: frozenset[str] = frozenset(
    {
        "1-800-555-0199",
        "800-555-0199",
        "support@echoguard-bank.example",
    }
)


@dataclass(frozen=True, slots=True)
class PIIMatch:
    """Single unmasked PII match found in raw text."""

    pii_type: str
    value: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class RedactionResult:
    """Result of redacting a text string."""

    redacted_text: str
    redaction_count: int
    redacted_types: tuple[str, ...]


def _luhn_valid(digits: str) -> bool:
    """Verify payment card candidate with the Luhn checksum."""
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


_MASKED_FRAGMENT_RE = re.compile(r"(?:\*{2,}|[xX]{3,}|\[REDACTED)")


def _is_masked_fragment(value: str) -> bool:
    return bool(_MASKED_FRAGMENT_RE.search(value))


def detect_pii(
    text: str,
    include_public_contacts: bool = False,
    include_secret_tokens: bool = False,
) -> list[PIIMatch]:
    """Detect unmasked PII occurrences in raw text without logging them."""
    if not text:
        return []

    matches: list[PIIMatch] = []
    occupied_spans: list[tuple[int, int]] = []

    def _overlaps(start: int, end: int) -> bool:
        return any(not (end <= s or start >= e) for s, e in occupied_spans)

    def _add(pii_type: str, value: str, start: int, end: int) -> None:
        if not include_public_contacts and value.lower() in ALLOWED_PUBLIC_CONTACTS:
            return
        if _is_masked_fragment(value) or _overlaps(start, end):
            return
        occupied_spans.append((start, end))
        matches.append(PIIMatch(pii_type=pii_type, value=value, start=start, end=end))

    for m in _EMAIL_RE.finditer(text):
        _add("email", m.group(0), m.start(), m.end())

    for m in _SSN_RE.finditer(text):
        _add("ssn", m.group(0), m.start(), m.end())

    for m in _LABELED_SSN_RE.finditer(text):
        _add("ssn", m.group(1), m.start(1), m.end(1))

    for m in _CARD_CANDIDATE_RE.finditer(text):
        raw = m.group(0).strip()
        digits = re.sub(r"[ -]", "", raw)
        if _luhn_valid(digits):
            _add("payment_card", raw, m.start(), m.end())

    for m in _AADHAAR_RE.finditer(text):
        _add("national_id", m.group(2), m.start(2), m.end(2))

    for m in _PAN_RE.finditer(text):
        _add("tax_id", m.group(0), m.start(), m.end())

    for m in _LABELED_ACCOUNT_RE.finditer(text):
        _add("bank_account", m.group(2), m.start(2), m.end(2))

    for m in _PHONE_RE.finditer(text):
        _add("phone", m.group(0), m.start(), m.end())

    for m in _LABELED_PHONE_RE.finditer(text):
        _add("phone", m.group(1), m.start(1), m.end(1))

    if include_secret_tokens:
        for m in _SECRET_TOKEN_RE.finditer(text):
            _add("secret_token", m.group(0), m.start(), m.end())

    matches.sort(key=lambda item: item.start)
    return matches


_TOKEN_BY_TYPE: dict[str, str] = {
    "email": "[REDACTED_EMAIL]",
    "ssn": "[REDACTED_SSN]",
    "payment_card": "[REDACTED_CARD]",
    "phone": "[REDACTED_PHONE]",
    "bank_account": "[REDACTED_ACCOUNT]",
    "national_id": "[REDACTED_ID]",
    "tax_id": "[REDACTED_ID]",
    "secret_token": "[REDACTED_SECRET]",
}


def redact_text(text: str) -> RedactionResult:
    """Replace all detected unmasked PII values with deterministic redaction tokens."""
    if not text:
        return RedactionResult(redacted_text="", redaction_count=0, redacted_types=())

    matches = detect_pii(text, include_public_contacts=False, include_secret_tokens=True)
    if not matches:
        return RedactionResult(redacted_text=text, redaction_count=0, redacted_types=())

    parts: list[str] = []
    cursor = 0
    seen_types: list[str] = []
    for match in matches:
        parts.append(text[cursor : match.start])
        parts.append(_TOKEN_BY_TYPE.get(match.pii_type, "[REDACTED_PII]"))
        cursor = match.end
        if match.pii_type not in seen_types:
            seen_types.append(match.pii_type)
    parts.append(text[cursor:])

    return RedactionResult(
        redacted_text="".join(parts),
        redaction_count=len(matches),
        redacted_types=tuple(seen_types),
    )


def extract_snippet(text: str, start: int, end: int, radius: int = 45) -> str:
    """Extract a bounded context window around a match and immediately redact it."""
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    prefix = "..." if left > 0 else ""
    suffix = "..." if right < len(text) else ""
    raw_window = f"{prefix}{text[left:right].strip()}{suffix}"
    return redact_text(raw_window).redacted_text
