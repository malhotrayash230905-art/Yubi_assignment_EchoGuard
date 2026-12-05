"""Pydantic schemas for human review transitions, audit history, and redacted notes."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.incident import IncidentRecord, IncidentStatus


class IncidentReviewRecord(BaseModel):
    review_id: str
    incident_id: str
    previous_status: IncidentStatus
    new_status: IncidentStatus
    reviewer_label: str
    review_note: str
    created_at: datetime


class ReviewNoteRecord(BaseModel):
    note_id: str
    incident_id: str
    author_label: str
    note_text: str
    created_at: datetime


class ReviewTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    new_status: IncidentStatus
    reviewer_label: str = Field(default="prototype-auditor", min_length=2, max_length=80)
    review_note: str = Field(min_length=3, max_length=800)


class ResolveIncidentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    reviewer_label: str = Field(default="prototype-auditor", min_length=2, max_length=80)
    resolution_summary: str = Field(min_length=3, max_length=800)


class IncidentDetailResponse(BaseModel):
    incident: IncidentRecord
    reviews: list[IncidentReviewRecord]
    notes: list[ReviewNoteRecord]
    allowed_next_statuses: list[IncidentStatus]
    auth_mode_notice: str = (
        "Prototype mode: reviewer labels are unauthenticated operator identifiers."
    )
