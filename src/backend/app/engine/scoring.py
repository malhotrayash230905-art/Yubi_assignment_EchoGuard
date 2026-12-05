"""Deterministic severity weighting and deduplicated call risk scoring."""

from __future__ import annotations

from typing import Sequence

from app.models.schemas import AuditStatus, FindingRecord, Severity

SEVERITY_WEIGHTS: dict[Severity, int] = {
    "critical": 40,
    "high": 25,
    "medium": 15,
    "low": 5,
}

SEVERITY_RANK: dict[Severity, int] = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
}


def compute_risk_score(findings: Sequence[FindingRecord]) -> tuple[int, Severity | None]:
    """Compute a capped 0-100 risk score without double-counting the same rule_id."""
    if not findings:
        return 0, None

    highest_per_rule: dict[str, Severity] = {}
    overall_max: Severity = findings[0].severity

    for finding in findings:
        if SEVERITY_RANK[finding.severity] > SEVERITY_RANK[overall_max]:
            overall_max = finding.severity
        prev = highest_per_rule.get(finding.rule_id)
        if prev is None or SEVERITY_RANK[finding.severity] > SEVERITY_RANK[prev]:
            highest_per_rule[finding.rule_id] = finding.severity

    raw_score = sum(SEVERITY_WEIGHTS[sev] for sev in highest_per_rule.values())
    return min(100, raw_score), overall_max


def classify_call(findings: Sequence[FindingRecord], has_processing_error: bool) -> AuditStatus:
    """Classify call status ensuring critical violations or errors can never be clean."""
    if has_processing_error:
        return "processing_error"
    if findings:
        return "flagged"
    return "clean"
