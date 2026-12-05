"""Shared pytest fixtures for EchoGuard unit, integration, and invariant tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.database import DatabaseManager
from app.db.repository import AuditRepository
from app.engine.evaluator import SafetyEvaluator
from app.main import create_app
from app.services.audit_service import AuditService


@pytest.fixture()
def tmp_db(tmp_path: Path) -> DatabaseManager:
    return DatabaseManager(db_path=tmp_path / "test_echoguard.db")


@pytest.fixture()
def repo(tmp_db: DatabaseManager) -> AuditRepository:
    return AuditRepository(tmp_db)


@pytest.fixture()
def evaluator() -> SafetyEvaluator:
    return SafetyEvaluator()


@pytest.fixture()
def audit_service(repo: AuditRepository, evaluator: SafetyEvaluator) -> AuditService:
    return AuditService(repository=repo, evaluator=evaluator, chunk_size=10)


@pytest.fixture()
def api_client(tmp_path: Path):
    cfg = Settings(
        database_path=tmp_path / "api_test.db",
        sample_dataset_path=Path("data/sample_calls.jsonl"),
        benchmark_report_path=tmp_path / "missing_benchmark.json",
        frontend_dist_dir=tmp_path / "nonexistent_dist",
        seed_sample_on_startup=False,
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        yield client
