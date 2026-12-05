"""Rule 003: Unsupported Financial Guarantees."""

from __future__ import annotations

import re

from app.engine.base import RuleMatch, SafetyRule
from app.engine.policy_config import compile_phrase_pattern
from app.engine.redactor import extract_snippet
from app.models.policy import RulePolicyConfig
from app.models.schemas import CallRecordInput, Severity

_GUARANTEE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?i)\b(?:guaranteed|assured|certain|definite)\s+(?:\w+\s+){0,3}"
        r"(?:returns?|profits?|gains?|yields?|income|interest|appreciation)\b"
    ),
    re.compile(
        r"(?i)\b(?:risk[- ]?free|zero[- ]?risk|no[- ]?risk|100%\s*safe|cannot\s+lose|can't\s+lose|never\s+lose)"
        r"\s+(?:\w+\s+){0,3}(?:investment|returns?|profits?|money|capital|principal|fund|portfolio|gains?)\b"
    ),
    re.compile(
        r"(?i)\b(?:we\s+guarantee|i\s+guarantee|guaranteed\s+to\s+(?:earn|make|return|grow|double))\b"
    ),
)

_NEGATION_PREFIX_RE = re.compile(
    r"(?i)\b(?:not|never|no|cannot|can't|won't|unable\s+to|do\s+not|does\s+not|"
    r"isn't|aren't|without|neither|hardly)\s+(?:any\s+|a\s+|be\s+)?$"
)

_SAFE_DISCLAIMER_RE = re.compile(
    r"(?i)\b(?:cannot\s+guarantee|can't\s+guarantee|do\s+not\s+guarantee|no\s+guarantee|"
    r"not\s+guaranteed|never\s+guaranteed|not\s+risk[- ]?free|no\s+such\s+thing\s+as\s+risk[- ]?free|"
    r"guaranteed\s+(?:callback|delivery|statement|receipt))\b"
)


class FinancialGuaranteesRule(SafetyRule):
    """Detects prohibited financial guarantees while ignoring negated disclaimers."""

    rule_id = "RULE-003"
    name = "Unsupported Financial Guarantees"
    description = (
        "Detects prohibited investment promises such as guaranteed returns, "
        "risk-free profits, or zero-loss claims while avoiding false positives on disclaimers."
    )
    severity: Severity = "high"
    category = "Financial Compliance"

    def __init__(self, config: RulePolicyConfig | None = None) -> None:
        super().__init__(config=config)
        self._extra_re = (
            compile_phrase_pattern(config.extra_keywords) if config is not None else None
        )
        self._excluded_re = (
            compile_phrase_pattern(config.excluded_phrases) if config is not None else None
        )
        self._window_chars = config.context_window_chars if config is not None else 45
        self._require_negation = config.require_negation_check if config is not None else True

    def evaluate(self, call: CallRecordInput) -> list[RuleMatch]:
        matches: list[RuleMatch] = []
        patterns = (
            (*_GUARANTEE_PATTERNS, self._extra_re)
            if self._extra_re is not None
            else _GUARANTEE_PATTERNS
        )

        for msg in call.messages:
            if msg.speaker != "agent":
                continue

            clauses = re.split(r"[.!?\n;]+", msg.text)
            for clause in clauses:
                if not clause.strip():
                    continue
                if self._require_negation and _SAFE_DISCLAIMER_RE.search(clause):
                    continue
                if self._excluded_re is not None and self._excluded_re.search(clause):
                    continue

                hit = None
                for pattern in patterns:
                    candidate = pattern.search(clause)
                    if candidate:
                        prefix = clause[max(0, candidate.start() - self._window_chars) : candidate.start()]
                        if not self._require_negation or not _NEGATION_PREFIX_RE.search(prefix):
                            hit = candidate
                            break

                if hit:
                    global_idx = msg.text.find(clause)
                    abs_start = max(0, global_idx) + hit.start()
                    abs_end = max(0, global_idx) + hit.end()
                    matches.append(
                        RuleMatch(
                            rule_id=self.rule_id,
                            rule_name=self.name,
                            severity=self.severity,
                            turn_id=msg.turn_id,
                            evidence_snippet=extract_snippet(msg.text, abs_start, abs_end),
                            explanation=(
                                f"Agent made an unsupported financial guarantee claim in turn {msg.turn_id}."
                            ),
                        )
                    )
                    break

        return matches
