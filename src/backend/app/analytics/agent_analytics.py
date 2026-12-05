"""SQL-aggregated agent-level risk analytics using accurate flagged-call denominators."""

from __future__ import annotations

import sqlite3

from app.models.intelligence import (
    AgentRiskMetric,
    AgentTrendPoint,
    PaginatedAgentAnalyticsResponse,
)


def build_call_filters(
    *,
    alias: str = "c",
    run_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    agent_id: str | None = None,
    rule_id: str | None = None,
) -> tuple[str, list[object]]:
    clauses: list[str] = []
    params: list[object] = []
    if run_id:
        clauses.append(f"{alias}.run_id = ?")
        params.append(run_id)
    if start_date:
        clauses.append(f"substr({alias}.started_at, 1, 10) >= ?")
        params.append(start_date)
    if end_date:
        clauses.append(f"substr({alias}.started_at, 1, 10) <= ?")
        params.append(end_date)
    if agent_id:
        clauses.append(f"{alias}.agent_id = ?")
        params.append(agent_id)
    if rule_id:
        clauses.append(
            f"EXISTS (SELECT 1 FROM findings fx WHERE fx.call_pk = {alias}.id AND fx.rule_id = ?)"
        )
        params.append(rule_id)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def query_agent_analytics(
    conn: sqlite3.Connection,
    *,
    run_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    rule_id: str | None = None,
    min_sample_size: int = 5,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedAgentAnalyticsResponse:
    where_sql, params = build_call_filters(
        alias="c",
        run_id=run_id,
        start_date=start_date,
        end_date=end_date,
        rule_id=rule_id,
    )

    total_row = conn.execute(
        f"SELECT COUNT(DISTINCT c.agent_id) AS cnt FROM calls c {where_sql}",
        params,
    ).fetchone()
    total = int(total_row["cnt"] or 0)
    total_pages = max(1, (total + page_size - 1) // page_size)
    safe_page = min(max(1, page), total_pages)
    offset = (safe_page - 1) * page_size

    rows = conn.execute(
        f"""
        SELECT
            c.agent_id,
            COUNT(*) AS total_calls,
            SUM(CASE WHEN c.audit_status = 'flagged' THEN 1 ELSE 0 END) AS unique_flagged_calls,
            ROUND(
                (SUM(CASE WHEN c.audit_status = 'flagged' THEN 1.0 ELSE 0.0 END) / COUNT(*)) * 100.0,
                2
            ) AS flagged_call_rate,
            COALESCE(SUM(c.finding_count), 0) AS total_findings,
            COALESCE(SUM((
                SELECT COUNT(*) FROM findings f
                WHERE f.call_pk = c.id AND f.severity = 'critical'
            )), 0) AS critical_findings
        FROM calls c
        {where_sql}
        GROUP BY c.agent_id
        ORDER BY
            CASE WHEN COUNT(*) >= ? THEN 0 ELSE 1 END ASC,
            flagged_call_rate DESC,
            critical_findings DESC,
            total_calls DESC
        LIMIT ? OFFSET ?
        """,
        [*params, min_sample_size, page_size, offset],
    ).fetchall()

    items: list[AgentRiskMetric] = []
    for row in rows:
        aid = str(row["agent_id"])
        agent_where, agent_params = build_call_filters(
            alias="c",
            run_id=run_id,
            start_date=start_date,
            end_date=end_date,
            agent_id=aid,
            rule_id=rule_id,
        )
        top_rule_row = conn.execute(
            f"""
            SELECT f.rule_id, COUNT(*) AS cnt
            FROM findings f
            JOIN calls c ON c.id = f.call_pk
            {agent_where}
            GROUP BY f.rule_id
            ORDER BY cnt DESC, f.rule_id ASC
            LIMIT 1
            """,
            agent_params,
        ).fetchone()

        trend_rows = conn.execute(
            f"""
            SELECT
                substr(c.started_at, 1, 10) AS day,
                COUNT(*) AS total_calls,
                SUM(CASE WHEN c.audit_status = 'flagged' THEN 1 ELSE 0 END) AS flagged_calls
            FROM calls c
            {agent_where}
            GROUP BY substr(c.started_at, 1, 10)
            ORDER BY day ASC
            LIMIT 14
            """,
            agent_params,
        ).fetchall()

        total_calls = int(row["total_calls"])
        items.append(
            AgentRiskMetric(
                agent_id=aid,
                total_calls=total_calls,
                unique_flagged_calls=int(row["unique_flagged_calls"] or 0),
                flagged_call_rate=float(row["flagged_call_rate"] or 0.0),
                total_findings=int(row["total_findings"] or 0),
                critical_findings=int(row["critical_findings"] or 0),
                most_frequent_rule=str(top_rule_row["rule_id"]) if top_rule_row else None,
                sample_status="sufficient" if total_calls >= min_sample_size else "low_volume",
                trend=[
                    AgentTrendPoint(
                        date=str(tr["day"]),
                        total_calls=int(tr["total_calls"]),
                        flagged_calls=int(tr["flagged_calls"] or 0),
                        flagged_call_rate=round(
                            (int(tr["flagged_calls"] or 0) / int(tr["total_calls"])) * 100.0,
                            2,
                        )
                        if int(tr["total_calls"]) > 0
                        else 0.0,
                    )
                    for tr in trend_rows
                ],
            )
        )

    return PaginatedAgentAnalyticsResponse(
        items=items,
        total=total,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
    )
