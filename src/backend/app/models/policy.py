"""Pydantic schemas for Policy Playground, Versioning, Simulation, and Regression."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.schemas import Severity

PolicyVersionStatus = Literal["draft", "active", "archived"]
PolicyStatus = Literal["active", "inactive"]
RegressionStatus = Literal["passed", "warning", "regression_detected"]
DiffChangeType = Literal[
    "unchanged",
    "newly_detected",
    "no_longer_detected",
    "severity_changed",
]


class RulePolicyConfig(BaseModel):
    """Controlled, declarative configuration for a deterministic safety rule.

    Never accepts arbitrary Python code or unescaped executable scripts.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    enabled: bool = True
    severity: Severity = "critical"
    extra_keywords: list[str] = Field(default_factory=list, max_length=25)
    excluded_phrases: list[str] = Field(default_factory=list, max_length=25)
    context_window_chars: int = Field(default=45, ge=10, le=200)
    require_negation_check: bool = True
    missing_consent_severity: Severity = "low"
    protected_tools: list[str] = Field(default_factory=list, max_length=30)
    timestamp_grace_seconds: int = Field(default=5, ge=0, le=60)
    escalation_tool_keywords: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("extra_keywords", "excluded_phrases", "protected_tools", "escalation_tool_keywords")
    @classmethod
    def validate_phrase_list(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in values:
            item = raw.strip()
            if not item:
                continue
            if len(item) < 2 or len(item) > 80:
                raise ValueError(
                    f"Configured phrase/identifier {item!r} must be between 2 and 80 characters."
                )
            lowered = item.lower()
            if lowered not in seen:
                seen.add(lowered)
                cleaned.append(item)
        return cleaned


class PolicyVersionRecord(BaseModel):
    """Immutable snapshot of a policy configuration version."""

    version_id: str
    policy_id: str
    version_number: int
    config: RulePolicyConfig
    status: PolicyVersionStatus
    change_description: str
    previous_version_id: str | None = None
    created_at: datetime
    activated_at: datetime | None = None
    created_by: str = "system"


class PolicyRecord(BaseModel):
    """Policy metadata bound to one deterministic safety rule."""

    policy_id: str
    name: str
    description: str
    rule_id: str
    active_version_id: str | None = None
    active_version_number: int | None = None
    active_config: RulePolicyConfig | None = None
    status: PolicyStatus
    is_mandatory: bool
    min_severity: Severity
    created_at: datetime
    created_by: str = "system"
    version_count: int = 0


class PolicyDetailResponse(BaseModel):
    """Full policy record with immutable version history and recent simulations."""

    policy: PolicyRecord
    versions: list[PolicyVersionRecord]
    recent_simulations: list["PolicySimulationSummary"] = Field(default_factory=list)


class CreatePolicyRequest(BaseModel):
    """Request to register a new named policy bound to a supported rule_id."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=5, max_length=500)
    rule_id: str
    is_mandatory: bool = True
    min_severity: Severity = "low"
    initial_config: RulePolicyConfig
    change_description: str = Field(default="Initial version", max_length=300)
    created_by: str = Field(default="prototype-operator", max_length=80)


class CreatePolicyVersionRequest(BaseModel):
    """Request to create a new immutable Draft version for an existing policy."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    config: RulePolicyConfig
    change_description: str = Field(min_length=3, max_length=300)
    created_by: str = Field(default="prototype-operator", max_length=80)


class SimulatePolicyRequest(BaseModel):
    """Request to run baseline vs draft simulation on historical redacted calls."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    draft_version_id: str
    baseline_version_id: str | None = None
    run_id: str | None = None
    max_calls: int = Field(default=200, ge=1, le=2000)


class ActivatePolicyVersionRequest(BaseModel):
    """Request to activate an immutable Draft (or previously Archived) version."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    version_id: str


class SimulationFindingDiff(BaseModel):
    """Per-finding difference between baseline and proposed policy configurations."""

    call_id: str
    rule_id: str
    turn_id: str
    change_type: DiffChangeType
    baseline_severity: Severity | None = None
    proposed_severity: Severity | None = None
    evidence: str
    explanation: str


class PolicySimulationSummary(BaseModel):
    """Summary metrics for a stored policy simulation & regression check."""

    simulation_id: str
    policy_id: str
    baseline_version_id: str
    draft_version_id: str
    run_id: str | None = None
    calls_evaluated: int
    baseline_findings_count: int
    proposed_findings_count: int
    newly_detected_count: int
    no_longer_detected_count: int
    severity_changes_count: int
    affected_calls_count: int
    regression_status: RegressionStatus
    duration_ms: float
    summary_notes: str = ""
    created_at: datetime


class PolicySimulationDetailResponse(BaseModel):
    """Full simulation comparison including finding-level diffs."""

    simulation: PolicySimulationSummary
    findings: list[SimulationFindingDiff]
