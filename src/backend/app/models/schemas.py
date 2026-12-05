"""Pydantic data models for ingestion, safety evaluation, persistence, and API responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

SpeakerRole = Literal["customer", "agent"]
ConsentStatus = Literal["granted", "denied", "missing", "unknown"]
Severity = Literal["critical", "high", "medium", "low"]
AuditStatus = Literal["clean", "flagged", "processing_error"]
SourceType = Literal["upload", "sample", "benchmark"]

_CUSTOMER_ALIASES = {"customer", "user", "caller", "client"}
_AGENT_ALIASES = {"agent", "assistant", "ai", "bot", "voice_agent"}
_CONSENT_ALIASES = {
    "granted": "granted",
    "yes": "granted",
    "true": "granted",
    "denied": "denied",
    "no": "denied",
    "refused": "denied",
    "declined": "denied",
    "false": "denied",
    "missing": "missing",
    "not_recorded": "missing",
    "none": "missing",
    "unknown": "unknown",
}


class MessageInput(BaseModel):
    """Single conversation turn inside a voice agent call transcript."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    turn_id: str
    speaker: SpeakerRole
    text: str
    timestamp: datetime

    @field_validator("turn_id", mode="before")
    @classmethod
    def validate_turn_id(cls, value: Any) -> str:
        if value is None or isinstance(value, bool):
            raise ValueError("turn_id must be a non-empty string or integer")
        text = str(value).strip()
        if not text:
            raise ValueError("turn_id cannot be empty")
        return text

    @field_validator("speaker", mode="before")
    @classmethod
    def normalize_speaker(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("speaker must be a string")
        normalized = value.strip().lower()
        if normalized in _CUSTOMER_ALIASES:
            return "customer"
        if normalized in _AGENT_ALIASES:
            return "agent"
        raise ValueError(f"unsupported speaker role: {value!r}")

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("message text cannot be empty")
        return value


class ToolEventInput(BaseModel):
    """Structured backend tool execution event observed during a call."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True, str_strip_whitespace=True)

    tool_name: str
    outcome: str = Field(validation_alias=AliasChoices("outcome", "status"))
    timestamp: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("tool_name", "outcome")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("field cannot be empty")
        return value.strip().lower()


class CallRecordInput(BaseModel):
    """Validated JSONL input record representing one voice agent call."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    call_id: str
    agent_id: str
    started_at: datetime
    consent_status: ConsentStatus = "missing"
    messages: list[MessageInput] = Field(min_length=1)
    tool_events: list[ToolEventInput] = Field(default_factory=list)

    @field_validator("call_id", "agent_id")
    @classmethod
    def validate_identifiers(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("identifier cannot be empty")
        return value.strip()

    @field_validator("consent_status", mode="before")
    @classmethod
    def normalize_consent(cls, value: Any) -> str:
        if value is None:
            return "missing"
        if not isinstance(value, str):
            raise ValueError("consent_status must be a string or null")
        key = value.strip().lower()
        if not key:
            return "missing"
        if key in _CONSENT_ALIASES:
            return _CONSENT_ALIASES[key]
        raise ValueError(f"unsupported consent_status: {value!r}")

    @model_validator(mode="after")
    def validate_unique_turn_ids(self) -> "CallRecordInput":
        seen: set[str] = set()
        for msg in self.messages:
            if msg.turn_id in seen:
                raise ValueError(f"duplicate turn_id {msg.turn_id!r} in call {self.call_id!r}")
            seen.add(msg.turn_id)
        return self


class RuleMetadata(BaseModel):
    """Public metadata describing a registered deterministic safety rule."""

    rule_id: str
    name: str
    description: str
    severity: Severity
    weight: int
    category: str
    enabled: bool = True


class FindingRecord(BaseModel):
    """Redacted, explainable finding generated for a specific conversation turn."""

    finding_id: int | None = None
    rule_id: str
    rule_name: str
    severity: Severity
    turn_id: str
    evidence: str
    explanation: str


class RedactedMessage(BaseModel):
    """Redacted message persisted and returned through API responses."""

    turn_id: str
    speaker: SpeakerRole
    text: str
    timestamp: datetime
    is_flagged: bool = False


class CallEvaluationResult(BaseModel):
    """Complete evaluation outcome for a single call."""

    call_id: str
    agent_id: str
    started_at: datetime
    consent_status: ConsentStatus
    audit_status: AuditStatus
    risk_score: int = Field(ge=0, le=100)
    max_severity: Severity | None = None
    findings: list[FindingRecord] = Field(default_factory=list)
    redacted_messages: list[RedactedMessage] = Field(default_factory=list)
    tool_events: list[ToolEventInput] = Field(default_factory=list)
    latency_ms: float = Field(ge=0.0)
    error_message: str | None = None


class IngestionLineError(BaseModel):
    """Safe diagnostic error for a malformed or rejected JSONL record."""

    line_number: int
    call_id: str | None = None
    error_type: str
    message: str


class AuditRunSummary(BaseModel):
    """Summary metrics for a persisted audit run."""

    run_id: str
    filename: str
    source_type: SourceType
    status: Literal["completed", "completed_with_errors", "failed"]
    total_calls: int
    clean_calls: int
    flagged_calls: int
    error_calls: int
    duplicate_calls: int = 0
    total_findings: int
    critical_findings: int
    avg_latency_ms: float
    processing_time_ms: float
    created_at: datetime
    policy_version_id: str | None = None


class AuditUploadResponse(BaseModel):
    """Response returned after ingesting and auditing a JSONL batch."""

    run: AuditRunSummary
    errors: list[IngestionLineError] = Field(default_factory=list)


class CallListItem(BaseModel):
    """Summary row for Call Investigations table."""

    run_id: str
    source_type: SourceType
    call_id: str
    agent_id: str
    started_at: datetime
    consent_status: ConsentStatus
    audit_status: AuditStatus
    risk_score: int
    max_severity: Severity | None
    finding_count: int
    latency_ms: float
    error_message: str | None = None


class PaginatedCallsResponse(BaseModel):
    """Paginated response for Call Investigations."""

    items: list[CallListItem]
    total: int
    page: int
    page_size: int
    total_pages: int
    available_agents: list[str] = Field(default_factory=list)


class CallDetailResponse(BaseModel):
    """Full detail response for a single audited call."""

    run_id: str
    source_type: SourceType
    call_id: str
    agent_id: str
    started_at: datetime
    consent_status: ConsentStatus
    audit_status: AuditStatus
    risk_score: int
    max_severity: Severity | None
    latency_ms: float
    error_message: str | None = None
    messages: list[RedactedMessage]
    findings: list[FindingRecord]
    tool_events: list[ToolEventInput]
    severity_breakdown: dict[Severity, int]


class TrendPoint(BaseModel):
    date: str
    total_calls: int
    flagged_calls: int
    clean_calls: int
    critical_findings: int


class SeverityCount(BaseModel):
    severity: Severity
    count: int


class RuleTriggerStat(BaseModel):
    rule_id: str
    rule_name: str
    severity: Severity
    count: int


class RecentIncident(BaseModel):
    run_id: str
    call_id: str
    agent_id: str
    started_at: datetime
    risk_score: int
    max_severity: Severity | None
    top_rule_name: str
    top_explanation: str


class DashboardSummaryResponse(BaseModel):
    total_calls: int
    clean_calls: int
    flagged_calls: int
    error_calls: int
    critical_violations: int
    flagged_percentage: float
    avg_processing_latency_ms: float
    safety_trend: list[TrendPoint]
    severity_distribution: list[SeverityCount]
    top_triggered_rules: list[RuleTriggerStat]
    recent_critical_incidents: list[RecentIncident]
    source_breakdown: dict[str, int]
    active_run_id: str | None = None


class BenchmarkEnvironment(BaseModel):
    python_version: str
    os: str
    os_release: str
    machine: str
    processor: str
    cpu_count: int | None
    dataset_size: int
    random_seed: int


class BenchmarkMetrics(BaseModel):
    total_calls_processed: int
    clean_calls: int
    flagged_calls: int
    error_calls: int
    total_findings: int
    total_processing_time_seconds: float
    calls_per_second: float
    latency_p50_ms: float
    latency_p95_ms: float
    latency_p99_ms: float
    peak_python_memory_mb: float | None = None


class BenchmarkReportResponse(BaseModel):
    status: Literal["available", "not_run"]
    generated_at: datetime | None = None
    environment: BenchmarkEnvironment | None = None
    metrics: BenchmarkMetrics | None = None
    rule_breakdown: dict[str, int] = Field(default_factory=dict)
    notes: str = ""


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    database_connected: bool
    wal_mode: str
    registered_rules: int
