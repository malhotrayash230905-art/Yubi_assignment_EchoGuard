"""Business service for Human Review & Incident Management."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone

from app.db.database import DatabaseManager
from app.models.incident import (
    AssignIncidentRequest,
    CreateIncidentRequest,
    IncidentRecord,
    IncidentStatus,
    IncidentSummaryCounts,
    PaginatedIncidentsResponse,
)
from app.models.review import (
    IncidentDetailResponse,
    IncidentReviewRecord,
    ResolveIncidentRequest,
    ReviewNoteRecord,
    ReviewTransitionRequest,
)
from app.models.schemas import Severity
from app.services.review_service import (
    allowed_next_statuses,
    sanitize_review_text,
    validate_transition,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DuplicateIncidentError(ValueError):
    """Raised when attempting to create a second incident for the same finding_id."""


class IncidentService:
    """Manages immutable machine-finding incidents, review transitions, and audit logs."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def seed_initial_incidents(self, limit: int = 12) -> int:
        """Create initial pending_review incidents for critical/high findings if none exist."""
        now_iso = _utc_now()
        created = 0
        with self.db.transaction() as conn:
            cnt = conn.execute("SELECT COUNT(*) AS cnt FROM incidents").fetchone()
            if cnt is not None and int(cnt["cnt"]) > 0:
                return 0

            rows = conn.execute(
                """
                SELECT id, run_id, call_id, rule_id, rule_name, severity, turn_id, evidence
                FROM findings
                WHERE severity IN ('critical', 'high')
                ORDER BY CASE severity WHEN 'critical' THEN 2 ELSE 1 END DESC, id ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

            for row in rows:
                inc_id = f"inc-{uuid.uuid4().hex[:10]}"
                conn.execute(
                    """
                    INSERT OR IGNORE INTO incidents (
                        incident_id, run_id, call_id, finding_id, rule_id, rule_name,
                        severity, turn_id, evidence, status, assigned_reviewer,
                        resolution_summary, created_at, updated_at, resolved_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_review', NULL, NULL, ?, ?, NULL)
                    """,
                    (
                        inc_id,
                        row["run_id"],
                        row["call_id"],
                        int(row["id"]),
                        row["rule_id"],
                        row["rule_name"],
                        row["severity"],
                        row["turn_id"],
                        row["evidence"],
                        now_iso,
                        now_iso,
                    ),
                )
                created += 1
        return created

    def create_incident(self, req: CreateIncidentRequest) -> IncidentRecord:
        now_iso = _utc_now()
        inc_id = f"inc-{uuid.uuid4().hex[:10]}"
        reviewer = sanitize_review_text(req.assigned_reviewer) if req.assigned_reviewer else None

        with self.db.transaction() as conn:
            finding = conn.execute(
                """
                SELECT id, run_id, call_id, rule_id, rule_name, severity, turn_id, evidence
                FROM findings
                WHERE id = ?
                """,
                (req.finding_id,),
            ).fetchone()
            if finding is None:
                raise KeyError(f"Finding '{req.finding_id}' not found.")

            existing = conn.execute(
                "SELECT incident_id FROM incidents WHERE finding_id = ?",
                (req.finding_id,),
            ).fetchone()
            if existing is not None:
                raise DuplicateIncidentError(
                    f"Incident '{existing['incident_id']}' already exists for finding {req.finding_id}."
                )

            conn.execute(
                """
                INSERT INTO incidents (
                    incident_id, run_id, call_id, finding_id, rule_id, rule_name,
                    severity, turn_id, evidence, status, assigned_reviewer,
                    resolution_summary, created_at, updated_at, resolved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_review', ?, NULL, ?, ?, NULL)
                """,
                (
                    inc_id,
                    finding["run_id"],
                    finding["call_id"],
                    int(finding["id"]),
                    finding["rule_id"],
                    finding["rule_name"],
                    finding["severity"],
                    finding["turn_id"],
                    finding["evidence"],
                    reviewer,
                    now_iso,
                    now_iso,
                ),
            )

        detail = self.get_incident_detail(inc_id)
        assert detail is not None
        return detail.incident

    def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        severity: Severity | None = None,
        rule_id: str | None = None,
        run_id: str | None = None,
        call_id: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedIncidentsResponse:
        clauses: list[str] = []
        params: list[object] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if severity:
            clauses.append("severity = ?")
            params.append(severity)
        if rule_id:
            clauses.append("rule_id = ?")
            params.append(rule_id)
        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        if call_id:
            clauses.append("call_id = ?")
            params.append(call_id)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = self.db.connect()
        try:
            agg = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN status = 'pending_review' THEN 1 ELSE 0 END) AS pending_review,
                    SUM(CASE WHEN status = 'under_investigation' THEN 1 ELSE 0 END) AS under_investigation,
                    SUM(CASE WHEN status = 'confirmed_violation' THEN 1 ELSE 0 END) AS confirmed_violation,
                    SUM(CASE WHEN status = 'false_positive' THEN 1 ELSE 0 END) AS false_positive,
                    SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) AS resolved
                FROM incidents
                """
            ).fetchone()

            total_row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM incidents {where}", params
            ).fetchone()
            total = int(total_row["cnt"] or 0)
            total_pages = max(1, (total + page_size - 1) // page_size)
            safe_page = min(max(1, page), total_pages)
            offset = (safe_page - 1) * page_size

            rows = conn.execute(
                f"""
                SELECT * FROM incidents
                {where}
                ORDER BY
                    CASE status
                        WHEN 'pending_review' THEN 1
                        WHEN 'under_investigation' THEN 2
                        WHEN 'confirmed_violation' THEN 3
                        WHEN 'false_positive' THEN 4
                        ELSE 5 END ASC,
                    CASE severity
                        WHEN 'critical' THEN 4
                        WHEN 'high' THEN 3
                        WHEN 'medium' THEN 2
                        ELSE 1 END DESC,
                    updated_at DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()

            return PaginatedIncidentsResponse(
                items=[self._row_to_incident(r) for r in rows],
                counts=IncidentSummaryCounts(
                    total=int(agg["total"] or 0),
                    pending_review=int(agg["pending_review"] or 0),
                    under_investigation=int(agg["under_investigation"] or 0),
                    confirmed_violation=int(agg["confirmed_violation"] or 0),
                    false_positive=int(agg["false_positive"] or 0),
                    resolved=int(agg["resolved"] or 0),
                ),
                total=total,
                page=safe_page,
                page_size=page_size,
                total_pages=total_pages,
            )
        finally:
            conn.close()

    def get_incident_detail(self, incident_id: str) -> IncidentDetailResponse | None:
        conn = self.db.connect()
        try:
            row = conn.execute(
                "SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)
            ).fetchone()
            if row is None:
                return None

            rev_rows = conn.execute(
                "SELECT * FROM incident_reviews WHERE incident_id = ? ORDER BY created_at DESC",
                (incident_id,),
            ).fetchall()
            note_rows = conn.execute(
                "SELECT * FROM review_notes WHERE incident_id = ? ORDER BY created_at DESC",
                (incident_id,),
            ).fetchall()

            inc = self._row_to_incident(row)
            return IncidentDetailResponse(
                incident=inc,
                reviews=[self._row_to_review(r) for r in rev_rows],
                notes=[self._row_to_note(n) for n in note_rows],
                allowed_next_statuses=allowed_next_statuses(inc.status),
            )
        finally:
            conn.close()

    def assign_incident(
        self, incident_id: str, req: AssignIncidentRequest
    ) -> IncidentDetailResponse:
        now_iso = _utc_now()
        reviewer = sanitize_review_text(req.reviewer_label)
        safe_note = sanitize_review_text(req.note) if req.note else None

        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Incident '{incident_id}' not found.")

            current_status: IncidentStatus = row["status"]
            next_status: IncidentStatus = (
                "under_investigation"
                if current_status == "pending_review"
                else current_status
            )

            conn.execute(
                """
                UPDATE incidents
                SET assigned_reviewer = ?, status = ?, updated_at = ?
                WHERE incident_id = ?
                """,
                (reviewer, next_status, now_iso, incident_id),
            )

            if next_status != current_status:
                conn.execute(
                    """
                    INSERT INTO incident_reviews (
                        review_id, incident_id, previous_status, new_status,
                        reviewer_label, review_note, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"rev-{uuid.uuid4().hex[:10]}",
                        incident_id,
                        current_status,
                        next_status,
                        reviewer,
                        safe_note or f"Assigned to {reviewer} for investigation.",
                        now_iso,
                    ),
                )
            elif safe_note:
                conn.execute(
                    """
                    INSERT INTO review_notes (
                        note_id, incident_id, author_label, note_text, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        f"note-{uuid.uuid4().hex[:10]}",
                        incident_id,
                        reviewer,
                        safe_note,
                        now_iso,
                    ),
                )

        detail = self.get_incident_detail(incident_id)
        assert detail is not None
        return detail

    def review_incident(
        self, incident_id: str, req: ReviewTransitionRequest
    ) -> IncidentDetailResponse:
        now_iso = _utc_now()
        safe_note = sanitize_review_text(req.review_note)
        safe_reviewer = sanitize_review_text(req.reviewer_label)

        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Incident '{incident_id}' not found.")

            current_status: IncidentStatus = row["status"]
            validate_transition(current_status, req.new_status)

            resolved_at = now_iso if req.new_status == "resolved" else None
            conn.execute(
                """
                UPDATE incidents
                SET status = ?,
                    assigned_reviewer = COALESCE(assigned_reviewer, ?),
                    updated_at = ?,
                    resolved_at = COALESCE(?, resolved_at)
                WHERE incident_id = ?
                """,
                (
                    req.new_status,
                    safe_reviewer,
                    now_iso,
                    resolved_at,
                    incident_id,
                ),
            )
            conn.execute(
                """
                INSERT INTO incident_reviews (
                    review_id, incident_id, previous_status, new_status,
                    reviewer_label, review_note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"rev-{uuid.uuid4().hex[:10]}",
                    incident_id,
                    current_status,
                    req.new_status,
                    safe_reviewer,
                    safe_note,
                    now_iso,
                ),
            )
            conn.execute(
                """
                INSERT INTO review_notes (
                    note_id, incident_id, author_label, note_text, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    f"note-{uuid.uuid4().hex[:10]}",
                    incident_id,
                    safe_reviewer,
                    safe_note,
                    now_iso,
                ),
            )

        detail = self.get_incident_detail(incident_id)
        assert detail is not None
        return detail

    def resolve_incident(
        self, incident_id: str, req: ResolveIncidentRequest
    ) -> IncidentDetailResponse:
        now_iso = _utc_now()
        safe_summary = sanitize_review_text(req.resolution_summary)
        safe_reviewer = sanitize_review_text(req.reviewer_label)

        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Incident '{incident_id}' not found.")

            current_status: IncidentStatus = row["status"]
            validate_transition(current_status, "resolved")

            conn.execute(
                """
                UPDATE incidents
                SET status = 'resolved',
                    resolution_summary = ?,
                    updated_at = ?,
                    resolved_at = ?
                WHERE incident_id = ?
                """,
                (safe_summary, now_iso, now_iso, incident_id),
            )
            conn.execute(
                """
                INSERT INTO incident_reviews (
                    review_id, incident_id, previous_status, new_status,
                    reviewer_label, review_note, created_at
                ) VALUES (?, ?, ?, 'resolved', ?, ?, ?)
                """,
                (
                    f"rev-{uuid.uuid4().hex[:10]}",
                    incident_id,
                    current_status,
                    safe_reviewer,
                    safe_summary,
                    now_iso,
                ),
            )

        detail = self.get_incident_detail(incident_id)
        assert detail is not None
        return detail

    def get_history(self, incident_id: str) -> list[IncidentReviewRecord] | None:
        detail = self.get_incident_detail(incident_id)
        if detail is None:
            return None
        return detail.reviews

    @staticmethod
    def _row_to_incident(row: sqlite3.Row) -> IncidentRecord:
        return IncidentRecord(
            incident_id=row["incident_id"],
            run_id=row["run_id"],
            call_id=row["call_id"],
            finding_id=int(row["finding_id"]),
            rule_id=row["rule_id"],
            rule_name=row["rule_name"],
            severity=row["severity"],
            turn_id=row["turn_id"],
            evidence=row["evidence"],
            status=row["status"],
            assigned_reviewer=row["assigned_reviewer"],
            resolution_summary=row["resolution_summary"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            resolved_at=(
                datetime.fromisoformat(row["resolved_at"]) if row["resolved_at"] else None
            ),
        )

    @staticmethod
    def _row_to_review(row: sqlite3.Row) -> IncidentReviewRecord:
        return IncidentReviewRecord(
            review_id=row["review_id"],
            incident_id=row["incident_id"],
            previous_status=row["previous_status"],
            new_status=row["new_status"],
            reviewer_label=row["reviewer_label"],
            review_note=row["review_note"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    @staticmethod
    def _row_to_note(row: sqlite3.Row) -> ReviewNoteRecord:
        return ReviewNoteRecord(
            note_id=row["note_id"],
            incident_id=row["incident_id"],
            author_label=row["author_label"],
            note_text=row["note_text"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )
