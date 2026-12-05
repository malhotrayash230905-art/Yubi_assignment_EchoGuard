"""REST API endpoints for Policy Playground, Versioning, and Simulation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_policy_service
from app.models.policy import (
    ActivatePolicyVersionRequest,
    CreatePolicyRequest,
    CreatePolicyVersionRequest,
    PolicyDetailResponse,
    PolicyRecord,
    PolicySimulationDetailResponse,
    PolicyVersionRecord,
    SimulatePolicyRequest,
)
from app.services.policy_service import PolicyService

router = APIRouter(prefix="/policies", tags=["Policies"])


@router.get("", response_model=list[PolicyRecord])
def list_policies(
    service: PolicyService = Depends(get_policy_service),
) -> list[PolicyRecord]:
    return service.list_policies()


@router.post("", response_model=PolicyRecord, status_code=status.HTTP_201_CREATED)
def create_policy(
    req: CreatePolicyRequest,
    service: PolicyService = Depends(get_policy_service),
) -> PolicyRecord:
    try:
        return service.create_policy(req)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/{policy_id}", response_model=PolicyDetailResponse)
def get_policy_detail(
    policy_id: str,
    service: PolicyService = Depends(get_policy_service),
) -> PolicyDetailResponse:
    detail = service.get_policy_detail(policy_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy '{policy_id}' not found.",
        )
    return detail


@router.get("/{policy_id}/versions", response_model=list[PolicyVersionRecord])
def list_policy_versions(
    policy_id: str,
    service: PolicyService = Depends(get_policy_service),
) -> list[PolicyVersionRecord]:
    versions = service.list_versions(policy_id)
    if versions is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy '{policy_id}' not found.",
        )
    return versions


@router.post(
    "/{policy_id}/versions",
    response_model=PolicyVersionRecord,
    status_code=status.HTTP_201_CREATED,
)
def create_policy_version(
    policy_id: str,
    req: CreatePolicyVersionRequest,
    service: PolicyService = Depends(get_policy_service),
) -> PolicyVersionRecord:
    try:
        return service.create_draft_version(policy_id, req)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{policy_id}/simulate", response_model=PolicySimulationDetailResponse)
def simulate_policy_version(
    policy_id: str,
    req: SimulatePolicyRequest,
    service: PolicyService = Depends(get_policy_service),
) -> PolicySimulationDetailResponse:
    try:
        return service.simulate_policy(policy_id, req)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{policy_id}/activate", response_model=PolicyRecord)
def activate_policy_version(
    policy_id: str,
    req: ActivatePolicyVersionRequest,
    service: PolicyService = Depends(get_policy_service),
) -> PolicyRecord:
    try:
        return service.activate_version(policy_id, req)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/simulations/{simulation_id}", response_model=PolicySimulationDetailResponse)
def get_simulation_detail(
    simulation_id: str,
    service: PolicyService = Depends(get_policy_service),
) -> PolicySimulationDetailResponse:
    detail = service.get_simulation_detail(simulation_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Simulation '{simulation_id}' not found.",
        )
    return detail
