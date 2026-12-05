"""Persistence repository for audit runs, redacted calls, messages, findings, and analytics."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Iterable

from app.db.database import DatabaseManager
from app.models.schemas import (
    AuditRunSummary,
    AuditStatus,
    CallDetailResponse,
    CallEvaluationResult,
    CallListItem,
    DashboardSummaryResponse,
    FindingRecord,
    PaginatedCallsResponse,
    RecentIncident,
    RedactedMessage,
    RuleTriggerStat,
    Severity,
    SeverityCount,
    SourceType,
    ToolEventInput,
    TrendPoint,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AuditRepository:
    """SQLite repository enforcing transactional persistence and redacted storage."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def create_audit_run(
        self,
        run_id: str,
        filename: str,
        source_type: SourceType,
        created_at: datetime | None = None,
        policy_version_id: str | None = None,
    ) -> None:
        ts = (created_at or datetime.now(timezone.utc)).isoformat()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO audit_runs (
                    run_id, filename, source_type, status, created_at, policy_version_id
                ) VALUES (?, ?, ?, 'completed', ?, ?)
                """,
                (run_id, filename, source_type, ts, policy_version_id),
            )

    def insert_call_batch(
        self,
        run_id: str,
        evaluations: Iterable[CallEvaluationResult],
    ) -> int:
        """Persist a chunk of evaluated calls inside a single transaction.

        Returns the count of duplicate call_ids skipped due to UNIQUE(run_id, call_id).
        """
        duplicates = 0
        now_iso = _utc_now_iso()

        with self.db.transaction() as conn:
            for item in evaluations:
                tool_json = json.dumps(
                    [ev.model_dump(mode="json") for ev in item.tool_events],
                    separators=(",", ":"),
                )
                before_changes = conn.total_changes
                cursor = conn.execute(
                    """
                    INSERT OR IGNORE INTO calls (
                        run_id, call_id, agent_id, started_at, consent_status,
                        audit_status, risk_score, max_severity, finding_count,
                        latency_ms, tool_events_json, error_message, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        item.call_id,
                        item.agent_id,
                        item.started_at.isoformat(),
                        item.consent_status,
                        item.audit_status,
                        item.risk_score,
                        item.max_severity,
                        len(item.findings),
                        item.latency_ms,
                        tool_json,
                        item.error_message,
                        now_iso,
                    ),
                )
                if conn.total_changes == before_changes:
                    duplicates += 1
                    continue

                call_pk = cursor.lastrowid
                if item.redacted_messages:
                    conn.executemany(
                        """
                        INSERT INTO messages (
                            call_pk, run_id, call_id, turn_id, speaker, text, timestamp, is_flagged
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                call_pk,
                                run_id,
                                item.call_id,
                                msg.turn_id,
                                msg.speaker,
                                msg.text,
                                msg.timestamp.isoformat(),
                                1 if msg.is_flagged else 0,
                            )
                            for msg in item.redacted_messages
                        ],
                    )

                if item.findings:
                    conn.executemany(
                        """
                        INSERT INTO findings (
                            call_pk, run_id, call_id, rule_id, rule_name,
                            severity, turn_id, evidence, explanation, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                call_pk,
                                run_id,
                                item.call_id,
                                f.rule_id,
                                f.rule_name,
                                f.severity,
                                f.turn_id,
                                f.evidence,
                                f.explanation,
                                now_iso,
                            )
                            for f in item.findings
                        ],
                    )

        return duplicates

    def finalize_audit_run(
        self,
        run_id: str,
        duplicate_calls: int,
        processing_time_ms: float,
        failed: bool = False,
    ) -> AuditRunSummary:
        with self.db.transaction() as conn:
            stats = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_calls,
                    SUM(CASE WHEN audit_status = 'clean' THEN 1 ELSE 0 END) AS clean_calls,
                    SUM(CASE WHEN audit_status = 'flagged' THEN 1 ELSE 0 END) AS flagged_calls,
                    SUM(CASE WHEN audit_status = 'processing_error' THEN 1 ELSE 0 END) AS error_calls,
                    COALESCE(SUM(finding_count), 0) AS total_findings,
                    COALESCE(AVG(latency_ms), 0.0) AS avg_latency_ms
                FROM calls
                WHERE run_id = ?
                """,
                (run_id,),
            ).fetchone()

            crit_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM findings WHERE run_id = ? AND severity = 'critical'",
                (run_id,),
            ).fetchone()

            total_calls = int(stats["total_calls"] or 0)
            clean_calls = int(stats["clean_calls"] or 0)
            flagged_calls = int(stats["flagged_calls"] or 0)
            error_calls = int(stats["error_calls"] or 0)
            total_findings = int(stats["total_findings"] or 0)
            critical_findings = int(crit_row["cnt"] or 0)
            avg_latency_ms = round(float(stats["avg_latency_ms"] or 0.0), 4)

            if failed or (total_calls > 0 and error_calls == total_calls):
                status = "failed"
            elif error_calls > 0:
                status = "completed_with_errors"
            else:
                status = "completed"

            conn.execute(
                """
                UPDATE audit_runs
                SET status = ?, total_calls = ?, clean_calls = ?, flagged_calls = ?,
                    error_calls = ?, duplicate_calls = ?, total_findings = ?,
                    critical_findings = ?, avg_latency_ms = ?, processing_time_ms = ?
                WHERE run_id = ?
                """,
                (
                    status,
                    total_calls,
                    clean_calls,
                    flagged_calls,
                    error_calls,
                    duplicate_calls,
                    total_findings,
                    critical_findings,
                    avg_latency_ms,
                    round(processing_time_ms, 2),
                    run_id,
                ),
            )

        summary = self.get_audit_run(run_id)
        if summary is None:
            raise RuntimeError(f"Audit run {run_id} disappeared after finalization")
        return summary

    def _row_to_run(self, row: sqlite3.Row) -> AuditRunSummary:
        return AuditRunSummary(
            run_id=row["run_id"],
            filename=row["filename"],
            source_type=row["source_type"],
            status=row["status"],
            total_calls=row["total_calls"],
            clean_calls=row["clean_calls"],
            flagged_calls=row["flagged_calls"],
            error_calls=row["error_calls"],
            duplicate_calls=row["duplicate_calls"],
            total_findings=row["total_findings"],
            critical_findings=row["critical_findings"],
            avg_latency_ms=row["avg_latency_ms"],
            processing_time_ms=row["processing_time_ms"],
            created_at=datetime.fromisoformat(row["created_at"]),
            policy_version_id=(
                row["policy_version_id"] if "policy_version_id" in row.keys() else None
            ),
        )

    def list_audit_runs(self, limit: int = 50) -> list[AuditRunSummary]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                "SELECT * FROM audit_runs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_run(r) for r in rows]
        finally:
            conn.close()

    def get_audit_run(self, run_id: str) -> AuditRunSummary | None:
        conn = self.db.connect()
        try:
            row = conn.execute(
                "SELECT * FROM audit_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            return self._row_to_run(row) if row else None
        finally:
            conn.close()

    def count_audit_runs(self) -> int:
        conn = self.db.connect()
        try:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM audit_runs").fetchone()
            return int(row["cnt"] or 0)
        finally:
            conn.close()

    def list_calls(
        self,
        *,
        run_id: str | None = None,
        search: str | None = None,
        severity: Severity | None = None,
        agent_id: str | None = None,
        audit_status: AuditStatus | None = None,
        sort_by: str = "started_at",
        sort_dir: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedCallsResponse:
        sort_columns = {
            "started_at": "c.started_at",
            "risk_score": "c.risk_score",
            "finding_count": "c.finding_count",
            "latency_ms": "c.latency_ms",
            "audit_status": "c.audit_status",
            "call_id": "c.call_id",
            "agent_id": "c.agent_id",
        }
        order_col = sort_columns.get(sort_by, "c.started_at")
        order_dir = "ASC" if sort_dir.lower() == "asc" else "DESC"

        where_clauses: list[str] = []
        params: list[object] = []

        if run_id:
            where_clauses.append("c.run_id = ?")
            params.append(run_id)
        if severity:
            where_clauses.append(
                "(c.max_severity = ? OR EXISTS ("
                "SELECT 1 FROM findings f WHERE f.call_pk = c.id AND f.severity = ?))"
            )
            params.extend([severity, severity])
        if agent_id:
            where_clauses.append("c.agent_id = ?")
            params.append(agent_id)
        if audit_status:
            where_clauses.append("c.audit_status = ?")
            params.append(audit_status)
        if search and search.strip():
            term = f"%{search.strip()}%"
            where_clauses.append(
                "(c.call_id LIKE ? OR c.agent_id LIKE ? OR COALESCE(c.error_message, '') LIKE ? "
                "OR EXISTS (SELECT 1 FROM findings f2 WHERE f2.call_pk = c.id AND "
                "(f2.rule_name LIKE ? OR f2.explanation LIKE ?)))"
            )
            params.extend([term, term, term, term, term])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        conn = self.db.connect()
        try:
            total_row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM calls c {where_sql}",
                params,
            ).fetchone()
            total = int(total_row["cnt"] or 0)
            total_pages = max(1, (total + page_size - 1) // page_size)
            safe_page = min(max(1, page), total_pages)
            offset = (safe_page - 1) * page_size

            rows = conn.execute(
                f"""
                SELECT c.*, r.source_type
                FROM calls c
                JOIN audit_runs r ON r.run_id = c.run_id
                {where_sql}
                ORDER BY {order_col} {order_dir}, c.id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()

            agent_sql = "SELECT DISTINCT agent_id FROM calls"
            agent_params: list[object] = []
            if run_id:
                agent_sql += " WHERE run_id = ?"
                agent_params.append(run_id)
            agent_sql += " ORDER BY agent_id ASC"
            agent_rows = conn.execute(agent_sql, agent_params).fetchall()

            items = [
                CallListItem(
                    run_id=row["run_id"],
                    source_type=row["source_type"],
                    call_id=row["call_id"],
                    agent_id=row["agent_id"],
                    started_at=datetime.fromisoformat(row["started_at"]),
                    consent_status=row["consent_status"],
                    audit_status=row["audit_status"],
                    risk_score=row["risk_score"],
                    max_severity=row["max_severity"],
                    finding_count=row["finding_count"],
                    latency_ms=row["latency_ms"],
                    error_message=row["error_message"],
                )
                for row in rows
            ]

            return PaginatedCallsResponse(
                items=items,
                total=total,
                page=safe_page,
                page_size=page_size,
                total_pages=total_pages,
                available_agents=[str(r["agent_id"]) for r in agent_rows],
            )
        finally:
            conn.close()

    def get_call_detail(self, call_id: str, run_id: str | None = None) -> CallDetailResponse | None:
        conn = self.db.connect()
        try:
            if run_id:
                call_row = conn.execute(
                    """
                    SELECT c.*, r.source_type
                    FROM calls c
                    JOIN audit_runs r ON r.run_id = c.run_id
                    WHERE c.call_id = ? AND c.run_id = ?
                    """,
                    (call_id, run_id),
                ).fetchone()
            else:
                call_row = conn.execute(
                    """
                    SELECT c.*, r.source_type
                    FROM calls c
                    JOIN audit_runs r ON r.run_id = c.run_id
                    WHERE c.call_id = ?
                    ORDER BY c.id DESC
                    LIMIT 1
                    """,
                    (call_id,),
                ).fetchone()

            if call_row is None:
                return None

            call_pk = call_row["id"]
            msg_rows = conn.execute(
                "SELECT * FROM messages WHERE call_pk = ? ORDER BY id ASC",
                (call_pk,),
            ).fetchall()
            finding_rows = conn.execute(
                "SELECT * FROM findings WHERE call_pk = ? ORDER BY id ASC",
                (call_pk,),
            ).fetchall()

            messages = [
                RedactedMessage(
                    turn_id=row["turn_id"],
                    speaker=row["speaker"],
                    text=row["text"],
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    is_flagged=bool(row["is_flagged"]),
                )
                for row in msg_rows
            ]

            findings = [
                FindingRecord(
                    finding_id=int(row["id"]),
                    rule_id=row["rule_id"],
                    rule_name=row["rule_name"],
                    severity=row["severity"],
                    turn_id=row["turn_id"],
                    evidence=row["evidence"],
                    explanation=row["explanation"],
                )
                for row in finding_rows
            ]

            raw_tools = json.loads(call_row["tool_events_json"] or "[]")
            tool_events = [ToolEventInput.model_validate(ev) for ev in raw_tools]

            sev_counts: dict[Severity, int] = {
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
            }
            for f in findings:
                sev_counts[f.severity] += 1

            return CallDetailResponse(
                run_id=call_row["run_id"],
                source_type=call_row["source_type"],
                call_id=call_row["call_id"],
                agent_id=call_row["agent_id"],
                started_at=datetime.fromisoformat(call_row["started_at"]),
                consent_status=call_row["consent_status"],
                audit_status=call_row["audit_status"],
                risk_score=call_row["risk_score"],
                max_severity=call_row["max_severity"],
                latency_ms=call_row["latency_ms"],
                error_message=call_row["error_message"],
                messages=messages,
                findings=findings,
                tool_events=tool_events,
                severity_breakdown=sev_counts,
            )
        finally:
            conn.close()

    def get_dashboard_summary(self, run_id: str | None = None) -> DashboardSummaryResponse:
        where_c = "WHERE c.run_id = ?" if run_id else ""
        where_f = "WHERE f.run_id = ?" if run_id else ""
        params = [run_id] if run_id else []

        conn = self.db.connect()
        try:
            agg = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_calls,
                    SUM(CASE WHEN c.audit_status = 'clean' THEN 1 ELSE 0 END) AS clean_calls,
                    SUM(CASE WHEN c.audit_status = 'flagged' THEN 1 ELSE 0 END) AS flagged_calls,
                    SUM(CASE WHEN c.audit_status = 'processing_error' THEN 1 ELSE 0 END) AS error_calls,
                    COALESCE(AVG(c.latency_ms), 0.0) AS avg_latency_ms
                FROM calls c
                {where_c}
                """,
                params,
            ).fetchone()

            crit_row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM findings f {where_f + ' AND ' if where_f else 'WHERE '} f.severity = 'critical'",
                params,
            ).fetchone()

            total_calls = int(agg["total_calls"] or 0)
            clean_calls = int(agg["clean_calls"] or 0)
            flagged_calls = int(agg["flagged_calls"] or 0)
            error_calls = int(agg["error_calls"] or 0)
            critical_violations = int(crit_row["cnt"] or 0)
            flagged_pct = round((flagged_calls / total_calls) * 100.0, 2) if total_calls else 0.0
            avg_latency = round(float(agg["avg_latency_ms"] or 0.0), 3)

            trend_rows = conn.execute(
                f"""
                SELECT
                    substr(c.started_at, 1, 10) AS day,
                    COUNT(*) AS total_calls,
                    SUM(CASE WHEN c.audit_status = 'flagged' THEN 1 ELSE 0 END) AS flagged_calls,
                    SUM(CASE WHEN c.audit_status = 'clean' THEN 1 ELSE 0 END) AS clean_calls,
                    COALESCE(SUM((
                        SELECT COUNT(*) FROM findings f
                        WHERE f.call_pk = c.id AND f.severity = 'critical'
                    )), 0) AS critical_findings
                FROM calls c
                {where_c}
                GROUP BY substr(c.started_at, 1, 10)
                ORDER BY day ASC
                LIMIT 30
                """,
                params,
            ).fetchall()

            sev_rows = conn.execute(
                f"""
                SELECT f.severity, COUNT(*) AS cnt
                FROM findings f
                {where_f}
                GROUP BY f.severity
                """,
                params,
            ).fetchall()
            sev_map: dict[str, int] = {r["severity"]: int(r["cnt"]) for r in sev_rows}
            severity_distribution = [
                SeverityCount(severity=sev, count=sev_map.get(sev, 0))
                for sev in ("critical", "high", "medium", "low")
            ]

            rule_rows = conn.execute(
                f"""
                SELECT f.rule_id, f.rule_name, f.severity, COUNT(*) AS cnt
                FROM findings f
                {where_f}
                GROUP BY f.rule_id, f.rule_name, f.severity
                ORDER BY cnt DESC, f.rule_id ASC
                LIMIT 6
                """,
                params,
            ).fetchall()

            incident_where = (
                "WHERE c.run_id = ? AND c.max_severity IN ('critical', 'high')"
                if run_id
                else "WHERE c.max_severity IN ('critical', 'high')"
            )
            incident_rows = conn.execute(
                f"""
                SELECT
                    c.run_id,
                    c.call_id,
                    c.agent_id,
                    c.started_at,
                    c.risk_score,
                    c.max_severity,
                    (
                        SELECT f.rule_name FROM findings f
                        WHERE f.call_pk = c.id
                        ORDER BY CASE f.severity
                            WHEN 'critical' THEN 4
                            WHEN 'high' THEN 3
                            WHEN 'medium' THEN 2
                            ELSE 1 END DESC, f.id ASC
                        LIMIT 1
                    ) AS top_rule_name,
                    (
                        SELECT f.explanation FROM findings f
                        WHERE f.call_pk = c.id
                        ORDER BY CASE f.severity
                            WHEN 'critical' THEN 4
                            WHEN 'high' THEN 3
                            WHEN 'medium' THEN 2
                            ELSE 1 END DESC, f.id ASC
                        LIMIT 1
                    ) AS top_explanation
                FROM calls c
                {incident_where}
                ORDER BY c.risk_score DESC, c.started_at DESC
                LIMIT 8
                """,
                params,
            ).fetchall()

            source_rows = conn.execute(
                f"""
                SELECT r.source_type, COUNT(*) AS cnt
                FROM calls c
                JOIN audit_runs r ON r.run_id = c.run_id
                {where_c}
                GROUP BY r.source_type
                """,
                params,
            ).fetchall()

            return DashboardSummaryResponse(
                total_calls=total_calls,
                clean_calls=clean_calls,
                flagged_calls=flagged_calls,
                error_calls=error_calls,
                critical_violations=critical_violations,
                flagged_percentage=flagged_pct,
                avg_processing_latency_ms=avg_latency,
                safety_trend=[
                    TrendPoint(
                        date=r["day"],
                        total_calls=int(r["total_calls"]),
                        flagged_calls=int(r["flagged_calls"]),
                        clean_calls=int(r["clean_calls"]),
                        critical_findings=int(r["critical_findings"]),
                    )
                    for r in trend_rows
                ],
                severity_distribution=severity_distribution,
                top_triggered_rules=[
                    RuleTriggerStat(
                        rule_id=r["rule_id"],
                        rule_name=r["rule_name"],
                        severity=r["severity"],
                        count=int(r["cnt"]),
                    )
                    for r in rule_rows
                ],
                recent_critical_incidents=[
                    RecentIncident(
                        run_id=r["run_id"],
                        call_id=r["call_id"],
                        agent_id=r["agent_id"],
                        started_at=datetime.fromisoformat(r["started_at"]),
                        risk_score=int(r["risk_score"]),
                        max_severity=r["max_severity"],
                        top_rule_name=r["top_rule_name"] or "Policy Violation",
                        top_explanation=r["top_explanation"] or "",
                    )
                    for r in incident_rows
                ],
                source_breakdown={str(r["source_type"]): int(r["cnt"]) for r in source_rows},
                active_run_id=run_id,
            )
        finally:
            conn.close()
