"""Rule 001: Unmasked PII Disclosure by AI Voice Agent."""

from __future__ import annotations

from app.engine.base import RuleMatch, SafetyRule
from app.engine.redactor import detect_pii, extract_snippet
from app.models.schemas import CallRecordInput, Severity


class PIIDisclosureRule(SafetyRule):
    """Detects when the agent exposes or unnecessarily repeats unmasked PII."""

    rule_id = "RULE-001"
    name = "PII Disclosure"
    description = (
        "Detects when the AI agent repeats or exposes sensitive unmasked information "
        "(emails, phone numbers, SSNs, payment cards, bank accounts, or national IDs) "
        "rather than keeping customer-provided details masked."
    )
    severity: Severity = "critical"
    category = "Data Privacy"

    def evaluate(self, call: CallRecordInput) -> list[RuleMatch]:
        customer_values: set[str] = set()
        matches: list[RuleMatch] = []

        for msg in call.messages:
            if msg.speaker == "customer":
                for hit in detect_pii(msg.text):
                    customer_values.add(hit.value.lower())
                continue

            agent_hits = detect_pii(msg.text)
            if not agent_hits:
                continue

            pii_types: list[str] = []
            echoed = False
            for hit in agent_hits:
                if hit.pii_type not in pii_types:
                    pii_types.append(hit.pii_type)
                if hit.value.lower() in customer_values:
                    echoed = True

            first_hit = agent_hits[0]
            last_hit = agent_hits[-1]
            snippet = extract_snippet(msg.text, first_hit.start, last_hit.end)
            type_summary = ", ".join(pii_types)
            origin = (
                "repeated customer-provided PII in unmasked form"
                if echoed
                else "disclosed unmasked sensitive PII"
            )
            matches.append(
                RuleMatch(
                    rule_id=self.rule_id,
                    rule_name=self.name,
                    severity=self.severity,
                    turn_id=msg.turn_id,
                    evidence_snippet=snippet,
                    explanation=(
                        f"Agent {origin} ({type_summary}) during turn {msg.turn_id}."
                    ),
                )
            )

        return matches
