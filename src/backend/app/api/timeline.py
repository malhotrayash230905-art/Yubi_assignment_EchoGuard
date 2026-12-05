"""REST API endpoints for Conversation Replay & Investigation Timeline."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import get_timeline_service
from app.models.timeline import (
    CallTimelineResponse,
    FindingContextResponse,
    TimelineEvent,
    TimelineEventType,
)
from app.services.timeline_service import TimelineService

router = APIRouter(prefix="/calls", tags=["Conversation Replay"])


@router.get("/{call_id}/timeline", response_model=CallTimelineResponse)
def get_call_timeline(
    call_id: str,
    run_id: str | None = Query(default=None),
    event_type: TimelineEventType | None = Query(default=None),
    service: TimelineService = Depends(get_timeline_service),
) -> CallTimelineResponse:
    timeline = service.get_call_timeline(
        call_id=call_id, run_id=run_id, event_type=event_type
    )
    if timeline is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Call '{call_id}' not found.",
        )
    return timeline


@router.get("/{call_id}/timeline/{event_id}", response_model=TimelineEvent)
def get_call_timeline_event(
    call_id: str,
    event_id: str,
    run_id: str | None = Query(default=None),
    service: TimelineService = Depends(get_timeline_service),
) -> TimelineEvent:
    ev = service.get_timeline_event(call_id=call_id, event_id=event_id, run_id=run_id)
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Timeline event '{event_id}' for call '{call_id}' not found.",
        )
    return ev


@router.get(
    "/{call_id}/findings/{finding_id}/context",
    response_model=FindingContextResponse,
)
def get_finding_context(
    call_id: str,
    finding_id: int,
    run_id: str | None = Query(default=None),
    window: int = Query(default=2, ge=1, le=5),
    service: TimelineService = Depends(get_timeline_service),
) -> FindingContextResponse:
    ctx = service.get_finding_context(
        call_id=call_id, finding_id=finding_id, run_id=run_id, window=window
    )
    if ctx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Finding '{finding_id}' on call '{call_id}' not found.",
        )
    return ctx
