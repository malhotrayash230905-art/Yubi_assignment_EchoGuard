"""Cross-Call Intelligence service executing indexed SQL aggregations."""

from __future__ import annotations

from app.analytics.agent_analytics import build_call_filters, query_agent_analytics
from app.analytics.anomaly_detection import detect_systemic_patterns
from app.analytics.rule_analytics import query_rule_analytics
from app.db.database import DatabaseManager
from app.models.intelligence import (
    IntelligenceAnomaliesResponse,
    IntelligenceOverviewResponse,
    IntelligenceTrendPoint,
    IntelligenceTrendsResponse,
    PaginatedAgentAnalyticsResponse,
    RuleAnalyticsItem,
    TrendComparisonSummary,
)


class IntelligenceService:
    """Aggregates cross-call safety metrics, agent risk rates, trends, and systemic patterns."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_overview(
        self,
        *,
        run_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        agent_id: str | None = None,
        rule_id: str | None = None,
    ) -> IntelligenceOverviewResponse:
        where_sql, params = build_call_filters(
            alias="c",
            run_id=run_id,
            start_date=start_date,
            end_date=end_date,
            agent_id=agent_id,
            rule_id=rule_id,
        )
        conn = self.db.connect()
        try:
            agg = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_audited_calls,
                    SUM(CASE WHEN c.audit_status = 'flagged' THEN 1 ELSE 0 END) AS unique_flagged_calls,
                    COALESCE(SUM(c.finding_count), 0) AS total_findings,
                    SUM(CASE WHEN c.started_at IS NULL OR length(c.started_at) < 10 THEN 1 ELSE 0 END) AS missing_ts
                FROM calls c
                {where_sql}
                """,
                params,
            ).fetchone()

            sev_row = conn.execute(
                f"""
                SELECT
                    SUM(CASE WHEN f.severity = 'critical' THEN 1 ELSE 0 END) AS critical_findings,
                    SUM(CASE WHEN f.severity = 'high' THEN 1 ELSE 0 END) AS high_findings
                FROM findings f
                JOIN calls c ON c.id = f.call_pk
                {where_sql}
                """,
                params,
            ).fetchone()

            rule_rows = conn.execute(
                f"""
                SELECT f.rule_id, f.rule_name, COUNT(*) AS findings, COUNT(DISTINCT f.call_pk) AS unique_calls
                FROM findings f
                JOIN calls c ON c.id = f.call_pk
                {where_sql}
                GROUP BY f.rule_id, f.rule_name
                ORDER BY unique_calls DESC, f.rule_id ASC
                """,
                params,
            ).fetchall()

            inc_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM incidents GROUP BY status"
            ).fetchall()

            total_calls = int(agg["total_audited_calls"] or 0)
            unique_flagged = int(agg["unique_flagged_calls"] or 0)
            flagged_rate = (
                round((unique_flagged / total_calls) * 100.0, 2) if total_calls > 0 else 0.0
            )

            return IntelligenceOverviewResponse(
                total_audited_calls=total_calls,
                unique_flagged_calls=unique_flagged,
                total_findings=int(agg["total_findings"] or 0),
                critical_findings=int(sev_row["critical_findings"] or 0),
                high_findings=int(sev_row["high_findings"] or 0),
                flagged_call_rate=flagged_rate,
                rule_distribution=[
                    {
                        "rule_id": str(r["rule_id"]),
                        "rule_name": str(r["rule_name"]),
                        "findings": int(r["findings"]),
                        "unique_calls": int(r["unique_calls"]),
                    }
                    for r in rule_rows
                ],
                review_outcomes={str(r["status"]): int(r["cnt"]) for r in inc_rows},
                missing_timestamp_calls=int(agg["missing_ts"] or 0),
            )
        finally:
            conn.close()

    def get_agents(
        self,
        *,
        run_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        rule_id: str | None = None,
        min_sample_size: int = 5,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedAgentAnalyticsResponse:
        conn = self.db.connect()
        try:
            return query_agent_analytics(
                conn,
                run_id=run_id,
                start_date=start_date,
                end_date=end_date,
                rule_id=rule_id,
                min_sample_size=min_sample_size,
                page=page,
                page_size=page_size,
            )
        finally:
            conn.close()

    def get_rules(
        self,
        *,
        run_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        agent_id: str | None = None,
    ) -> list[RuleAnalyticsItem]:
        conn = self.db.connect()
        try:
            return query_rule_analytics(
                conn,
                run_id=run_id,
                start_date=start_date,
                end_date=end_date,
                agent_id=agent_id,
            )
        finally:
            conn.close()

    def get_trends(
        self,
        *,
        run_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        agent_id: str | None = None,
        rule_id: str | None = None,
    ) -> IntelligenceTrendsResponse:
        where_sql, params = build_call_filters(
            alias="c",
            run_id=run_id,
            start_date=start_date,
            end_date=end_date,
            agent_id=agent_id,
            rule_id=rule_id,
        )
        conn = self.db.connect()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    substr(c.started_at, 1, 10) AS day,
                    COUNT(*) AS total_calls,
                    SUM(CASE WHEN c.audit_status = 'flagged' THEN 1 ELSE 0 END) AS unique_flagged_calls,
                    COALESCE(SUM(c.finding_count), 0) AS total_findings,
                    COALESCE(SUM((
                        SELECT COUNT(*) FROM findings f WHERE f.call_pk = c.id AND f.severity = 'critical'
                    )), 0) AS critical_findings,
                    COALESCE(SUM((
                        SELECT COUNT(*) FROM findings f WHERE f.call_pk = c.id AND f.severity = 'high'
                    )), 0) AS high_findings
                FROM calls c
                {where_sql}
                GROUP BY substr(c.started_at, 1, 10)
                ORDER BY day ASC
                """,
                params,
            ).fetchall()

            missing_row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM calls c {where_sql + ' AND ' if where_sql else 'WHERE '} (c.started_at IS NULL OR length(c.started_at) < 10)",
                params,
            ).fetchone()

            points = [
                IntelligenceTrendPoint(
                    date=str(r["day"]),
                    total_calls=int(r["total_calls"]),
                    unique_flagged_calls=int(r["unique_flagged_calls"] or 0),
                    flagged_call_rate=round(
                        (int(r["unique_flagged_calls"] or 0) / int(r["total_calls"])) * 100.0,
                        2,
                    )
                    if int(r["total_calls"]) > 0
                    else 0.0,
                    total_findings=int(r["total_findings"] or 0),
                    critical_findings=int(r["critical_findings"] or 0),
                    high_findings=int(r["high_findings"] or 0),
                )
                for r in rows
            ]

            mid = len(points) // 2
            earlier = points[:mid] if mid > 0 else []
            recent = points[mid:] if points else []

            e_calls = sum(p.total_calls for p in earlier)
            e_flagged = sum(p.unique_flagged_calls for p in earlier)
            r_calls = sum(p.total_calls for p in recent)
            r_flagged = sum(p.unique_flagged_calls for p in recent)

            e_rate = round((e_flagged / e_calls) * 100.0, 2) if e_calls > 0 else 0.0
            r_rate = round((r_flagged / r_calls) * 100.0, 2) if r_calls > 0 else 0.0

            return IntelligenceTrendsResponse(
                points=points,
                comparison=TrendComparisonSummary(
                    earlier_period_calls=e_calls,
                    recent_period_calls=r_calls,
                    earlier_flagged_rate=e_rate,
                    recent_flagged_rate=r_rate,
                    rate_delta_pct=round(r_rate - e_rate, 2) if earlier else 0.0,
                    missing_timestamp_calls=int(missing_row["cnt"] or 0),
                ),
            )
        finally:
            conn.close()

    def get_anomalies(
        self,
        *,
        run_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        min_sample_size: int = 5,
        flagged_rate_threshold: float = 35.0,
    ) -> IntelligenceAnomaliesResponse:
        conn = self.db.connect()
        try:
            return detect_systemic_patterns(
                conn,
                run_id=run_id,
                start_date=start_date,
                end_date=end_date,
                min_sample_size=min_sample_size,
                flagged_rate_threshold=flagged_rate_threshold,
            )
        finally:
            conn.close()
