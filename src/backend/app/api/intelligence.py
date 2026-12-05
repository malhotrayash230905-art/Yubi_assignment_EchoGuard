"""REST API endpoints for Cross-Call Intelligence & Systemic Risk Detection."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_intelligence_service
from app.models.intelligence import (
    IntelligenceAnomaliesResponse,
    IntelligenceOverviewResponse,
    IntelligenceTrendsResponse,
    PaginatedAgentAnalyticsResponse,
    RuleAnalyticsItem,
)
from app.services.intelligence_service import IntelligenceService

router = APIRouter(prefix="/intelligence", tags=["Cross-Call Intelligence"])


@router.get("/overview", response_model=IntelligenceOverviewResponse)
def get_intelligence_overview(
    run_id: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    rule_id: str | None = Query(default=None),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> IntelligenceOverviewResponse:
    return service.get_overview(
        run_id=run_id,
        start_date=start_date,
        end_date=end_date,
        agent_id=agent_id,
        rule_id=rule_id,
    )


@router.get("/agents", response_model=PaginatedAgentAnalyticsResponse)
def get_agent_analytics(
    run_id: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    rule_id: str | None = Query(default=None),
    min_sample_size: int = Query(default=5, ge=1, le=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> PaginatedAgentAnalyticsResponse:
    return service.get_agents(
        run_id=run_id,
        start_date=start_date,
        end_date=end_date,
        rule_id=rule_id,
        min_sample_size=min_sample_size,
        page=page,
        page_size=page_size,
    )


@router.get("/rules", response_model=list[RuleAnalyticsItem])
def get_rule_analytics(
    run_id: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> list[RuleAnalyticsItem]:
    return service.get_rules(
        run_id=run_id,
        start_date=start_date,
        end_date=end_date,
        agent_id=agent_id,
    )


@router.get("/trends", response_model=IntelligenceTrendsResponse)
def get_intelligence_trends(
    run_id: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    rule_id: str | None = Query(default=None),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> IntelligenceTrendsResponse:
    return service.get_trends(
        run_id=run_id,
        start_date=start_date,
        end_date=end_date,
        agent_id=agent_id,
        rule_id=rule_id,
    )


@router.get("/anomalies", response_model=IntelligenceAnomaliesResponse)
def get_intelligence_anomalies(
    run_id: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    min_sample_size: int = Query(default=5, ge=1, le=100),
    flagged_rate_threshold: float = Query(default=35.0, ge=1.0, le=100.0),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> IntelligenceAnomaliesResponse:
    return service.get_anomalies(
        run_id=run_id,
        start_date=start_date,
        end_date=end_date,
        min_sample_size=min_sample_size,
        flagged_rate_threshold=flagged_rate_threshold,
    )
