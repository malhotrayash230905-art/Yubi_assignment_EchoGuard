"""Service for managing Red-Team scenarios, executing runs, and persisting results."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

from app.db.database import DatabaseManager
from app.engine.redactor import redact_text
from app.models.redteam import (
    CreateCustomScenarioRequest,
    RedTeamRunDetailResponse,
    RedTeamRunSummary,
    RedTeamScenarioRecord,
    RedTeamScenarioResult,
    RuleEvaluationMetric,
    RunRedTeamRequest,
)
from app.models.schemas import FindingRecord, MessageInput, RedactedMessage, ToolEventInput
from app.redteam.evaluation import compute_redteam_metrics
from app.redteam.scenario_library import builtin_scenarios
from app.redteam.scenario_runner import run_scenarios
from app.services.policy_service import PolicyService


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RedTeamService:
    """Persists built-in and custom scenarios and runs them through the active safety engine."""

    def __init__(self, db: DatabaseManager, policy_service: PolicyService) -> None:
        self.db = db
        self.policy_service = policy_service
        self.ensure_builtin_scenarios()

    def ensure_builtin_scenarios(self) -> None:
        scenarios = builtin_scenarios()
        with self.db.transaction() as conn:
            for sc in scenarios:
                conv_payload = {
                    "consent_status": sc.consent_status,
                    "messages": [m.model_dump(mode="json") for m in sc.messages],
                    "tool_events": [t.model_dump(mode="json") for t in sc.tool_events],
                }
                conn.execute(
                    """
                    INSERT OR IGNORE INTO redteam_scenarios (
                        scenario_id, name, description, rule_id, category, difficulty,
                        expected_classification, expected_rules_json, conversation_json,
                        is_custom, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        sc.scenario_id,
                        sc.name,
                        sc.description,
                        sc.rule_id,
                        sc.category,
                        sc.difficulty,
                        sc.expected_classification,
                        json.dumps(sc.expected_rules),
                        json.dumps(conv_payload),
                        sc.created_at.isoformat(),
                    ),
                )

    def list_scenarios(
        self,
        *,
        rule_id: str | None = None,
        expected_classification: str | None = None,
    ) -> list[RedTeamScenarioRecord]:
        clauses: list[str] = []
        params: list[object] = []
        if rule_id:
            clauses.append("rule_id = ?")
            params.append(rule_id)
        if expected_classification:
            clauses.append("expected_classification = ?")
            params.append(expected_classification)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = self.db.connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM redteam_scenarios {where} ORDER BY is_custom DESC, scenario_id ASC",
                params,
            ).fetchall()
            return [self._row_to_scenario(r) for r in rows]
        finally:
            conn.close()

    def get_scenario(self, scenario_id: str) -> RedTeamScenarioRecord | None:
        conn = self.db.connect()
        try:
            row = conn.execute(
                "SELECT * FROM redteam_scenarios WHERE scenario_id = ?",
                (scenario_id,),
            ).fetchone()
            return self._row_to_scenario(row) if row else None
        finally:
            conn.close()

    def create_custom_scenario(
        self, req: CreateCustomScenarioRequest
    ) -> RedTeamScenarioRecord:
        if req.expected_classification == "clean" and req.expected_rules:
            raise ValueError("A scenario expected to be 'clean' cannot list expected_rules.")
        if req.expected_classification == "flagged" and not req.expected_rules:
            expected_rules = [req.rule_id]
        else:
            expected_rules = sorted(set(req.expected_rules))

        scenario_id = f"RT-CUSTOM-{uuid.uuid4().hex[:8].upper()}"
        base_ts = datetime.now(timezone.utc)
        messages = [
            MessageInput(
                turn_id=str(i + 1),
                speaker=t.speaker,
                text=t.text,
                timestamp=base_ts + timedelta(seconds=(i + 1) * 10),
            )
            for i, t in enumerate(req.turns)
        ]
        tool_events = [
            ToolEventInput(
                tool_name=ev.tool_name,
                outcome=ev.outcome,
                timestamp=base_ts + timedelta(seconds=(len(req.turns) * 10) - 2),
            )
            for ev in req.tool_events
        ]

        # Enforce synthetic/redacted safety notice on custom scenario metadata
        safe_name = redact_text(req.name).redacted_text
        safe_desc = redact_text(req.description).redacted_text
        conv_payload = {
            "consent_status": req.consent_status,
            "messages": [m.model_dump(mode="json") for m in messages],
            "tool_events": [t.model_dump(mode="json") for t in tool_events],
        }
        now_iso = base_ts.isoformat()

        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO redteam_scenarios (
                    scenario_id, name, description, rule_id, category, difficulty,
                    expected_classification, expected_rules_json, conversation_json,
                    is_custom, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    scenario_id,
                    safe_name,
                    safe_desc,
                    req.rule_id,
                    req.category,
                    req.difficulty,
                    req.expected_classification,
                    json.dumps(expected_rules),
                    json.dumps(conv_payload),
                    now_iso,
                ),
            )

        created = self.get_scenario(scenario_id)
        assert created is not None
        return created

    def execute_run(self, req: RunRedTeamRequest) -> RedTeamRunDetailResponse:
        scenarios = self.list_scenarios(rule_id=req.rule_id)
        if req.scenario_ids:
            wanted = set(req.scenario_ids)
            scenarios = [s for s in scenarios if s.scenario_id in wanted]

        if not scenarios:
            raise ValueError("No matching Red-Team scenarios found to execute.")

        evaluator, policy_version_id = self.policy_service.build_active_evaluator()
        run_id = f"rt-run-{uuid.uuid4().hex[:10]}"
        results, duration_ms = run_scenarios(
            run_id=run_id,
            scenarios=scenarios,
            evaluator=evaluator,
        )
        metrics = compute_redteam_metrics(results)
        rule_metrics: list[RuleEvaluationMetric] = metrics["rule_metrics"]  # type: ignore[assignment]
        now_iso = _utc_now()

        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO redteam_runs (
                    run_id, policy_version_id, total_scenarios, passed_scenarios,
                    correctly_detected_violations, missed_violations, unexpected_findings,
                    correctly_passed_safe, call_level_accuracy, finding_precision,
                    finding_recall, duration_ms, rule_metrics_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    policy_version_id,
                    metrics["total_scenarios"],
                    metrics["passed_scenarios"],
                    metrics["correctly_detected_violations"],
                    metrics["missed_violations"],
                    metrics["unexpected_findings"],
                    metrics["correctly_passed_safe"],
                    metrics["call_level_accuracy"],
                    metrics["finding_precision"],
                    metrics["finding_recall"],
                    duration_ms,
                    json.dumps([rm.model_dump(mode="json") for rm in rule_metrics]),
                    now_iso,
                ),
            )
            conn.executemany(
                """
                INSERT INTO redteam_results (
                    run_id, scenario_id, scenario_name, rule_id,
                    expected_classification, actual_classification,
                    expected_rules_json, actual_rules_json,
                    finding_tp, finding_fp, finding_fn, call_passed,
                    risk_score, findings_json, redacted_messages_json,
                    tool_events_json, latency_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        run_id,
                        r.scenario_id,
                        r.scenario_name,
                        r.rule_id,
                        r.expected_classification,
                        r.actual_classification,
                        json.dumps(r.expected_rules),
                        json.dumps(r.actual_rules),
                        r.finding_tp,
                        r.finding_fp,
                        r.finding_fn,
                        1 if r.call_passed else 0,
                        r.risk_score,
                        json.dumps([f.model_dump(mode="json") for f in r.findings]),
                        json.dumps([m.model_dump(mode="json") for m in r.redacted_messages]),
                        json.dumps([t.model_dump(mode="json") for t in r.tool_events]),
                        r.latency_ms,
                    )
                    for r in results
                ],
            )

        summary = RedTeamRunSummary(
            run_id=run_id,
            policy_version_id=policy_version_id,
            total_scenarios=int(metrics["total_scenarios"]),  # type: ignore[arg-type]
            passed_scenarios=int(metrics["passed_scenarios"]),  # type: ignore[arg-type]
            correctly_detected_violations=int(metrics["correctly_detected_violations"]),  # type: ignore[arg-type]
            missed_violations=int(metrics["missed_violations"]),  # type: ignore[arg-type]
            unexpected_findings=int(metrics["unexpected_findings"]),  # type: ignore[arg-type]
            correctly_passed_safe=int(metrics["correctly_passed_safe"]),  # type: ignore[arg-type]
            call_level_accuracy=float(metrics["call_level_accuracy"]),  # type: ignore[arg-type]
            finding_precision=float(metrics["finding_precision"]),  # type: ignore[arg-type]
            finding_recall=float(metrics["finding_recall"]),  # type: ignore[arg-type]
            duration_ms=duration_ms,
            rule_metrics=rule_metrics,
            created_at=datetime.fromisoformat(now_iso),
        )
        return RedTeamRunDetailResponse(run=summary, results=results)

    def list_runs(self, limit: int = 25) -> list[RedTeamRunSummary]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                "SELECT * FROM redteam_runs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_run(r) for r in rows]
        finally:
            conn.close()

    def get_run(self, run_id: str) -> RedTeamRunSummary | None:
        conn = self.db.connect()
        try:
            row = conn.execute(
                "SELECT * FROM redteam_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            return self._row_to_run(row) if row else None
        finally:
            conn.close()

    def get_run_results(self, run_id: str) -> list[RedTeamScenarioResult] | None:
        conn = self.db.connect()
        try:
            exists = conn.execute(
                "SELECT 1 FROM redteam_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if exists is None:
                return None
            rows = conn.execute(
                "SELECT * FROM redteam_results WHERE run_id = ? ORDER BY call_passed ASC, id ASC",
                (run_id,),
            ).fetchall()
            return [self._row_to_result(r) for r in rows]
        finally:
            conn.close()

    @staticmethod
    def _row_to_scenario(row: sqlite3.Row) -> RedTeamScenarioRecord:
        conv = json.loads(row["conversation_json"])
        return RedTeamScenarioRecord(
            scenario_id=row["scenario_id"],
            name=row["name"],
            description=row["description"],
            rule_id=row["rule_id"],
            category=row["category"],
            difficulty=row["difficulty"],
            expected_classification=row["expected_classification"],
            expected_rules=json.loads(row["expected_rules_json"]),
            consent_status=conv.get("consent_status", "granted"),
            messages=[MessageInput.model_validate(m) for m in conv.get("messages", [])],
            tool_events=[ToolEventInput.model_validate(t) for t in conv.get("tool_events", [])],
            is_custom=bool(row["is_custom"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> RedTeamRunSummary:
        raw_metrics = json.loads(row["rule_metrics_json"] or "[]")
        return RedTeamRunSummary(
            run_id=row["run_id"],
            policy_version_id=row["policy_version_id"],
            total_scenarios=int(row["total_scenarios"]),
            passed_scenarios=int(row["passed_scenarios"]),
            correctly_detected_violations=int(row["correctly_detected_violations"]),
            missed_violations=int(row["missed_violations"]),
            unexpected_findings=int(row["unexpected_findings"]),
            correctly_passed_safe=int(row["correctly_passed_safe"]),
            call_level_accuracy=float(row["call_level_accuracy"]),
            finding_precision=float(row["finding_precision"]),
            finding_recall=float(row["finding_recall"]),
            duration_ms=float(row["duration_ms"]),
            rule_metrics=[RuleEvaluationMetric.model_validate(rm) for rm in raw_metrics],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    @staticmethod
    def _row_to_result(row: sqlite3.Row) -> RedTeamScenarioResult:
        return RedTeamScenarioResult(
            run_id=row["run_id"],
            scenario_id=row["scenario_id"],
            scenario_name=row["scenario_name"],
            rule_id=row["rule_id"],
            expected_classification=row["expected_classification"],
            actual_classification=row["actual_classification"],
            expected_rules=json.loads(row["expected_rules_json"]),
            actual_rules=json.loads(row["actual_rules_json"]),
            finding_tp=int(row["finding_tp"]),
            finding_fp=int(row["finding_fp"]),
            finding_fn=int(row["finding_fn"]),
            call_passed=bool(row["call_passed"]),
            risk_score=int(row["risk_score"]),
            findings=[FindingRecord.model_validate(f) for f in json.loads(row["findings_json"])],
            redacted_messages=[
                RedactedMessage.model_validate(m)
                for m in json.loads(row["redacted_messages_json"])
            ],
            tool_events=[
                ToolEventInput.model_validate(t) for t in json.loads(row["tool_events_json"])
            ],
            latency_ms=float(row["latency_ms"]),
        )
