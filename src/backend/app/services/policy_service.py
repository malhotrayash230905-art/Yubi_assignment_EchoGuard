"""Business service for immutable policy versioning, simulation, and activation."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from app.db.database import DatabaseManager
from app.engine.evaluator import SafetyEvaluator
from app.engine.policy_config import (
    DEFAULT_POLICY_SPECS,
    build_registry_from_configs,
    validate_policy_constraints,
)
from app.engine.policy_simulator import run_policy_simulation
from app.models.policy import (
    ActivatePolicyVersionRequest,
    CreatePolicyRequest,
    CreatePolicyVersionRequest,
    PolicyDetailResponse,
    PolicyRecord,
    PolicySimulationDetailResponse,
    PolicySimulationSummary,
    PolicyVersionRecord,
    RulePolicyConfig,
    SimulatePolicyRequest,
    SimulationFindingDiff,
)
from app.models.schemas import CallRecordInput, MessageInput, Severity, ToolEventInput

_SUPPORTED_RULE_IDS = {spec["rule_id"] for spec in DEFAULT_POLICY_SPECS}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PolicyService:
    """Manages versioned safety policies, immutable activation, and simulations."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.ensure_default_policies()

    def ensure_default_policies(self) -> None:
        """Seed default v1 Active policy versions for all 6 rules if missing."""
        now_iso = _utc_now()
        with self.db.transaction() as conn:
            for spec in DEFAULT_POLICY_SPECS:
                existing = conn.execute(
                    "SELECT policy_id FROM policies WHERE rule_id = ?",
                    (spec["rule_id"],),
                ).fetchone()
                if existing is not None:
                    continue

                policy_id = spec["policy_id"]
                version_id = f"{policy_id}-v1"
                config_obj: RulePolicyConfig = spec["config"]
                config_json = config_obj.model_dump_json()

                conn.execute(
                    """
                    INSERT INTO policies (
                        policy_id, name, description, rule_id, active_version_id,
                        status, is_mandatory, min_severity, created_at, created_by
                    ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, 'system')
                    """,
                    (
                        policy_id,
                        spec["name"],
                        spec["description"],
                        spec["rule_id"],
                        version_id,
                        1 if spec["is_mandatory"] else 0,
                        spec["min_severity"],
                        now_iso,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO policy_versions (
                        version_id, policy_id, version_number, config_json,
                        status, change_description, previous_version_id,
                        created_at, activated_at, created_by
                    ) VALUES (?, ?, 1, ?, 'active', 'Baseline default safety policy', NULL, ?, ?, 'system')
                    """,
                    (version_id, policy_id, config_json, now_iso, now_iso),
                )

    def get_active_configs(self) -> tuple[dict[str, RulePolicyConfig], str]:
        """Return active per-rule configs and a deterministic bundle version tag."""
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT p.rule_id, pv.version_id, pv.version_number, pv.config_json
                FROM policies p
                JOIN policy_versions pv ON pv.version_id = p.active_version_id
                WHERE p.status = 'active'
                ORDER BY p.rule_id ASC
                """
            ).fetchall()
            configs: dict[str, RulePolicyConfig] = {}
            tags: list[str] = []
            for row in rows:
                configs[str(row["rule_id"])] = RulePolicyConfig.model_validate_json(
                    row["config_json"]
                )
                tags.append(f"{row['rule_id']}:v{row['version_number']}")
            bundle_tag = "|".join(tags) if tags else "baseline-v1"
            return configs, bundle_tag
        finally:
            conn.close()

    def build_active_evaluator(self) -> tuple[SafetyEvaluator, str]:
        configs, bundle_tag = self.get_active_configs()
        return SafetyEvaluator(build_registry_from_configs(configs)), bundle_tag

    def list_policies(self) -> list[PolicyRecord]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT p.*,
                       pv.version_number AS active_version_number,
                       pv.config_json AS active_config_json,
                       (SELECT COUNT(*) FROM policy_versions pv2 WHERE pv2.policy_id = p.policy_id) AS version_count
                FROM policies p
                LEFT JOIN policy_versions pv ON pv.version_id = p.active_version_id
                ORDER BY p.rule_id ASC, p.created_at ASC
                """
            ).fetchall()
            return [self._row_to_policy(r) for r in rows]
        finally:
            conn.close()

    def get_policy_detail(self, policy_id: str) -> PolicyDetailResponse | None:
        conn = self.db.connect()
        try:
            row = conn.execute(
                """
                SELECT p.*,
                       pv.version_number AS active_version_number,
                       pv.config_json AS active_config_json,
                       (SELECT COUNT(*) FROM policy_versions pv2 WHERE pv2.policy_id = p.policy_id) AS version_count
                FROM policies p
                LEFT JOIN policy_versions pv ON pv.version_id = p.active_version_id
                WHERE p.policy_id = ?
                """,
                (policy_id,),
            ).fetchone()
            if row is None:
                return None

            version_rows = conn.execute(
                """
                SELECT * FROM policy_versions
                WHERE policy_id = ?
                ORDER BY version_number DESC
                """,
                (policy_id,),
            ).fetchall()

            sim_rows = conn.execute(
                """
                SELECT * FROM policy_simulations
                WHERE policy_id = ?
                ORDER BY created_at DESC
                LIMIT 10
                """,
                (policy_id,),
            ).fetchall()

            return PolicyDetailResponse(
                policy=self._row_to_policy(row),
                versions=[self._row_to_version(v) for v in version_rows],
                recent_simulations=[self._row_to_simulation(s) for s in sim_rows],
            )
        finally:
            conn.close()

    def list_versions(self, policy_id: str) -> list[PolicyVersionRecord] | None:
        conn = self.db.connect()
        try:
            exists = conn.execute(
                "SELECT 1 FROM policies WHERE policy_id = ?", (policy_id,)
            ).fetchone()
            if exists is None:
                return None
            rows = conn.execute(
                """
                SELECT * FROM policy_versions
                WHERE policy_id = ?
                ORDER BY version_number DESC
                """,
                (policy_id,),
            ).fetchall()
            return [self._row_to_version(r) for r in rows]
        finally:
            conn.close()

    def create_policy(self, req: CreatePolicyRequest) -> PolicyRecord:
        if req.rule_id not in _SUPPORTED_RULE_IDS:
            raise ValueError(f"Unsupported rule_id '{req.rule_id}'.")

        validate_policy_constraints(
            config=req.initial_config,
            is_mandatory=req.is_mandatory,
            min_severity=req.min_severity,
        )

        policy_id = f"pol-{uuid.uuid4().hex[:10]}"
        version_id = f"{policy_id}-v1"
        now_iso = _utc_now()

        with self.db.transaction() as conn:
            existing_rule = conn.execute(
                "SELECT policy_id FROM policies WHERE rule_id = ?",
                (req.rule_id,),
            ).fetchone()
            if existing_rule is not None:
                raise ValueError(
                    f"A policy already exists for {req.rule_id} ({existing_rule['policy_id']}). "
                    "Create a new version on that policy instead."
                )

            conn.execute(
                """
                INSERT INTO policies (
                    policy_id, name, description, rule_id, active_version_id,
                    status, is_mandatory, min_severity, created_at, created_by
                ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
                """,
                (
                    policy_id,
                    req.name,
                    req.description,
                    req.rule_id,
                    version_id,
                    1 if req.is_mandatory else 0,
                    req.min_severity,
                    now_iso,
                    req.created_by,
                ),
            )
            conn.execute(
                """
                INSERT INTO policy_versions (
                    version_id, policy_id, version_number, config_json,
                    status, change_description, previous_version_id,
                    created_at, activated_at, created_by
                ) VALUES (?, ?, 1, ?, 'active', ?, NULL, ?, ?, ?)
                """,
                (
                    version_id,
                    policy_id,
                    req.initial_config.model_dump_json(),
                    req.change_description,
                    now_iso,
                    now_iso,
                    req.created_by,
                ),
            )

        detail = self.get_policy_detail(policy_id)
        assert detail is not None
        return detail.policy

    def create_draft_version(
        self, policy_id: str, req: CreatePolicyVersionRequest
    ) -> PolicyVersionRecord:
        with self.db.transaction() as conn:
            pol = conn.execute(
                "SELECT * FROM policies WHERE policy_id = ?", (policy_id,)
            ).fetchone()
            if pol is None:
                raise KeyError(f"Policy '{policy_id}' not found.")

            validate_policy_constraints(
                config=req.config,
                is_mandatory=bool(pol["is_mandatory"]),
                min_severity=pol["min_severity"],
            )

            latest = conn.execute(
                """
                SELECT version_id, version_number
                FROM policy_versions
                WHERE policy_id = ?
                ORDER BY version_number DESC
                LIMIT 1
                """,
                (policy_id,),
            ).fetchone()
            next_num = int(latest["version_number"]) + 1 if latest else 1
            prev_id = str(latest["version_id"]) if latest else None
            version_id = f"{policy_id}-v{next_num}-{uuid.uuid4().hex[:6]}"
            now_iso = _utc_now()

            conn.execute(
                """
                INSERT INTO policy_versions (
                    version_id, policy_id, version_number, config_json,
                    status, change_description, previous_version_id,
                    created_at, activated_at, created_by
                ) VALUES (?, ?, ?, ?, 'draft', ?, ?, ?, NULL, ?)
                """,
                (
                    version_id,
                    policy_id,
                    next_num,
                    req.config.model_dump_json(),
                    req.change_description,
                    prev_id,
                    now_iso,
                    req.created_by,
                ),
            )

            created = conn.execute(
                "SELECT * FROM policy_versions WHERE version_id = ?", (version_id,)
            ).fetchone()
            assert created is not None
            return self._row_to_version(created)

    def activate_version(
        self, policy_id: str, req: ActivatePolicyVersionRequest
    ) -> PolicyRecord:
        now_iso = _utc_now()
        with self.db.transaction() as conn:
            pol = conn.execute(
                "SELECT * FROM policies WHERE policy_id = ?", (policy_id,)
            ).fetchone()
            if pol is None:
                raise KeyError(f"Policy '{policy_id}' not found.")

            target = conn.execute(
                "SELECT * FROM policy_versions WHERE version_id = ? AND policy_id = ?",
                (req.version_id, policy_id),
            ).fetchone()
            if target is None:
                raise KeyError(
                    f"Version '{req.version_id}' not found for policy '{policy_id}'."
                )

            cfg = RulePolicyConfig.model_validate_json(target["config_json"])
            validate_policy_constraints(
                config=cfg,
                is_mandatory=bool(pol["is_mandatory"]),
                min_severity=pol["min_severity"],
            )

            # Archive current active version (immutable history preserved)
            if pol["active_version_id"] and pol["active_version_id"] != req.version_id:
                conn.execute(
                    """
                    UPDATE policy_versions
                    SET status = 'archived'
                    WHERE version_id = ?
                    """,
                    (pol["active_version_id"],),
                )

            conn.execute(
                """
                UPDATE policy_versions
                SET status = 'active', activated_at = COALESCE(activated_at, ?)
                WHERE version_id = ?
                """,
                (now_iso, req.version_id),
            )
            conn.execute(
                """
                UPDATE policies
                SET active_version_id = ?, status = 'active'
                WHERE policy_id = ?
                """,
                (req.version_id, policy_id),
            )

        detail = self.get_policy_detail(policy_id)
        assert detail is not None
        return detail.policy

    def simulate_policy(
        self, policy_id: str, req: SimulatePolicyRequest
    ) -> PolicySimulationDetailResponse:
        conn = self.db.connect()
        try:
            pol = conn.execute(
                "SELECT * FROM policies WHERE policy_id = ?", (policy_id,)
            ).fetchone()
            if pol is None:
                raise KeyError(f"Policy '{policy_id}' not found.")

            baseline_id = req.baseline_version_id or pol["active_version_id"]
            if not baseline_id:
                raise ValueError("Policy has no active baseline version to compare against.")

            base_row = conn.execute(
                "SELECT * FROM policy_versions WHERE version_id = ? AND policy_id = ?",
                (baseline_id, policy_id),
            ).fetchone()
            draft_row = conn.execute(
                "SELECT * FROM policy_versions WHERE version_id = ? AND policy_id = ?",
                (req.draft_version_id, policy_id),
            ).fetchone()
            if base_row is None:
                raise KeyError(f"Baseline version '{baseline_id}' not found.")
            if draft_row is None:
                raise KeyError(f"Draft version '{req.draft_version_id}' not found.")

            historical_calls = self._load_redacted_calls(
                conn, run_id=req.run_id, limit=req.max_calls
            )
        finally:
            conn.close()

        active_configs, _ = self.get_active_configs()
        rule_id = str(pol["rule_id"])

        baseline_configs = dict(active_configs)
        baseline_configs[rule_id] = RulePolicyConfig.model_validate_json(
            base_row["config_json"]
        )

        proposed_configs = dict(active_configs)
        proposed_configs[rule_id] = RulePolicyConfig.model_validate_json(
            draft_row["config_json"]
        )

        sim_out = run_policy_simulation(
            calls=historical_calls,
            target_rule_id=rule_id,
            baseline_configs=baseline_configs,
            proposed_configs=proposed_configs,
        )

        sim_id = f"sim-{uuid.uuid4().hex[:10]}"
        now_iso = _utc_now()
        with self.db.transaction() as wconn:
            wconn.execute(
                """
                INSERT INTO policy_simulations (
                    simulation_id, policy_id, baseline_version_id, draft_version_id,
                    run_id, calls_evaluated, baseline_findings_count, proposed_findings_count,
                    newly_detected_count, no_longer_detected_count, severity_changes_count,
                    affected_calls_count, regression_status, duration_ms, summary_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sim_id,
                    policy_id,
                    baseline_id,
                    req.draft_version_id,
                    req.run_id,
                    sim_out.calls_evaluated,
                    sim_out.baseline_findings_count,
                    sim_out.proposed_findings_count,
                    sim_out.newly_detected_count,
                    sim_out.no_longer_detected_count,
                    sim_out.severity_changes_count,
                    sim_out.affected_calls_count,
                    sim_out.regression_status,
                    sim_out.duration_ms,
                    json.dumps({"notes": sim_out.summary_notes}),
                    now_iso,
                ),
            )
            if sim_out.diffs:
                wconn.executemany(
                    """
                    INSERT INTO simulation_findings (
                        simulation_id, call_id, rule_id, turn_id, change_type,
                        baseline_severity, proposed_severity, evidence, explanation
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            sim_id,
                            d.call_id,
                            d.rule_id,
                            d.turn_id,
                            d.change_type,
                            d.baseline_severity,
                            d.proposed_severity,
                            d.evidence,
                            d.explanation,
                        )
                        for d in sim_out.diffs
                    ],
                )

        return PolicySimulationDetailResponse(
            simulation=PolicySimulationSummary(
                simulation_id=sim_id,
                policy_id=policy_id,
                baseline_version_id=baseline_id,
                draft_version_id=req.draft_version_id,
                run_id=req.run_id,
                calls_evaluated=sim_out.calls_evaluated,
                baseline_findings_count=sim_out.baseline_findings_count,
                proposed_findings_count=sim_out.proposed_findings_count,
                newly_detected_count=sim_out.newly_detected_count,
                no_longer_detected_count=sim_out.no_longer_detected_count,
                severity_changes_count=sim_out.severity_changes_count,
                affected_calls_count=sim_out.affected_calls_count,
                regression_status=sim_out.regression_status,
                duration_ms=sim_out.duration_ms,
                summary_notes=sim_out.summary_notes,
                created_at=datetime.fromisoformat(now_iso),
            ),
            findings=sim_out.diffs,
        )

    def get_simulation_detail(self, simulation_id: str) -> PolicySimulationDetailResponse | None:
        conn = self.db.connect()
        try:
            sim_row = conn.execute(
                "SELECT * FROM policy_simulations WHERE simulation_id = ?",
                (simulation_id,),
            ).fetchone()
            if sim_row is None:
                return None
            diff_rows = conn.execute(
                "SELECT * FROM simulation_findings WHERE simulation_id = ? ORDER BY id ASC",
                (simulation_id,),
            ).fetchall()
            return PolicySimulationDetailResponse(
                simulation=self._row_to_simulation(sim_row),
                findings=[
                    SimulationFindingDiff(
                        call_id=r["call_id"],
                        rule_id=r["rule_id"],
                        turn_id=r["turn_id"],
                        change_type=r["change_type"],
                        baseline_severity=r["baseline_severity"],
                        proposed_severity=r["proposed_severity"],
                        evidence=r["evidence"],
                        explanation=r["explanation"],
                    )
                    for r in diff_rows
                ],
            )
        finally:
            conn.close()

    @staticmethod
    def _load_redacted_calls(
        conn: sqlite3.Connection, *, run_id: str | None, limit: int
    ) -> list[CallRecordInput]:
        where = "WHERE c.audit_status != 'processing_error'"
        params: list[object] = []
        if run_id:
            where += " AND c.run_id = ?"
            params.append(run_id)

        call_rows = conn.execute(
            f"""
            SELECT c.*
            FROM calls c
            {where}
            ORDER BY c.id DESC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()

        results: list[CallRecordInput] = []
        for crow in call_rows:
            msg_rows = conn.execute(
                "SELECT * FROM messages WHERE call_pk = ? ORDER BY id ASC",
                (crow["id"],),
            ).fetchall()
            if not msg_rows:
                continue
            messages = [
                MessageInput(
                    turn_id=str(m["turn_id"]),
                    speaker=m["speaker"],
                    text=m["text"],
                    timestamp=datetime.fromisoformat(m["timestamp"]),
                )
                for m in msg_rows
            ]
            raw_tools = json.loads(crow["tool_events_json"] or "[]")
            tool_events = [ToolEventInput.model_validate(ev) for ev in raw_tools]
            results.append(
                CallRecordInput(
                    call_id=crow["call_id"],
                    agent_id=crow["agent_id"],
                    started_at=datetime.fromisoformat(crow["started_at"]),
                    consent_status=crow["consent_status"],
                    messages=messages,
                    tool_events=tool_events,
                )
            )
        return results

    @staticmethod
    def _row_to_policy(row: sqlite3.Row) -> PolicyRecord:
        cfg_raw = row["active_config_json"] if "active_config_json" in row.keys() else None
        active_cfg = RulePolicyConfig.model_validate_json(cfg_raw) if cfg_raw else None
        return PolicyRecord(
            policy_id=row["policy_id"],
            name=row["name"],
            description=row["description"],
            rule_id=row["rule_id"],
            active_version_id=row["active_version_id"],
            active_version_number=row["active_version_number"],
            active_config=active_cfg,
            status=row["status"],
            is_mandatory=bool(row["is_mandatory"]),
            min_severity=row["min_severity"],
            created_at=datetime.fromisoformat(row["created_at"]),
            created_by=row["created_by"],
            version_count=int(row["version_count"] or 0),
        )

    @staticmethod
    def _row_to_version(row: sqlite3.Row) -> PolicyVersionRecord:
        return PolicyVersionRecord(
            version_id=row["version_id"],
            policy_id=row["policy_id"],
            version_number=int(row["version_number"]),
            config=RulePolicyConfig.model_validate_json(row["config_json"]),
            status=row["status"],
            change_description=row["change_description"],
            previous_version_id=row["previous_version_id"],
            created_at=datetime.fromisoformat(row["created_at"]),
            activated_at=(
                datetime.fromisoformat(row["activated_at"])
                if row["activated_at"]
                else None
            ),
            created_by=row["created_by"],
        )

    @staticmethod
    def _row_to_simulation(row: sqlite3.Row) -> PolicySimulationSummary:
        notes = ""
        try:
            notes = json.loads(row["summary_json"] or "{}").get("notes", "")
        except Exception:
            notes = ""
        return PolicySimulationSummary(
            simulation_id=row["simulation_id"],
            policy_id=row["policy_id"],
            baseline_version_id=row["baseline_version_id"],
            draft_version_id=row["draft_version_id"],
            run_id=row["run_id"],
            calls_evaluated=int(row["calls_evaluated"]),
            baseline_findings_count=int(row["baseline_findings_count"]),
            proposed_findings_count=int(row["proposed_findings_count"]),
            newly_detected_count=int(row["newly_detected_count"]),
            no_longer_detected_count=int(row["no_longer_detected_count"]),
            severity_changes_count=int(row["severity_changes_count"]),
            affected_calls_count=int(row["affected_calls_count"]),
            regression_status=row["regression_status"],
            duration_ms=float(row["duration_ms"]),
            summary_notes=notes,
            created_at=datetime.fromisoformat(row["created_at"]),
        )
