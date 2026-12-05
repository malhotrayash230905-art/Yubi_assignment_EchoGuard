"""Explainable threshold-based and z-score systemic risk & anomaly detection."""

from __future__ import annotations

import math
import sqlite3

from app.analytics.agent_analytics import build_call_filters
from app.models.intelligence import (
    CoOccurringRulePair,
    IntelligenceAnomaliesResponse,
    SystemicPatternAlert,
)


def detect_systemic_patterns(
    conn: sqlite3.Connection,
    *,
    run_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    min_sample_size: int = 5,
    flagged_rate_threshold: float = 35.0,
    critical_concentration_threshold: int = 3,
    z_score_threshold: float = 2.0,
) -> IntelligenceAnomaliesResponse:
    where_sql, params = build_call_filters(
        alias="c",
        run_id=run_id,
        start_date=start_date,
        end_date=end_date,
    )

    patterns: list[SystemicPatternAlert] = []

    # 1. Agent-level flagged call rate & repeated violation checks
    agent_rows = conn.execute(
        f"""
        SELECT
            c.agent_id,
            COUNT(*) AS total_calls,
            SUM(CASE WHEN c.audit_status = 'flagged' THEN 1 ELSE 0 END) AS flagged_calls,
            COALESCE(SUM((
                SELECT COUNT(*) FROM findings f WHERE f.call_pk = c.id AND f.severity = 'critical'
            )), 0) AS critical_findings
        FROM calls c
        {where_sql}
        GROUP BY c.agent_id
        ORDER BY flagged_calls DESC
        """,
        params,
    ).fetchall()

    for idx, row in enumerate(agent_rows, start=1):
        aid = str(row["agent_id"])
        total = int(row["total_calls"])
        flagged = int(row["flagged_calls"] or 0)
        crit = int(row["critical_findings"] or 0)
        rate = round((flagged / total) * 100.0, 2) if total > 0 else 0.0

        if total < min_sample_size:
            if flagged > 0:
                patterns.append(
                    SystemicPatternAlert(
                        pattern_id=f"pat-insuff-{idx}",
                        classification="Insufficient Data",
                        pattern_type="low_sample_agent",
                        title=f"Low sample size for {aid}",
                        description=(
                            f"{aid} has {flagged} flagged call(s) out of {total} total calls, "
                            f"below minimum sample size ({min_sample_size}) required for rate claims."
                        ),
                        metric_value=rate,
                        threshold_value=float(min_sample_size),
                        sample_size=total,
                        agent_id=aid,
                        severity="low",
                    )
                )
            continue

        if rate >= flagged_rate_threshold:
            patterns.append(
                SystemicPatternAlert(
                    pattern_id=f"pat-rate-{idx}",
                    classification="Threshold Breach",
                    pattern_type="elevated_agent_flagged_rate",
                    title=f"Elevated flagged rate on {aid} ({rate:.1f}%)",
                    description=(
                        f"{aid} recorded {flagged}/{total} unique flagged calls ({rate:.1f}%), "
                        f"exceeding the {flagged_rate_threshold:.0f}% policy threshold."
                    ),
                    metric_value=rate,
                    threshold_value=flagged_rate_threshold,
                    sample_size=total,
                    agent_id=aid,
                    severity="high" if crit == 0 else "critical",
                )
            )

        if crit >= critical_concentration_threshold:
            patterns.append(
                SystemicPatternAlert(
                    pattern_id=f"pat-crit-{idx}",
                    classification="Threshold Breach",
                    pattern_type="critical_concentration",
                    title=f"Critical violation concentration on {aid}",
                    description=(
                        f"{aid} accumulated {crit} critical findings across {total} audited calls "
                        f"(threshold: {critical_concentration_threshold})."
                    ),
                    metric_value=float(crit),
                    threshold_value=float(critical_concentration_threshold),
                    sample_size=total,
                    agent_id=aid,
                    severity="critical",
                )
            )

    # 2. Repeated single-rule violations per agent
    repeat_rows = conn.execute(
        f"""
        SELECT c.agent_id, f.rule_id, COUNT(DISTINCT f.call_pk) AS affected_calls
        FROM findings f
        JOIN calls c ON c.id = f.call_pk
        {where_sql}
        GROUP BY c.agent_id, f.rule_id
        HAVING COUNT(DISTINCT f.call_pk) >= 3
        ORDER BY affected_calls DESC
        LIMIT 8
        """,
        params,
    ).fetchall()
    for idx, rrow in enumerate(repeat_rows, start=1):
        patterns.append(
            SystemicPatternAlert(
                pattern_id=f"pat-repeat-{idx}",
                classification="Threshold Breach",
                pattern_type="repeated_rule_by_agent",
                title=f"Repeated {rrow['rule_id']} on {rrow['agent_id']}",
                description=(
                    f"{rrow['agent_id']} violated {rrow['rule_id']} across "
                    f"{int(rrow['affected_calls'])} distinct calls."
                ),
                metric_value=float(rrow["affected_calls"]),
                threshold_value=3.0,
                sample_size=int(rrow["affected_calls"]),
                rule_id=str(rrow["rule_id"]),
                agent_id=str(rrow["agent_id"]),
                severity="high",
            )
        )

    # 3. Daily rule spike z-score analysis (explainable statistical check)
    daily_rule_rows = conn.execute(
        f"""
        SELECT f.rule_id, substr(c.started_at, 1, 10) AS day, COUNT(*) AS cnt
        FROM findings f
        JOIN calls c ON c.id = f.call_pk
        {where_sql}
        GROUP BY f.rule_id, substr(c.started_at, 1, 10)
        ORDER BY f.rule_id ASC, day ASC
        """,
        params,
    ).fetchall()

    series_by_rule: dict[str, list[tuple[str, int]]] = {}
    for dr in daily_rule_rows:
        series_by_rule.setdefault(str(dr["rule_id"]), []).append(
            (str(dr["day"]), int(dr["cnt"]))
        )

    for rule_id, points in series_by_rule.items():
        if len(points) < 3:
            continue
        counts = [p[1] for p in points]
        baseline = counts[:-1]
        latest_day, latest_cnt = points[-1]
        mean = sum(baseline) / len(baseline)
        variance = sum((x - mean) ** 2 for x in baseline) / len(baseline)
        std = math.sqrt(variance)
        if std > 0 and latest_cnt >= 3:
            z = (latest_cnt - mean) / std
            if z >= z_score_threshold:
                patterns.append(
                    SystemicPatternAlert(
                        pattern_id=f"pat-spike-{rule_id}",
                        classification="Potential Anomaly",
                        pattern_type="daily_rule_spike",
                        title=f"Potential spike in {rule_id} on {latest_day}",
                        description=(
                            f"{rule_id} reached {latest_cnt} findings on {latest_day} "
                            f"(prior baseline mean={mean:.2f}, std={std:.2f}, z={z:.2f} >= {z_score_threshold:.1f})."
                        ),
                        metric_value=round(z, 2),
                        threshold_value=z_score_threshold,
                        sample_size=len(points),
                        rule_id=rule_id,
                        severity="high",
                    )
                )

    # 4. Co-occurring violation rule pairs in the same call
    pair_rows = conn.execute(
        f"""
        SELECT
            f1.rule_id AS rule_a,
            f2.rule_id AS rule_b,
            COUNT(DISTINCT f1.call_pk) AS co_calls,
            GROUP_CONCAT(DISTINCT c.call_id) AS sample_calls
        FROM findings f1
        JOIN findings f2 ON f1.call_pk = f2.call_pk AND f1.rule_id < f2.rule_id
        JOIN calls c ON c.id = f1.call_pk
        {where_sql}
        GROUP BY f1.rule_id, f2.rule_id
        ORDER BY co_calls DESC
        LIMIT 8
        """,
        params,
    ).fetchall()

    co_pairs = [
        CoOccurringRulePair(
            rule_a=str(pr["rule_a"]),
            rule_b=str(pr["rule_b"]),
            co_occurrence_calls=int(pr["co_calls"]),
            sample_call_ids=[
                cid for cid in str(pr["sample_calls"] or "").split(",") if cid
            ][:5],
        )
        for pr in pair_rows
    ]

    return IntelligenceAnomaliesResponse(
        min_sample_size=min_sample_size,
        flagged_rate_threshold=flagged_rate_threshold,
        patterns=patterns,
        co_occurring_pairs=co_pairs,
    )
