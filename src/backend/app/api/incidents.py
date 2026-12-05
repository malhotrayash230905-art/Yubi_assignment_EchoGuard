"""REST API endpoints for Human Review & Incident Management."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import get_incident_service
from app.models.incident import (
    AssignIncidentRequest,
    CreateIncidentRequest,
    IncidentRecord,
    IncidentStatus,
    PaginatedIncidentsResponse,
)
from app.models.review import (
    IncidentDetailResponse,
    IncidentReviewRecord,
    ResolveIncidentRequest,
    ReviewTransitionRequest,
)
from app.models.schemas import Severity
from app.services.incident_service import DuplicateIncidentError, IncidentService

router = APIRouter(prefix="/incidents", tags=["Incident Management"])


@router.get("", response_model=PaginatedIncidentsResponse)
def list_incidents(
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    severity: Severity | None = Query(default=None),
    rule_id: str | None = Query(default=None),
    run_id: str | None = Query(default=None),
    call_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    service: IncidentService = Depends(get_incident_service),
) -> PaginatedIncidentsResponse:
    return service.list_incidents(
        status=status_filter,
        severity=severity,
        rule_id=rule_id,
        run_id=run_id,
        call_id=call_id,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=IncidentRecord, status_code=status.HTTP_201_CREATED)
def create_incident(
    req: CreateIncidentRequest,
    service: IncidentService = Depends(get_incident_service),
) -> IncidentRecord:
    try:
        return service.create_incident(req)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DuplicateIncidentError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/{incident_id}", response_model=IncidentDetailResponse)
def get_incident_detail(
    incident_id: str,
    service: IncidentService = Depends(get_incident_service),
) -> IncidentDetailResponse:
    detail = service.get_incident_detail(incident_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found.",
        )
    return detail


@router.post("/{incident_id}/assign", response_model=IncidentDetailResponse)
def assign_incident(
    incident_id: str,
    req: AssignIncidentRequest,
    service: IncidentService = Depends(get_incident_service),
) -> IncidentDetailResponse:
    try:
        return service.assign_incident(incident_id, req)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{incident_id}/review", response_model=IncidentDetailResponse)
def review_incident(
    incident_id: str,
    req: ReviewTransitionRequest,
    service: IncidentService = Depends(get_incident_service),
) -> IncidentDetailResponse:
    try:
        return service.review_incident(incident_id, req)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/{incident_id}/history", response_model=list[IncidentReviewRecord])
def get_incident_history(
    incident_id: str,
    service: IncidentService = Depends(get_incident_service),
) -> list[IncidentReviewRecord]:
    history = service.get_history(incident_id)
    if history is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found.",
        )
    return history


@router.post("/{incident_id}/resolve", response_model=IncidentDetailResponse)
def resolve_incident(
    incident_id: str,
    req: ResolveIncidentRequest,
    service: IncidentService = Depends(get_incident_service),
) -> IncidentDetailResponse:
    try:
        return service.resolve_incident(incident_id, req)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
