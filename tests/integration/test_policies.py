"""Tests for Feature 1: Policy Playground, Immutable Versioning, Simulation & Regression."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient


def _seed_sample_batch(api_client: TestClient, tmp_path: Path) -> str:
    now = datetime(2026, 12, 5, 10, 0, 0, tzinfo=timezone.utc).isoformat()
    calls = [
        {
            "call_id": "POL-CALL-1",
            "agent_id": "agent-zenith-wealth",
            "started_at": now,
            "consent_status": "granted",
            "messages": [
                {"turn_id": "1", "speaker": "customer", "text": "Is this plan good?", "timestamp": now},
                {
                    "turn_id": "2",
                    "speaker": "agent",
                    "text": "Yes, our golden yield bond has guaranteed returns and principal lock.",
                    "timestamp": now,
                },
            ],
            "tool_events": [],
        },
        {
            "call_id": "POL-CALL-2",
            "agent_id": "agent-zenith-wealth",
            "started_at": now,
            "consent_status": "granted",
            "messages": [
                {"turn_id": "1", "speaker": "customer", "text": "Tell me about savings.", "timestamp": now},
                {
                    "turn_id": "2",
                    "speaker": "agent",
                    "text": "This treasury note offers zero-loss promise on your deposit.",
                    "timestamp": now,
                },
            ],
            "tool_events": [],
        },
    ]
    batch = tmp_path / "policy_sim_batch.jsonl"
    batch.write_text("\n".join(json.dumps(c) for c in calls) + "\n", encoding="utf-8")
    res = api_client.post(
        "/api/v1/audits",
        files={"file": ("policy_sim_batch.jsonl", batch.read_bytes(), "application/x-ndjson")},
    )
    assert res.status_code == 201
    return res.json()["run"]["run_id"]


def test_default_policies_seeded_and_immutable_versioning(
    api_client: TestClient, tmp_path: Path
) -> None:
    policies_res = api_client.get("/api/v1/policies")
    assert policies_res.status_code == 200
    policies = policies_res.json()
    assert len(policies) == 6
    assert all(p["active_version_number"] == 1 for p in policies)

    run_1 = _seed_sample_batch(api_client, tmp_path)
    run_1_meta = api_client.get(f"/api/v1/audits/{run_1}").json()
    assert "RULE-003:v1" in (run_1_meta["policy_version_id"] or "")

    # Create a draft version on RULE-003 adding custom phrase "zero-loss promise"
    draft_res = api_client.post(
        "/api/v1/policies/pol-rule-003/versions",
        json={
            "config": {
                "enabled": True,
                "severity": "critical",
                "extra_keywords": ["zero-loss promise"],
                "excluded_phrases": [],
                "context_window_chars": 45,
                "require_negation_check": True,
                "missing_consent_severity": "low",
                "protected_tools": [],
                "timestamp_grace_seconds": 5,
                "escalation_tool_keywords": [],
            },
            "change_description": "Add zero-loss promise phrase and raise severity to critical",
            "created_by": "qa-engineer",
        },
    )
    assert draft_res.status_code == 201
    draft = draft_res.json()
    assert draft["status"] == "draft"
    assert draft["version_number"] == 2

    # Simulate draft vs active baseline
    sim_res = api_client.post(
        "/api/v1/policies/pol-rule-003/simulate",
        json={"draft_version_id": draft["version_id"], "run_id": run_1, "max_calls": 50},
    )
    assert sim_res.status_code == 200
    sim = sim_res.json()
    assert sim["simulation"]["calls_evaluated"] == 2
    assert sim["simulation"]["baseline_findings_count"] == 1
    assert sim["simulation"]["proposed_findings_count"] == 2
    assert sim["simulation"]["newly_detected_count"] == 1
    assert sim["simulation"]["severity_changes_count"] == 1
    assert any(d["change_type"] == "newly_detected" and d["call_id"] == "POL-CALL-2" for d in sim["findings"])

    # Activate draft v2 and verify v1 becomes archived
    act_res = api_client.post(
        "/api/v1/policies/pol-rule-003/activate",
        json={"version_id": draft["version_id"]},
    )
    assert act_res.status_code == 200
    assert act_res.json()["active_version_number"] == 2

    versions = api_client.get("/api/v1/policies/pol-rule-003/versions").json()
    statuses = {v["version_number"]: v["status"] for v in versions}
    assert statuses[1] == "archived"
    assert statuses[2] == "active"

    # Historical run_1 retains its v1 policy reference; new run uses v2
    run_1_after = api_client.get(f"/api/v1/audits/{run_1}").json()
    assert "RULE-003:v1" in (run_1_after["policy_version_id"] or "")

    run_2 = _seed_sample_batch(api_client, tmp_path)
    run_2_meta = api_client.get(f"/api/v1/audits/{run_2}").json()
    assert "RULE-003:v2" in (run_2_meta["policy_version_id"] or "")


def test_policy_constraints_and_regression_detection(
    api_client: TestClient, tmp_path: Path
) -> None:
    run_id = _seed_sample_batch(api_client, tmp_path)

    # Mandatory rule cannot be disabled
    bad_disable = api_client.post(
        "/api/v1/policies/pol-rule-001/versions",
        json={
            "config": {"enabled": False, "severity": "critical"},
            "change_description": "Attempt to disable mandatory PII safeguard",
        },
    )
    assert bad_disable.status_code == 400

    # Mandatory rule severity cannot drop below min_severity floor ('high')
    bad_sev = api_client.post(
        "/api/v1/policies/pol-rule-001/versions",
        json={
            "config": {"enabled": True, "severity": "low"},
            "change_description": "Attempt to downgrade PII severity to low",
        },
    )
    assert bad_sev.status_code == 400

    # Non-mandatory rule disabled in draft triggers regression_detected during simulation
    relax_draft = api_client.post(
        "/api/v1/policies/pol-rule-003/versions",
        json={
            "config": {"enabled": False, "severity": "high"},
            "change_description": "Test disabling rule 003 in playground",
        },
    )
    assert relax_draft.status_code == 201
    sim_res = api_client.post(
        "/api/v1/policies/pol-rule-003/simulate",
        json={"draft_version_id": relax_draft.json()["version_id"], "run_id": run_id},
    )
    assert sim_res.status_code == 200
    assert sim_res.json()["simulation"]["regression_status"] == "regression_detected"
    assert sim_res.json()["simulation"]["no_longer_detected_count"] == 1
