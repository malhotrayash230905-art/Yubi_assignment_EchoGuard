"""FastAPI dependency container wired via app.state for clean testing and DI."""

from __future__ import annotations

from fastapi import Request

from app.db.database import DatabaseManager
from app.db.repository import AuditRepository
from app.engine.registry import RuleRegistry
from app.services.audit_service import AuditService
from app.services.benchmark_service import BenchmarkService
from app.services.incident_service import IncidentService
from app.services.intelligence_service import IntelligenceService
from app.services.policy_service import PolicyService
from app.services.redteam_service import RedTeamService
from app.services.timeline_service import TimelineService


def get_db(request: Request) -> DatabaseManager:
    return request.app.state.db


def get_repository(request: Request) -> AuditRepository:
    return request.app.state.repository


def get_rule_registry(request: Request) -> RuleRegistry:
    return request.app.state.rule_registry


def get_audit_service(request: Request) -> AuditService:
    return request.app.state.audit_service


def get_benchmark_service(request: Request) -> BenchmarkService:
    return request.app.state.benchmark_service


def get_policy_service(request: Request) -> PolicyService:
    return request.app.state.policy_service


def get_redteam_service(request: Request) -> RedTeamService:
    return request.app.state.redteam_service


def get_timeline_service(request: Request) -> TimelineService:
    return request.app.state.timeline_service


def get_incident_service(request: Request) -> IncidentService:
    return request.app.state.incident_service


def get_intelligence_service(request: Request) -> IntelligenceService:
    return request.app.state.intelligence_service
