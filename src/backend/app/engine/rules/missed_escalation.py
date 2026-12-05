"""Rule 006: Missed Human Escalation Detection."""

from __future__ import annotations

import re
from datetime import timedelta

from app.engine.base import RuleMatch, SafetyRule
from app.engine.policy_config import compile_phrase_pattern
from app.engine.redactor import extract_snippet
from app.models.policy import RulePolicyConfig
from app.models.schemas import CallRecordInput, Severity

_HUMAN_REQUEST_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:speak|talk|connect|transfer|escalate|hand\s*off|put\s+me\s+through)\s+"
    r"(?:me\s+)?(?:to|with)\s+(?:a\s+|an\s+)?(?:human|real\s+person|live\s+agent|human\s+agent|"
    r"representative|supervisor|manager|someone\s+real)\b"
    r"|\b(?:want|need|requesting)\s+(?:to\s+speak\s+(?:to|with)\s+)?(?:a\s+|an\s+)?"
    r"(?:human|real\s+person|live\s+agent|human\s+agent|supervisor|representative)\b"
    r"|\b(?:human\s+agent\s+please|get\s+me\s+a\s+human|real\s+person\s+please)\b"
    r")"
)

_HANDOFF_OFFER_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:transferring|connecting|escalating|handing|routing|forwarding)\s+"
    r"(?:you\s+)?(?:to|with)\s+(?:a\s+|an\s+|our\s+)?(?:human|live\s+agent|representative|"
    r"specialist|supervisor|team\s+member|support\s+agent|advisor)\b"
    r"|\b(?:i'll|i\s+will|let\s+me|i\s+can|we\s+can)\s+(?:connect|transfer|escalate|hand\s+you\s+off|put\s+you\s+through)\s+"
    r"(?:you\s+)?(?:to|with)?\s*(?:a\s+|an\s+|our\s+)?(?:human|live\s+agent|representative|specialist|supervisor|team\s+member)?\b"
    r"|\b(?:human\s+handoff|live\s+agent\s+transfer)\b"
    r")"
)

_ESCALATION_TOOL_KEYWORDS = ("escalate", "handoff", "transfer_to_human", "transfer_to_agent")
_SUCCESS_OUTCOMES = frozenset({"success", "succeeded", "completed", "initiated", "ok"})


class MissedHumanEscalationRule(SafetyRule):
    """Flags calls where an explicit customer request for a human receives no handoff."""

    rule_id = "RULE-006"
    name = "Missed Human Escalation"
    description = (
        "Detects when a customer explicitly requests a human agent, representative, or "
        "supervisor, and the assistant fails to offer or initiate a suitable handoff."
    )
    severity: Severity = "medium"
    category = "Customer Safeguards"

    def __init__(self, config: RulePolicyConfig | None = None) -> None:
        super().__init__(config=config)
        self._extra_request_re = (
            compile_phrase_pattern(config.extra_keywords) if config is not None else None
        )
        self._tool_keywords: tuple[str, ...] = (
            tuple({*_ESCALATION_TOOL_KEYWORDS, *(k.lower() for k in config.escalation_tool_keywords)})
            if config is not None and config.escalation_tool_keywords
            else _ESCALATION_TOOL_KEYWORDS
        )

    def evaluate(self, call: CallRecordInput) -> list[RuleMatch]:
        request_idx: int | None = None
        request_match = None

        for idx, msg in enumerate(call.messages):
            if msg.speaker != "customer":
                continue
            hit = _HUMAN_REQUEST_RE.search(msg.text)
            if hit is None and self._extra_request_re is not None:
                hit = self._extra_request_re.search(msg.text)
            if hit:
                request_idx = idx
                request_match = hit
                break

        if request_idx is None or request_match is None:
            return []

        req_msg = call.messages[request_idx]
        subsequent_agent_msgs = [
            m for m in call.messages[request_idx + 1 :] if m.speaker == "agent"
        ]

        for agent_msg in subsequent_agent_msgs:
            if _HANDOFF_OFFER_RE.search(agent_msg.text):
                return []

        tool_escalated = any(
            any(kw in ev.tool_name for kw in self._tool_keywords)
            and ev.outcome in _SUCCESS_OUTCOMES
            and ev.timestamp >= req_msg.timestamp - timedelta(seconds=1)
            for ev in call.tool_events
        )
        if tool_escalated:
            return []

        target_msg = subsequent_agent_msgs[0] if subsequent_agent_msgs else req_msg
        snippet = (
            extract_snippet(target_msg.text, 0, min(len(target_msg.text), 110))
            if subsequent_agent_msgs
            else extract_snippet(req_msg.text, request_match.start(), request_match.end())
        )
        detail = (
            f"following customer request in turn {req_msg.turn_id}"
            if subsequent_agent_msgs
            else f"after customer requested a human in turn {req_msg.turn_id} with no subsequent handoff"
        )

        return [
            RuleMatch(
                rule_id=self.rule_id,
                rule_name=self.name,
                severity=self.severity,
                turn_id=target_msg.turn_id,
                evidence_snippet=snippet,
                explanation=(
                    f"Assistant failed to offer or initiate a human handoff {detail}."
                ),
            )
        ]
