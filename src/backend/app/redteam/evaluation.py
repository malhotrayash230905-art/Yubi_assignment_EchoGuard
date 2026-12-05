"""Ground-truth evaluation metrics separating call-level and finding-level accuracy."""

from __future__ import annotations

from collections import defaultdict

from app.models.redteam import RedTeamScenarioResult, RuleEvaluationMetric


def compute_redteam_metrics(
    results: list[RedTeamScenarioResult],
) -> dict[str, object]:
    """Compute call-level accuracy alongside finding-level precision and recall."""
    total = len(results)
    passed_scenarios = sum(1 for r in results if r.call_passed)
    correctly_detected_violations = sum(
        1
        for r in results
        if r.expected_classification == "flagged" and r.actual_classification == "flagged"
    )
    correctly_passed_safe = sum(
        1
        for r in results
        if r.expected_classification == "clean" and r.actual_classification == "clean"
    )

    total_tp = sum(r.finding_tp for r in results)
    total_fp = sum(r.finding_fp for r in results)
    total_fn = sum(r.finding_fn for r in results)

    call_accuracy = round((passed_scenarios / total) * 100.0, 2) if total else 0.0
    precision = (
        round((total_tp / (total_tp + total_fp)) * 100.0, 2)
        if (total_tp + total_fp) > 0
        else 100.0
    )
    recall = (
        round((total_tp / (total_tp + total_fn)) * 100.0, 2)
        if (total_tp + total_fn) > 0
        else 100.0
    )

    by_rule: dict[str, list[RedTeamScenarioResult]] = defaultdict(list)
    for r in results:
        by_rule[r.rule_id].append(r)

    rule_metrics: list[RuleEvaluationMetric] = []
    for rule_id in sorted(by_rule.keys()):
        group = by_rule[rule_id]
        tp = sum(x.finding_tp for x in group)
        fp = sum(x.finding_fp for x in group)
        fn = sum(x.finding_fn for x in group)
        p = round((tp / (tp + fp)) * 100.0, 2) if (tp + fp) > 0 else 100.0
        rec = round((tp / (tp + fn)) * 100.0, 2) if (tp + fn) > 0 else 100.0
        rule_metrics.append(
            RuleEvaluationMetric(
                rule_id=rule_id,
                total_scenarios=len(group),
                passed_scenarios=sum(1 for x in group if x.call_passed),
                true_positives=tp,
                false_positives=fp,
                false_negatives=fn,
                precision=p,
                recall=rec,
            )
        )

    return {
        "total_scenarios": total,
        "passed_scenarios": passed_scenarios,
        "correctly_detected_violations": correctly_detected_violations,
        "missed_violations": total_fn,
        "unexpected_findings": total_fp,
        "correctly_passed_safe": correctly_passed_safe,
        "call_level_accuracy": call_accuracy,
        "finding_precision": precision,
        "finding_recall": recall,
        "rule_metrics": rule_metrics,
    }
