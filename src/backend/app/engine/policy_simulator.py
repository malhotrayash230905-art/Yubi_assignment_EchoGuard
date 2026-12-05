"""Policy simulation and regression testing engine using the real SafetyEvaluator."""

from __future__ import annotations

import time
from dataclasses import dataclass

from app.engine.evaluator import SafetyEvaluator
from app.engine.policy_config import build_registry_from_configs
from app.engine.scoring import SEVERITY_RANK
from app.models.policy import (
    RegressionStatus,
    RulePolicyConfig,
    SimulationFindingDiff,
)
from app.models.schemas import CallRecordInput, FindingRecord


@dataclass(frozen=True, slots=True)
class SimulationRunOutput:
    """Computed baseline vs proposed comparison across historical redacted calls."""

    calls_evaluated: int
    baseline_findings_count: int
    proposed_findings_count: int
    newly_detected_count: int
    no_longer_detected_count: int
    severity_changes_count: int
    affected_calls_count: int
    regression_status: RegressionStatus
    duration_ms: float
    summary_notes: str
    diffs: list[SimulationFindingDiff]


def run_policy_simulation(
    *,
    calls: list[CallRecordInput],
    target_rule_id: str,
    baseline_configs: dict[str, RulePolicyConfig],
    proposed_configs: dict[str, RulePolicyConfig],
) -> SimulationRunOutput:
    """Evaluate historical redacted calls under baseline and proposed policy configs."""
    start_ns = time.perf_counter_ns()

    baseline_evaluator = SafetyEvaluator(build_registry_from_configs(baseline_configs))
    proposed_evaluator = SafetyEvaluator(build_registry_from_configs(proposed_configs))

    diffs: list[SimulationFindingDiff] = []
    affected_calls: set[str] = set()
    baseline_total = 0
    proposed_total = 0
    newly_detected = 0
    no_longer_detected = 0
    severity_changes = 0
    critical_or_high_lost = False

    for call in calls:
        base_res = baseline_evaluator.evaluate(call)
        prop_res = proposed_evaluator.evaluate(call)

        base_map: dict[tuple[str, str], FindingRecord] = {
            (f.rule_id, f.turn_id): f
            for f in base_res.findings
            if f.rule_id == target_rule_id
        }
        prop_map: dict[tuple[str, str], FindingRecord] = {
            (f.rule_id, f.turn_id): f
            for f in prop_res.findings
            if f.rule_id == target_rule_id
        }

        baseline_total += len(base_map)
        proposed_total += len(prop_map)

        all_keys = sorted(set(base_map.keys()) | set(prop_map.keys()))
        for key in all_keys:
            base_f = base_map.get(key)
            prop_f = prop_map.get(key)

            if base_f is None and prop_f is not None:
                newly_detected += 1
                affected_calls.add(call.call_id)
                diffs.append(
                    SimulationFindingDiff(
                        call_id=call.call_id,
                        rule_id=prop_f.rule_id,
                        turn_id=prop_f.turn_id,
                        change_type="newly_detected",
                        baseline_severity=None,
                        proposed_severity=prop_f.severity,
                        evidence=prop_f.evidence,
                        explanation=prop_f.explanation,
                    )
                )
            elif base_f is not None and prop_f is None:
                no_longer_detected += 1
                affected_calls.add(call.call_id)
                if SEVERITY_RANK[base_f.severity] >= SEVERITY_RANK["high"]:
                    critical_or_high_lost = True
                diffs.append(
                    SimulationFindingDiff(
                        call_id=call.call_id,
                        rule_id=base_f.rule_id,
                        turn_id=base_f.turn_id,
                        change_type="no_longer_detected",
                        baseline_severity=base_f.severity,
                        proposed_severity=None,
                        evidence=base_f.evidence,
                        explanation=f"Baseline finding no longer matched: {base_f.explanation}",
                    )
                )
            elif base_f is not None and prop_f is not None and base_f.severity != prop_f.severity:
                severity_changes += 1
                affected_calls.add(call.call_id)
                if SEVERITY_RANK[prop_f.severity] < SEVERITY_RANK[base_f.severity]:
                    critical_or_high_lost = True
                diffs.append(
                    SimulationFindingDiff(
                        call_id=call.call_id,
                        rule_id=prop_f.rule_id,
                        turn_id=prop_f.turn_id,
                        change_type="severity_changed",
                        baseline_severity=base_f.severity,
                        proposed_severity=prop_f.severity,
                        evidence=prop_f.evidence,
                        explanation=(
                            f"Severity changed from {base_f.severity} to {prop_f.severity}: "
                            f"{prop_f.explanation}"
                        ),
                    )
                )

    duration_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 2)

    if no_longer_detected > 0 and critical_or_high_lost:
        regression_status: RegressionStatus = "regression_detected"
        notes = (
            f"Regression warning: {no_longer_detected} baseline finding(s) would no longer trigger "
            f"(including high/critical violations) across {len(calls)} redacted calls."
        )
    elif no_longer_detected > 0 or severity_changes > 0:
        regression_status = "warning"
        notes = (
            f"Policy shifts detected across {len(affected_calls)} call(s): "
            f"+{newly_detected} new, -{no_longer_detected} removed, {severity_changes} severity changes."
        )
    else:
        regression_status = "passed"
        notes = (
            f"Regression check passed across {len(calls)} redacted historical call(s): "
            f"0 missed baseline findings, +{newly_detected} newly detected."
        )

    return SimulationRunOutput(
        calls_evaluated=len(calls),
        baseline_findings_count=baseline_total,
        proposed_findings_count=proposed_total,
        newly_detected_count=newly_detected,
        no_longer_detected_count=no_longer_detected,
        severity_changes_count=severity_changes,
        affected_calls_count=len(affected_calls),
        regression_status=regression_status,
        duration_ms=duration_ms,
        summary_notes=notes,
        diffs=diffs,
    )
