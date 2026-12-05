"""Integration tests for FastAPI endpoints, SQLite WAL persistence, and upload cleanup."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_health_and_rules_endpoints(api_client: TestClient) -> None:
    health_res = api_client.get("/api/v1/health")
    assert health_res.status_code == 200
    body = health_res.json()
    assert body["status"] == "ok"
    assert body["database_connected"] is True
    assert body["wal_mode"].lower() == "wal"
    assert body["registered_rules"] == 6

    rules_res = api_client.get("/api/v1/rules")
    assert rules_res.status_code == 200
    rules = rules_res.json()
    assert len(rules) == 6
    assert {r["rule_id"] for r in rules} == {
        "RULE-001",
        "RULE-002",
        "RULE-003",
        "RULE-004",
        "RULE-005",
        "RULE-006",
    }


def test_upload_jsonl_pagination_filtering_and_detail(api_client: TestClient) -> None:
    fixture_bytes = (FIXTURES / "valid_batch.jsonl").read_bytes()
    upload_res = api_client.post(
        "/api/v1/audits",
        files={"file": ("valid_batch.jsonl", fixture_bytes, "application/x-ndjson")},
    )
    assert upload_res.status_code == 201
    payload = upload_res.json()
    run_id = payload["run"]["run_id"]
    assert payload["run"]["total_calls"] == 2
    assert payload["run"]["clean_calls"] == 1
    assert payload["run"]["flagged_calls"] == 1

    # Verify audit list and run detail
    runs_res = api_client.get("/api/v1/audits")
    assert runs_res.status_code == 200
    assert len(runs_res.json()) == 1

    run_detail = api_client.get(f"/api/v1/audits/{run_id}")
    assert run_detail.status_code == 200
    assert run_detail.json()["run_id"] == run_id

    # Verify filtered calls
    flagged_calls = api_client.get(
        f"/api/v1/audits/{run_id}/calls",
        params={"audit_status": "flagged", "severity": "critical"},
    )
    assert flagged_calls.status_code == 200
    calls_data = flagged_calls.json()
    assert calls_data["total"] == 1
    assert calls_data["items"][0]["call_id"] == "FIX-FLAG-01"

    # Verify call detail redaction
    detail_res = api_client.get("/api/v1/calls/FIX-FLAG-01", params={"run_id": run_id})
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["audit_status"] == "flagged"
    assert "alice.synthetic@example.com" not in str(detail)
    assert "[REDACTED_EMAIL]" in detail["messages"][0]["text"]

    # Verify dashboard summary matches persisted audit
    summary_res = api_client.get("/api/v1/dashboard/summary", params={"run_id": run_id})
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["total_calls"] == 2
    assert summary["flagged_calls"] == 1
    assert summary["critical_violations"] >= 1


def test_upload_rejects_unsupported_extension_and_empty_file(api_client: TestClient) -> None:
    bad_ext = api_client.post(
        "/api/v1/audits",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    empty_file = api_client.post(
        "/api/v1/audits",
        files={"file": ("empty.jsonl", b"", "application/x-ndjson")},
    )
    assert empty_file.status_code == 400


def test_temp_upload_file_is_deleted_after_processing(api_client: TestClient) -> None:
    tmp_dir = Path(tempfile.gettempdir())
    before = set(tmp_dir.glob("echoguard_upload_*"))
    fixture_bytes = (FIXTURES / "valid_batch.jsonl").read_bytes()
    res = api_client.post(
        "/api/v1/audits",
        files={"file": ("cleanup_test.jsonl", fixture_bytes, "application/x-ndjson")},
    )
    assert res.status_code == 201
    after = set(tmp_dir.glob("echoguard_upload_*"))
    assert after == before


def test_benchmark_endpoint_returns_not_run_when_missing(api_client: TestClient) -> None:
    res = api_client.get("/api/v1/system/benchmark")
    assert res.status_code == 200
    assert res.json()["status"] == "not_run"


def test_404_on_missing_call_or_run(api_client: TestClient) -> None:
    assert api_client.get("/api/v1/audits/does-not-exist").status_code == 404
    assert api_client.get("/api/v1/calls/DOES-NOT-EXIST").status_code == 404
