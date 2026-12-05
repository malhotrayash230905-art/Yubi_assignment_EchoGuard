"""Versioned REST API endpoints (/api/v1) for EchoGuard."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.api.deps import (
    get_audit_service,
    get_benchmark_service,
    get_db,
    get_repository,
    get_rule_registry,
)
from app.core.config import settings
from app.db.database import DatabaseManager
from app.db.repository import AuditRepository
from app.engine.registry import RuleRegistry
from app.models.schemas import (
    AuditRunSummary,
    AuditStatus,
    AuditUploadResponse,
    BenchmarkReportResponse,
    CallDetailResponse,
    DashboardSummaryResponse,
    HealthResponse,
    PaginatedCallsResponse,
    RuleMetadata,
    Severity,
)
from app.services.audit_service import AuditService, EmptyBatchError
from app.services.benchmark_service import BenchmarkService

router = APIRouter()

_ALLOWED_EXTENSIONS = {".jsonl", ".ndjson"}
_UPLOAD_CHUNK_BYTES = 64 * 1024


@router.get("/health", response_model=HealthResponse, tags=["System"])
def get_health(
    db: DatabaseManager = Depends(get_db),
    registry: RuleRegistry = Depends(get_rule_registry),
) -> HealthResponse:
    connected, wal_mode = db.health_check()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        database_connected=connected,
        wal_mode=wal_mode,
        registered_rules=len(registry.enabled_rules()),
    )


@router.post(
    "/audits",
    response_model=AuditUploadResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Audits"],
)
async def upload_audit_batch(
    file: UploadFile = File(...),
    audit_service: AuditService = Depends(get_audit_service),
) -> AuditUploadResponse:
    filename = Path(file.filename or "upload.jsonl").name
    suffix = Path(filename).suffix.lower()
    if suffix not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Please upload a .jsonl or .ndjson transcript batch.",
        )

    tmp_path: Path | None = None
    total_bytes = 0
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".jsonl",
            prefix="echoguard_upload_",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            while True:
                chunk = await file.read(_UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > settings.max_upload_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail=f"Upload exceeds maximum allowed size of {settings.max_upload_bytes} bytes.",
                    )
                tmp_file.write(chunk)

        if total_bytes == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded JSONL file is empty.",
            )

        return audit_service.ingest_jsonl_file(
            tmp_path,
            filename=filename,
            source_type="upload",
        )
    except EmptyBatchError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must be UTF-8 encoded JSONL text.",
        ) from exc
    finally:
        await file.close()
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


@router.post(
    "/audits/sample",
    response_model=AuditUploadResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Audits"],
)
def run_synthetic_sample_audit(
    audit_service: AuditService = Depends(get_audit_service),
) -> AuditUploadResponse:
    sample_path = settings.sample_dataset_path
    if not sample_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bundled synthetic sample dataset was not found.",
        )
    return audit_service.ingest_jsonl_file(
        sample_path,
        filename=sample_path.name,
        source_type="sample",
    )


@router.get("/audits", response_model=list[AuditRunSummary], tags=["Audits"])
def list_audit_runs(
    limit: int = Query(default=50, ge=1, le=200),
    repo: AuditRepository = Depends(get_repository),
) -> list[AuditRunSummary]:
    return repo.list_audit_runs(limit=limit)


@router.get("/audits/{run_id}", response_model=AuditRunSummary, tags=["Audits"])
def get_audit_run(
    run_id: str,
    repo: AuditRepository = Depends(get_repository),
) -> AuditRunSummary:
    run = repo.get_audit_run(run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit run '{run_id}' not found.",
        )
    return run


@router.get("/audits/{run_id}/calls", response_model=PaginatedCallsResponse, tags=["Calls"])
def list_run_calls(
    run_id: str,
    search: str | None = Query(default=None),
    severity: Severity | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    audit_status: AuditStatus | None = Query(default=None),
    sort_by: str = Query(default="started_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    repo: AuditRepository = Depends(get_repository),
) -> PaginatedCallsResponse:
    if repo.get_audit_run(run_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit run '{run_id}' not found.",
        )
    return repo.list_calls(
        run_id=run_id,
        search=search,
        severity=severity,
        agent_id=agent_id,
        audit_status=audit_status,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.get("/calls", response_model=PaginatedCallsResponse, tags=["Calls"])
def list_all_calls(
    run_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    severity: Severity | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    audit_status: AuditStatus | None = Query(default=None),
    sort_by: str = Query(default="started_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    repo: AuditRepository = Depends(get_repository),
) -> PaginatedCallsResponse:
    return repo.list_calls(
        run_id=run_id,
        search=search,
        severity=severity,
        agent_id=agent_id,
        audit_status=audit_status,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.get("/calls/{call_id}", response_model=CallDetailResponse, tags=["Calls"])
def get_call_detail(
    call_id: str,
    run_id: str | None = Query(default=None),
    repo: AuditRepository = Depends(get_repository),
) -> CallDetailResponse:
    detail = repo.get_call_detail(call_id=call_id, run_id=run_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Call '{call_id}' not found.",
        )
    return detail


@router.get("/dashboard/summary", response_model=DashboardSummaryResponse, tags=["Dashboard"])
def get_dashboard_summary(
    run_id: str | None = Query(default=None),
    repo: AuditRepository = Depends(get_repository),
) -> DashboardSummaryResponse:
    if run_id is not None and repo.get_audit_run(run_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit run '{run_id}' not found.",
        )
    return repo.get_dashboard_summary(run_id=run_id)


@router.get("/rules", response_model=list[RuleMetadata], tags=["Policy"])
def list_rules(
    registry: RuleRegistry = Depends(get_rule_registry),
) -> list[RuleMetadata]:
    return registry.list_metadata()


@router.get("/system/benchmark", response_model=BenchmarkReportResponse, tags=["System"])
def get_system_benchmark(
    benchmark_service: BenchmarkService = Depends(get_benchmark_service),
) -> BenchmarkReportResponse:
    return benchmark_service.get_latest_report()
