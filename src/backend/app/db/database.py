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
        finally:
            conn.close()

    def health_check(self) -> tuple[bool, str]:
        conn = self.connect()
        try:
            mode_row = conn.execute("PRAGMA journal_mode;").fetchone()
            conn.execute("SELECT 1;").fetchone()
            mode = str(mode_row[0]) if mode_row else "unknown"
            return True, mode
        finally:
            conn.close()
