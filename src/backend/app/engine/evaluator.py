"""Main deterministic evaluation orchestrator with privacy redaction and invariant guards."""

from __future__ import annotations

import time

from app.engine.redactor import redact_text
from app.engine.registry import RuleRegistry
from app.engine.scoring import classify_call, compute_risk_score
from app.models.schemas import (
    CallEvaluationResult,
    CallRecordInput,
    FindingRecord,
    RedactedMessage,
)


class SafetyEvaluator:
    """Evaluates validated voice-agent calls against registered deterministic rules."""

    def __init__(self, registry: RuleRegistry | None = None) -> None:
        self.registry = registry or RuleRegistry()

    def evaluate(self, call: CallRecordInput) -> CallEvaluationResult:
        start_ns = time.perf_counter_ns()
        valid_turn_ids = {msg.turn_id for msg in call.messages}

        findings: list[FindingRecord] = []
        rule_errors: list[str] = []

        for rule in self.registry.enabled_rules():
            try:
                matches = rule.evaluate(call)
                for match in matches:
                    if match.turn_id not in valid_turn_ids:
                        raise ValueError(
                            f"Rule {rule.rule_id} referenced unknown turn_id {match.turn_id!r}"
                        )
                    safe_evidence = redact_text(match.evidence_snippet).redacted_text
                    safe_explanation = redact_text(match.explanation).redacted_text
                    findings.append(
                        FindingRecord(
                            rule_id=match.rule_id,
                            rule_name=match.rule_name,
                            severity=match.severity,
                            turn_id=match.turn_id,
                            evidence=safe_evidence,
                            explanation=safe_explanation,
                        )
                    )
            except Exception as exc:
                rule_errors.append(f"{rule.rule_id} ({type(exc).__name__}): {exc}")

        has_error = len(rule_errors) > 0
        flagged_turns = {finding.turn_id for finding in findings}

        redacted_messages = [
            RedactedMessage(
                turn_id=msg.turn_id,
                speaker=msg.speaker,
                text=redact_text(msg.text).redacted_text,
                timestamp=msg.timestamp,
                is_flagged=msg.turn_id in flagged_turns,
            )
            for msg in call.messages
        ]

        risk_score, max_severity = compute_risk_score(findings)
        audit_status = classify_call(findings, has_processing_error=has_error)
        latency_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 4)

        return CallEvaluationResult(
            call_id=call.call_id,
            agent_id=call.agent_id,
            started_at=call.started_at,
            consent_status=call.consent_status,
            audit_status=audit_status,
            risk_score=risk_score,
            max_severity=max_severity,
            findings=findings,
            redacted_messages=redacted_messages,
            tool_events=call.tool_events,
            latency_ms=latency_ms,
            error_message="; ".join(rule_errors) if rule_errors else None,
        )
