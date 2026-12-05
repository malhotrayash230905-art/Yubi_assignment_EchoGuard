"""SQL-aggregated rule-wise analytics across all six safety policies."""

from __future__ import annotations

import sqlite3

from app.analytics.agent_analytics import build_call_filters
from app.engine.policy_config import DEFAULT_POLICY_SPECS
from app.models.intelligence import RuleAnalyticsItem
from app.models.schemas import Severity


def query_rule_analytics(
    conn: sqlite3.Connection,
    *,
    run_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    agent_id: str | None = None,
) -> list[RuleAnalyticsItem]:
    where_sql, params = build_call_filters(
        alias="c",
        run_id=run_id,
        start_date=start_date,
        end_date=end_date,
        agent_id=agent_id,
    )

    total_row = conn.execute(
        f"SELECT COUNT(*) AS cnt FROM calls c {where_sql}", params
    ).fetchone()
    total_calls = int(total_row["cnt"] or 0)

    rule_meta = {spec["rule_id"]: spec["name"] for spec in DEFAULT_POLICY_SPECS}
    items: list[RuleAnalyticsItem] = []

    for rule_id, rule_name in rule_meta.items():
        r_clause = "f.rule_id = ?"
        r_where = f"{where_sql} AND {r_clause}" if where_sql else f"WHERE {r_clause}"
        r_params = [*params, rule_id]

        agg = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total_occurrences,
                COUNT(DISTINCT f.call_pk) AS unique_affected_calls,
                SUM(CASE WHEN f.severity = 'critical' THEN 1 ELSE 0 END) AS crit_cnt,
                SUM(CASE WHEN f.severity = 'high' THEN 1 ELSE 0 END) AS high_cnt,
                SUM(CASE WHEN f.severity = 'medium' THEN 1 ELSE 0 END) AS med_cnt,
                SUM(CASE WHEN f.severity = 'low' THEN 1 ELSE 0 END) AS low_cnt
            FROM findings f
            JOIN calls c ON c.id = f.call_pk
            {r_where}
            """,
            r_params,
        ).fetchone()

        total_occ = int(agg["total_occurrences"] or 0)
        unique_calls = int(agg["unique_affected_calls"] or 0)
        pct = round((unique_calls / total_calls) * 100.0, 2) if total_calls > 0 else 0.0

        sev_breakdown: dict[Severity, int] = {
            "critical": int(agg["crit_cnt"] or 0),
            "high": int(agg["high_cnt"] or 0),
            "medium": int(agg["med_cnt"] or 0),
            "low": int(agg["low_cnt"] or 0),
        }

        agent_rows = conn.execute(
            f"""
            SELECT c.agent_id, COUNT(DISTINCT f.call_pk) AS affected_calls, COUNT(*) AS findings
            FROM findings f
            JOIN calls c ON c.id = f.call_pk
            {r_where}
            GROUP BY c.agent_id
            ORDER BY affected_calls DESC, c.agent_id ASC
            LIMIT 5
            """,
            r_params,
        ).fetchall()

        trend_rows = conn.execute(
            f"""
            SELECT substr(c.started_at, 1, 10) AS day, COUNT(*) AS occurrences
            FROM findings f
            JOIN calls c ON c.id = f.call_pk
            {r_where}
            GROUP BY substr(c.started_at, 1, 10)
            ORDER BY day ASC
            LIMIT 14
            """,
            r_params,
        ).fetchall()

        items.append(
            RuleAnalyticsItem(
                rule_id=rule_id,
                rule_name=rule_name,
                total_occurrences=total_occ,
                unique_affected_calls=unique_calls,
                percentage_of_calls_affected=pct,
                severity_breakdown=sev_breakdown,
                top_affected_agents=[
                    {
                        "agent_id": str(r["agent_id"]),
                        "affected_calls": int(r["affected_calls"]),
                        "findings": int(r["findings"]),
                    }
                    for r in agent_rows
                ],
                trend=[
                    {"date": str(t["day"]), "occurrences": int(t["occurrences"])}
                    for t in trend_rows
                ],
            )
        )

    return items
