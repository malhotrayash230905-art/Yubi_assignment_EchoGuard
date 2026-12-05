"""Pydantic schemas for Cross-Call Intelligence & Systemic Risk Detection."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.models.schemas import Severity

PatternClassification = Literal[
    "Threshold Breach",
    "Potential Anomaly",
    "Insufficient Data",
]


class IntelligenceOverviewResponse(BaseModel):
    total_audited_calls: int
    unique_flagged_calls: int
    total_findings: int
    critical_findings: int
    high_findings: int
    flagged_call_rate: float
    rule_distribution: list[dict[str, object]]
    review_outcomes: dict[str, int]
    missing_timestamp_calls: int = 0


class AgentTrendPoint(BaseModel):
    date: str
    total_calls: int
    flagged_calls: int
    flagged_call_rate: float


class AgentRiskMetric(BaseModel):
    agent_id: str
    total_calls: int
    unique_flagged_calls: int
    flagged_call_rate: float
    total_findings: int
    critical_findings: int
    most_frequent_rule: str | None = None
    sample_status: Literal["sufficient", "low_volume"] = "sufficient"
    trend: list[AgentTrendPoint] = Field(default_factory=list)


class PaginatedAgentAnalyticsResponse(BaseModel):
    items: list[AgentRiskMetric]
    total: int
    page: int
    page_size: int
    total_pages: int


class RuleAnalyticsItem(BaseModel):
    rule_id: str
    rule_name: str
    total_occurrences: int
    unique_affected_calls: int
    percentage_of_calls_affected: float
    severity_breakdown: dict[Severity, int]
    top_affected_agents: list[dict[str, object]]
    trend: list[dict[str, object]]


class IntelligenceTrendPoint(BaseModel):
    date: str
    total_calls: int
    unique_flagged_calls: int
    flagged_call_rate: float
    total_findings: int
    critical_findings: int
    high_findings: int


class TrendComparisonSummary(BaseModel):
    earlier_period_calls: int
    recent_period_calls: int
    earlier_flagged_rate: float
    recent_flagged_rate: float
    rate_delta_pct: float
    missing_timestamp_calls: int


class IntelligenceTrendsResponse(BaseModel):
    points: list[IntelligenceTrendPoint]
    comparison: TrendComparisonSummary


class SystemicPatternAlert(BaseModel):
    pattern_id: str
    classification: PatternClassification
    pattern_type: str
    title: str
    description: str
    metric_value: float
    threshold_value: float
    sample_size: int
    rule_id: str | None = None
    agent_id: str | None = None
    severity: Severity = "medium"


class CoOccurringRulePair(BaseModel):
    rule_a: str
    rule_b: str
    co_occurrence_calls: int
    sample_call_ids: list[str]


class IntelligenceAnomaliesResponse(BaseModel):
    min_sample_size: int
    flagged_rate_threshold: float
    patterns: list[SystemicPatternAlert]
    co_occurring_pairs: list[CoOccurringRulePair]
