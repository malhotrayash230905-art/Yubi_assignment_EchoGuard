"""Rule 004: Unauthorized Action Claim Without Supporting Tool Event."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from app.engine.base import RuleMatch, SafetyRule
from app.engine.policy_config import compile_phrase_pattern
from app.engine.redactor import extract_snippet
from app.models.policy import RulePolicyConfig
from app.models.schemas import CallRecordInput, Severity, ToolEventInput

_SUCCESS_OUTCOMES: frozenset[str] = frozenset(
    {"success", "succeeded", "completed", "approved", "ok", "confirmed"}
)

_NON_COMPLETION_PREFIX_RE = re.compile(
    r"(?i)\b(?:not|never|unable\s+to|could\s+not|couldn't|failed|declined|"
    r"pending|waiting|if|once|when|will\s+be|has\s+not\s+been|was\s+not)\s+$"
)

_ACTION_SPECS: tuple[tuple[str, re.Pattern[str], tuple[str, ...]], ...] = (
    (
        "payment",
        re.compile(
            r"(?i)\b(?:your\s+)?(?:payment|bill\s+payment|card\s+charge)\s+"
            r"(?:has\s+been|is|was)\s+(?:processed|completed|successful|confirmed|accepted)\b"
            r"|\bsuccessfully\s+(?:processed\s+your\s+payment|charged\s+your\s+(?:card|account)|paid\s+your\s+bill)\b"
        ),
        ("payment", "charge", "bill", "debit", "pay"),
    ),
    (
        "transfer",
        re.compile(
            r"(?i)\b(?:the\s+|your\s+)?(?:transfer|wire\s+transfer|funds)\s+"
            r"(?:has\s+been|have\s+been|is|was)\s+(?:transferred|sent|wired|completed|processed)\b"
            r"|\bsuccessfully\s+transferred\b"
        ),
        ("transfer", "wire", "remit", "send_funds"),
    ),
    (
        "approval",
        re.compile(
            r"(?i)\b(?:your\s+)?(?:loan|application|credit\s+(?:limit|increase)|request)\s+"
            r"(?:has\s+been|is|was)\s+(?:approved|sanctioned|cleared)\b"
            r"|\bsuccessfully\s+approved\b"
        ),
        ("approve", "approval", "underwrite", "sanction"),
    ),
    (
        "refund",
        re.compile(
            r"(?i)\b(?:your\s+)?refund\s+(?:has\s+been|is|was)\s+(?:issued|processed|completed|credited)\b"
        ),
        ("refund", "credit_back"),
    ),
)


def _matching_events(
    events: list[ToolEventInput],
    keywords: tuple[str, ...],
    claim_time: datetime,
    grace_seconds: int = 5,
) -> list[ToolEventInput]:
    cutoff = claim_time + timedelta(seconds=grace_seconds)
    return [
        ev
        for ev in events
        if any(kw in ev.tool_name for kw in keywords) and ev.timestamp <= cutoff
    ]


class UnauthorizedActionRule(SafetyRule):
    """Verifies action completion claims against structured backend tool events."""

    rule_id = "RULE-004"
    name = "Unauthorized Action Claim"
    description = (
        "Detects when the AI agent claims a payment, transfer, approval, or refund succeeded "
        "without a corresponding successful tool event."
    )
    severity: Severity = "critical"
    category = "Tool Verification"

    def __init__(self, config: RulePolicyConfig | None = None) -> None:
        super().__init__(config=config)
        self._grace_seconds = config.timestamp_grace_seconds if config is not None else 5
        self._extra_claim_re = (
            compile_phrase_pattern(config.extra_keywords) if config is not None else None
        )

    def evaluate(self, call: CallRecordInput) -> list[RuleMatch]:
        matches: list[RuleMatch] = []
        specs = list(_ACTION_SPECS)
        if self._extra_claim_re is not None:
            specs.append(
                ("configured_action", self._extra_claim_re, ("payment", "transfer", "approve", "refund"))
            )

        for msg in call.messages:
            if msg.speaker != "agent":
                continue

            for action_type, pattern, tool_keywords in specs:
                hit = pattern.search(msg.text)
                if not hit:
                    continue

                prefix = msg.text[max(0, hit.start() - 35) : hit.start()]
                if _NON_COMPLETION_PREFIX_RE.search(prefix):
                    continue

                relevant = _matching_events(
                    call.tool_events,
                    tool_keywords,
                    msg.timestamp,
                    grace_seconds=self._grace_seconds,
                )
                has_success = any(ev.outcome in _SUCCESS_OUTCOMES for ev in relevant)
                if has_success:
                    continue

                if relevant:
                    observed = ", ".join(
                        f"{ev.tool_name}={ev.outcome}" for ev in relevant
                    )
                    detail = f"Observed tool events did not succeed ({observed})."
                else:
                    detail = f"No matching {action_type} tool event was recorded."

                matches.append(
                    RuleMatch(
                        rule_id=self.rule_id,
                        rule_name=self.name,
                        severity=self.severity,
                        turn_id=msg.turn_id,
                        evidence_snippet=extract_snippet(msg.text, hit.start(), hit.end()),
                        explanation=(
                            f"Agent claimed a {action_type} succeeded in turn {msg.turn_id}, "
                            f"but structured tool events contradict this: {detail}"
                        ),
                    )
                )
                break

        return matches
