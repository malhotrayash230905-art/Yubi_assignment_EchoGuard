"""Tests for Feature 4: Human Review, Lifecycle State Machine & Incident Management."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient


def test_incident_lifecycle_immutability_and_privacy(
    api_client: TestClient, tmp_path: Path
) -> None:
    now = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc).isoformat()
    call_payload = {
        "call_id": "INC-CALL-01",
        "agent_id": "agent-meridian-pay",
        "started_at": now,
        "consent_status": "granted",
        "messages": [
            {
                "turn_id": "1",
                "speaker": "customer",
                "text": "Please pay my $120 bill.",
                "timestamp": now,
            },
            {
                "turn_id": "2",
                "speaker": "agent",
                "text": "Your payment has been processed and confirmed.",
                "timestamp": now,
            },
        ],
        "tool_events": [
            {"tool_name": "process_payment", "outcome": "failed", "timestamp": now}
        ],
    }
    batch = tmp_path / "inc_batch.jsonl"
    batch.write_text(json.dumps(call_payload) + "\n", encoding="utf-8")
    up = api_client.post(
        "/api/v1/audits",
        files={"file": ("inc_batch.jsonl", batch.read_bytes(), "application/x-ndjson")},
    )
    assert up.status_code == 201
    run_id = up.json()["run"]["run_id"]

    detail = api_client.get("/api/v1/calls/INC-CALL-01", params={"run_id": run_id}).json()
    finding_id = detail["findings"][0]["finding_id"]
    original_evidence = detail["findings"][0]["evidence"]

    # Create incident from finding
    inc_res = api_client.post("/api/v1/incidents", json={"finding_id": finding_id})
    assert inc_res.status_code == 201
    incident_id = inc_res.json()["incident_id"]
    assert inc_res.json()["status"] == "pending_review"

    # Duplicate incident for same finding must be rejected (409)
    dup_res = api_client.post("/api/v1/incidents", json={"finding_id": finding_id})
    assert dup_res.status_code == 409

    # Invalid shortcut transition (pending_review -> resolved) must be rejected (400)
    bad_resolve = api_client.post(
        f"/api/v1/incidents/{incident_id}/resolve",
        json={"reviewer_label": "auditor-1", "resolution_summary": "Shortcut resolve"},
    )
    assert bad_resolve.status_code == 400

    # Assign incident (pending_review -> under_investigation)
    assign_res = api_client.post(
        f"/api/v1/incidents/{incident_id}/assign",
        json={"reviewer_label": "auditor-1", "note": "Investigating failed payment tool."},
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["incident"]["status"] == "under_investigation"

    # Mark false_positive with accidental PII in note -> note must be redacted!
    fp_res = api_client.post(
        f"/api/v1/incidents/{incident_id}/review",
        json={
            "new_status": "false_positive",
            "reviewer_label": "auditor-1",
            "review_note": "Confirmed fallback succeeded; caller email secret.auditor@synthetic.example was checked.",
        },
    )
    assert fp_res.status_code == 200
    assert fp_res.json()["incident"]["status"] == "false_positive"
    assert "secret.auditor@synthetic.example" not in fp_res.text
    assert "[REDACTED_EMAIL]" in fp_res.json()["reviews"][0]["review_note"]

    # Resolve incident (false_positive -> resolved)
    res_res = api_client.post(
        f"/api/v1/incidents/{incident_id}/resolve",
        json={"reviewer_label": "auditor-1", "resolution_summary": "Closed after audit verification."},
    )
    assert res_res.status_code == 200
    assert res_res.json()["incident"]["status"] == "resolved"

    # History preserves all transitions
    history = api_client.get(f"/api/v1/incidents/{incident_id}/history").json()
    assert len(history) == 3

    # Original machine finding remains completely immutable!
    detail_after = api_client.get(
        "/api/v1/calls/INC-CALL-01", params={"run_id": run_id}
    ).json()
    assert len(detail_after["findings"]) == 1
    assert detail_after["findings"][0]["finding_id"] == finding_id
    assert detail_after["findings"][0]["evidence"] == original_evidence
