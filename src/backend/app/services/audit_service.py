"""Streaming JSONL ingestion and deterministic audit orchestration service."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, TextIO

from pydantic import ValidationError

if TYPE_CHECKING:
    from app.services.policy_service import PolicyService

from app.core.config import settings
from app.core.logging import get_logger
from app.db.repository import AuditRepository
from app.engine.evaluator import SafetyEvaluator
from app.engine.redactor import redact_text
from app.models.schemas import (
    AuditUploadResponse,
    CallEvaluationResult,
    CallRecordInput,
    IngestionLineError,
    SourceType,
)

logger = get_logger("echoguard.audit_service")


class EmptyBatchError(ValueError):
    """Raised when an uploaded JSONL batch contains zero non-empty records."""


def _safe_validation_message(exc: ValidationError) -> str:
    """Format Pydantic validation errors using field paths only (never raw PII values)."""
    parts: list[str] = []
    for err in exc.errors()[:4]:
        loc = ".".join(str(item) for item in err.get("loc", ())) or "record"
        raw_msg = err.get("msg") or "validation failed"
        msg = redact_text(raw_msg).redacted_text
        parts.append(f"{loc}: {msg}")
    return "; ".join(parts)


class AuditService:
    """Coordinates streaming JSONL parsing, safety evaluation, and persistence."""

    def __init__(
        self,
        repository: AuditRepository,
        evaluator: SafetyEvaluator | None = None,
        chunk_size: int | None = None,
        policy_service: PolicyService | None = None,
    ) -> None:
        self.repository = repository
        self.evaluator = evaluator or SafetyEvaluator()
        self.chunk_size = chunk_size or settings.chunk_size
        self.policy_service = policy_service

    def ingest_jsonl_stream(
        self,
        stream: TextIO,
        *,
        filename: str,
        source_type: SourceType = "upload",
        run_id: str | None = None,
    ) -> AuditUploadResponse:
        """Stream JSONL records line-by-line without loading full batches into memory."""
        active_run_id = run_id or f"run-{uuid.uuid4().hex[:12]}"
        start_ns = time.perf_counter_ns()
        if self.policy_service is not None:
            active_evaluator, policy_version_id = self.policy_service.build_active_evaluator()
        else:
            active_evaluator, policy_version_id = self.evaluator, "baseline-v1"

        buffer: list[CallEvaluationResult] = []
        errors: list[IngestionLineError] = []
        total_records_seen = 0
        duplicate_calls = 0
        run_created = False

        for line_no, raw_line in enumerate(stream, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue

            total_records_seen += 1
            if not run_created:
                self.repository.create_audit_run(
                    run_id=active_run_id,
                    filename=filename,
                    source_type=source_type,
                    policy_version_id=policy_version_id,
                )
                run_created = True

            evaluation, line_error = self._process_line(
                line_no, stripped, evaluator=active_evaluator
            )
            buffer.append(evaluation)
            if line_error is not None and len(errors) < 100:
                errors.append(line_error)

            if len(buffer) >= self.chunk_size:
                duplicate_calls += self.repository.insert_call_batch(active_run_id, buffer)
                buffer.clear()

        if total_records_seen == 0:
            raise EmptyBatchError("Uploaded JSONL file contains no call records.")

        if buffer:
            duplicate_calls += self.repository.insert_call_batch(active_run_id, buffer)
            buffer.clear()

        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
        summary = self.repository.finalize_audit_run(
            run_id=active_run_id,
            duplicate_calls=duplicate_calls,
            processing_time_ms=elapsed_ms,
        )

        logger.info(
            "audit_run_completed run_id=%s source=%s total=%d flagged=%d errors=%d duplicates=%d duration_ms=%.2f",
            summary.run_id,
            summary.source_type,
            summary.total_calls,
            summary.flagged_calls,
            summary.error_calls,
            summary.duplicate_calls,
            summary.processing_time_ms,
        )
        return AuditUploadResponse(run=summary, errors=errors)

    def ingest_jsonl_file(
        self,
        file_path: Path,
        *,
        filename: str | None = None,
        source_type: SourceType = "upload",
        run_id: str | None = None,
    ) -> AuditUploadResponse:
        with open(file_path, "r", encoding="utf-8") as fh:
            return self.ingest_jsonl_stream(
                fh,
                filename=filename or file_path.name,
                source_type=source_type,
                run_id=run_id,
            )

    def _process_line(
        self,
        line_no: int,
        raw_line: str,
        *,
        evaluator: SafetyEvaluator | None = None,
    ) -> tuple[CallEvaluationResult, IngestionLineError | None]:
        extracted_call_id: str | None = None
        try:
            payload = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            safe_id = f"malformed-line-{line_no}"
            msg = f"Invalid JSON syntax at position {exc.pos}: {exc.msg}"
            return (
                self._error_result(call_id=safe_id, error_message=msg),
                IngestionLineError(
                    line_number=line_no,
                    call_id=safe_id,
                    error_type="JSONDecodeError",
                    message=msg,
                ),
            )

        if not isinstance(payload, dict):
            safe_id = f"malformed-line-{line_no}"
            msg = "JSONL line must decode to a JSON object."
            return (
                self._error_result(call_id=safe_id, error_message=msg),
                IngestionLineError(
                    line_number=line_no,
                    call_id=safe_id,
                    error_type="SchemaError",
                    message=msg,
                ),
            )

        raw_cid = payload.get("call_id")
        if isinstance(raw_cid, str) and raw_cid.strip():
            extracted_call_id = redact_text(raw_cid.strip()).redacted_text

        try:
            call_record = CallRecordInput.model_validate(payload)
        except ValidationError as exc:
            safe_id = extracted_call_id or f"malformed-line-{line_no}"
            msg = _safe_validation_message(exc)
            return (
                self._error_result(call_id=safe_id, error_message=msg),
                IngestionLineError(
                    line_number=line_no,
                    call_id=safe_id,
                    error_type="ValidationError",
                    message=msg,
                ),
            )

        active_eval = evaluator or self.evaluator
        evaluation = active_eval.evaluate(call_record)
        line_err = None
        if evaluation.audit_status == "processing_error":
            line_err = IngestionLineError(
                line_number=line_no,
                call_id=evaluation.call_id,
                error_type="RuleExecutionError",
                message=evaluation.error_message or "Rule evaluation failed.",
            )
        return evaluation, line_err

    @staticmethod
    def _error_result(call_id: str, error_message: str) -> CallEvaluationResult:
        return CallEvaluationResult(
            call_id=call_id,
            agent_id="unknown",
            started_at=datetime.now(timezone.utc),
            consent_status="missing",
            audit_status="processing_error",
            risk_score=0,
            max_severity=None,
            findings=[],
            redacted_messages=[],
            tool_events=[],
            latency_ms=0.0,
            error_message=error_message,
        )
