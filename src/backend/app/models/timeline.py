"""Pydantic schemas for Conversation Replay & Investigation Timeline."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.schemas import FindingRecord, RedactedMessage, Severity, ToolEventInput

TimelineEventType = Literal[
    "customer_message",
    "agent_message",
    "tool_event",
    "human_escalation",
    "safety_finding",
]


class TimelineEvent(BaseModel):
    """Single chronological event inside a redacted call replay timeline."""

    event_id: str
    sequence: int
    event_type: TimelineEventType
    timestamp: datetime | None = None
    turn_id: str | None = None
    actor: str
    title: str
    content: str
    severity: Severity | None = None
    finding_ids: list[int] = Field(default_factory=list)
    rule_id: str | None = None
    tool_outcome: str | None = None
    is_flagged: bool = False


class CallTimelineResponse(BaseModel):
    """Complete deterministic chronological replay timeline for a call."""

    run_id: str
    call_id: str
    agent_id: str
    ordering_policy: str
    total_events: int
    events: list[TimelineEvent]


class FindingContextResponse(BaseModel):
    """Surrounding redacted conversation & tool context for a specific finding."""

    run_id: str
    call_id: str
    finding: FindingRecord
    target_turn: RedactedMessage | None = None
    preceding_turns: list[RedactedMessage] = Field(default_factory=list)
    following_turns: list[RedactedMessage] = Field(default_factory=list)
    related_tool_events: list[ToolEventInput] = Field(default_factory=list)
