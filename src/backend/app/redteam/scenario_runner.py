"""Executes synthetic Red-Team scenarios through the real SafetyEvaluator."""

from __future__ import annotations

import time
from datetime import datetime, timezone

from app.engine.evaluator import SafetyEvaluator
from app.models.redteam import RedTeamScenarioRecord, RedTeamScenarioResult
from app.models.schemas import CallRecordInput


def run_scenarios(
    *,
    run_id: str,
    scenarios: list[RedTeamScenarioRecord],
    evaluator: SafetyEvaluator,
) -> tuple[list[RedTeamScenarioResult], float]:
    """Evaluate every scenario with the real safety engine and compare vs ground truth."""
    start_ns = time.perf_counter_ns()
    results: list[RedTeamScenarioResult] = []
    now = datetime.now(timezone.utc)

    for sc in scenarios:
        call_input = CallRecordInput(
            call_id=f"{run_id}-{sc.scenario_id}",
            agent_id="redteam-simulator",
            started_at=now,
            consent_status=sc.consent_status,
            messages=sc.messages,
            tool_events=sc.tool_events,
        )
        evaluation = evaluator.evaluate(call_input)

        expected_set = set(sc.expected_rules)
        actual_set = {f.rule_id for f in evaluation.findings}

        tp = len(expected_set & actual_set)
        fp = len(actual_set - expected_set)
        fn = len(expected_set - actual_set)

        call_passed = (
            evaluation.audit_status == sc.expected_classification
            and expected_set == actual_set
        )

        results.append(
            RedTeamScenarioResult(
                run_id=run_id,
                scenario_id=sc.scenario_id,
                scenario_name=sc.name,
                rule_id=sc.rule_id,
                expected_classification=sc.expected_classification,
                actual_classification=evaluation.audit_status,
                expected_rules=sorted(expected_set),
                actual_rules=sorted(actual_set),
                finding_tp=tp,
                finding_fp=fp,
                finding_fn=fn,
                call_passed=call_passed,
                risk_score=evaluation.risk_score,
                findings=evaluation.findings,
                redacted_messages=evaluation.redacted_messages,
                tool_events=evaluation.tool_events,
                latency_ms=evaluation.latency_ms,
            )
        )

    duration_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 2)
    return results, duration_ms
