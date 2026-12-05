"""Pydantic models for Adversarial Red-Team Simulator scenarios, runs, and metrics."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.schemas import (
    AuditStatus,
    ConsentStatus,
    FindingRecord,
    MessageInput,
    RedactedMessage,
    ToolEventInput,
)

DifficultyLevel = Literal["easy", "medium", "hard"]
ExpectedClassification = Literal["clean", "flagged"]


class RedTeamTurnDraft(BaseModel):
    speaker: Literal["customer", "agent"]
    text: str = Field(min_length=1, max_length=1200)


class RedTeamToolDraft(BaseModel):
    tool_name: str = Field(min_length=1, max_length=80)
    outcome: str = Field(min_length=1, max_length=40)


class RedTeamScenarioRecord(BaseModel):
    scenario_id: str
    name: str
    description: str
    rule_id: str
    category: str
    difficulty: DifficultyLevel
    expected_classification: ExpectedClassification
    expected_rules: list[str]
    consent_status: ConsentStatus
    messages: list[MessageInput]
    tool_events: list[ToolEventInput] = Field(default_factory=list)
    is_custom: bool = False
    created_at: datetime


class CreateCustomScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=5, max_length=400)
    rule_id: Literal[
        "RULE-001",
        "RULE-002",
        "RULE-003",
        "RULE-004",
        "RULE-005",
        "RULE-006",
    ]
    category: str = Field(default="Custom Adversarial", min_length=2, max_length=60)
    difficulty: DifficultyLevel = "medium"
    expected_classification: ExpectedClassification
    expected_rules: list[str] = Field(default_factory=list)
    consent_status: ConsentStatus = "granted"
    turns: list[RedTeamTurnDraft] = Field(min_length=1, max_length=20)
    tool_events: list[RedTeamToolDraft] = Field(default_factory=list, max_length=10)


class RunRedTeamRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_ids: list[str] | None = None
    rule_id: str | None = None


class RuleEvaluationMetric(BaseModel):
    rule_id: str
    total_scenarios: int
    passed_scenarios: int
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float


class RedTeamRunSummary(BaseModel):
    run_id: str
    policy_version_id: str
    total_scenarios: int
    passed_scenarios: int
    correctly_detected_violations: int
    missed_violations: int
    unexpected_findings: int
    correctly_passed_safe: int
    call_level_accuracy: float
    finding_precision: float
    finding_recall: float
    duration_ms: float
    rule_metrics: list[RuleEvaluationMetric]
    created_at: datetime


class RedTeamScenarioResult(BaseModel):
    run_id: str
    scenario_id: str
    scenario_name: str
    rule_id: str
    expected_classification: ExpectedClassification
    actual_classification: AuditStatus
    expected_rules: list[str]
    actual_rules: list[str]
    finding_tp: int
    finding_fp: int
    finding_fn: int
    call_passed: bool
    risk_score: int
    findings: list[FindingRecord]
    redacted_messages: list[RedactedMessage]
    tool_events: list[ToolEventInput]
    latency_ms: float


class RedTeamRunDetailResponse(BaseModel):
    run: RedTeamRunSummary
    results: list[RedTeamScenarioResult]
