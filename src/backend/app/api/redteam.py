"""REST API endpoints for the Adversarial Red-Team Simulator."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import get_redteam_service
from app.models.redteam import (
    CreateCustomScenarioRequest,
    RedTeamRunDetailResponse,
    RedTeamRunSummary,
    RedTeamScenarioRecord,
    RedTeamScenarioResult,
    RunRedTeamRequest,
)
from app.services.redteam_service import RedTeamService

router = APIRouter(prefix="/redteam", tags=["Red-Team Simulator"])


@router.get("/scenarios", response_model=list[RedTeamScenarioRecord])
def list_scenarios(
    rule_id: str | None = Query(default=None),
    expected_classification: str | None = Query(default=None),
    service: RedTeamService = Depends(get_redteam_service),
) -> list[RedTeamScenarioRecord]:
    return service.list_scenarios(
        rule_id=rule_id,
        expected_classification=expected_classification,
    )


@router.post(
    "/scenarios",
    response_model=RedTeamScenarioRecord,
    status_code=status.HTTP_201_CREATED,
)
def create_custom_scenario(
    req: CreateCustomScenarioRequest,
    service: RedTeamService = Depends(get_redteam_service),
) -> RedTeamScenarioRecord:
    try:
        return service.create_custom_scenario(req)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/scenarios/{scenario_id}", response_model=RedTeamScenarioRecord)
def get_scenario(
    scenario_id: str,
    service: RedTeamService = Depends(get_redteam_service),
) -> RedTeamScenarioRecord:
    scenario = service.get_scenario(scenario_id)
    if scenario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scenario '{scenario_id}' not found.",
        )
    return scenario


@router.post(
    "/runs",
    response_model=RedTeamRunDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def run_redteam_suite(
    req: RunRedTeamRequest,
    service: RedTeamService = Depends(get_redteam_service),
) -> RedTeamRunDetailResponse:
    try:
        return service.execute_run(req)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/runs", response_model=list[RedTeamRunSummary])
def list_redteam_runs(
    limit: int = Query(default=25, ge=1, le=100),
    service: RedTeamService = Depends(get_redteam_service),
) -> list[RedTeamRunSummary]:
    return service.list_runs(limit=limit)


@router.get("/runs/{run_id}", response_model=RedTeamRunSummary)
def get_redteam_run(
    run_id: str,
    service: RedTeamService = Depends(get_redteam_service),
) -> RedTeamRunSummary:
    run = service.get_run(run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Red-Team run '{run_id}' not found.",
        )
    return run


@router.get("/runs/{run_id}/results", response_model=list[RedTeamScenarioResult])
def get_redteam_run_results(
    run_id: str,
    service: RedTeamService = Depends(get_redteam_service),
) -> list[RedTeamScenarioResult]:
    results = service.get_run_results(run_id)
    if results is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Red-Team run '{run_id}' not found.",
        )
    return results
