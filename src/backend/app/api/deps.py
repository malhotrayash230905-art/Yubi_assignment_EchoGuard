"""FastAPI dependency container wired via app.state for clean testing and DI."""

from __future__ import annotations

from fastapi import Request

from app.db.database import DatabaseManager
from app.db.repository import AuditRepository
from app.engine.registry import RuleRegistry
from app.services.audit_service import AuditService
from app.services.benchmark_service import BenchmarkService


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
