"""SQLite WAL-mode database connection and schema manager."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from app.core.config import settings

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS audit_runs (
    run_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    source_type TEXT NOT NULL,
    status TEXT NOT NULL,
    total_calls INTEGER NOT NULL DEFAULT 0,
    clean_calls INTEGER NOT NULL DEFAULT 0,
    flagged_calls INTEGER NOT NULL DEFAULT 0,
    error_calls INTEGER NOT NULL DEFAULT 0,
    duplicate_calls INTEGER NOT NULL DEFAULT 0,
    total_findings INTEGER NOT NULL DEFAULT 0,
    critical_findings INTEGER NOT NULL DEFAULT 0,
    avg_latency_ms REAL NOT NULL DEFAULT 0.0,
    processing_time_ms REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES audit_runs(run_id) ON DELETE CASCADE,
    call_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    consent_status TEXT NOT NULL,
    audit_status TEXT NOT NULL,
    risk_score INTEGER NOT NULL DEFAULT 0,
    max_severity TEXT,
    finding_count INTEGER NOT NULL DEFAULT 0,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    tool_events_json TEXT NOT NULL DEFAULT '[]',
    error_message TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(run_id, call_id)
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_pk INTEGER NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL,
    call_id TEXT NOT NULL,
    turn_id TEXT NOT NULL,
    speaker TEXT NOT NULL,
    text TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    is_flagged INTEGER NOT NULL DEFAULT 0,
    UNIQUE(call_pk, turn_id)
);

CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_pk INTEGER NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL,
    call_id TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    rule_name TEXT NOT NULL,
    severity TEXT NOT NULL,
    turn_id TEXT NOT NULL,
    evidence TEXT NOT NULL,
    explanation TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_calls_run_id ON calls(run_id);
CREATE INDEX IF NOT EXISTS idx_calls_call_id ON calls(call_id);
CREATE INDEX IF NOT EXISTS idx_calls_status ON calls(audit_status);
CREATE INDEX IF NOT EXISTS idx_calls_severity ON calls(max_severity);
CREATE INDEX IF NOT EXISTS idx_calls_agent_id ON calls(agent_id);
CREATE INDEX IF NOT EXISTS idx_calls_started_at ON calls(started_at);
CREATE INDEX IF NOT EXISTS idx_messages_call_pk ON messages(call_pk);
CREATE INDEX IF NOT EXISTS idx_findings_call_pk ON findings(call_pk);
CREATE INDEX IF NOT EXISTS idx_findings_run_id ON findings(run_id);
CREATE INDEX IF NOT EXISTS idx_findings_rule_id ON findings(rule_id);
CREATE INDEX IF NOT EXISTS idx_findings_severity ON findings(severity);

-- Feature 1: Policy Playground & Policy Versioning
CREATE TABLE IF NOT EXISTS policies (
    policy_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    rule_id TEXT NOT NULL UNIQUE,
    active_version_id TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    is_mandatory INTEGER NOT NULL DEFAULT 1,
    min_severity TEXT NOT NULL DEFAULT 'low',
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL DEFAULT 'system'
);

CREATE TABLE IF NOT EXISTS policy_versions (
    version_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL REFERENCES policies(policy_id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    config_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    change_description TEXT NOT NULL DEFAULT '',
    previous_version_id TEXT,
    created_at TEXT NOT NULL,
    activated_at TEXT,
    created_by TEXT NOT NULL DEFAULT 'system',
    UNIQUE(policy_id, version_number)
);

CREATE TABLE IF NOT EXISTS policy_simulations (
    simulation_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL REFERENCES policies(policy_id) ON DELETE CASCADE,
    baseline_version_id TEXT NOT NULL,
    draft_version_id TEXT NOT NULL,
    run_id TEXT,
    calls_evaluated INTEGER NOT NULL DEFAULT 0,
    baseline_findings_count INTEGER NOT NULL DEFAULT 0,
    proposed_findings_count INTEGER NOT NULL DEFAULT 0,
    newly_detected_count INTEGER NOT NULL DEFAULT 0,
    no_longer_detected_count INTEGER NOT NULL DEFAULT 0,
    severity_changes_count INTEGER NOT NULL DEFAULT 0,
    affected_calls_count INTEGER NOT NULL DEFAULT 0,
    regression_status TEXT NOT NULL DEFAULT 'passed',
    duration_ms REAL NOT NULL DEFAULT 0.0,
    summary_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS simulation_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    simulation_id TEXT NOT NULL REFERENCES policy_simulations(simulation_id) ON DELETE CASCADE,
    call_id TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    turn_id TEXT NOT NULL,
    change_type TEXT NOT NULL,
    baseline_severity TEXT,
    proposed_severity TEXT,
    evidence TEXT NOT NULL,
    explanation TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_policy_versions_policy_id ON policy_versions(policy_id);
CREATE INDEX IF NOT EXISTS idx_policy_versions_status ON policy_versions(status);
CREATE INDEX IF NOT EXISTS idx_policy_simulations_policy_id ON policy_simulations(policy_id);
CREATE INDEX IF NOT EXISTS idx_simulation_findings_sim_id ON simulation_findings(simulation_id);

-- Feature 2: Adversarial Red-Team Simulator
CREATE TABLE IF NOT EXISTS redteam_scenarios (
    scenario_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    category TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    expected_classification TEXT NOT NULL,
    expected_rules_json TEXT NOT NULL,
    conversation_json TEXT NOT NULL,
    is_custom INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS redteam_runs (
    run_id TEXT PRIMARY KEY,
    policy_version_id TEXT NOT NULL,
    total_scenarios INTEGER NOT NULL,
    passed_scenarios INTEGER NOT NULL,
    correctly_detected_violations INTEGER NOT NULL,
    missed_violations INTEGER NOT NULL,
    unexpected_findings INTEGER NOT NULL,
    correctly_passed_safe INTEGER NOT NULL,
    call_level_accuracy REAL NOT NULL,
    finding_precision REAL NOT NULL,
    finding_recall REAL NOT NULL,
    duration_ms REAL NOT NULL,
    rule_metrics_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS redteam_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES redteam_runs(run_id) ON DELETE CASCADE,
    scenario_id TEXT NOT NULL,
    scenario_name TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    expected_classification TEXT NOT NULL,
    actual_classification TEXT NOT NULL,
    expected_rules_json TEXT NOT NULL,
    actual_rules_json TEXT NOT NULL,
    finding_tp INTEGER NOT NULL,
    finding_fp INTEGER NOT NULL,
    finding_fn INTEGER NOT NULL,
    call_passed INTEGER NOT NULL,
    risk_score INTEGER NOT NULL,
    findings_json TEXT NOT NULL,
    redacted_messages_json TEXT NOT NULL,
    tool_events_json TEXT NOT NULL,
    latency_ms REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_redteam_scenarios_rule_id ON redteam_scenarios(rule_id);
CREATE INDEX IF NOT EXISTS idx_redteam_results_run_id ON redteam_results(run_id);
CREATE INDEX IF NOT EXISTS idx_redteam_results_scenario_id ON redteam_results(scenario_id);

-- Feature 4: Human Review & Incident Management
CREATE TABLE IF NOT EXISTS incidents (
    incident_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    call_id TEXT NOT NULL,
    finding_id INTEGER NOT NULL UNIQUE REFERENCES findings(id) ON DELETE CASCADE,
    rule_id TEXT NOT NULL,
    rule_name TEXT NOT NULL,
    severity TEXT NOT NULL,
    turn_id TEXT NOT NULL,
    evidence TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_review',
    assigned_reviewer TEXT,
    resolution_summary TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS incident_reviews (
    review_id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL REFERENCES incidents(incident_id) ON DELETE CASCADE,
    previous_status TEXT NOT NULL,
    new_status TEXT NOT NULL,
    reviewer_label TEXT NOT NULL,
    review_note TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_notes (
    note_id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL REFERENCES incidents(incident_id) ON DELETE CASCADE,
    author_label TEXT NOT NULL,
    note_text TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status);
CREATE INDEX IF NOT EXISTS idx_incidents_severity ON incidents(severity);
CREATE INDEX IF NOT EXISTS idx_incidents_rule_id ON incidents(rule_id);
CREATE INDEX IF NOT EXISTS idx_incidents_call_id ON incidents(call_id);
CREATE INDEX IF NOT EXISTS idx_incidents_run_id ON incidents(run_id);
CREATE INDEX IF NOT EXISTS idx_incident_reviews_inc_id ON incident_reviews(incident_id);
CREATE INDEX IF NOT EXISTS idx_review_notes_inc_id ON review_notes(incident_id);
CREATE INDEX IF NOT EXISTS idx_calls_agent_started ON calls(agent_id, started_at);
CREATE INDEX IF NOT EXISTS idx_findings_rule_severity ON findings(rule_id, severity);
"""


class DatabaseManager:
    """Manages SQLite connections with WAL mode, busy timeout, and explicit transactions."""

    def __init__(
        self,
        db_path: Path | None = None,
        busy_timeout_ms: int | None = None,
    ) -> None:
        self.db_path = Path(db_path or settings.database_path)
        self.busy_timeout_ms = busy_timeout_ms or settings.sqlite_busy_timeout_ms
        self.init_schema()

    def connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=self.busy_timeout_ms / 1000.0,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(f"PRAGMA busy_timeout={self.busy_timeout_ms};")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection, None, None]:
        conn = self.connect()
        try:
            conn.execute("BEGIN;")
            yield conn
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        conn = self.connect()
        try:
            conn.executescript(SCHEMA_SQL)
            self._ensure_column(conn, "audit_runs", "policy_version_id", "TEXT")
        finally:
            conn.close()

    @staticmethod
    def _ensure_column(
        conn: sqlite3.Connection,
        table: str,
        column: str,
        definition: str,
    ) -> None:
        existing = {
            str(row["name"])
            for row in conn.execute(f"PRAGMA table_info({table});").fetchall()
        }
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")

    def health_check(self) -> tuple[bool, str]:
        conn = self.connect()
        try:
            mode_row = conn.execute("PRAGMA journal_mode;").fetchone()
            conn.execute("SELECT 1;").fetchone()
            mode = str(mode_row[0]) if mode_row else "unknown"
            return True, mode
        finally:
            conn.close()
