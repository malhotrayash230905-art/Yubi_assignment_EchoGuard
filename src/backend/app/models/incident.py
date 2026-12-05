"""Pydantic schemas for Human Review & Incident Management."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.schemas import Severity

IncidentStatus = Literal[
    "pending_review",
    "under_investigation",
    "confirmed_violation",
    "false_positive",
    "resolved",
]


class IncidentRecord(BaseModel):
    incident_id: str
    run_id: str
    call_id: str
    finding_id: int
    rule_id: str
    rule_name: str
    severity: Severity
    turn_id: str
    evidence: str
    status: IncidentStatus
    assigned_reviewer: str | None = None
    resolution_summary: str | None = None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


class CreateIncidentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: int
    assigned_reviewer: str | None = Field(default=None, max_length=80)


class AssignIncidentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    reviewer_label: str = Field(min_length=2, max_length=80)
    note: str | None = Field(default=None, max_length=600)


class IncidentSummaryCounts(BaseModel):
    total: int
    pending_review: int
    under_investigation: int
    confirmed_violation: int
    false_positive: int
    resolved: int


class PaginatedIncidentsResponse(BaseModel):
    items: list[IncidentRecord]
    counts: IncidentSummaryCounts
    total: int
    page: int
    page_size: int
    total_pages: int
    auth_mode_notice: str = (
        "Prototype mode: reviewer labels are unauthenticated operator identifiers."
    )
