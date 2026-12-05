"""FastAPI application factory, lifecycle seeding, and SPA static serving."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.incidents import router as incidents_router
from app.api.intelligence import router as intelligence_router
from app.api.policies import router as policies_router
from app.api.redteam import router as redteam_router
from app.api.routes import router as api_router
from app.api.timeline import router as timeline_router
from app.core.config import Settings, settings
from app.core.logging import get_logger
from app.db.database import DatabaseManager
from app.db.repository import AuditRepository
from app.engine.evaluator import SafetyEvaluator
from app.engine.registry import RuleRegistry
from app.services.audit_service import AuditService
from app.services.benchmark_service import BenchmarkService
from app.services.incident_service import IncidentService
from app.services.intelligence_service import IntelligenceService
from app.services.policy_service import PolicyService
from app.services.redteam_service import RedTeamService
from app.services.timeline_service import TimelineService

logger = get_logger("echoguard.app")


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    cfg = custom_settings or settings

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = DatabaseManager(
            db_path=cfg.database_path,
            busy_timeout_ms=cfg.sqlite_busy_timeout_ms,
        )
        repo = AuditRepository(db)
        registry = RuleRegistry()
        evaluator = SafetyEvaluator(registry)
        policy_service = PolicyService(db)
        redteam_service = RedTeamService(db, policy_service)
        timeline_service = TimelineService(repo)
        incident_service = IncidentService(db)
        intelligence_service = IntelligenceService(db)
        audit_service = AuditService(
            repository=repo,
            evaluator=evaluator,
            chunk_size=cfg.chunk_size,
            policy_service=policy_service,
        )
        benchmark_service = BenchmarkService(report_path=cfg.benchmark_report_path)

        app.state.db = db
        app.state.repository = repo
        app.state.rule_registry = registry
        app.state.evaluator = evaluator
        app.state.policy_service = policy_service
        app.state.redteam_service = redteam_service
        app.state.timeline_service = timeline_service
        app.state.incident_service = incident_service
        app.state.intelligence_service = intelligence_service
        app.state.audit_service = audit_service
        app.state.benchmark_service = benchmark_service

        if (
            cfg.seed_sample_on_startup
            and repo.count_audit_runs() == 0
            and cfg.sample_dataset_path.exists()
        ):
            logger.info("Seeding initial synthetic sample dataset from %s", cfg.sample_dataset_path.name)
            audit_service.ingest_jsonl_file(
                cfg.sample_dataset_path,
                filename=cfg.sample_dataset_path.name,
                source_type="sample",
                run_id="run-sample-initial",
            )

        incident_service.seed_initial_incidents()

        yield

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=cfg.api_prefix)
    app.include_router(policies_router, prefix=cfg.api_prefix)
    app.include_router(redteam_router, prefix=cfg.api_prefix)
    app.include_router(timeline_router, prefix=cfg.api_prefix)
    app.include_router(incidents_router, prefix=cfg.api_prefix)
    app.include_router(intelligence_router, prefix=cfg.api_prefix)

    dist_dir = Path(cfg.frontend_dist_dir)
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            candidate = dist_dir / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
